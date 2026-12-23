"""Report endpoints (docs/02 §4.14). Reads are aggregates computed per request;
exports are frozen as ReportSnapshot and printed to PDF by the portal."""

from __future__ import annotations

from django.contrib.auth import get_user_model
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.translation import gettext
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, viewsets
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from academic.models import AcademicYear, CourseOffering, OfferingInstructor, Term
from accounts import rbac
from accounts.rbac import Role
from audit.services import RequestMeta
from core.permissions import capability
from core.text import clean_number
from organization.models import Department, Program

from . import metrics, services
from .models import ReportSnapshot
from .serializers import (
    AdmissionsReportSerializer,
    AffairsReportSerializer,
    DepartmentReportSerializer,
    ReportSnapshotCreateSerializer,
    ReportSnapshotListSerializer,
    ReportSnapshotSerializer,
    TeacherProfileSerializer,
    TeachersReportSerializer,
    TranscriptSerializer,
)

TERM = OpenApiParameter("term", int, description="Defaults to the current term.")
DEPARTMENT = OpenApiParameter("department", int)


def _int(value, name: str) -> int | None:
    if value in (None, ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ValidationError({name: [gettext("Expected a number.")]}) from None


def _term(value) -> Term:
    term_id = _int(value, "term")
    term = Term.objects.filter(pk=term_id).first() if term_id else metrics.current_term()
    if term is None:
        raise NotFound(gettext("No term."))
    return term


def _places(scope: rbac.Scope, value) -> tuple[list[int], list[int] | None]:
    """Departments to report on — the one asked for (if in scope) or all in scope — and, for a
    programme's head or supervisor, the programmes of them the report is limited to (``None``:
    the whole departments). Owner, 2026-11-13: a programme is reported like a department."""
    department_id = _int(value, "department")
    if department_id is not None:
        if scope.allows(department_id):
            return [department_id], None
        programs = list(
            Program.objects.filter(department_id=department_id, pk__in=scope.programs).values_list(
                "id", flat=True
            )
        )
        if not programs:
            raise PermissionDenied()
        return [department_id], programs
    if scope.everything:
        return list(Department.objects.values_list("id", flat=True)), None
    if scope.departments:
        return sorted(scope.departments), None
    programs = sorted(scope.programs)
    departments = Program.objects.filter(pk__in=programs).values_list("department_id", flat=True)
    return sorted(set(departments)), programs


def _whole_departments(programs: list[int] | None) -> None:
    """A saved report is filed under a department, for that department's roles to find: one
    limited to some of its programmes is read on the page, not saved."""
    if programs is not None:
        raise PermissionDenied(gettext("Saved reports are kept by department."))


def _term_ref(term: Term) -> dict:
    return {"id": term.id, "name": term.name_ar, "week": metrics.weeks_elapsed(term)}


# ─── Department ───────────────────────────────────────────────────────────


def build_department(
    user, term_value, department_value
) -> tuple[dict, Term, list[int], list[int] | None]:
    """The report, its term, its departments and — when it covers only some programmes of
    them — those programmes."""
    scope = rbac.scope_for(user, "reports.department")
    term = _term(term_value)
    dept_ids, programs = _places(scope, department_value)
    also = []
    if programs is None and not scope.everything and _int(department_value, "department") is None:
        # One who runs a department and heads a programme of another reads both (docs/03 §2:
        # rights add up), like the teachers' report.
        also = sorted(
            Program.objects.filter(pk__in=scope.programs)
            .exclude(department_id__in=dept_ids)
            .values_list("id", flat=True)
        )
    data = metrics.department_report(term, dept_ids, program_ids=programs, also_programs=also)
    return data, term, dept_ids, programs if programs is not None else also or None


class DepartmentReportView(APIView):
    permission_classes = [capability("reports.department")]

    @extend_schema(parameters=[TERM, DEPARTMENT], responses=DepartmentReportSerializer)
    def get(self, request):
        data, *_ = build_department(
            request.user, request.query_params.get("term"), request.query_params.get("department")
        )
        return Response(DepartmentReportSerializer(data).data)


# ─── Teachers ─────────────────────────────────────────────────────────────


def build_teachers(user, term_value, department_value, kind) -> tuple[dict, Term]:
    scope = rbac.scope_for(user, "reports.teachers")
    term = _term(term_value)
    department_id = _int(department_value, "department")
    if department_id is not None:
        _places(scope, department_value)  # in scope, as a department or through a programme
    if kind not in (None, "", "teacher", "ta"):
        raise ValidationError({"kind": [gettext("teacher or ta.")]})
    data = metrics.teachers_report(term, scope, department_id=department_id, kind=kind or None)
    return data, term


class TeachersReportView(APIView):
    permission_classes = [capability("reports.teachers")]

    @extend_schema(
        operation_id="reports_teachers_list",
        parameters=[TERM, DEPARTMENT, OpenApiParameter("kind", str, enum=["teacher", "ta"])],
        responses=TeachersReportSerializer,
    )
    def get(self, request):
        params = request.query_params
        data, _ = build_teachers(
            request.user, params.get("term"), params.get("department"), params.get("kind")
        )
        return Response(TeachersReportSerializer(data).data)


def teacher_profile(term, scope, teacher, *, notices) -> dict | None:
    """One teacher's indicators and courses for ``term`` within ``scope``; None if there is
    nothing to show. ``notices`` is the HR file (None when the viewer may not see it)."""
    rows = metrics.teacher_rows(term, scope, user_ids={teacher.id})
    if not rows:
        return None
    before = metrics.previous_term(term)
    previous = metrics.teacher_rows(before, scope, user_ids={teacher.id}) if before else []
    offerings = scope.filter(
        CourseOffering.objects.filter(term=term, instructors__user=teacher).exclude(
            status=CourseOffering.Status.DRAFT  # not counted in the row above it either
        ),
        "course__department_id",
        "course__program_id",
    ).select_related("course")
    stats = metrics._offering_stats([o.id for o in offerings], timezone.now())
    roles = dict(
        OfferingInstructor.objects.filter(offering__in=offerings, user=teacher).values_list(
            "offering_id", "role"
        )
    )
    planned = metrics.weeks_elapsed(term) * metrics.thresholds()["lectures_per_week"]
    return {
        "term": _term_ref(term),
        "thresholds": metrics.thresholds(),
        "row": rows[0],
        "previous": previous[0] if previous else None,
        "offerings": [
            {
                "public_id": o.public_id,
                "code": o.course.code,
                "name": o.course.name_ar,
                "role": roles.get(o.id, "teacher"),
                "students": stats[o.id]["students"],
                "lectures": stats[o.id]["lectures"],
                "planned": planned,
                "ungraded": stats[o.id]["ungraded"],
            }
            for o in offerings
        ],
        "notices": notices,
    }


class TeacherProfileView(APIView):
    """One teacher's indicators, courses and (for HR roles) the notices in their file."""

    permission_classes = [capability("reports.teachers")]

    @extend_schema(
        operation_id="reports_teacher_profile",
        parameters=[TERM],
        responses=TeacherProfileSerializer,
    )
    def get(self, request, public_id):
        user = request.user
        teacher = get_object_or_404(get_user_model(), public_id=public_id)
        notices = None
        if rbac.can(user, "hr.view"):
            from notifications.models import HRNotice

            notices = HRNotice.objects.filter(teacher=teacher).select_related(
                "teacher", "sent_by", "term"
            )
        data = teacher_profile(
            _term(request.query_params.get("term")),
            rbac.scope_for(user, "reports.teachers"),
            teacher,
            notices=notices,
        )
        if data is None:
            raise NotFound()
        return Response(TeacherProfileSerializer(data).data)


class MyTeachingView(APIView):
    """A teacher's or TA's own indicators (docs/03 §7 «تقارير الأساتذة»: 👁 ذاته; review
    2026-10-25 decisions, item 6): the same figures the department and HR see, for themself,
    across every department they teach in. The HR file stays with HR."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        operation_id="reports_my_teaching",
        parameters=[TERM],
        responses=TeacherProfileSerializer,
    )
    def get(self, request):
        user = request.user
        if not rbac.roles_of(user) & {Role.TEACHER, Role.TA}:
            raise PermissionDenied()
        data = teacher_profile(
            _term(request.query_params.get("term")),
            rbac.Scope(everything=True),
            user,
            notices=None,
        )
        if data is None:
            raise NotFound(gettext("No courses this term."))
        return Response(TeacherProfileSerializer(data).data)


# ─── Admissions / student affairs ─────────────────────────────────────────


def build_admissions(user, cycle_value, department_value):
    from admissions.models import AdmissionCycle

    scope = rbac.scope_for(user, "reports.admissions")
    department_id = _int(department_value, "department")
    programs = None
    if department_id is not None or not scope.everything:
        # A department role reports on one of its departments, never the college: the first
        # one unless the page picks another. A programme's head: their programmes of it.
        dept_ids, programs = _places(scope, department_value)
        if not dept_ids:
            raise PermissionDenied()
        department_id = department_id if department_id is not None else dept_ids[0]
        if programs is not None:
            programs = list(
                Program.objects.filter(pk__in=programs, department_id=department_id).values_list(
                    "id", flat=True
                )
            )
    cycle_id = _int(cycle_value, "cycle")
    cycles = scope.filter(
        AdmissionCycle.objects.order_by("-opens_at"),
        "intakes__program__department",
        "intakes__program",
    ).distinct()
    cycle = cycles.filter(pk=cycle_id).first() if cycle_id else cycles.first()
    if cycle is None:
        raise NotFound(gettext("No admission cycle."))
    data = metrics.admissions_report(cycle, department_id=department_id, program_ids=programs)
    return data, cycle, department_id, programs


class AdmissionsReportView(APIView):
    permission_classes = [capability("reports.admissions")]

    @extend_schema(
        parameters=[OpenApiParameter("cycle", int), DEPARTMENT],
        responses=AdmissionsReportSerializer,
    )
    def get(self, request):
        data, *_ = build_admissions(
            request.user, request.query_params.get("cycle"), request.query_params.get("department")
        )
        return Response(AdmissionsReportSerializer(data).data)


def build_affairs(user, year_value, department_value):
    year_id = _int(year_value, "year")
    years = AcademicYear.objects.order_by("-starts_on")
    year = (
        years.filter(pk=year_id).first()
        if year_id
        else years.filter(is_current=True).first() or years.first()
    )
    if year is None:
        raise NotFound(gettext("No academic year."))
    department_id = _int(department_value, "department")
    return metrics.affairs_report(year, department_id=department_id), year


class AffairsReportView(APIView):
    permission_classes = [capability("reports.affairs")]

    @extend_schema(
        parameters=[OpenApiParameter("year", int), DEPARTMENT],
        responses=AffairsReportSerializer,
    )
    def get(self, request):
        data, _ = build_affairs(
            request.user, request.query_params.get("year"), request.query_params.get("department")
        )
        return Response(AffairsReportSerializer(data).data)


# ─── Snapshots ────────────────────────────────────────────────────────────

SNAPSHOT_SERIALIZERS = {
    ReportSnapshot.Kind.DEPARTMENT: DepartmentReportSerializer,
    ReportSnapshot.Kind.TEACHERS: TeachersReportSerializer,
    ReportSnapshot.Kind.ADMISSIONS: AdmissionsReportSerializer,
    ReportSnapshot.Kind.AFFAIRS: AffairsReportSerializer,
}


class ReportSnapshotViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    """Frozen exports. The server computes the data; they are never edited or deleted."""

    permission_classes = [IsAuthenticated]
    lookup_field = "public_id"
    filterset_fields = ["kind"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return ReportSnapshot.objects.none()
        return services.visible_snapshots(self.request.user)

    def get_serializer_class(self):
        if self.action == "list":
            return ReportSnapshotListSerializer
        if self.action == "create":
            return ReportSnapshotCreateSerializer
        return ReportSnapshotSerializer

    def list(self, request, *args, **kwargs):
        if not any(rbac.can(request.user, c) for c in services.SNAPSHOT_CAPABILITY.values()):
            raise PermissionDenied()
        return super().list(request, *args, **kwargs)

    @extend_schema(
        request=ReportSnapshotCreateSerializer, responses={201: ReportSnapshotSerializer}
    )
    def create(self, request, *args, **kwargs):
        body = ReportSnapshotCreateSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        v = body.validated_data
        kind = v["kind"]
        user = request.user
        if not rbac.can(user, services.SNAPSHOT_CAPABILITY[kind]):
            raise PermissionDenied()
        # A department that does not exist is the caller's mistake, not a 500 further down
        # (review 2026-12-16 L1-006).
        if (
            v.get("department") is not None
            and not Department.objects.filter(pk=v["department"]).exists()
        ):
            raise ValidationError({"department": [gettext("Invalid department.")]})
        links: dict = {
            "params": {k: v[k] for k in ("term", "department", "cycle", "year") if k in v}
        }
        K = ReportSnapshot.Kind
        if kind == K.DEPARTMENT:
            data, term, dept_ids, programs = build_department(
                user, v.get("term"), v.get("department")
            )
            _whole_departments(programs)
            links["term"] = term
            if len(dept_ids) == 1:
                links["department"] = Department.objects.get(pk=dept_ids[0])
            elif not rbac.scope_for(user, "reports.department").everything:
                raise ValidationError({"department": [gettext("Choose a department.")]})
            title = f"تقرير القسم — {'، '.join(data['departments'][:3])} — {term.name_ar}"
        elif kind == K.TEACHERS:
            scope = rbac.scope_for(user, "reports.teachers")
            if not scope.everything and v.get("department") is None:
                raise ValidationError({"department": [gettext("Choose a department.")]})
            _whole_departments(_places(scope, v.get("department"))[1])
            data, term = build_teachers(user, v.get("term"), v.get("department"), None)
            links["term"] = term
            if v.get("department") is not None:
                links["department"] = Department.objects.get(pk=v["department"])
            title = f"تقرير أداء هيئة التدريس — {term.name_ar}"
        elif kind == K.ADMISSIONS:
            data, cycle, department_id, programs = build_admissions(
                user, v.get("cycle"), v.get("department")
            )
            _whole_departments(programs)
            if department_id is not None:
                # Filed under its department, so that department's roles find it.
                links["department"] = Department.objects.get(pk=department_id)
            title = f"تقرير القبول والتسجيل — {cycle.name}"
        else:
            data, year = build_affairs(user, v.get("year"), v.get("department"))
            title = f"تقرير شؤون الطلاب — {year.name}"
        payload = SNAPSHOT_SERIALIZERS[kind](data).data
        snapshot = services.create_snapshot(
            RequestMeta.from_request(request),
            kind=kind,
            title=title,
            data=payload,
            notes=v.get("notes", ""),
            **links,
        )
        return Response(ReportSnapshotSerializer(snapshot).data, status=201)


# ─── Transcript ───────────────────────────────────────────────────────────


class TranscriptView(APIView):
    """Official academic record for results staff (printed to PDF by the portal)."""

    permission_classes = [capability("results.view")]

    @extend_schema(responses=TranscriptSerializer)
    def get(self, request, university_number):
        from results import services as results
        from students.models import StudentRecord

        record_ = get_object_or_404(
            StudentRecord.objects.select_related("program", "track", "department"),
            university_number__iexact=clean_number(university_number),  # a typed address (R90)
        )
        if not rbac.can_for(request.user, "results.view", record_):
            raise NotFound()
        view = results.transcript(record_)
        data = {
            "university_number": record_.university_number,
            "full_name_ar": record_.full_name_ar,
            "full_name_en": record_.full_name_en,
            "program": record_.program.name_ar,
            "track": record_.track.name_ar if record_.track_id else None,
            "department": record_.department.name_ar,
            "level": record_.level,
            "status": record_.get_status_display(),
            "cumulative_gpa": view["cumulative_gpa"],
            "earned_hours": view["earned_hours"],
            "issued_at": timezone.now(),
            "terms": [
                {
                    "term": t["term"].name_ar,
                    "credit_hours": t["credit_hours"],
                    "gpa": t["gpa"],
                    "results": [
                        {
                            "course_code": r.offering.course.code,
                            "course_name": r.offering.course.name_ar,
                            "credit_hours": r.offering.course.credit_hours,
                            "score": r.score,
                            "letter": r.letter,
                            "grade_points": r.grade_points,
                            "status": r.get_status_display(),
                        }
                        for r in t["rows"]
                    ],
                }
                for t in view["terms"]
            ],
        }
        return Response(TranscriptSerializer(data).data)
