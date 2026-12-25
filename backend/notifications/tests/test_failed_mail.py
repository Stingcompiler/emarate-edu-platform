"""Mail that never arrived (review 2026-12-24, P4): the admin is told, sees why, and sends it
again."""

from datetime import timedelta

import pytest
from django.core import mail
from django.utils import timezone

from accounts import emails
from accounts.rbac import Role
from audit.models import AuditLog
from notifications import tasks
from notifications.models import Notification, Outbox

URL = "/api/v1/failed-emails"


@pytest.fixture
def broken(monkeypatch):
    def refuse(*args, **kwargs):
        raise OSError("smtp down")

    with monkeypatch.context() as patch:
        patch.setattr(tasks, "send_mail", refuse)
        yield patch


def _give_up(*addresses):
    for address in addresses:
        Outbox.objects.create(to=address, subject="s", body="b", attempts=tasks.MAX_ATTEMPTS - 1)
    tasks.deliver_outbox()


def _failed(**fields):
    created = fields.pop("created_at", None)
    row = Outbox.objects.create(
        to="x@x.test", subject="سر", body="نص خاص", status="failed", last_error="no", **fields
    )
    if created:
        Outbox.objects.filter(pk=row.pk).update(created_at=created)
    return row


def test_the_admin_hears_once_and_never_by_the_mail_that_failed(
    broken, api, make_user, django_capture_on_commit_callbacks
):
    admin = make_user(Role.SYSTEM_ADMIN)
    with django_capture_on_commit_callbacks(execute=True):
        _give_up("a@x.test", "b@x.test")
        _give_up("c@x.test")
    [row] = api(admin).get("/api/v1/notifications").data["results"]
    assert row["category"] == "ops" and row["action_url"] == "/system/settings#mail"
    assert Outbox.objects.count() == 3  # nothing queued for the admin
    # Still failing a day later: said again.
    Notification.objects.update(created_at=timezone.now() - timedelta(days=2))
    _give_up("d@x.test")
    assert Notification.objects.count() == 2


def test_the_list_says_to_whom_and_why_and_keeps_the_text_to_itself(api, make_user):
    client = api(make_user(Role.SYSTEM_ADMIN))
    _failed()
    data = client.get(URL)
    assert data.data["count"] == 1
    assert data.data["latest"][0]["to"] == "x@x.test" and data.data["latest"][0]["error"] == "no"
    assert "سر" not in data.content.decode() and "نص خاص" not in data.content.decode()
    assert client.get("/api/v1/system-status").data["email"]["failed"] == 1


def test_sent_again_except_what_is_no_use_any_more(
    api, make_user, django_capture_on_commit_callbacks
):
    now = timezone.now()
    hidden = Notification.objects.create(category="course", title="t", hidden_at=now)
    good = _failed()
    useless = [
        _failed(expires_at=now - timedelta(minutes=1)),
        _failed(created_at=now - timedelta(days=8)),
        _failed(notification=hidden),
    ]
    client = api(make_user(Role.SYSTEM_ADMIN))
    with django_capture_on_commit_callbacks(execute=True):
        response = client.post(URL, {"action": "resend"})
    assert response.status_code == 200 and response.data == {"resent": 1, "dropped": 3}
    assert len(mail.outbox) == 1
    good.refresh_from_db()
    assert good.status == "sent"
    for row in useless:
        row.refresh_from_db()
        assert row.status == "cancelled"
    assert client.get(URL).data["count"] == 0
    entry = AuditLog.objects.get(action="mail.resend")
    assert entry.new == {"resent": 1, "dropped": 3}


def test_dismissed_sends_nothing_and_only_the_admin_may(api, make_user):
    _failed()
    assert api(make_user(Role.HEAD_REGISTRAR)).post(URL, {"action": "dismiss"}).status_code == 403
    client = api(make_user(Role.SYSTEM_ADMIN))
    assert client.post(URL, {"action": "no"}).status_code == 400
    assert client.post(URL, {"action": "dismiss"}).data == {"resent": 0, "dropped": 1}
    assert not mail.outbox and AuditLog.objects.filter(action="mail.dismiss").count() == 1


def test_a_code_is_not_tried_after_it_expires(broken, db):
    row = Outbox.objects.create(
        to="v@x.test", subject="s", body="b", expires_at=timezone.now() + timedelta(seconds=30)
    )
    tasks.deliver_outbox()
    row.refresh_from_db()
    assert row.status == "failed" and row.attempts == 1


# ─── Account mail through the queue (P6), and a stopped worker (P8) ───────


@pytest.fixture
def no_worker(monkeypatch):
    monkeypatch.setattr(tasks.deliver_outbox, "delay", lambda: None)


def _waiting(**fields):
    row = Outbox.objects.create(to="w@x.test", subject="s", body="b")
    Outbox.objects.filter(pk=row.pk).update(**fields)
    return row


def test_a_reset_answers_the_same_for_every_address_when_the_mail_server_is_down(
    broken, api, make_user, django_capture_on_commit_callbacks
):
    make_user(Role.SYSTEM_ADMIN, email="known@x.test")
    answers = []
    for address in ("known@x.test", "unknown@x.test"):
        with django_capture_on_commit_callbacks(execute=True):
            answers.append(api().post("/api/public/password/forgot", {"email": address}))
    known, unknown = answers
    assert known.status_code == unknown.status_code < 300 and known.data == unknown.data
    row = Outbox.objects.get()  # tried once, and again in a minute
    assert row.to == "known@x.test" and row.status == "pending" and row.attempts == 1


@pytest.mark.django_db(transaction=True)
def test_the_request_does_not_fail_when_the_broker_is_down(monkeypatch):
    def refuse():
        raise ConnectionError("redis down")

    monkeypatch.setattr(tasks.deliver_outbox, "delay", refuse)
    emails.registration_code("s@x.test", "123456", 10)
    assert Outbox.objects.get().status == "pending"  # Beat sends it later


@pytest.mark.django_db(transaction=True)
def test_a_code_is_not_kept_after_it_is_sent():
    emails.registration_code("s@x.test", "123456", 10)
    assert "123456" in mail.outbox[0].body
    row = Outbox.objects.get()
    assert row.status == "sent" and row.body == ""


def test_a_newer_code_replaces_the_one_still_waiting(no_worker, db):
    emails.registration_code("s@x.test", "111111", 10)
    emails.registration_code("other@x.test", "333333", 10)
    emails.registration_code("s@x.test", "222222", 10)
    tasks.deliver_outbox()
    sent = " ".join(m.body for m in mail.outbox)
    assert "222222" in sent and "333333" in sent and "111111" not in sent


def test_codes_leave_before_the_mail_that_was_waiting(no_worker, db):
    for n in range(tasks.CLAIM_SIZE * 2):
        Outbox.objects.create(to=f"r{n}@x.test", subject="نتيجتك", body="b")
    emails.account_invitation("new@x.test", "سارة", "tok", 7)
    emails.registration_code("s@x.test", "123456", 10)
    assert tasks.deliver_outbox() == tasks.CLAIM_SIZE * 2 + 2
    assert [m.to for m in mail.outbox[:2]] == [["s@x.test"], ["new@x.test"]]


def test_a_code_that_waited_too_long_is_not_sent(no_worker, make_user):
    make_user(Role.SYSTEM_ADMIN)
    emails.registration_code("s@x.test", "123456", 10)
    Outbox.objects.update(expires_at=timezone.now() - timedelta(minutes=1))
    tasks.deliver_outbox()
    assert not mail.outbox and Outbox.objects.get().status == "failed"


def test_the_admin_sees_mail_nobody_is_sending(api, make_user):
    client = api(make_user(Role.SYSTEM_ADMIN))
    old = timezone.now() - timedelta(minutes=11)
    _waiting()  # just queued
    assert client.get(URL).data["late"] == 0 and client.get(URL).data["late_since"] is None
    _waiting(updated_at=old, created_at=old)
    data = client.get(URL).data
    assert data["late"] == 1 and data["late_since"] is not None and data["count"] == 0
    assert client.get("/api/v1/system-status").data["email"]["late"] == 1
    # The worker sends: the rest is only a long queue.
    _waiting(status="sent")
    assert client.get(URL).data["late"] == 0
