"""Automated review 2026-12-16 (docs/review/REVIEW_REPORT.md): one test per finding that the
review fixed outside an app's own test file."""

import pytest
from rest_framework.test import APIClient


def _broker_down(*args, **kwargs):
    raise ConnectionError("broker unreachable")


@pytest.mark.django_db
def test_a_saved_change_is_not_a_500_when_the_broker_is_down(
    monkeypatch, django_capture_on_commit_callbacks
):
    """L1-004: the visitor's code is saved in the outbox; a broker that refuses the «send now»
    task must not answer 500 for work that is done (the beat sends it within 5 minutes)."""
    from notifications import tasks
    from notifications.models import Outbox

    monkeypatch.setattr(tasks.deliver_outbox, "delay", _broker_down)
    with django_capture_on_commit_callbacks(execute=True):
        response = APIClient().post("/api/public/visitor/otp", {"email": "v@example.test"})
    assert response.status_code < 300, response.data
    assert Outbox.objects.filter(to="v@example.test").exists()


@pytest.mark.parametrize(
    "audience",
    [
        {"type": "role", "roles": [{"x": 1}]},
        {"type": "role", "roles": "teacher"},
        {"type": "role", "roles": ["teacher"], "departments": [1, "a"]},
        {"type": "department", "ids": 5},
        {"type": "college", "members": ["staff"]},
    ],
)
def test_a_malformed_audience_is_a_400_not_a_500(api, make_user, audience):
    """L1-005: the audience's shape is checked before anything uses it."""
    from accounts.rbac import Role

    sender = api(make_user(Role.SYSTEM_ADMIN))
    body = {"title": "t", "body": "b", "audience": audience}
    response = sender.post("/api/v1/notifications/sent/preview", body, format="json")
    assert response.status_code == 400, response.status_code


@pytest.mark.parametrize("kind", ["department", "teachers", "admissions"])
def test_a_saved_report_for_a_department_that_does_not_exist_is_a_400(api, make_user, term, kind):
    """L1-006: the department is checked before the report is built."""
    from accounts.rbac import Role

    admin = api(make_user(Role.SYSTEM_ADMIN))
    response = admin.post(
        "/api/v1/report-snapshots", {"kind": kind, "department": 999999}, format="json"
    )
    assert response.status_code == 400, response.status_code


def test_idempotency_keys_older_than_a_day_are_purged(make_user):
    """L1-008: every user's expired keys go, not only a key its own user sends again."""
    from datetime import timedelta

    from django.utils import timezone

    from accounts.rbac import Role
    from core.models import IdempotencyRecord
    from core.tasks import purge_idempotency_keys

    user = make_user(Role.TEACHER)
    old = IdempotencyRecord.objects.create(
        user=user, key="old", method="POST", path="/x", body_digest="d"
    )
    IdempotencyRecord.objects.filter(pk=old.pk).update(
        created_at=timezone.now() - timedelta(hours=25)
    )
    IdempotencyRecord.objects.create(
        user=user, key="new", method="POST", path="/x", body_digest="d"
    )
    assert purge_idempotency_keys() == 1
    assert list(IdempotencyRecord.objects.values_list("key", flat=True)) == ["new"]


def test_a_key_freed_by_a_failed_first_request_answers_retry(make_user, monkeypatch):
    """L1-008: the first request failed and freed its key between the second's insert and read;
    the second is told to try again (409), not a 500."""
    from django.db import IntegrityError
    from rest_framework.response import Response
    from rest_framework.test import APIRequestFactory

    from accounts.rbac import Role
    from core import idempotency
    from core.errors import Conflict

    request = APIRequestFactory().post("/x", {}, HTTP_IDEMPOTENCY_KEY="k")
    request.user = make_user(Role.TEACHER)

    def taken(**kwargs):
        raise IntegrityError("the key is taken")

    monkeypatch.setattr(idempotency.IdempotencyRecord.objects, "create", taken)
    with pytest.raises(Conflict) as refused:
        idempotency.run_once(request, lambda: Response({}, status=201))
    assert refused.value.get_codes() == "retry"


def test_numbers_and_references_take_the_year_in_khartoum(it_program, monkeypatch):
    """L3-002: at 00:30 on 1 January in Khartoum it is still 31 December in UTC; the year in a
    new university number, application reference and inquiry reference is Khartoum's. Also
    pins their formats (BUSINESS_LOGIC.md listed APP-YYYY-NNNNNN as untested)."""
    import re
    from datetime import UTC, datetime

    from django.db import transaction
    from django.utils import timezone

    from admissions.services import _reference as application_reference
    from inquiries.services import _reference as inquiry_reference
    from students.services import issue_university_number

    new_year_in_khartoum = datetime(2026, 12, 31, 22, 30, tzinfo=UTC)  # 00:30, 1 Jan 2027
    monkeypatch.setattr(timezone, "now", lambda: new_year_in_khartoum)
    with transaction.atomic():
        assert issue_university_number(it_program) == "27-IT-0001"
    assert re.fullmatch(r"APP-2027-\d{6}", application_reference())
    assert re.fullmatch(r"INQ-27-[0-9A-F]{6}", inquiry_reference())


def test_long_jobs_go_to_their_own_queue_with_their_own_time_limit(db, settings):
    """Review 2026-12-16 (L2-003): the long jobs run on the heavy worker, the rest on the main
    one; every task has a time limit, the long ones a longer one. A renamed task would leave
    its route pointing at nothing, so every name must be a real task."""
    from config.celery import app

    app.loader.import_default_modules()
    for name in settings.CELERY_HEAVY_TASKS:
        assert name in app.tasks, name
        assert app.amqp.router.route({}, name)["queue"].name == "heavy"
        task = app.tasks[name]
        assert task.soft_time_limit == 4 * 3600 and task.time_limit > task.soft_time_limit
    light = app.tasks["exams.tasks.close_expired_attempts"]
    assert app.amqp.router.route({}, light.name)["queue"].name == "celery"
    assert app.conf.task_soft_time_limit == 15 * 60 and app.conf.task_time_limit == 20 * 60
