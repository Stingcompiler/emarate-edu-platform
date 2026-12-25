"""Audiences: validate, authorize against the sender's roles (docs/03 §8), resolve to users.

An audience is JSON:
    {"type": "offering",   "ids": [offering ids]}                       students of the course(s)
    {"type": "department", "ids": [...], "members": "students|staff|all", "level": 2?}
    {"type": "program",    "ids": [...], "level": 2?, "members": "staff|all"?}
                                    students; with members: the staff linked to the programme
    {"type": "program",    "ids": [one], "track": track id, "level": 3?}
                                    the students of one of its tracks
    {"type": "college",    "members": "students|staff|all"}
    {"type": "role",       "roles": ["teacher", "ta"], "departments": [ids]?}
    {"type": "users",      "ids": [user public_ids]}
"""

from __future__ import annotations

from django.contrib.auth import get_user_model
from django.db.models import Count, Q, QuerySet
from django.utils.translation import gettext
from rest_framework.exceptions import PermissionDenied, ValidationError

from academic.models import CourseOffering, DepartmentMembership
from accounts import rbac
from accounts.rbac import DEPARTMENT_SCOPED_ROLES, Role
from organization.models import Department, Program, ProgramTrack

TYPES = {"offering", "department", "program", "college", "role", "users"}
MEMBERS = {"students", "staff", "all"}
STAFF_ROLES = set(Role) - {Role.STUDENT}


def normalize(audience: dict) -> dict:
    """Validate shape; return a clean copy (ids as sorted lists)."""
    if not isinstance(audience, dict) or audience.get("type") not in TYPES:
        raise ValidationError(
            {"audience": [gettext("type must be one of %(sorted)s.") % {"sorted": sorted(TYPES)}]}
        )
    kind = audience["type"]
    clean: dict = {"type": kind}
    if kind in {"offering", "department", "program"}:
        ids = audience.get("ids")
        if not ids or not isinstance(ids, list) or not all(isinstance(i, int) for i in ids):
            raise ValidationError({"audience": [gettext("ids: a non-empty list of numbers.")]})
        clean["ids"] = sorted(set(ids))
    if kind == "users":
        ids = audience.get("ids")
        if not ids or not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
            raise ValidationError({"audience": [gettext("ids: a non-empty list of user ids.")]})
        clean["ids"] = sorted(set(ids))
    if kind in {"department", "college"}:
        members = audience.get("members", "students")
        if not isinstance(members, str) or members not in MEMBERS:
            raise ValidationError(
                {
                    "audience": [
                        gettext("members must be one of %(sorted)s.") % {"sorted": sorted(MEMBERS)}
                    ]
                }
            )
        clean["members"] = members
    if kind == "program" and audience.get("members", "students") != "students":
        # A programme's own staff — those linked to it, its head and supervisor (owner,
        # 2026-11-13). Left out, a programme means its students, as it always did.
        if not isinstance(audience["members"], str) or audience["members"] not in MEMBERS:
            raise ValidationError(
                {
                    "audience": [
                        gettext("members must be one of %(sorted)s.") % {"sorted": sorted(MEMBERS)}
                    ]
                }
            )
        clean["members"] = audience["members"]
    if kind in {"department", "program"} and audience.get("level") is not None:
        level = audience["level"]
        if not isinstance(level, int) or not 1 <= level <= 10:
            raise ValidationError({"audience": [gettext("level must be between 1 and 10.")]})
        clean["level"] = level
    if kind == "program" and audience.get("track") is not None:
        # One track of one programme (owner, 2026-12-23), and its students alone: the sender's
        # right is checked on the programme, so the track must be that programme's.
        track = audience["track"]
        if (
            not isinstance(track, int)
            or len(clean["ids"]) != 1
            or "members" in clean
            or not ProgramTrack.objects.filter(pk=track, program=clean["ids"][0]).exists()
        ):
            raise ValidationError(
                {"audience": [gettext("This track belongs to another programme.")]}
            )
        clean["track"] = track
    if kind == "role":
        roles = audience.get("roles") or []
        # Checked as a list of strings first: anything else was a 500 (review 2026-12-16 L1-005).
        if (
            not isinstance(roles, list)
            or not all(isinstance(r, str) for r in roles)
            or not roles
            or not set(roles) <= {r.value for r in Role}
        ):
            raise ValidationError({"audience": [gettext("roles: a non-empty list of roles.")]})
        clean["roles"] = sorted(set(roles))
        departments = audience.get("departments")
        if departments:
            if not isinstance(departments, list) or not all(
                isinstance(d, int) for d in departments
            ):
                raise ValidationError(
                    {"audience": [gettext("departments: a list of department numbers.")]}
                )
            clean["departments"] = sorted(set(departments))
    return clean


# ─── Who may send to whom ─────────────────────────────────────────────────


def _departments_of(audience: dict) -> set[int] | None:
    """Departments an audience touches; None = college-wide."""
    kind = audience["type"]
    if kind == "department":
        return set(audience["ids"])
    if kind == "program":
        return set(
            Program.objects.filter(pk__in=audience["ids"]).values_list("department_id", flat=True)
        )
    if kind == "offering":
        return set(
            CourseOffering.objects.filter(pk__in=audience["ids"]).values_list(
                "course__department_id", flat=True
            )
        )
    if kind == "role" and audience.get("departments"):
        return set(audience["departments"])
    return None


def _places_of(audience: dict) -> set[tuple[int, int | None]]:
    """(department, programme) of each thing a department, programme or course audience
    names: a department head addresses any of them in the department, a programme head those
    of their programme (owner, 2026-11-13)."""
    kind = audience["type"]
    if kind == "department":
        return {(pk, None) for pk in audience["ids"]}
    if kind == "program":
        return set(
            Program.objects.filter(pk__in=audience["ids"]).values_list("department_id", "id")
        )
    if kind == "offering":
        return set(
            CourseOffering.objects.filter(pk__in=audience["ids"]).values_list(
                "course__department_id", "course__program_id"
            )
        )
    return set()


def _only_students(user_ids: list[str]) -> bool:
    users = get_user_model().objects.filter(public_id__in=user_ids)
    return (
        users.count() == len(user_ids) and not users.exclude(student_record__isnull=False).exists()
    )


def _students(audience: dict) -> bool:
    kind = audience["type"]
    if kind == "offering":
        return True
    if kind == "program":
        return audience.get("members", "students") == "students"
    if kind in {"department", "college"}:
        return audience["members"] == "students"
    if kind == "users":
        return _only_students(audience["ids"])
    return False


def is_allowed(sender, audience: dict) -> bool:
    roles = rbac.roles_of(sender)
    kind = audience["type"]
    if roles & {Role.SYSTEM_ADMIN, Role.SYSTEM_SUPERVISOR}:
        return True
    departments = _departments_of(audience)

    if Role.SITE_MANAGER in roles and kind == "college":
        return True
    # Head registrar: students by group; student affairs: also individual students.
    if (
        roles & {Role.HEAD_REGISTRAR, Role.STUDENT_AFFAIRS}
        and _students(audience)
        and (kind != "users" or Role.STUDENT_AFFAIRS in roles)
    ):
        return True
    if Role.HEAD_REGISTRAR in roles and kind == "role" and set(audience["roles"]) <= {"registrar"}:
        return True
    # Academic affairs addresses teachers and TAs, college-wide or per department (docs/03 §7
    # «◐ أساتذة»). A department's "staff" also holds its registrars, so it is not theirs
    # (review 2026-10-25 R22).
    if (
        Role.ACADEMIC_AFFAIRS in roles
        and kind == "role"
        and set(audience["roles"]) <= {"teacher", "ta"}
    ):
        return True
    # Department manager / supervisor: anything inside their departments; a programme's head
    # and supervisor: their programme and its courses.
    scope = rbac.scope_for(sender, "learning.manage")
    places = _places_of(audience)
    if (
        departments
        and places
        and kind in {"department", "program", "offering"}
        and all(scope.allows(d, p) for d, p in places)
    ):
        return True
    # Teachers (and TAs with permission): students of the courses they teach.
    if kind == "offering":
        teaching = (
            rbac.teaching(sender).filter(offering_id__in=audience["ids"]).select_related("offering")
        )
        allowed = {
            t.offering_id
            for t in teaching
            if t.role == "teacher" or (t.role == "ta" and t.offering.ta_can_notify)
        }
        if allowed >= set(audience["ids"]):
            return True
    return False


def authorize(sender, audience: dict) -> dict:
    clean = normalize(audience)
    if not is_allowed(sender, clean):
        raise PermissionDenied(gettext("This audience is outside what you may notify."))
    return clean


# ─── Resolution ───────────────────────────────────────────────────────────


def _student_users(q: Q) -> Q:
    return Q(student_record__status="active") & q


def resolve(audience: dict) -> QuerySet:
    User = get_user_model()
    kind = audience["type"]
    level = audience.get("level")
    level_q = Q(student_record__level=level) if level else Q()
    if kind == "offering":
        q = _student_users(
            Q(
                student_record__enrollments__offering__in=audience["ids"],
                student_record__enrollments__status="active",
            )
        )
    elif kind == "program":
        track_q = Q(student_record__track=audience["track"]) if audience.get("track") else Q()
        students = _student_users(
            Q(student_record__program__in=audience["ids"]) & level_q & track_q
        )
        member_ids = (
            DepartmentMembership.objects.standing()
            .filter(program__in=audience["ids"])
            .values("user_id")
        )
        staff = Q(pk__in=member_ids) | Q(role_assignments__program__in=audience["ids"])
        q = {"students": students, "staff": staff, "all": students | staff}[
            audience.get("members", "students")
        ]
    elif kind == "department":
        students = _student_users(Q(student_record__department__in=audience["ids"]) & level_q)
        member_ids = (
            DepartmentMembership.objects.standing()
            .filter(department__in=audience["ids"])
            .values("user_id")
        )
        # Its own roles, and the heads and supervisors of its programmes.
        staff = (
            Q(pk__in=member_ids)
            | Q(
                role_assignments__role__in=sorted(DEPARTMENT_SCOPED_ROLES),
                role_assignments__department__in=audience["ids"],
            )
            | Q(role_assignments__program__department__in=audience["ids"])
        )
        q = {"students": students, "staff": staff, "all": students | staff}[audience["members"]]
    elif kind == "college":
        students = _student_users(Q(student_record__isnull=False))
        staff = Q(role_assignments__role__in=sorted(STAFF_ROLES))
        q = {"students": students, "staff": staff, "all": students | staff}[audience["members"]]
    elif kind == "role":
        q = Q(role_assignments__role__in=audience["roles"])
        if audience.get("departments"):
            members = (
                DepartmentMembership.objects.standing()
                .filter(department__in=audience["departments"])
                .values("user_id")
            )
            q &= Q(role_assignments__department__in=audience["departments"]) | Q(pk__in=members)
    else:  # users
        q = Q(public_id__in=audience["ids"])
    ids = User.objects.filter(q, is_active=True).values("pk")
    return User.objects.filter(pk__in=ids)


# ─── What the sender may pick from (for the compose screen) ───────────────


def options(sender) -> list[dict]:
    """Ready-made audiences for the compose form, limited to the sender's scope.

    ``group`` lets the form show one radio per group: single audiences
    (college, department, staff) directly, cohorts and courses as a picker.
    Cohorts with nobody to reach are left out.
    """
    roles = rbac.roles_of(sender)
    found: list[dict] = []

    def add(group: str, label: str, audience: dict, *, keep_empty: bool = True) -> None:
        clean = normalize(audience)
        if not is_allowed(sender, clean):
            return
        count = resolve(clean).count()
        if count or keep_empty:
            found.append({"group": group, "label": label, "audience": clean, "count": count})

    if roles & {Role.SYSTEM_ADMIN, Role.SYSTEM_SUPERVISOR, Role.SITE_MANAGER}:
        add("college", "كل مستخدمي الكلية", {"type": "college", "members": "all"})
    if roles & {
        Role.SYSTEM_ADMIN,
        Role.SYSTEM_SUPERVISOR,
        Role.HEAD_REGISTRAR,
        Role.STUDENT_AFFAIRS,
    }:
        add("college", "كل طلاب الكلية", {"type": "college", "members": "students"})
    if roles & {Role.SYSTEM_ADMIN, Role.SYSTEM_SUPERVISOR, Role.ACADEMIC_AFFAIRS}:
        add("staff", "كل الأساتذة والمعيدين", {"type": "role", "roles": ["teacher", "ta"]})

    def add_tracks(program: Program) -> None:
        for track in program.tracks.all():
            add(
                "cohort",
                f"{program.name_ar} — تخصص {track.name_ar}",
                {"type": "program", "ids": [program.pk], "track": track.pk},
                keep_empty=False,
            )

    def add_courses(where: Q) -> None:
        """This term's courses of a place the sender manages, counted in one query (three for
        each course before). Whom each reaches is ``resolve``'s rule for an offering."""
        reached = Q(
            enrollments__status="active",
            enrollments__student_record__status="active",
            enrollments__student_record__user__is_active=True,
        )
        for offering in (
            CourseOffering.objects.filter(where, term__is_current=True)
            .select_related("course")
            .annotate(
                reach=Count("enrollments__student_record__user", filter=reached, distinct=True)
            )
            .order_by("course__code", "section", "id")
        ):
            if offering.reach:
                found.append(
                    {
                        "group": "course",
                        "label": f"{offering.course.code} — {offering.course.name_ar} "
                        f"({offering.section})",
                        "audience": {"type": "offering", "ids": [offering.pk]},
                        "count": offering.reach,
                    }
                )

    scope = rbac.scope_for(sender, "learning.manage")
    if not scope.none and not scope.everything:
        for department in Department.objects.filter(pk__in=scope.departments):
            add(
                "department",
                f"كل طلاب قسم {department.name_ar}",
                {"type": "department", "ids": [department.pk]},
            )
            for program in department.programs.filter(is_active=True):
                for level in range(1, program.levels_count + 1):
                    add(
                        "cohort",
                        f"{program.name_ar} — المستوى {level}",
                        {"type": "program", "ids": [program.pk], "level": level},
                        keep_empty=False,
                    )
                add_tracks(program)
            add_courses(Q(course__department=department))
            add(
                "staff",
                f"أساتذة ومعيدو قسم {department.name_ar}",
                {"type": "department", "ids": [department.pk], "members": "staff"},
            )
        # A programme head: their programme, its levels and its courses.
        for program in Program.objects.filter(pk__in=scope.programs, is_active=True).exclude(
            department__in=scope.departments
        ):
            add(
                "cohort",
                f"كل طلاب {program.name_ar}",
                {"type": "program", "ids": [program.pk]},
            )
            add(
                "staff",
                f"أساتذة ومعيدو {program.name_ar}",
                {"type": "program", "ids": [program.pk], "members": "staff"},
            )
            for level in range(1, program.levels_count + 1):
                add(
                    "cohort",
                    f"{program.name_ar} — المستوى {level}",
                    {"type": "program", "ids": [program.pk], "level": level},
                    keep_empty=False,
                )
            add_tracks(program)
            add_courses(Q(course__program=program))
    teaching = (
        rbac.teaching(sender)
        .filter(offering__term__is_current=True)
        .select_related("offering__course")
    )
    listed = {tuple(o["audience"].get("ids", [])) for o in found if o["group"] == "course"}
    for row in teaching:
        offering = row.offering
        if (offering.pk,) not in listed:
            add(
                "course",
                f"{offering.course.code} — {offering.course.name_ar} ({offering.section})",
                {"type": "offering", "ids": [offering.pk]},
            )
    return found
