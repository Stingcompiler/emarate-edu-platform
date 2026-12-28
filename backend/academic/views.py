from django.db import transaction
from django.db.models import Count, Prefetch, Q
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils.translation import gettext
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts import rbac
from audit.services import RequestMeta, record, snapshot
from core.permissions import capability
from core.viewsets import ScopedModelViewSet
from learning.access import for_offering
from organization.models import Department
from students.importer import MAX_BYTES, ImportFileError
from students.models import StudentRecord

from . import importer, services
from .models import (
    AcademicYear,
    Course,
    CourseOffering,
    DepartmentMembership,
    Enrollment,
    OfferingInstructor,
    Term,
)
from .serializers import (
    AcademicYearSerializer,
    BulkEnrollResultSerializer,
    BulkEnrollSerializer,
    CourseImportResultSerializer,
    CourseImportSerializer,
    CourseSerializer,
    DirectoryPersonSerializer,
    EnrollmentCreateSerializer,
    EnrollmentSerializer,
    InstructorAddSerializer,
    InstructorCandidateSerializer,
    InstructorSerializer,
    LeaderSerializer,
    MembershipAddSerializer,
    MembershipSerializer,
    MyCourseSerializer,
    OfferingSerializer,
    TaAnnouncingSerializer,
    TaGradingSerializer,
    TermSerializer,
)

_INSTRUCTORS = Prefetch("instructors", queryset=OfferingInstructor.objects.select_related("user"))


class AcademicYearViewSet(ScopedModelViewSet):
    queryset = AcademicYear.objects.all()
    serializer_class = AcademicYearSerializer
    read_capability = "structure.view"
    write_capability = "structure.manage"
    department_lookup = None
    audit_name = "academic_year"

    def department_of(self, obj):
        return None

    def perform_destroy(self, instance):
        services.refuse_removing(instance)
        super().perform_destroy(instance)


class TermViewSet(ScopedModelViewSet):
    queryset = Term.objects.select_related("academic_year")
    serializer_class = TermSerializer
    read_capability = "structure.view"
    write_capability = "structure.manage"
    department_lookup = None
    audit_name = "term"
    filterset_fields = ["academic_year", "is_current", "status"]

    def department_of(self, obj):
        return None

    def perform_destroy(self, instance):
        services.refuse_removing(instance)
        super().perform_destroy(instance)

    @extend_schema(request=None, responses=TermSerializer)
    @action(detail=True, methods=["post"], url_path="set-current")
    def set_current(self, request, pk=None):
        """Make this the current term (and its year the current year); one of each at a time."""
        term = self.get_object()
        with transaction.atomic():
            previous = Term.objects.filter(is_current=True).exclude(pk=term.pk).first()
            Term.objects.filter(is_current=True).exclude(pk=term.pk).update(is_current=False)
            AcademicYear.objects.filter(is_current=True).exclude(pk=term.academic_year_id).update(
                is_current=False
            )
            AcademicYear.objects.filter(pk=term.academic_year_id).update(is_current=True)
            term.is_current = True
            term.save(update_fields=["is_current", "updated_at"])
            record(
                RequestMeta.from_request(request),
                "term.set_current",
                term,
                old={"current": previous.pk if previous else None},
                new={"current": term.pk},
            )
        return Response(TermSerializer(term).data)


class CourseViewSet(ScopedModelViewSet):
    """Course catalogue. Department roles see and edit their own department."""

    queryset = Course.objects.select_related("department", "program").prefetch_related("tracks")
    serializer_class = CourseSerializer
    program_lookup = "program"
    read_capability = "courses.view"
    write_capability = "courses.manage"
    delete_capability = "courses.delete"
    audit_name = "course"
    filterset_fields = ["department", "program", "default_level", "default_term_order", "is_active"]
    search_fields = ["code", "name_ar", "name_en"]
    ordering_fields = ["code", "default_level", "default_term_order"]

    def snapshot_of(self, obj):
        return {**snapshot(obj), "tracks": list(obj.tracks.values_list("name_ar", flat=True))}

    @extend_schema(
        request={"multipart/form-data": CourseImportSerializer},
        responses={200: CourseImportResultSerializer},
    )
    @action(detail=False, methods=["post"], url_path="import", parser_classes=[MultiPartParser])
    def import_file(self, request):
        """A programme's courses from a file: what it would do, then, with that answer's
        ``digest``, doing it."""
        sent = CourseImportSerializer(data=request.data)
        sent.is_valid(raise_exception=True)
        program, file = sent.validated_data["program"], sent.validated_data["file"]
        self.require_scope(program.department_id, program.pk)
        if file.size > MAX_BYTES:
            raise ValidationError({"file": [gettext("The file is larger than 5 MB.")]})
        try:
            answer = importer.import_courses(
                self.meta, program, file.name, file.read(), sent.validated_data.get("digest", "")
            )
        except ImportFileError as error:
            raise ValidationError({"file": [str(error)]}) from None
        except UnicodeDecodeError:
            raise ValidationError({"file": [gettext("Save the CSV as UTF-8.")]}) from None
        return Response(CourseImportResultSerializer(answer).data)


class OfferingViewSet(ScopedModelViewSet):
    """A course taught in a term (section), with its instructors."""

    serializer_class = OfferingSerializer
    read_capability = "courses.view"
    write_capability = "courses.manage"
    delete_capability = "courses.delete"
    department_lookup = "course__department"
    program_lookup = "course__program"
    audit_name = "offering"
    filterset_fields = ["term", "course", "course__department", "course__program", "status"]
    search_fields = ["course__code", "course__name_ar"]

    def get_queryset(self):
        self.queryset = (
            CourseOffering.objects.select_related("course__program", "term")
            .prefetch_related(_INSTRUCTORS, "course__tracks")
            .annotate(enrolled_count=Count("enrollments", filter=Q(enrollments__status="active")))
            # GROUP BY drops the model's default ordering; restate it for pagination.
            .order_by("course__code", "section", "id")
        )
        return super().get_queryset()

    def department_of(self, obj):
        return obj.course.department_id

    def department_of_data(self, data):
        course = data.get("course")
        return course.department_id if course is not None else None

    def program_of(self, obj):
        return obj.course.program_id

    def program_of_data(self, data):
        course = data.get("course")
        return course.program_id if course is not None else None

    @extend_schema(request=InstructorAddSerializer, responses={201: InstructorSerializer})
    @action(detail=True, methods=["post"], url_path="instructors")
    def add_instructor(self, request, pk=None):
        offering = self.get_object()
        data = InstructorAddSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        instructor = services.add_instructor(
            RequestMeta.from_request(request),
            offering,
            data.validated_data["user"],
            data.validated_data["role"],
            join=data.validated_data["join"],
        )
        return Response(InstructorSerializer(instructor).data, status=status.HTTP_201_CREATED)

    @extend_schema(
        operation_id="offering_candidates",
        parameters=[
            OpenApiParameter("role", enum=OfferingInstructor.Kind.values, required=True),
        ],
        responses=InstructorCandidateSerializer(many=True),
    )
    @action(detail=True, methods=["get"], pagination_class=None, filter_backends=[])
    def candidates(self, request, pk=None):
        """Who may be assigned to this course as its teacher or TA, its programme's staff first."""
        offering = self.get_object()
        role = request.query_params.get("role")
        if role not in OfferingInstructor.Kind.values:
            raise ValidationError({"role": [gettext("Choose teacher or TA.")]})
        people = services.instructor_candidates(RequestMeta.from_request(request), offering, role)
        return Response(
            InstructorCandidateSerializer(people.select_related("photo"), many=True).data
        )

    @extend_schema(request=None, responses={204: None})
    @action(detail=True, methods=["delete"], url_path=r"instructors/(?P<instructor_id>\d+)")
    def remove_instructor(self, request, pk=None, instructor_id=None):
        offering = self.get_object()
        instructor = get_object_or_404(OfferingInstructor, pk=instructor_id, offering=offering)
        services.remove_instructor(RequestMeta.from_request(request), instructor)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(request=TaGradingSerializer, responses=TaGradingSerializer)
    @action(detail=True, methods=["post"], url_path="ta-grading")
    def ta_grading(self, request, pk=None):
        """The course's teacher lets its TAs grade, or stops them (docs/03 §1)."""
        offering = self._taught_or_run(pk)
        data = TaGradingSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        offering = services.set_ta_grading(
            RequestMeta.from_request(request), offering, data.validated_data["ta_can_grade"]
        )
        return Response(TaGradingSerializer(offering).data)

    @extend_schema(request=TaAnnouncingSerializer, responses=TaAnnouncingSerializer)
    @action(detail=True, methods=["post"], url_path="ta-announcing")
    def ta_announcing(self, request, pk=None):
        """The course's teacher lets its TAs announce to its students, or stops them."""
        offering = self._taught_or_run(pk)
        data = TaAnnouncingSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        offering = services.set_ta_announcing(
            RequestMeta.from_request(request), offering, data.validated_data["ta_can_notify"]
        )
        return Response(TaAnnouncingSerializer(offering).data)

    def _taught_or_run(self, pk) -> CourseOffering:
        """Not the department's list: a teacher holds no «courses.view». Someone with nothing
        to do with the course is not told that it exists."""
        offering = get_object_or_404(CourseOffering.objects.select_related("course"), pk=pk)
        if not for_offering(self.request.user, offering).any:
            raise Http404
        return offering

    def get_permissions(self):
        if self.action in ("ta_grading", "ta_announcing"):
            return [IsAuthenticated()]  # the course's teacher, too: the service decides
        if self.action == "candidates":
            return [IsAuthenticated(), capability("courses.manage")()]
        # Instructor removal is a delete (supervisors cannot); adding is a write.
        if self.action == "remove_instructor":
            return [IsAuthenticated(), capability("courses.view", "courses.unassign")()]
        return super().get_permissions()


def _programs_in(user, capability: str, department) -> bool | set[int]:
    """Where ``user`` holds ``capability`` in this department: ``True`` for all of it (a
    department or college-wide role), else the ids of its programmes they hold — empty when
    none (owner, 2026-11-13: a programme head acts inside their programme)."""
    scope = rbac.scope_for(user, capability)
    if scope.allows(department.pk):
        return True
    if not scope.programs:
        return set()
    return set(department.programs.filter(pk__in=scope.programs).values_list("pk", flat=True))


class DepartmentMembersView(APIView):
    """Teachers and TAs belonging to a department (docs/02 D13)."""

    permission_classes = [
        IsAuthenticated,
        capability("courses.view", "membership.manage", "membership.remove"),
    ]

    def _department(self, request, department_id):
        department = get_object_or_404(Department, pk=department_id)
        name = "courses.view" if request.method == "GET" else "membership.manage"
        if not _programs_in(request.user, name, department):
            # Hide departments outside the caller's scope entirely.
            raise Http404
        return department

    @extend_schema(responses=MembershipSerializer(many=True))
    def get(self, request, department_id):
        department = self._department(request, department_id)
        rows = DepartmentMembership.objects.filter(department=department).select_related(
            "user", "program"
        )
        programs = _programs_in(request.user, "courses.view", department)
        if programs is not True:
            # A programme head sees the staff of their programmes, not the whole department.
            rows = rows.filter(program_id__in=programs)
        return Response(MembershipSerializer(rows, many=True).data)

    @extend_schema(request=MembershipAddSerializer, responses={201: MembershipSerializer})
    def post(self, request, department_id):
        department = self._department(request, department_id)
        data = MembershipAddSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        membership = services.add_member(
            RequestMeta.from_request(request),
            department,
            data.validated_data["user"],
            data.validated_data["kind"],
            data.validated_data.get("program"),
        )
        return Response(MembershipSerializer(membership).data, status=status.HTTP_201_CREATED)


class DepartmentLeadersView(APIView):
    """A department's head and supervisor, for its page in the portal (review 2026-11-12: who
    leads a department was only on the users page). Read by whoever reads its members."""

    permission_classes = [IsAuthenticated, capability("courses.view")]

    @extend_schema(responses=LeaderSerializer(many=True))
    def get(self, request, department_id):
        from accounts.models import RoleAssignment
        from accounts.rbac import Role

        department = get_object_or_404(Department, pk=department_id)
        if not _programs_in(request.user, "courses.view", department):
            raise Http404
        rows = (
            RoleAssignment.objects.filter(
                department=department,
                role__in=[Role.DEPARTMENT_MANAGER, Role.DEPARTMENT_SUPERVISOR],
            )
            .select_related("user", "user__photo")
            .order_by("role", "user__full_name_ar")
        )
        return Response(LeaderSerializer(rows, many=True).data)


class ProgramLeadersView(APIView):
    """A programme's head and supervisor (owner, 2026-11-13: every programme has its own), for
    the programme's page. Read by whoever reads its courses."""

    permission_classes = [IsAuthenticated, capability("courses.view")]

    @extend_schema(responses=LeaderSerializer(many=True))
    def get(self, request, program_id):
        from accounts.models import RoleAssignment
        from accounts.rbac import Role
        from organization.models import Program

        program = get_object_or_404(Program, pk=program_id)
        if not rbac.can(request.user, "courses.view", program.department_id, program.pk):
            raise Http404
        rows = (
            RoleAssignment.objects.filter(
                program=program, role__in=[Role.PROGRAM_MANAGER, Role.PROGRAM_SUPERVISOR]
            )
            .select_related("user", "user__photo")
            .order_by("role", "user__full_name_ar")
        )
        return Response(LeaderSerializer(rows, many=True).data)


class DepartmentMemberDetailView(APIView):
    permission_classes = [IsAuthenticated, capability("courses.view", "membership.remove")]

    @extend_schema(request=None, responses={204: None})
    def delete(self, request, department_id, membership_id):
        membership = get_object_or_404(
            DepartmentMembership, pk=membership_id, department_id=department_id
        )
        if not rbac.can_for(request.user, "courses.view", membership):
            raise Http404
        services.remove_member(RequestMeta.from_request(request), membership)
        return Response(status=status.HTTP_204_NO_CONTENT)


class EnrollmentViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Enrollment is created (single or bulk) and dropped — never deleted."""

    serializer_class = EnrollmentSerializer
    permission_classes = [IsAuthenticated, capability("enrollment.manage")]
    filterset_fields = [
        "offering",
        "status",
        "offering__term",
        "student_record__level",
        "student_record__public_id",
    ]
    search_fields = ["student_record__university_number", "student_record__full_name_ar"]

    def get_queryset(self):
        queryset = Enrollment.objects.select_related(
            "student_record", "offering__course__program", "offering__term"
        ).prefetch_related(
            Prefetch(
                "offering__instructors", queryset=OfferingInstructor.objects.select_related("user")
            ),
            "offering__course__tracks",
        )
        scope = rbac.scope_for(self.request.user, "enrollment.manage")
        return scope.filter(queryset, "offering__course__department", "offering__course__program")

    @extend_schema(request=EnrollmentCreateSerializer, responses={201: EnrollmentSerializer})
    def create(self, request):
        data = EnrollmentCreateSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        enrollment = services.enroll(
            RequestMeta.from_request(request),
            data.validated_data["offering"],
            data.validated_data["student_record"],
        )
        return Response(EnrollmentSerializer(enrollment).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=BulkEnrollSerializer, responses={200: BulkEnrollResultSerializer})
    @action(detail=False, methods=["post"])
    def bulk(self, request):
        data = BulkEnrollSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        summary = services.bulk_enroll(
            RequestMeta.from_request(request),
            data.validated_data["term"],
            data.validated_data["program"],
            data.validated_data["level"],
        )
        return Response(summary)

    @extend_schema(request=None, responses={200: EnrollmentSerializer})
    @action(detail=True, methods=["post"])
    def drop(self, request, pk=None):
        enrollment = services.drop(RequestMeta.from_request(request), self.get_object())
        return Response(EnrollmentSerializer(enrollment).data)


class MyCoursesView(APIView):
    """Current-term courses for the signed-in student (enrolled) or teacher/TA (teaching).

    ``?managed=1`` adds every current-term course of the departments the caller runs.
    ``?offering=<id>`` returns that one course (any term) as the caller sees it. A
    department manager or supervisor gets every course of their department with
    ``my_role = "manager"``, so the course space opens for them with full control
    (owner 2026-09-29); read-only department roles get ``"viewer"``. Anything else
    outside the caller's courses is an empty list.
    """

    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses=MyCourseSerializer(many=True),
        tags=["me"],
        parameters=[
            OpenApiParameter("offering", int, required=False),
            OpenApiParameter("managed", bool, required=False),
        ],
    )
    def get(self, request):
        if request.query_params.get("offering"):
            return self._one(request, request.query_params["offering"])
        term = Term.current()
        if term is None:
            return Response([])
        base = CourseOffering.objects.filter(term=term).select_related("course__program", "term")
        base = base.prefetch_related(_INSTRUCTORS, "course__tracks").annotate(
            students_count=Count(
                "enrollments", filter=Q(enrollments__status="active"), distinct=True
            )
        )
        courses = []
        record_ = StudentRecord.objects.filter(user=request.user).first()
        # A suspended, withdrawn or graduated student has no course to open.
        if record_ is not None and record_.status == StudentRecord.Status.ACTIVE:
            for offering in base.filter(
                enrollments__student_record=record_, enrollments__status="active"
            ):
                offering.my_role = "student"
                courses.append(offering)
        teaching = {
            row.offering_id: row.role
            for row in rbac.teaching(request.user).filter(offering__term=term)
        }
        for offering in base.filter(pk__in=teaching):
            offering.my_role = self._staff_role(request.user, offering, teaching[offering.pk])
            courses.append(offering)
        if request.query_params.get("managed") in ("1", "true"):
            # Course pickers (new exam, live session, announcement): add every course of
            # the departments the user runs, as "manager".
            scope = rbac.scope_for(request.user, "learning.manage")
            managed = scope.filter(base, "course__department", "course__program").exclude(
                pk__in=teaching
            )
            for offering in managed.order_by("course__code", "section"):
                offering.my_role = "manager"
                courses.append(offering)
        return Response(MyCourseSerializer(courses, many=True).data)

    @staticmethod
    def _staff_role(user, offering, role: str | None) -> str | None:
        """The strongest of what the caller is in the course: a department's manager who is also
        its TA acts as its manager (docs/03 §2: rights add up)."""
        course = offering.course
        if role != "teacher" and rbac.can(
            user, "learning.manage", course.department_id, course.program_id
        ):
            return "manager"
        return role

    def _one(self, request, offering_id: str):
        try:
            pk = int(offering_id)
        except ValueError:
            return Response([])
        offering = (
            CourseOffering.objects.filter(pk=pk)
            .select_related("course__program", "term")
            .prefetch_related(_INSTRUCTORS, "course__tracks")
            .first()
        )
        if offering is None:
            return Response([])
        user = request.user
        role = rbac.teaching(user).filter(offering=offering).values_list("role", flat=True).first()
        department, program = offering.course.department_id, offering.course.program_id
        role = self._staff_role(user, offering, role)
        if (
            role is None
            and Enrollment.objects.filter(
                offering=offering,
                student_record__user=user,
                student_record__status=StudentRecord.Status.ACTIVE,
                status=Enrollment.Status.ACTIVE,
            ).exists()
        ):
            role = "student"
        if role is None and rbac.can(user, "learning.view", department, program):
            role = "viewer"
        if role is None:
            return Response([])
        offering.my_role = role
        return Response(MyCourseSerializer([offering], many=True).data)


@extend_schema(tags=["academic"])
class TeacherDirectoryView(APIView):
    """Find teacher/TA accounts to add to a department (board DesktopDeptProfessors).

    Only for those who manage memberships; returns names and emails of active
    teaching accounts, and academic affairs, who may teach too (review 2026-11-12: the
    department could not find them) — never other users. ``kinds`` says what each may join as.
    """

    permission_classes = [IsAuthenticated, capability("membership.manage")]

    @extend_schema(
        operation_id="teachers_directory",
        parameters=[OpenApiParameter("search", str, required=True)],
        responses=DirectoryPersonSerializer(many=True),
    )
    def get(self, request):
        from accounts.models import User
        from accounts.rbac import Role

        term = request.query_params.get("search", "").strip()
        if len(term) < 2:
            return Response([])
        people = (
            User.objects.filter(
                is_active=True,
                role_assignments__role__in=[Role.TEACHER, Role.TA, Role.ACADEMIC_AFFAIRS],
            )
            .filter(Q(full_name_ar__icontains=term) | Q(email__icontains=term))
            .distinct()
            .prefetch_related("role_assignments")
            .order_by("full_name_ar")[:20]
        )
        return Response(DirectoryPersonSerializer(people, many=True).data)
