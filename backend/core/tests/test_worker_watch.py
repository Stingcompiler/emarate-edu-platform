"""A stopped worker is seen, and said by something other than itself (review 2026-12-24, P8)."""

from datetime import timedelta
from unittest import mock

import pytest
from django.core import mail
from django.core.cache import cache
from django.core.management import call_command
from django.db import OperationalError
from django.utils import timezone

from accounts.rbac import Role
from core import worker
from core.tasks import heartbeat

ALL = "/api/public/health/all"


@pytest.fixture
def real_worker(settings):
    settings.CELERY_TASK_ALWAYS_EAGER = False


def _ago(minutes):
    return timezone.now() - timedelta(minutes=minutes)


def test_a_worker_that_stopped_shows_and_leaves_the_api_in_service(real_worker, api, make_user):
    heartbeat()
    assert api().get(ALL).status_code == 200
    cache.set(worker.MARK, _ago(11), None)
    response = api().get(ALL)
    assert response.status_code == 503 and response.data["worker"] == "error"
    assert response.data["database"] == response.data["cache"] == "ok"
    # Docker and the web server ask this one: the API itself still serves.
    assert api().get("/api/public/health").status_code == 200
    seen = api(make_user(Role.SYSTEM_ADMIN)).get("/api/v1/system-status").data["worker"]
    assert seen["ok"] is False and seen["last_seen"] is not None
    heartbeat()
    assert api().get(ALL).status_code == 200


def test_no_mark_at_all_is_given_ten_minutes(real_worker, db):
    assert worker.status() == {"ok": True, "last_seen": None}  # Redis just restarted
    cache.set(worker.MISSED, _ago(11), None)
    assert worker.status()["ok"] is False
    heartbeat()
    assert worker.status()["ok"] is True and cache.get(worker.MISSED) is None


def test_beat_marks_every_minute(settings):
    entry = settings.CELERY_BEAT_SCHEDULE["heartbeat"]
    assert entry == {"task": "core.tasks.heartbeat", "schedule": 60}


@pytest.fixture
def alerts(tmp_path, monkeypatch):
    import tempfile

    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(tmp_path))


def test_the_alert_goes_by_mail_with_the_database_or_redis_down(
    alerts, settings, monkeypatch, make_user
):
    settings.OPS_ALERT_EMAIL = "ops@example.test"
    make_user(Role.SYSTEM_ADMIN, email="admin@example.test")
    with mock.patch("notifications.services.notify", side_effect=ConnectionError("redis")):
        call_command("notify_ops", unit="ecst-health", detail="x")
    assert sorted(mail.outbox[0].to) == ["admin@example.test", "ops@example.test"]
    with mock.patch("accounts.models.User.objects.filter", side_effect=OperationalError):
        call_command("notify_ops", unit="ecst-other", detail="x")
    assert mail.outbox[1].to == ["ops@example.test"]


def test_an_admin_whose_address_is_also_the_ops_one_hears_once(alerts, settings, make_user):
    settings.OPS_ALERT_EMAIL = "admin@example.test"
    make_user(Role.SYSTEM_ADMIN, email="admin@example.test")
    call_command("notify_ops", unit="ecst-health", detail="x")
    assert mail.outbox[0].to == ["admin@example.test"]


def test_a_faults_own_words_are_the_alert(alerts, make_user):
    """scripts/ops/healthcheck.sh says what is wrong in Arabic."""
    make_user(Role.SYSTEM_ADMIN, email="admin@example.test")
    said = "الخدمة الخلفية متوقفة: لا يخرج بريد ولا تذكيرات."
    call_command("notify_ops", unit="ecst-health", detail=said)
    [message] = mail.outbox
    assert "خلل في المنصة" in message.subject and said in message.body
