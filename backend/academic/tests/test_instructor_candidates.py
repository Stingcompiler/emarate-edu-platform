"""Assigning a course's teacher (owner, 2026-12-25): the picker was empty until someone had been
added to the programme on another page, and said nothing about it."""

import pytest

from academic.models import DepartmentMembership
from accounts.models import RoleAssignment
from accounts.rbac import Role
from audit.models import AuditLog

pytestmark = pytest.mark.django_db


@pytest.fixture
def manager(make_user, it_dept):
    return make_user(Role.DEPARTMENT_MANAGER, department=it_dept)


def url(offering, what="instructors"):
    return f"/api/v1/offerings/{offering.pk}/{what}"


def names(response):
    assert response.status_code == 200, response.data
    return [(p["public_id"], p["member"]) for p in response.data]


def test_everyone_who_teaches_is_offered_the_programmes_own_first(
    api, make_user, manager, it_program, it_offering
):
    outside = make_user(Role.TEACHER, full_name_ar="أحمد")
    own = make_user(Role.TEACHER, full_name_ar="ياسر")
    DepartmentMembership.objects.create(program=it_program, user=own, kind="teacher")
    make_user(Role.TA)
    make_user(Role.TEACHER, is_active=False)
    former = make_user(Role.TEACHER)
    DepartmentMembership.objects.create(program=it_program, user=former, kind="teacher")
    RoleAssignment.objects.filter(user=former).delete()
    client = api(manager)
    list_url = url(it_offering, "candidates")
    assert names(client.get(f"{list_url}?role=teacher")) == [
        (str(own.public_id), True),
        (str(outside.public_id), False),
    ]
    assert len(client.get(f"{list_url}?role=ta").data) == 1
    assert client.get(list_url).status_code == 400
    # Once on the course they are not offered for it again.
    it_offering.instructors.create(user=own, role="teacher")
    assert names(client.get(f"{list_url}?role=teacher")) == [(str(outside.public_id), False)]


def test_another_departments_manager_sees_no_candidates(api, make_user, ba_dept, it_offering):
    other = api(make_user(Role.DEPARTMENT_MANAGER, department=ba_dept))
    assert other.get(f"{url(it_offering, 'candidates')}?role=teacher").status_code == 404


@pytest.mark.parametrize("role", [Role.DEPARTMENT_MANAGER, Role.SYSTEM_ADMIN])
def test_someone_from_outside_joins_the_programme_with_the_assignment(
    api, make_user, it_dept, it_program, it_offering, role
):
    actor = make_user(role, department=it_dept if role == Role.DEPARTMENT_MANAGER else None)
    teacher = make_user(Role.TEACHER)
    body = {"user": str(teacher.public_id), "role": "teacher", "join": True}
    assert api(actor).post(url(it_offering), body, format="json").status_code == 201
    member = DepartmentMembership.objects.get(user=teacher)
    assert (member.program, member.kind, member.added_by) == (it_program, "teacher", actor)
    assert it_offering.instructors.get().user == teacher
    assert AuditLog.objects.filter(action="membership.add").count() == 1


def test_who_cannot_teach_does_not_join_either(api, make_user, manager, it_offering):
    clerk = make_user(Role.HR)
    body = {"user": str(clerk.public_id), "role": "teacher", "join": True}
    assert api(manager).post(url(it_offering), body, format="json").status_code == 400
    assert not DepartmentMembership.objects.exists()


def test_joining_an_assignment_that_fails_leaves_nothing_behind(
    api, make_user, manager, it_offering
):
    """Already on the course, though not on the programme's staff."""
    teacher = make_user(Role.TEACHER)
    it_offering.instructors.create(user=teacher, role="teacher")
    body = {"user": str(teacher.public_id), "role": "teacher", "join": True}
    assert api(manager).post(url(it_offering), body, format="json").status_code == 409
    assert not DepartmentMembership.objects.exists()
