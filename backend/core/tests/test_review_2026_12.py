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
