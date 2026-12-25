"""Content permissions, announcement audiences and the site rebuild hook."""

from __future__ import annotations

import logging
import urllib.request

from django.conf import settings
from django.core.cache import cache
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext
from rest_framework.exceptions import PermissionDenied

from academic.models import CourseOffering, DepartmentMembership, Enrollment
from accounts import rbac
from accounts.rbac import DEPARTMENT_SCOPED_ROLES, Role
from organization.models import Program, ProgramTrack
from students.models import StudentRecord

from .models import Announcement, Status

log = logging.getLogger(__name__)
A = Announcement


def department_of(scope: str, scope_id: int | None) -> int | None:
    if scope == A.Scope.DEPARTMENT:
        return scope_id
    if scope == A.Scope.PROGRAM:
        return Program.objects.filter(pk=scope_id).values_list("department_id", flat=True).first()
    if scope == A.Scope.TRACK:
        return (
            ProgramTrack.objects.filter(pk=scope_id)
            .values_list("program__department_id", flat=True)
            .first()
        )
    if scope == A.Scope.OFFERING:
        return (
            CourseOffering.objects.filter(pk=scope_id)
            .values_list("course__department_id", flat=True)
            .first()
        )
    return None


def program_of(scope: str, scope_id: int | None) -> int | None:
    """The programme an announcement is addressed inside: the programme itself, or a track's or
    a course's.
    A programme head addresses those, never the whole department (owner, 2026-11-13)."""
    if scope == A.Scope.PROGRAM:
        return scope_id
    if scope == A.Scope.TRACK:
        return ProgramTrack.objects.filter(pk=scope_id).values_list("program_id", flat=True).first()
    if scope == A.Scope.OFFERING:
        return (
            CourseOffering.objects.filter(pk=scope_id)
            .values_list("course__program_id", flat=True)
            .first()
        )
    return None


def _college_grant(roles, scope: str, audience: str) -> bool:
    """What a college-wide role may address on its own (docs/03 §7 «إعلانات»)."""
    if roles & {Role.SYSTEM_ADMIN, Role.SYSTEM_SUPERVISOR}:
        return True
    college = scope == A.Scope.COLLEGE
    if college and Role.SITE_MANAGER in roles:
        return True
    if (
        Role.HEAD_REGISTRAR in roles
        and audience == A.Audience.STUDENTS
        and scope != A.Scope.OFFERING
    ):
        return True
    return bool(
        Role.ACADEMIC_AFFAIRS in roles
        and audience == A.Audience.STAFF
        and scope in (A.Scope.COLLEGE, A.Scope.DEPARTMENT)
    )


def may_announce(user, scope: str, scope_id: int | None, audience: str) -> bool:
    """docs/03 §7 «إعلانات»: who may address which scope and audience."""
    return _college_grant(rbac.roles_of(user), scope, audience) or _local_grant(
        user, scope, scope_id, audience
    )


def _college_owner(user, announcement) -> bool:
    """What a college-wide role may change or delete of someone else's announcement (review
    2026-11): the system admin anything; the site manager the college's (the events manager
    was folded into it, owner 2026-12-16); the head registrar and academic affairs only
    their own — addressing an audience never made every author's announcement theirs."""
    roles = rbac.roles_of(user)
    scope, audience = announcement.scope, announcement.audience
    if Role.SYSTEM_ADMIN in roles:
        return True
    if scope == A.Scope.COLLEGE and Role.SITE_MANAGER in roles:
        return True
    own = announcement.created_by_id == user.pk
    return own and _college_grant(roles, scope, audience)


def may_edit_announcement(user, announcement) -> bool:
    """One's own, what a college-wide role owns (above), or what a department role may address
    in its department (the department's announcements are its staff's to keep)."""
    if announcement.created_by_id == user.pk or _college_owner(user, announcement):
        return True
    return _local_grant(user, announcement.scope, announcement.scope_id, announcement.audience)


def _local_grant(user, scope: str, scope_id: int | None, audience: str) -> bool:
    department = department_of(scope, scope_id)
    if (
        department
        and audience != A.Audience.PUBLIC
        and rbac.can(user, "learning.manage", department, program_of(scope, scope_id))
    ):
        return True
    # Owner decision 2026-09-30: a department manager publishes their department's news on
    # its public page (department scope only — the college-wide site stays the site team's).
    if (
        scope == A.Scope.DEPARTMENT
        and audience == A.Audience.PUBLIC
        and rbac.has_role_in(user, Role.DEPARTMENT_MANAGER, scope_id)
    ):
        return True
    if scope == A.Scope.OFFERING and audience == A.Audience.STUDENTS:
        row = rbac.teaching(user).filter(offering=scope_id).select_related("offering").first()
        if row and (row.role == "teacher" or row.offering.ta_can_notify):
            return True
    return False


def may_delete_announcement(user, announcement, place: tuple | None = None) -> bool:
    """Deleting is narrower than announcing (docs/03 §3.7, §3.9, §7 «الحذف»): a supervisor or a
    TA never deletes; a teacher removes only their own course announcement.

    Each role is judged on its own and the answers are OR-ed (review 2026-10-25 R15): a
    supervisor who is also the site manager may address the department as supervisor and
    delete college announcements as site manager, but neither role deletes a department's.

    ``place``: its (department, programme) when already read (``places_of``, for a list).
    """
    scope, scope_id, audience = announcement.scope, announcement.scope_id, announcement.audience
    if _college_owner(user, announcement):
        return True
    department, program = place or (department_of(scope, scope_id), program_of(scope, scope_id))
    if department is None:
        return False
    if audience != A.Audience.PUBLIC and rbac.can(user, "learning.delete", department, program):
        return True
    if (
        scope == A.Scope.DEPARTMENT
        and audience == A.Audience.PUBLIC
        and rbac.has_role_in(user, Role.DEPARTMENT_MANAGER, scope_id)
    ):
        return True
    return (
        scope == A.Scope.OFFERING
        and announcement.created_by_id == user.pk
        and rbac.teaching(user, Role.TEACHER).filter(offering=scope_id).exists()
    )


def places_of(announcements) -> dict[int, tuple[int | None, int | None]]:
    """(department, programme) of each announcement by its id, read once for a whole list."""
    by_scope: dict[str, set[int]] = {}
    for a in announcements:
        by_scope.setdefault(a.scope, set()).add(a.scope_id)
    programs = dict(
        Program.objects.filter(pk__in=by_scope.get(A.Scope.PROGRAM, ())).values_list(
            "pk", "department_id"
        )
    )
    offerings = {
        pk: (department, program)
        for pk, department, program in CourseOffering.objects.filter(
            pk__in=by_scope.get(A.Scope.OFFERING, ())
        ).values_list("pk", "course__department_id", "course__program_id")
    }
    tracks = {
        pk: (department, program)
        for pk, department, program in ProgramTrack.objects.filter(
            pk__in=by_scope.get(A.Scope.TRACK, ())
        ).values_list("pk", "program__department_id", "program_id")
    }
    nowhere = (None, None)
    out = {}
    for a in announcements:
        if a.scope == A.Scope.DEPARTMENT:
            out[a.pk] = (a.scope_id, None)
        elif a.scope == A.Scope.PROGRAM:
            out[a.pk] = (programs.get(a.scope_id), a.scope_id)
        elif a.scope == A.Scope.TRACK:
            out[a.pk] = tracks.get(a.scope_id, nowhere)
        else:
            out[a.pk] = offerings.get(a.scope_id, nowhere)
    return out


def require_announce(user, scope, scope_id, audience) -> None:
    if not may_announce(user, scope, scope_id, audience):
        raise PermissionDenied(
            gettext("This scope or audience is outside what you may announce to.")
        )


def live_q(now=None) -> Q:
    now = now or timezone.now()
    return (
        Q(status=Status.PUBLISHED)
        & (Q(publish_at__isnull=True) | Q(publish_at__lte=now))
        & (Q(expires_at__isnull=True) | Q(expires_at__gt=now))
    )


def feed_q(user) -> Q:
    """Published announcements this user should see in the portal."""
    # A suspended, withdrawn or graduated student is not among «the students», as in the
    # notifications, and has no course.
    record_ = StudentRecord.objects.filter(user=user, status=StudentRecord.Status.ACTIVE).first()
    is_student = record_ is not None
    staff_roles = rbac.roles_of(user) - {Role.STUDENT}
    departments: set[int] = set()
    programs: set[int] = set()
    offerings: set[int] = set()
    if record_:
        departments.add(record_.department_id)
        programs.add(record_.program_id)
        offerings |= set(
            Enrollment.objects.filter(student_record=record_, status="active").values_list(
                "offering_id", flat=True
            )
        )
    departments |= set(
        DepartmentMembership.objects.filter(user=user).values_list("department_id", flat=True)
    )
    departments |= {
        d
        for r, d in user.role_assignments.values_list("role", "department_id")
        if r in DEPARTMENT_SCOPED_ROLES and d
    }
    # A programme's head and supervisor read what is addressed to their programme, and to the
    # department that holds it; so do the staff linked to a programme.
    for program_id, department_id in user.role_assignments.filter(
        program__isnull=False
    ).values_list("program_id", "program__department_id"):
        programs.add(program_id)
        departments.add(department_id)
    programs |= set(
        DepartmentMembership.objects.filter(user=user, program__isnull=False).values_list(
            "program_id", flat=True
        )
    )
    offerings |= set(rbac.teaching(user).values_list("offering_id", flat=True))

    audiences = {A.Audience.PUBLIC, A.Audience.ALL_INTERNAL}
    if is_student:
        audiences.add(A.Audience.STUDENTS)
    if staff_roles:
        audiences.add(A.Audience.STAFF)
    in_scope = (
        Q(scope=A.Scope.COLLEGE)
        | Q(scope=A.Scope.DEPARTMENT, scope_id__in=departments)
        | Q(scope=A.Scope.PROGRAM, scope_id__in=programs)
        | Q(scope=A.Scope.OFFERING, scope_id__in=offerings)
    )
    if record_ and record_.track_id:
        in_scope |= Q(scope=A.Scope.TRACK, scope_id=record_.track_id)
    return live_q() & Q(audience__in=audiences) & in_scope


def department_q(user) -> Q:
    """The announcements of a department (its programmes and courses too) are kept by those who
    run it, and a course's by whoever teaches it (docs/03 §3.6, ``may_edit_announcement``): they
    find them here, whoever wrote them. Another author's draft is still theirs alone."""
    scope = rbac.scope_for(user, "learning.manage")
    if scope.everything:
        return ~Q(status=Status.DRAFT)  # the administration keeps them all
    taught = Q(
        scope=A.Scope.OFFERING,
        audience=A.Audience.STUDENTS,
        scope_id__in=rbac.teaching(user)
        .filter(Q(role=Role.TEACHER) | Q(offering__ta_can_notify=True))
        .values("offering_id"),
    )
    if scope.none:
        return ~Q(status=Status.DRAFT) & taught
    programs = Program.objects.filter(
        Q(department__in=scope.departments) | Q(pk__in=scope.programs)
    ).values("pk")
    offerings = CourseOffering.objects.filter(
        Q(course__department__in=scope.departments) | Q(course__program__in=scope.programs)
    ).values("pk")
    return ~Q(status=Status.DRAFT) & (
        Q(scope=A.Scope.DEPARTMENT, scope_id__in=scope.departments)
        | Q(scope=A.Scope.PROGRAM, scope_id__in=programs)
        | Q(
            scope=A.Scope.TRACK,
            scope_id__in=ProgramTrack.objects.filter(program__in=programs).values("pk"),
        )
        | Q(scope=A.Scope.OFFERING, scope_id__in=offerings)
        | taught
    )


def public_q() -> Q:
    return live_q() & Q(audience=A.Audience.PUBLIC, scope=A.Scope.COLLEGE)


def department_public_q_any(department_ids) -> Q:
    """Departments' public news, shown on their pages of the public site."""
    return live_q() & Q(
        audience=A.Audience.PUBLIC, scope=A.Scope.DEPARTMENT, scope_id__in=department_ids
    )


def request_site_rebuild() -> None:
    """Debounced (30 seconds: enough to gather a burst of saves, short enough that a new
    programme shows soon — owner 2026-11-02) call to the static site's deploy hook (docs/05 §8.7).
    Without SITE_REBUILD_HOOK_URL (the static host's deploy hook) this does nothing."""
    url = getattr(settings, "SITE_REBUILD_HOOK_URL", "")
    if not url or not cache.add("site-rebuild-pending", True, timeout=30):
        return
    from .tasks import trigger_site_rebuild

    trigger_site_rebuild.apply_async(countdown=30)


def call_rebuild_hook() -> bool:
    """False when the hook did not answer: the task tries again."""
    url = getattr(settings, "SITE_REBUILD_HOOK_URL", "")
    cache.delete("site-rebuild-pending")
    if not url.startswith("https://"):
        return False
    try:
        request = urllib.request.Request(  # noqa: S310  (https only, checked above)
            url, data=b"{}", method="POST", headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(request, timeout=15):  # noqa: S310  (https only)
            return True
    except OSError:
        log.warning("site rebuild hook failed")
        return False
