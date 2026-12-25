"""Public catalogue for the website (docs/02 §6): departments, programs, pages, stats.

Read-only, anonymous, cached for a minute like the other /api/public views.
The Astro build reads these at build time; nothing personal is exposed.
"""

from __future__ import annotations

import re
from collections import defaultdict

from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.response import Response

from academic.models import Course, DepartmentMembership
from accounts import staff_profile
from accounts.models import RoleAssignment, User
from accounts.rbac import Role
from content.models import Announcement, Page, Status
from content.official import ORDER, public_path
from content.services import department_public_q_any
from content.views import PUBLIC_CACHE, _PublicRead
from students.models import StudentRecord

from .models import Department, Program

S = serializers


class IntakeStateSerializer(S.Serializer):
    id = S.IntegerField()
    accepting = S.BooleanField()
    cycle = S.CharField()
    opens_at = S.DateTimeField()
    closes_at = S.DateTimeField()
    seats_left = S.IntegerField(allow_null=True)


class PublicProgramSerializer(S.Serializer):
    code = S.CharField()
    name_ar = S.CharField()
    name_en = S.CharField()
    degree = S.CharField()
    degree_label = S.CharField()
    department_code = S.CharField()
    department_name = S.CharField()
    department_name_en = S.CharField()
    duration_terms = S.IntegerField()
    levels_count = S.IntegerField()
    # The programme's stated total (Program.total_credit_hours); null until the college sets it.
    credit_hours = S.IntegerField(allow_null=True)
    # Yearly fees as the college states them; null until set (never a guess).
    fee_sdg = S.IntegerField(allow_null=True)
    fee_usd = S.IntegerField(allow_null=True)
    intake = IntakeStateSerializer(allow_null=True)


class PlanCourseSerializer(S.Serializer):
    code = S.CharField()
    name_ar = S.CharField()
    name_en = S.CharField()
    credit_hours = S.IntegerField()
    # The semester of the level, 1 or 2 (owner, 2026-11-05).
    semester = S.IntegerField(source="default_term_order")
    # The tracks that take it, by id (``tracks`` of the programme); empty: every student.
    tracks = S.SerializerMethodField()

    def get_tracks(self, course) -> list[int]:
        return sorted(t.pk for t in course.tracks.all())


class PublicTrackSerializer(S.Serializer):
    id = S.IntegerField()
    name_ar = S.CharField()
    name_en = S.CharField()


class PlanLevelSerializer(S.Serializer):
    level = S.IntegerField()
    courses = PlanCourseSerializer(many=True)


class RequiredDocumentSerializer(S.Serializer):
    key = S.CharField()
    label = S.CharField()
    required = S.BooleanField()


class ProgramHeadSerializer(S.Serializer):
    """Who leads the programme, named only with their consent: its own head, or — where the
    programme has none — the manager of the department that holds it (owner, 2026-11-13). An
    object, not a bare name, so the site's sample filter hides it like any staff card."""

    name_ar = S.CharField()
    name_en = S.CharField()
    title_ar = S.CharField()
    title_en = S.CharField()
    role = S.ChoiceField(choices=["program_manager", "department_manager"])


class PublicProgramDetailSerializer(PublicProgramSerializer):
    head = ProgramHeadSerializer(allow_null=True)
    description_ar = S.CharField()
    description_en = S.CharField()
    # One item per line in the portal, a list here; empty until the college writes them.
    outcomes_ar = S.ListField(child=S.CharField())
    outcomes_en = S.ListField(child=S.CharField())
    careers_ar = S.ListField(child=S.CharField())
    careers_en = S.ListField(child=S.CharField())
    requirements_ar = S.CharField()
    required_documents = RequiredDocumentSerializer(many=True)
    # The programme branches (owner, 2026-12-23): from this semester of the plan, into these.
    tracks_from_semester = S.IntegerField(allow_null=True)
    tracks = PublicTrackSerializer(many=True)
    plan = PlanLevelSerializer(many=True)


class FacultyQualificationSerializer(S.Serializer):
    degree = S.CharField()
    degree_ar = S.CharField()
    field = S.CharField()
    institution = S.CharField()
    year = S.IntegerField(allow_null=True)


class FacultyLinkSerializer(S.Serializer):
    label = S.CharField()
    url = S.CharField()


class FacultyMemberSerializer(S.Serializer):
    # The member's page on the site, /staff/<id>/ (owner, 2026-10-30).
    id = S.CharField()
    name_ar = S.CharField()
    name_en = S.CharField()
    title_ar = S.CharField()
    title_en = S.CharField()
    role = S.ChoiceField(choices=["manager", "teacher", "ta"])
    # «الكوادر» (owner, 2026-10-30): the photo only with its own consent and unless academic
    # affairs hid it; the degrees as the member entered them, highest first.
    photo = S.CharField(allow_null=True)
    research_interests = S.CharField()
    qualifications = FacultyQualificationSerializer(many=True)
    # Accounts elsewhere the member switched on (owner, 2026-10-31).
    links = FacultyLinkSerializer(many=True)


class DepartmentNewsSerializer(S.Serializer):
    public_id = S.CharField()
    title = S.CharField()
    body = S.CharField()
    publish_at = S.DateTimeField(allow_null=True)


class PublicDepartmentSerializer(S.Serializer):
    id = S.IntegerField()
    code = S.CharField()
    name_ar = S.CharField()
    name_en = S.CharField()
    description = S.CharField()
    manager = S.CharField(allow_null=True)
    teachers = S.IntegerField()
    students = S.IntegerField()
    programs = PublicProgramSerializer(many=True)
    # Members who chose to appear (their own consent), the head first; empty until then.
    faculty = FacultyMemberSerializer(many=True)
    # The department's own public news, newest first (at most five).
    news = DepartmentNewsSerializer(many=True)


class PublicPageRefSerializer(S.Serializer):
    slug = S.CharField()
    # Where the site serves it: official pages at their own path, the rest under p/.
    path = S.SerializerMethodField()
    title_ar = S.CharField()
    title_en = S.CharField()
    updated_at = S.DateTimeField()
    # False for a page of sample text or guidance only: the site does not build it, so nothing
    # should link to it (the portal's site navigation; review 2026-11-01).
    has_content = S.SerializerMethodField()

    def get_path(self, page) -> str:
        return public_path(page.slug)

    def get_has_content(self, page) -> bool:
        from content.placeholder import has_content

        return has_content(page.blocks)


class PublicStatsSerializer(S.Serializer):
    students = S.IntegerField()
    teachers = S.IntegerField()
    programs = S.IntegerField()
    departments = S.IntegerField()


def _intakes(now) -> dict[int, dict]:
    """The latest intake of each program in an active cycle, with seats left."""
    from admissions.models import Application, ProgramIntake

    intakes = (
        ProgramIntake.objects.filter(cycle__is_active=True)
        .select_related("cycle", "program__department")
        .annotate(
            taken=Count(
                "applications",
                filter=~Q(
                    applications__status__in=[
                        Application.Status.DRAFT,
                        Application.Status.WITHDRAWN,
                        Application.Status.REJECTED,
                        Application.Status.EXPIRED,
                    ]
                ),
            )
        )
        .order_by("program_id", "-cycle__opens_at")
    )
    out: dict[int, dict] = {}
    for intake in intakes:
        if intake.program_id in out:
            continue
        out[intake.program_id] = {
            "id": intake.id,
            "accepting": intake.accepting(now),
            "cycle": intake.cycle.name,
            "opens_at": intake.cycle.opens_at,
            "closes_at": intake.closes_at or intake.cycle.closes_at,
            "seats_left": max(0, intake.capacity - intake.taken) if intake.capacity else None,
            "requirements_ar": intake.requirements_ar,
            "required_documents": intake.required_documents,
        }
    return out


def _programs(queryset) -> list[dict]:
    now = timezone.now()
    intakes = _intakes(now)
    rows = []
    for p in queryset.select_related("department"):
        intake = intakes.get(p.id)
        rows.append(
            {
                "id": p.id,
                "code": p.code,
                "name_ar": p.name_ar,
                "name_en": p.name_en,
                "degree": p.degree,
                "degree_label": p.get_degree_display(),
                "department_code": p.department.code,
                "department_name": p.department.name_ar,
                "department_name_en": p.department.name_en,
                "duration_terms": p.duration_terms,
                "levels_count": p.levels_count,
                "credit_hours": p.total_credit_hours,
                "fee_sdg": p.annual_fee_sdg,
                "fee_usd": p.annual_fee_usd,
                "intake": intake,
                "description_ar": p.description_ar,
                "description_en": p.description_en,
            }
        )
    return rows


_MARKER = re.compile(r"^(?:[-•*·]|\d{1,2}[.)-])\s+")


def _lines(text: str) -> list[str]:
    """One item per line; list markers someone typed ("- ", "• ", "1. ") are dropped."""
    items = (_MARKER.sub("", line.strip()).strip() for line in text.splitlines())
    return [item for item in items if item]


def _active_programs():
    return Program.objects.filter(is_active=True, department__is_active=True)


@PUBLIC_CACHE
@extend_schema(tags=["public"])
class PublicProgramsView(_PublicRead):
    @extend_schema(
        operation_id="public_programs_list", responses=PublicProgramSerializer(many=True)
    )
    def get(self, request):
        return Response(PublicProgramSerializer(_programs(_active_programs()), many=True).data)


@PUBLIC_CACHE
@extend_schema(tags=["public"])
class PublicProgramView(_PublicRead):
    @extend_schema(operation_id="public_program_get", responses=PublicProgramDetailSerializer)
    def get(self, request, code):
        program = get_object_or_404(_active_programs(), code=code)
        row = _programs(Program.objects.filter(pk=program.pk))[0]
        levels: dict[int, list] = defaultdict(list)
        for course in (
            # A stopped course is no longer in the plan, as in results.plan_progress.
            Course.objects.filter(program=program, is_active=True)
            .prefetch_related("tracks")
            .order_by("default_level", "default_term_order", "code")
        ):
            levels[course.default_level].append(course)
        intake = row["intake"] or {}
        row.update(
            head=_program_head(program),
            outcomes_ar=_lines(program.outcomes_ar),
            outcomes_en=_lines(program.outcomes_en),
            careers_ar=_lines(program.careers_ar),
            careers_en=_lines(program.careers_en),
            requirements_ar=intake.get("requirements_ar", ""),
            required_documents=intake.get("required_documents", []),
            tracks_from_semester=program.tracks_from_semester,
            tracks=list(program.tracks.all()),
            plan=[
                {"level": level, "courses": courses} for level, courses in sorted(levels.items())
            ],
        )
        return Response(PublicProgramDetailSerializer(row).data)


def _program_head(program) -> dict | None:
    """The programme's own head, else its department's manager — whoever agreed to appear."""
    consenting = RoleAssignment.objects.filter(
        user__public_profile=True, user__is_active=True
    ).select_related("user")
    found = (
        consenting.filter(role=Role.PROGRAM_MANAGER, program=program)
        .order_by("user__full_name_ar")
        .first()
        or consenting.filter(role=Role.DEPARTMENT_MANAGER, department_id=program.department_id)
        .order_by("id")
        .first()
    )
    if found is None:
        return None
    return {
        "name_ar": found.user.full_name_ar,
        "name_en": found.user.full_name_en,
        "title_ar": found.user.academic_title_ar,
        "title_en": found.user.academic_title_en,
        "role": found.role,
    }


def _departments(queryset, request=None) -> list[dict]:
    ids = list(queryset.values_list("id", flat=True))
    # The head's name too only with their consent, like their card below (review 2026-11-12:
    # the header named a head the faculty list left out).
    managers = dict(
        RoleAssignment.objects.filter(
            role=Role.DEPARTMENT_MANAGER,
            department_id__in=ids,
            user__public_profile=True,
            user__is_active=True,
        )
        .order_by("id")
        .values_list("department_id", "user__full_name_ar")
    )
    teachers = dict(
        DepartmentMembership.objects.standing()
        .filter(department_id__in=ids, user__is_active=True)
        .values("department_id")
        .annotate(n=Count("user", distinct=True))
        .order_by()
        .values_list("department_id", "n")
    )
    students = dict(
        StudentRecord.objects.filter(department_id__in=ids, status=StudentRecord.Status.ACTIVE)
        .values("department_id")
        .annotate(n=Count("id"))
        .order_by()
        .values_list("department_id", "n")
    )
    programs: dict[str, list] = defaultdict(list)
    for row in _programs(_active_programs().filter(department_id__in=ids)):
        programs[row["department_code"]].append(row)
    faculty = _faculty(ids, request)
    news: dict[int, list] = defaultdict(list)
    for a in Announcement.objects.filter(department_public_q_any(ids)).order_by(
        "-publish_at", "-id"
    ):
        if len(news[a.scope_id]) < 5:
            news[a.scope_id].append(a)
    return [
        {
            "id": d.id,
            "code": d.code,
            "name_ar": d.name_ar,
            "name_en": d.name_en,
            "description": d.description,
            "manager": managers.get(d.id),
            "teachers": teachers.get(d.id, 0),
            "students": students.get(d.id, 0),
            "programs": programs.get(d.code, []),
            "faculty": faculty.get(d.id, []),
            "news": news.get(d.id, []),
        }
        for d in queryset
    ]


def _faculty(ids: list[int], request=None) -> dict[int, list[dict]]:
    """Members who turned on their public profile, per department: the head, then teachers,
    then teaching assistants, each by name. Nobody appears without their own consent."""
    rows: dict[int, list[dict]] = defaultdict(list)
    seen: set[tuple[int, int]] = set()

    def add(department_id, user, role):
        if (department_id, user.pk) in seen:
            return
        seen.add((department_id, user.pk))
        shows_photo = user.public_photo and not user.public_photo_hidden and user.photo_id
        photo = f"/api/public/staff-photos/{user.public_id}.webp" if shows_photo else None
        if photo and request is not None:
            photo = request.build_absolute_uri(photo)
        degrees = staff_profile.ranked(q for q in user.qualifications.all() if not q.hidden)
        rows[department_id].append(
            {
                "id": str(user.public_id),
                "name_ar": user.full_name_ar,
                "name_en": user.full_name_en,
                "title_ar": user.academic_title_ar,
                "title_en": user.academic_title_en,
                "role": role,
                "photo": photo,
                "research_interests": user.research_interests,
                "qualifications": [
                    {
                        "degree": q.degree,
                        "degree_ar": q.get_degree_display(),
                        "field": q.field,
                        "institution": q.institution,
                        "year": q.year,
                    }
                    for q in degrees
                ],
                "links": [
                    {"label": link.label, "url": link.url}
                    for link in user.staff_links.all()
                    if link.public
                ],
            }
        )

    visible = {"user__public_profile": True, "user__is_active": True}
    for ra in (
        RoleAssignment.objects.filter(
            role=Role.DEPARTMENT_MANAGER, department_id__in=ids, **visible
        )
        .select_related("user")
        .prefetch_related("user__qualifications", "user__staff_links")
        .order_by("user__full_name_ar")
    ):
        add(ra.department_id, ra.user, "manager")
    order = {DepartmentMembership.Kind.TEACHER: 0, DepartmentMembership.Kind.TA: 1}
    members = (
        DepartmentMembership.objects.standing()
        .filter(department_id__in=ids, **visible)
        .select_related("user")
        .prefetch_related("user__qualifications", "user__staff_links")
        .order_by("user__full_name_ar")
    )
    for m in sorted(members, key=lambda m: order.get(m.kind, 2)):
        add(m.department_id, m.user, m.kind)
    return rows


@PUBLIC_CACHE
@extend_schema(tags=["public"])
class PublicDepartmentsView(_PublicRead):
    @extend_schema(
        operation_id="public_departments_list", responses=PublicDepartmentSerializer(many=True)
    )
    def get(self, request):
        departments = Department.objects.filter(is_active=True).order_by("name_ar")
        return Response(
            PublicDepartmentSerializer(_departments(departments, request), many=True).data
        )


@PUBLIC_CACHE
@extend_schema(tags=["public"])
class PublicDepartmentView(_PublicRead):
    @extend_schema(operation_id="public_department_get", responses=PublicDepartmentSerializer)
    def get(self, request, code):
        department = Department.objects.filter(is_active=True, code=code)
        if not department.exists():
            raise NotFound()
        return Response(PublicDepartmentSerializer(_departments(department, request)[0]).data)


@PUBLIC_CACHE
@extend_schema(tags=["public"])
class PublicPagesView(_PublicRead):
    """Published pages (for the sitemap and the build's page list)."""

    @extend_schema(operation_id="public_pages_list", responses=PublicPageRefSerializer(many=True))
    def get(self, request):
        now = timezone.now()
        pages = (
            Page.objects.filter(status=Status.PUBLISHED)
            .filter(Q(publish_at__isnull=True) | Q(publish_at__lte=now))
            .order_by("slug")
        )
        # Official pages in their natural order (about, history, vision …), then the rest.
        pages = sorted(pages, key=lambda p: (ORDER.get(p.slug, len(ORDER)), p.slug))
        return Response(PublicPageRefSerializer(pages, many=True).data)


@PUBLIC_CACHE
@extend_schema(tags=["public"])
class PublicStatsView(_PublicRead):
    """Headline numbers for the home page (counts only)."""

    @extend_schema(operation_id="public_stats_get", responses=PublicStatsSerializer)
    def get(self, request):
        return Response(
            PublicStatsSerializer(
                {
                    "students": StudentRecord.objects.filter(
                        status=StudentRecord.Status.ACTIVE
                    ).count(),
                    "teachers": DepartmentMembership.objects.standing()
                    .filter(user__is_active=True)
                    .values("user")
                    .distinct()
                    .count(),
                    "programs": _active_programs().count(),
                    "departments": Department.objects.filter(is_active=True).count(),
                }
            ).data
        )


class CalendarTermSerializer(S.Serializer):
    name_ar = S.CharField()
    name_en = S.CharField()
    starts_on = S.DateField()
    ends_on = S.DateField()
    is_current = S.BooleanField()


class CalendarAdmissionSerializer(S.Serializer):
    name = S.CharField()
    opens_at = S.DateTimeField()
    closes_at = S.DateTimeField()


class PublicCalendarSerializer(S.Serializer):
    terms = CalendarTermSerializer(many=True)
    admission = CalendarAdmissionSerializer(allow_null=True)


@PUBLIC_CACHE
@extend_schema(tags=["public"])
class PublicCalendarView(_PublicRead):
    """The academic calendar: this year's and upcoming terms, and the admission window."""

    @extend_schema(operation_id="public_calendar", responses=PublicCalendarSerializer)
    def get(self, request):
        from academic.models import Term
        from admissions.models import AdmissionCycle

        today = timezone.localdate()
        current = Term.objects.filter(is_current=True).select_related("academic_year").first()
        since = current.academic_year.starts_on if current else today
        terms = Term.objects.filter(ends_on__gte=since).order_by("starts_on")
        cycle = AdmissionCycle.objects.filter(is_active=True).order_by("-opens_at").first()
        return Response(
            PublicCalendarSerializer(
                {
                    "terms": [
                        {
                            "name_ar": t.name_ar,
                            "name_en": t.name_en or t.name_ar,
                            "starts_on": t.starts_on,
                            "ends_on": t.ends_on,
                            "is_current": t.is_current,
                        }
                        for t in terms
                    ],
                    "admission": (
                        {
                            "name": cycle.name,
                            "opens_at": cycle.opens_at,
                            "closes_at": cycle.closes_at,
                        }
                        if cycle
                        else None
                    ),
                }
            ).data
        )


@extend_schema(exclude=True)
class PublicStaffPhotoView(_PublicRead):
    """A staff member's photo on the site — only if they appear there, agreed to show it and
    academic affairs did not hide it (owner, 2026-10-30). Anything else is a plain 404."""

    def get(self, request, public_id):
        from django.db.models import Exists, OuterRef
        from django.http import FileResponse, Http404

        from content import staff as site_staff
        from content.models import StaffPlacement

        # Only someone «الكوادر» lists: a department head or a member of a department. A
        # member who left teaching drops off the site, and so does their photo (review 2026-11).
        # Since 2026-11-09 also an account the site team placed in a visible group (owner).
        on_staff = (
            Q(
                Exists(
                    RoleAssignment.objects.filter(user=OuterRef("pk"), role=Role.DEPARTMENT_MANAGER)
                )
            )
            | Q(Exists(DepartmentMembership.objects.standing().filter(user=OuterRef("pk"))))
            # Placed by the site team, while still a staff account: the same rule as the
            # public list (content.staff.staff_q; review 2026-11-10, K5).
            | (
                Q(
                    Exists(
                        StaffPlacement.objects.filter(
                            entry__user=OuterRef("pk"), group__is_visible=True
                        )
                    )
                )
                & site_staff.staff_q()
            )
        )
        user = (
            User.objects.filter(
                on_staff,
                public_id=public_id,
                is_active=True,
                public_profile=True,
                public_photo=True,
                public_photo_hidden=False,
                photo__isnull=False,
            )
            .select_related("photo")
            .first()
        )
        if user is None:
            raise Http404
        response = FileResponse(user.photo.file.open("rb"), content_type="image/webp")
        # Five minutes, not a day: withdrawn consent reaches browsers and caches soon.
        response["Cache-Control"] = "public, max-age=300"
        response["X-Content-Type-Options"] = "nosniff"
        return response
