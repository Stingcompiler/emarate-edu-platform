"""Who records that a student graduated or withdrew (owner, 2026-12-23): the head registrar, and
the system admins; and how a mistake is undone."""

import pytest
from django.utils import timezone

from accounts.rbac import Role
from audit.models import AuditLog
from notifications.models import NotificationRecipient

MAY = {Role.SYSTEM_ADMIN, Role.SYSTEM_SUPERVISOR, Role.HEAD_REGISTRAR}


@pytest.fixture
def url(classroom):
    return f"/api/v1/students/{classroom.record.public_id}/finish"


def ask(client, url, status="graduated", reason="قرار مجلس الكلية"):
    return client.post(url, {"status": status, "reason": reason}, format="json")


@pytest.mark.parametrize("role", list(Role))
def test_who_records_that_a_student_finished(api, users, classroom, url, role):
    answer = ask(api(users[role]), url)
    classroom.record.refresh_from_db()
    if role in MAY:
        assert answer.status_code == 200 and answer.data["status"] == "graduated"
        assert classroom.record.status == "graduated"
    else:
        assert answer.status_code in (403, 404)
        assert classroom.record.status == "active"


def test_it_is_logged_and_the_department_hears_of_it(
    api, users, classroom, url, django_capture_on_commit_callbacks
):
    registrar = api(users[Role.HEAD_REGISTRAR])
    assert ask(registrar, url, reason="  ").status_code == 400
    assert ask(registrar, url, status="suspended").status_code == 400  # student affairs' own
    with django_capture_on_commit_callbacks(execute=True):
        assert ask(registrar, url, "withdrawn", "بطلب الطالب").status_code == 200
    row = AuditLog.objects.get(action="students.finish")
    assert row.new == {"status": "withdrawn", "reason": "بطلب الطالب"}
    assert row.old == {"status": "active"}
    heard = NotificationRecipient.objects.filter(notification__title="سُجّل انسحاب طالب لديكم")
    assert heard.filter(user=users[Role.DEPARTMENT_MANAGER]).exists()
    assert not heard.filter(user=classroom.student).exists()
    # The registrar's own log shows it.
    actions = [r["action"] for r in registrar.get("/api/v1/audit-logs").data["results"]]
    assert "students.finish" in actions

    assert ask(registrar, url, "withdrawn").data["code"] == "no_change"
    # Recorded as the wrong one, then recorded by mistake altogether.
    assert ask(registrar, url, "graduated").status_code == 200
    assert ask(registrar, url, "active", "سُجّل خطأً").data["status"] == "active"
    assert AuditLog.objects.filter(action="students.finish_undo").count() == 1


def test_a_finished_students_courses_close_and_the_record_stays(api, users, classroom, url):
    lectures = f"/api/v1/lectures?offering={classroom.offering.pk}"
    exams = "/api/v1/results/me"
    before = api(classroom.student).get(exams).status_code
    assert api(classroom.student).get(lectures).status_code == 200
    ask(api(users[Role.HEAD_REGISTRAR]), url)
    student = type(classroom.student).objects.get(pk=classroom.student.pk)
    closed = api(student).get(lectures)
    assert closed.status_code in (403, 404) or closed.data["count"] == 0
    assert api(student).get(exams).status_code == before
    assert api(student).get("/api/v1/me").data["student"]["status"] == "graduated"


def test_a_suspension_is_lifted_by_student_affairs_first(api, users, classroom, url):
    classroom.record.status = "suspended"
    classroom.record.save()
    registrar = api(users[Role.HEAD_REGISTRAR])
    for status in ("active", "graduated", "withdrawn"):
        answer = ask(registrar, url, status)
        assert answer.status_code == 409 and answer.data["code"] == "suspended"
    classroom.record.refresh_from_db()
    assert classroom.record.status == "suspended"


def test_a_record_whose_account_moved_on_stays_closed(api, users, classroom, url):
    classroom.record.status = "graduated"
    classroom.record.account_moved_at = timezone.now()
    classroom.record.save()
    answer = ask(api(users[Role.HEAD_REGISTRAR]), url, "active")
    assert answer.status_code == 409 and answer.data["code"] == "account_moved"
