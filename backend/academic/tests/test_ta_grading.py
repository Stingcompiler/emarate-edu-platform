"""Who lets a course's TAs grade (docs/03 §1, ``ta_can_grade``), and what a department's manager
who is also a TA of the course is called in it (medium round, RD-021 and RD-024)."""

import pytest

from accounts.models import RoleAssignment
from accounts.rbac import Role
from audit.models import AuditLog

V = "/api/v1"


@pytest.fixture
def url(classroom):
    return f"{V}/offerings/{classroom.offering.pk}/ta-grading"


def test_who_lets_the_tas_grade(api, users, make_user, classroom, url, ba_dept):
    def ask(user, value=True):
        return api(user).post(url, {"ta_can_grade": value}, format="json").status_code

    assert ask(classroom.teacher) == 200
    classroom.offering.refresh_from_db()
    assert classroom.offering.ta_can_grade is True
    row = AuditLog.objects.get(action="offering.ta_grading")
    assert row.actor_id == classroom.teacher.pk
    assert ask(classroom.teacher) == 200  # nothing changed: nothing more in the log
    assert AuditLog.objects.filter(action="offering.ta_grading").count() == 1
    for role in (Role.DEPARTMENT_MANAGER, Role.DEPARTMENT_SUPERVISOR, Role.PROGRAM_MANAGER):
        assert ask(users[role], False) == 200, role

    # Neither the TA, for themselves, nor a student of the course …
    for user in (classroom.ta, classroom.student):
        assert ask(user) == 403
    # … and one with nothing to do with the course is not told that it exists.
    for user in (make_user(Role.TEACHER), make_user(Role.DEPARTMENT_MANAGER, department=ba_dept)):
        assert ask(user) == 404
    classroom.offering.refresh_from_db()
    assert classroom.offering.ta_can_grade is False


def test_the_rest_of_the_course_is_not_the_teachers_to_edit(api, classroom):
    patch = api(classroom.teacher).patch(
        f"{V}/offerings/{classroom.offering.pk}", {"ta_can_grade": True}, format="json"
    )
    assert patch.status_code == 403


def test_a_manager_who_is_also_the_ta_is_the_courses_manager(api, classroom, it_dept):
    def role():
        client = api(classroom.ta)
        one = client.get(f"{V}/me/courses", {"offering": classroom.offering.pk}).data
        return one[0]["my_role"], [c["my_role"] for c in client.get(f"{V}/me/courses").data]

    assert role() == ("ta", ["ta"])
    RoleAssignment.objects.create(
        user=classroom.ta, role=Role.DEPARTMENT_MANAGER, department=it_dept
    )
    classroom.ta = type(classroom.ta).objects.get(pk=classroom.ta.pk)
    assert role() == ("manager", ["manager"])


def test_who_lets_the_tas_announce_and_what_it_opens(api, users, make_user, classroom, ba_dept):
    """Owner, 2026-12-23: whoever gives the grading gives this too."""
    from notifications.audience import is_allowed

    pk = classroom.offering.pk

    def ask(user, value=True):
        url = f"{V}/offerings/{pk}/ta-announcing"
        return api(user).post(url, {"ta_can_notify": value}, format="json").status_code

    def announce():
        body = {"scope": "offering", "scope_id": pk, "audience": "students"}
        body |= {"title": "تنبيه", "body": "نص"}
        return api(classroom.ta).post(f"{V}/announcements", body, format="json").status_code

    def notify():
        return is_allowed(classroom.ta, {"type": "offering", "ids": [pk]})

    assert announce() == 403 and not notify()
    for user in (classroom.ta, classroom.student):
        assert ask(user) == 403
    for user in (make_user(Role.TEACHER), make_user(Role.DEPARTMENT_MANAGER, department=ba_dept)):
        assert ask(user) == 404

    assert ask(classroom.teacher) == 200
    row = AuditLog.objects.get(action="offering.ta_announcing")
    assert (row.old, row.new) == ({"ta_can_notify": False}, {"ta_can_notify": True})
    assert announce() == 201 and notify()
    classroom.offering.refresh_from_db()
    assert classroom.offering.ta_can_grade is False  # the one says nothing of the other

    for role in (Role.DEPARTMENT_MANAGER, Role.DEPARTMENT_SUPERVISOR, Role.PROGRAM_MANAGER):
        assert ask(users[role], False) == 200, role
    assert announce() == 403 and not notify()
