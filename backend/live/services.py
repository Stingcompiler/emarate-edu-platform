"""Who may schedule, see and join live sessions; reminders (docs/03 §7 «جلسات بث»)."""

from __future__ import annotations

from datetime import timedelta
from urllib.parse import urlsplit

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from academic.models import Enrollment
from accounts import rbac
from audit.services import RequestMeta, record
from core.times import moment
from learning import access
from notifications.models import Category
from notifications.services import claim_reminder, moved, notify_audience, renew_reminder
from students.models import StudentRecord

from .models import LiveSession

REMIND_BEFORE = timedelta(minutes=30)
JOIN_EARLY = timedelta(minutes=15)  # the link opens 15 minutes before the start


def can_manage(user, session_or_data) -> bool:
    offering = getattr(session_or_data, "offering", None) or (
        session_or_data.get("offering") if isinstance(session_or_data, dict) else None
    )
    if offering is not None:
        return access.for_offering(user, offering).edit
    program = getattr(session_or_data, "program", None) or session_or_data.get("program")
    return rbac.can(user, "learning.manage", program.department_id, program.pk)


def visible_q(user) -> Q:
    """Sessions a user may see: staff by course/department, students by enrollment/cohort."""
    scope = rbac.scope_for(user, "learning.view")
    staff = access.staff_offerings_q(user) | scope.q("program__department", "program")
    return staff | _attending_q(user)


def _attending_q(user) -> Q:
    """Sessions a student attends: their courses, or their cohort."""
    record_ = StudentRecord.objects.filter(user=user, status="active").first()
    if record_ is None:
        return Q(pk__in=[])
    enrolled = Enrollment.objects.filter(student_record=record_, status="active").values(
        "offering_id"
    )
    return Q(offering_id__in=enrolled) | Q(program=record_.program_id, level=record_.level)


def save(
    meta: RequestMeta, session: LiveSession | None, *, join_url: str | None = None, **data
) -> LiveSession:
    target = session or data
    if not can_manage(meta.actor, target if session else data):
        raise PermissionDenied(gettext("You cannot schedule sessions for this course or cohort."))
    if join_url is not None and (provider := check_link(join_url)):
        data["provider"] = provider
    with transaction.atomic():
        if session is None:
            if not join_url:
                raise ValidationError({"join_url": [gettext("Add the meeting link.")]})
            session = LiveSession(host=meta.actor, **data)
            session.join_url = join_url
            session.full_clean(exclude=["join_url_encrypted"])
            session.save()
            record(
                meta,
                "live.create",
                session,
                new={"starts_at": session.starts_at.isoformat()},
                department_id=session.department_id,
            )
            opens = moment(session.starts_at)
            notify_audience(
                _audience(session),
                category=Category.COURSE,
                title=f"جلسة بث: {session.title}",
                body=opens,
                action_url="/live",
            )
            return session
        if session.status == LiveSession.Status.CANCELLED:
            raise ValidationError({"detail": [gettext("This session was cancelled.")]})
        before = session.starts_at
        relinked = bool(join_url) and join_url != session.join_url
        for field, value in data.items():
            setattr(session, field, value)
        if join_url:
            session.join_url = join_url
        rescheduled = moved(before, session.starts_at)
        if rescheduled:
            renew_reminder(session, session.starts_at, REMIND_BEFORE)
        session.save()
        record(meta, "live.update", session, department_id=session.department_id)
        if rescheduled and session.starts_at > timezone.now():
            notify_audience(
                _audience(session),
                category=Category.COURSE,
                title=f"تغيّر موعد جلسة: {session.title}",
                body=f"الموعد الجديد {_starts(session)}",
                action_url="/live",
            )
        elif relinked and link_is_open(session):
            # Some have opened the old link already; before that nobody has seen one.
            notify_audience(
                _audience(session),
                category=Category.COURSE,
                title=f"تغيّر رابط جلسة: {session.title}",
                body="انضم من الرابط الجديد في صفحة البث.",
                action_url="/live",
            )
    return session


def _starts(session: LiveSession) -> str:
    return timezone.localtime(session.starts_at).strftime("%Y-%m-%d %H:%M")


def _audience(session: LiveSession) -> dict:
    if session.offering_id:
        return {"type": "offering", "ids": [session.offering_id]}
    return {"type": "program", "ids": [session.program_id], "level": session.level}


def cancel(meta: RequestMeta, session: LiveSession) -> LiveSession:
    if not can_manage(meta.actor, session):
        raise PermissionDenied()
    if session.status == LiveSession.Status.CANCELLED:
        return session  # tapped twice: the students are told once
    if session.ends_at <= timezone.now():
        raise ValidationError({"detail": [gettext("This session is over.")]})
    session.status = LiveSession.Status.CANCELLED
    session.save(update_fields=["status", "updated_at"])
    record(meta, "live.cancel", session, department_id=session.department_id)
    notify_audience(
        _audience(session),
        category=Category.COURSE,
        title=f"أُلغيت جلسة: {session.title}",
        body=f"كان موعدها {_starts(session)}",
        action_url="/live",
    )
    return session


# Where each provider's meetings live: a link says what it is better than the form's choice.
_PROVIDER_HOSTS = {
    LiveSession.Provider.ZOOM: ("zoom.us", "zoom.com"),
    LiveSession.Provider.MEET: ("meet.google.com",),
    LiveSession.Provider.TEAMS: ("teams.microsoft.com", "teams.live.com", "teams.cloud.microsoft"),
}
# The provider's own pages, which open no one's meeting («/new» makes another for each student).
_NO_MEETING = {"", "/", "/new", "/landing", "/home", "/join", "/v2", "/v2/"}


def check_link(url: str) -> str | None:
    """The provider a meeting link belongs to, or None for another platform."""
    if not url.startswith("https://"):
        raise ValidationError({"join_url": [gettext("Use the https:// meeting link.")]})
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    for provider, hosts in _PROVIDER_HOSTS.items():
        if any(host == known or host.endswith(f".{known}") for known in hosts):
            if parts.path in _NO_MEETING and not parts.query and not parts.fragment:
                raise ValidationError(
                    {"join_url": [gettext("This opens the site, not a meeting. Paste its link.")]}
                )
            return provider
    return None


def link_is_open(session: LiveSession) -> bool:
    """Whether a student may open the link now: from a little before the start to the end."""
    return session.starts_at - JOIN_EARLY <= timezone.now() <= session.ends_at


def _hosting(user, session: LiveSession) -> bool:
    return (
        can_manage(user, session)
        or rbac.teaching(user).filter(offering=session.offering_id).exists()
    )


def may_join(user, session: LiveSession) -> bool:
    """Hosts (managers and instructors) and the students the session is for."""
    return _hosting(user, session) or (
        LiveSession.objects.filter(_attending_q(user), pk=session.pk).exists()
    )


def join_link(user, session: LiveSession) -> str:
    """The meeting link, only for someone entitled and only near the session time."""
    if not LiveSession.objects.filter(visible_q(user), pk=session.pk).exists():
        raise NotFound()
    if session.status == LiveSession.Status.CANCELLED:
        raise ValidationError({"detail": [gettext("This session was cancelled.")]})
    staff = _hosting(user, session)
    if not staff and not may_join(user, session):
        # Seeing the schedule (academic affairs reads every course) is not joining the class
        # (docs/03 §7 «جلسات بث»: aa 👁 without joining; review 2026-10-25 decisions, item 4).
        raise PermissionDenied(gettext("You can see this session but not join it."))
    if not staff and not link_is_open(session):
        raise ValidationError(
            {"detail": [gettext("The link opens 15 minutes before the start.")]}, code="not_yet"
        )
    return session.join_url


def remind_upcoming() -> int:
    now = timezone.now()
    soon = LiveSession.objects.filter(
        status=LiveSession.Status.SCHEDULED,
        reminder_sent_at__isnull=True,
        starts_at__gt=now,
        starts_at__lte=now + REMIND_BEFORE,
    )
    count = 0
    for session in soon:
        with transaction.atomic():
            if not claim_reminder(LiveSession, session.pk, now):
                continue
            notify_audience(
                _audience(session),
                category=Category.COURSE,
                title=f"تبدأ خلال 30 دقيقة: {session.title}",
                action_url="/live",
            )
        count += 1
    return count
