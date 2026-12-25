"""Send notifications and fan them out to in-app, push and email."""

from __future__ import annotations

from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext
from rest_framework.exceptions import ValidationError

from audit.services import RequestMeta, record

from . import audience as audiences
from .models import (
    Category,
    Channel,
    Notification,
    NotificationPreference,
    NotificationRecipient,
    Outbox,
    PushSubscription,
)

# Categories that email by default (docs/02 §5.4: results, admission/account).
EMAIL_BY_DEFAULT = {Category.RESULTS, Category.ACCOUNT}
BATCH = 1000


def _channels(channels) -> list[str]:
    clean = sorted(set(channels or [Channel.INAPP, Channel.PUSH]))
    if not set(clean) <= set(Channel.values):
        raise ValidationError(
            {"channels": [gettext("Choose from %(values)s.") % {"values": Channel.values}]}
        )
    if Channel.INAPP not in clean:
        clean.insert(0, Channel.INAPP)  # every notification lands in the inbox
    return clean


def send(
    meta: RequestMeta,
    *,
    title,
    body="",
    category,
    priority="normal",
    action_url="",
    audience,
    channels=None,
) -> Notification:
    """A manual notification from a staff member, limited to their allowed audiences."""
    clean = audiences.authorize(meta.actor, audience)
    with transaction.atomic():
        notification = Notification.objects.create(
            sender=meta.actor,
            kind=Notification.Kind.MANUAL,
            category=category,
            priority=priority,
            title=title,
            body=body,
            action_url=action_url,
            audience=clean,
            channels=_channels(channels),
        )
        record(meta, "notification.send", notification, new={"audience": clean})
        _schedule(notification)
    return notification


def notify(
    users, *, category, title, body="", action_url="", channels=None, kind=Notification.Kind.SYSTEM
) -> Notification | None:
    """A system notification to specific users (automatic events). A deleted account (an author
    that is gone, owner 2026-12-02) is skipped."""
    ids = sorted({str(u.public_id) for u in users if u is not None})
    if not ids:
        return None
    notification = Notification.objects.create(
        kind=kind,
        category=category,
        title=title[:160],
        body=body,
        action_url=action_url,
        audience={"type": "users", "ids": ids},
        channels=_channels(channels),
    )
    _schedule(notification)
    return notification


def notify_admins(title: str, body: str, action_url: str = "/system/settings") -> None:
    """Every system admin and supervisor hears of it, in the portal and by e-mail — the one
    who did it too: what is done in their name is theirs to notice."""
    from accounts.models import User
    from accounts.rbac import Role

    admins = User.objects.filter(
        is_active=True, role_assignments__role__in=[Role.SYSTEM_ADMIN, Role.SYSTEM_SUPERVISOR]
    ).distinct()
    notify(
        list(admins),
        category=Category.OPS,
        title=title,
        body=body,
        action_url=action_url,
        channels=[Channel.INAPP, Channel.EMAIL],
    )


# ─── The mail queue ───────────────────────────────────────────────────────


def queue_email(to: str, subject: str, body: str, *, valid_for: timedelta | None = None) -> Outbox:
    """One email for the worker to send. With ``valid_for`` (a code, a link) it is not sent once
    that time is up, and it replaces the same email still waiting: the older code is dead."""
    from .tasks import deliver_outbox

    now = timezone.now()
    with transaction.atomic():
        if valid_for:
            Outbox.objects.filter(
                to=to,
                subject=subject,
                expires_at__isnull=False,
                status__in=[Outbox.Status.PENDING, Outbox.Status.FAILED],
            ).update(status=Outbox.Status.CANCELLED, body="", updated_at=now)
        row = Outbox.objects.create(
            to=to, subject=subject, body=body, expires_at=now + valid_for if valid_for else None
        )
        # robust: with the broker down the row is saved all the same, and Beat sends it later.
        transaction.on_commit(lambda: deliver_outbox.delay(), robust=True)
    return row


# Waiting longer than this without a try: Beat looks every five minutes.
LATE = timedelta(minutes=10)


def late_mail():
    """Mail nobody is sending: the worker is stopped (review 2026-12-24, P8). While it still
    sends, what waits is only a long queue."""
    since = timezone.now() - LATE
    waiting = Outbox.objects.filter(status=Outbox.Status.PENDING, updated_at__lt=since)
    if Outbox.objects.filter(status=Outbox.Status.SENT, updated_at__gte=since).exists():
        return waiting.none()
    return waiting


# ─── Mail that never arrived (review 2026-12-24, P4) ──────────────────────

FAILED_MAIL_URL = "/system/settings#mail"
# Older than this, a message says nothing useful any more: it is dropped, not sent again.
RESEND_WITHIN = timedelta(days=7)


def alert_failed_mail() -> None:
    """The system admins hear, once a day at most, that messages are not arriving: in the portal
    and by push, never by the mail that just failed."""
    from accounts.models import User
    from accounts.rbac import Role

    if Notification.objects.filter(
        category=Category.OPS,
        action_url=FAILED_MAIL_URL,
        created_at__gt=timezone.now() - timedelta(days=1),
    ).exists():
        return
    admins = User.objects.filter(
        is_active=True, role_assignments__role=Role.SYSTEM_ADMIN
    ).distinct()
    notify(
        list(admins),
        category=Category.OPS,
        title="رسائل بريد لم تصل إلى أصحابها",
        body="تعذّر إرسالها بعد عدة محاولات. راجع السبب ثم أعد الإرسال من الإعدادات.",
        action_url=FAILED_MAIL_URL,
        channels=[Channel.INAPP, Channel.PUSH],
    )


def failed_mail():
    """What gave up and nobody has dealt with yet."""
    return Outbox.objects.filter(status=Outbox.Status.FAILED)


def _worth_sending(now) -> Q:
    return (
        Q(created_at__gt=now - RESEND_WITHIN)
        & (Q(expires_at__isnull=True) | Q(expires_at__gt=now))
        & (Q(notification__isnull=True) | Q(notification__hidden_at__isnull=True))
    )


def settle_failed_mail(meta: RequestMeta, *, resend: bool) -> dict[str, int]:
    """Clear the failed list: send again what is still worth reading (``resend``), and drop the
    rest — an expired code, a message a week old, one its sender has hidden since."""
    now = timezone.now()
    with transaction.atomic():
        ids = list(failed_mail().select_for_update().values_list("pk", flat=True))
        again = []
        if resend:
            again = list(
                Outbox.objects.filter(_worth_sending(now), pk__in=ids).values_list("pk", flat=True)
            )
            Outbox.objects.filter(pk__in=again).update(
                status=Outbox.Status.PENDING, attempts=0, next_try_at=None, updated_at=now
            )
        dropped = (
            Outbox.objects.filter(pk__in=ids)
            .exclude(pk__in=again)
            .update(status=Outbox.Status.CANCELLED, updated_at=now)
        )
        result = {"resent": len(again), "dropped": dropped}
        if ids:
            record(meta, "mail.resend" if resend else "mail.dismiss", meta.actor, new=result)
        if again:
            from .tasks import deliver_outbox

            transaction.on_commit(lambda: deliver_outbox.delay())
    return result


def notify_audience(audience: dict, **kwargs) -> Notification:
    """A system notification to an audience (no sender, so no authorization)."""
    notification = Notification.objects.create(
        kind=Notification.Kind.SYSTEM,
        category=kwargs["category"],
        title=kwargs["title"][:160],
        body=kwargs.get("body", ""),
        action_url=kwargs.get("action_url", ""),
        audience=audiences.normalize(audience),
        channels=_channels(kwargs.get("channels")),
    )
    _schedule(notification)
    return notification


def _schedule(notification: Notification) -> None:
    from .tasks import fan_out

    # robust: the notification is saved; a broker that refuses the task must not turn that into
    # a 500 — redeliver_lost_fan_outs picks it up (review 2026-12-16 L1-004, L2-002).
    transaction.on_commit(lambda: fan_out.delay(notification.pk), robust=True)


# A notification not fanned out this long after it was made lost its task; one older than the
# window is not sent late (a «results published» a day on misleads more than it helps).
LOST_AFTER = timedelta(minutes=5)
LOST_WITHIN = timedelta(hours=24)


def redeliver_lost_fan_outs() -> int:
    """Queue the fan-out again for notifications whose task never ran (the broker was down when
    it was sent): fanned_out_at is still empty. fan_out is idempotent, so one that is merely
    slow is not sent twice (review 2026-12-16 L2-002)."""
    from .tasks import fan_out

    now = timezone.now()
    lost = Notification.objects.filter(
        fanned_out_at__isnull=True,
        hidden_at__isnull=True,
        created_at__lt=now - LOST_AFTER,
        created_at__gte=now - LOST_WITHIN,
    ).values_list("pk", flat=True)
    count = 0
    for pk in lost:
        fan_out.delay(pk)
        count += 1
    return count


def deliver_outbox_after_commit() -> None:
    """Send the queued emails once the change is saved. ``robust``: a broker that is down or
    slow must not turn a request whose work is already committed into a 500 the user would
    retry (review 2026-12-16 L1-004); the beat runs deliver_outbox every 5 minutes anyway."""
    from .tasks import deliver_outbox

    transaction.on_commit(lambda: deliver_outbox.delay(), robust=True)


def claim_reminder(model, pk: int, now) -> bool:
    """Mark a reminder sent *before* sending it, inside the caller's transaction: a second beat
    run at the same moment, or a retry after a crash between sending and marking, finds it
    taken and sends nothing; a failed send rolls the mark back for the next run (review
    2026-12-16 L2-011)."""
    return bool(
        model.objects.filter(pk=pk, reminder_sent_at__isnull=True).update(reminder_sent_at=now)
    )


def moved(before, after) -> bool:
    """Whether a date changed as people read it: a form sends minutes back, not seconds."""
    return before.replace(second=0, microsecond=0) != after.replace(second=0, microsecond=0)


def renew_reminder(item, moment, window: timedelta) -> None:
    """The date the reminder was about has moved: one is due for the new date, unless that is
    already so near that the notice of the change says it all. The caller saves ``item``."""
    if moment > timezone.now() + window:
        item.reminder_sent_at = None


def preferences_for(user_ids, category: str) -> dict[int, NotificationPreference]:
    return {
        p.user_id: p
        for p in NotificationPreference.objects.filter(user_id__in=user_ids, category=category)
    }


def _default(category: str) -> NotificationPreference:
    return NotificationPreference(category=category, email=category in EMAIL_BY_DEFAULT)


def fan_out(notification: Notification) -> int:
    """Create inbox rows, send push and queue email, honouring each user's preferences."""
    if notification.fanned_out_at is not None:
        return notification.recipients_count  # idempotent: a retried task does nothing
    users = list(
        audiences.resolve(notification.audience)
        .exclude(pk=notification.sender_id or 0)
        .values_list("pk", "email")
    )
    prefs = preferences_for([pk for pk, _ in users], notification.category)
    channels = set(notification.channels)
    inbox, push_users, emails = [], [], []
    for pk, email in users:
        pref = prefs.get(pk) or _default(notification.category)
        # Account notices always reach the inbox; other categories follow preferences.
        if pref.inapp or notification.category == Category.ACCOUNT:
            inbox.append(NotificationRecipient(notification=notification, user_id=pk))
        if Channel.PUSH in channels and pref.push:
            push_users.append(pk)
        if Channel.EMAIL in channels and pref.email and email:
            emails.append(email)
    with transaction.atomic():
        # Checked again under the notification's lock: two runs of the task at once (a retry,
        # a redelivered message) write and send once (review 2026-11-15, R96).
        locked = Notification.objects.select_for_update().get(pk=notification.pk)
        if locked.fanned_out_at is not None:
            return locked.recipients_count
        NotificationRecipient.objects.bulk_create(inbox, batch_size=BATCH, ignore_conflicts=True)
        Outbox.objects.bulk_create(
            [
                Outbox(
                    notification=notification,
                    to=address,
                    subject=notification.title,
                    body=_email_body(notification),
                )
                for address in emails
            ],
            batch_size=BATCH,
        )
        notification.recipients_count = len(inbox)
        notification.fanned_out_at = timezone.now()
        notification.save(update_fields=["recipients_count", "fanned_out_at", "updated_at"])
    if push_users:
        from .tasks import send_push

        for subscription_id in PushSubscription.objects.filter(user_id__in=push_users).values_list(
            "pk", flat=True
        ):
            send_push.delay(subscription_id, notification.pk)
    if emails:
        from .tasks import deliver_outbox

        deliver_outbox.delay()
    return len(inbox)


def push_payload(notification: Notification) -> dict:
    return {
        "title": notification.title,
        "body": notification.body[:240],
        "url": notification.action_url or "/notifications",
        "tag": str(notification.public_id),
        "category": notification.category,
        "urgent": notification.priority == Notification.Priority.URGENT,
    }


def _email_body(notification: Notification) -> str:
    link = notification.action_url or "/notifications"
    if link.startswith("/"):
        link = settings.PORTAL_BASE_URL.rstrip("/") + link
    return f"{notification.body}\n\n{link}\n\n— بوابة كلية الإمارات"


# ─── HR notices (docs/03 §3.11) ───────────────────────────────────────────


def create_hr_notice(
    meta: RequestMeta,
    *,
    teacher,
    body: str,
    requires_ack: bool = True,
    subject: str = "",
    topic: str = "other",
    cc_department_manager: bool = False,
):
    """A directed notice to one teacher, with this term's indicators attached."""
    import json

    from django.core.serializers.json import DjangoJSONEncoder
    from rest_framework.exceptions import PermissionDenied

    from accounts import rbac
    from accounts.rbac import Role

    from . import events
    from .models import HRNotice

    if not rbac.can(meta.actor, "hr.notify"):
        raise PermissionDenied()
    if not rbac.has_role(teacher, Role.TEACHER, Role.TA) or not teacher.is_active:
        raise ValidationError({"teacher": [gettext("Choose a teacher or TA.")]})
    from reports.services import teacher_evidence

    evidence, term = teacher_evidence(teacher)
    with transaction.atomic():
        notice = HRNotice.objects.create(
            teacher=teacher,
            sent_by=meta.actor,
            topic=topic,
            subject=(subject.strip() or HRNotice.Topic(topic).label)[:160],
            body=body,
            requires_ack=requires_ack,
            evidence=json.loads(json.dumps(evidence, cls=DjangoJSONEncoder)),
            term=term,
            cc_department_manager=cc_department_manager,
        )
        notice.notification = events.hr_notice(notice)
        notice.save(update_fields=["notification", "updated_at"])
        if cc_department_manager:
            events.hr_notice_copy(notice)
        record(meta, "hr_notice.send", notice, new={"teacher": teacher.email, "topic": topic})
    return notice


def open_hr_notice(notice, user):
    """The teacher opening their notice marks it seen (HR sees "فُتح")."""
    if notice.teacher_id == user.pk and notice.opened_at is None:
        notice.opened_at = timezone.now()
        notice.save(update_fields=["opened_at", "updated_at"])
    return notice


def acknowledge_hr_notice(meta: RequestMeta, notice):
    from core.errors import Conflict

    if notice.acknowledged_at is not None:
        raise Conflict(gettext("Already acknowledged."), code="already_acknowledged")
    with transaction.atomic():
        notice.acknowledged_at = timezone.now()
        notice.opened_at = notice.opened_at or notice.acknowledged_at
        notice.save(update_fields=["acknowledged_at", "opened_at", "updated_at"])
        record(meta, "hr_notice.acknowledge", notice)
    return notice
