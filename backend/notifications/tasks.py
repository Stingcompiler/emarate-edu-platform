from datetime import timedelta

from celery import shared_task
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from . import push, services
from .mail import send_mail
from .models import Notification, Outbox, PushSubscription

MAX_ATTEMPTS = 5


@shared_task(acks_late=True)
def fan_out(notification_id: int) -> int:
    notification = Notification.objects.filter(pk=notification_id).first()
    if notification is None:
        return 0
    return services.fan_out(notification)


@shared_task
def redeliver_lost_fan_outs() -> int:
    """Beat, every 10 minutes: notifications whose fan-out task was lost (services)."""
    return services.redeliver_lost_fan_outs()


@shared_task
def send_push(subscription_id: int, notification_id: int) -> bool:
    subscription = PushSubscription.objects.filter(pk=subscription_id).first()
    notification = Notification.objects.filter(pk=notification_id).first()
    # Hidden by its sender meanwhile (a busy worker, a retry): nothing is sent (R81).
    if subscription is None or notification is None or notification.hidden_at is not None:
        return False
    return push.send(subscription, services.push_payload(notification))


# A claimed email not marked within this time is tried again (its worker died mid-send).
CLAIM = timedelta(minutes=10)
# Claimed a few at a time, codes first: someone is waiting for a code, and results to a thousand
# students are not to hold it up.
CLAIM_SIZE = 10


@shared_task
def deliver_outbox(limit: int = 200) -> int:
    """Send pending emails, up to ``limit``; failures retry with backoff (1, 2, 4, 8 minutes),
    then give up."""
    sent = failed = done = 0
    while done < limit:
        rows = _claim(min(CLAIM_SIZE, limit - done))
        if not rows:
            break
        done += len(rows)
        for row in rows:
            status = _deliver(row)
            sent += status == Outbox.Status.SENT
            failed += status == Outbox.Status.FAILED
    if failed:
        services.alert_failed_mail()
    return sent


def _claim(size: int) -> list[Outbox]:
    """Taken in a short transaction, then each email is sent and marked on its own: a worker
    stopped in the middle resends at most the one it was sending, not the whole batch its
    rolled-back transaction would have left pending (review 2026-11-15, R97)."""
    now = timezone.now()
    with transaction.atomic():
        rows = list(
            Outbox.objects.select_for_update(skip_locked=True)
            .filter(status=Outbox.Status.PENDING)
            .exclude(next_try_at__gt=now)
            .order_by(F("expires_at").asc(nulls_last=True), "id")[:size]
        )
        for row in rows:
            row.attempts += 1
            row.next_try_at = now + CLAIM
        Outbox.objects.bulk_update(rows, ["attempts", "next_try_at"])
    return rows


def _deliver(row: Outbox) -> str | None:
    """Send one claimed email and mark it; its new status, or None when it waits or was dropped."""
    # Cancelled meanwhile (its notification hidden, R81; a newer code): not sent.
    if not Outbox.objects.filter(pk=row.pk, status=Outbox.Status.PENDING).exists():
        return None
    changes: dict = {}
    if row.expires_at and row.expires_at <= timezone.now():
        # The worker was stopped, or the queue long: a dead code only misleads.
        changes = {"status": Outbox.Status.FAILED, "last_error": "انتهت صلاحيتها قبل إرسالها"}
    else:
        try:
            send_mail(row.subject, row.body, None, [row.to])
        except Exception as error:
            changes = {"last_error": str(error)[:300]}
            again = timezone.now() + timedelta(minutes=2 ** (row.attempts - 1))
            if row.attempts >= MAX_ATTEMPTS or (row.expires_at and again >= row.expires_at):
                changes["status"] = Outbox.Status.FAILED
            else:
                changes["next_try_at"] = again
        else:
            changes = {"status": Outbox.Status.SENT, "next_try_at": None}
            if row.expires_at:
                changes["body"] = ""  # the code itself is kept only hashed (accounts.otp)
    Outbox.objects.filter(pk=row.pk).update(**changes, updated_at=timezone.now())
    return changes.get("status")


@shared_task
def remind_due_assignments() -> int:
    """Once per assignment: remind students who have not submitted, 24 hours before the deadline."""
    from . import events

    return events.remind_due_assignments()
