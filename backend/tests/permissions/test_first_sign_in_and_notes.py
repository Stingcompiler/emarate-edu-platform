"""A temporary password opens nothing but its own change, and the reviewers' notes stay with
the reviewers (audit 2026-12-21)."""

import json
from datetime import timedelta

import pytest
from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.rbac import Role as R
from conftest import PASSWORD

from .test_access_ends import applications  # noqa: F401  (fixture)

NEW = "A-Brand-New-Str0ng-Pass-2026"


def sign_in(user, password=PASSWORD):
    cache.clear()  # the login throttle
    client = APIClient()
    r = client.post("/api/v1/auth/login", {"identifier": user.email, "password": password})
    assert r.status_code == 200, r.data
    return client


@pytest.fixture
def reset(api, make_user):
    """A head registrar whom the system admin just gave a temporary password."""
    head = make_user(R.HEAD_REGISTRAR)
    r = api(make_user(R.SYSTEM_ADMIN)).post(f"/api/v1/users/{head.public_id}/reset-password")
    return head, r.data["temporary_password"]


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/api/v1/students"),
        ("post", "/api/v1/students"),
        ("get", "/api/v1/notifications"),
        ("patch", "/api/v1/me"),
        ("patch", "/api/v1/me/name"),
        ("post", "/api/v1/me/email"),
    ],
)
def test_a_temporary_password_opens_nothing(reset, method, path):
    client = sign_in(*reset)
    r = getattr(client, method)(path, {}, format="json")
    assert r.status_code == 403
    assert r.data["code"] == "password_change_required"


def test_changing_the_temporary_password_opens_the_account(reset):
    head, temporary = reset
    client = sign_in(head, temporary)
    assert client.get("/api/v1/me").data["must_change_password"] is True
    assert client.get("/api/public/site").status_code == 200  # the site stays public
    # Another person may sign in on the same browser.
    again = client.post("/api/v1/auth/login", {"identifier": head.email, "password": temporary})
    assert again.status_code == 200
    assert client.post("/api/v1/auth/refresh").status_code == 200
    changed = client.post(
        "/api/v1/auth/change-password", {"current_password": temporary, "new_password": NEW}
    )
    assert changed.status_code == 200, changed.data
    assert client.get("/api/v1/students").status_code == 200
    assert client.post("/api/v1/auth/logout").status_code == 200


def test_the_django_admin_follows_the_same_rule(db, client, make_user):
    from accounts.models import User

    user = make_user(R.SYSTEM_ADMIN)
    User.objects.filter(pk=user.pk).update(is_staff=True, is_superuser=True)
    client.force_login(User.objects.get(pk=user.pk))
    assert client.get("/admin/").status_code == 200
    assert client.get("/api/v1/students").status_code == 200
    User.objects.filter(pk=user.pk).update(must_change_password=True)
    assert client.get("/admin/").status_code == 302  # back to its sign-in page
    assert client.get("/api/v1/students").status_code == 403


# ─── The reviewers' notes ─────────────────────────────────────────────────


@pytest.fixture
def reviewed(api, make_user, applications):  # noqa: F811
    """Moved through review to a decision, each step with a note."""
    head = api(make_user(R.HEAD_REGISTRAR))

    def move(*steps):
        app = applications["it"]
        for to in steps:
            r = head.post(
                f"/api/v1/applications/{app.public_id}/transition",
                {"to": to, "note": f"NOTE-{to}"},
                format="json",
            )
            assert r.status_code == 200, r.data
        app.refresh_from_db()
        return app

    return move


def visitor(app):
    from contacts.visitor import VisitorSession, _hash

    token = "visitor-token"
    VisitorSession.objects.create(
        contact=app.contact,
        token_hash=_hash(token),
        expires_at=timezone.now() + timedelta(minutes=5),
    )
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Visitor {token}")
    return client.get(f"/api/visitor/applications/{app.public_id}").data


def test_the_applicant_reads_only_the_reason_of_a_refusal(reviewed):
    app = reviewed("under_review", "eligible", "accepted")
    assert app.decision_note == "NOTE-accepted"
    assert "NOTE-" not in json.dumps(visitor(app), default=str)


def test_the_applicant_still_reads_why_they_were_refused(reviewed):
    assert visitor(reviewed("under_review", "rejected"))["decision_note"] == "NOTE-rejected"


@pytest.mark.parametrize(
    "role",
    [R.DEPARTMENT_MANAGER, R.DEPARTMENT_SUPERVISOR, R.PROGRAM_MANAGER, R.PROGRAM_SUPERVISOR],
)
def test_the_department_does_not_read_the_reviewers_notes(
    api, make_user, it_dept, it_program, reviewed, role
):
    app = reviewed("under_review", "eligible", "accepted")
    programme = role in (R.PROGRAM_MANAGER, R.PROGRAM_SUPERVISOR)
    scope = {"program": it_program} if programme else {"department": it_dept}
    url = f"/api/v1/applications/{app.public_id}"
    seen = api(make_user(role, **scope)).get(url).data
    assert "NOTE-" not in json.dumps(seen, default=str)
    assert [h["to_status"] for h in seen["history"]]  # the steps themselves stay
    reviewer = api(make_user(R.REGISTRAR, department=it_dept)).get(url).data
    assert reviewer["decision_note"] == "NOTE-accepted"
