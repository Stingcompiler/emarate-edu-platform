"""An installation with no college yet (2026-12-25): the first department brings it."""

from accounts.rbac import Role
from audit.models import AuditLog
from organization.models import College, Department


def test_the_first_department_brings_the_college(api, make_user):
    client = api(make_user(Role.SYSTEM_ADMIN))
    first = client.post("/api/v1/departments", {"code": "IT", "name_ar": "تقنية"}, format="json")
    assert first.status_code == 201, first.data
    second = client.post("/api/v1/departments", {"code": "BA", "name_ar": "إدارة"}, format="json")
    assert second.status_code == 201, second.data
    assert College.objects.count() == 1 and Department.objects.count() == 2
    assert AuditLog.objects.filter(action="college.create").count() == 1


def test_a_code_used_twice_is_a_message_not_an_error(api, make_user, it_dept):
    client = api(make_user(Role.SYSTEM_ADMIN))
    body = {"code": it_dept.code, "name_ar": "آخر"}
    refused = client.post("/api/v1/departments", body, format="json")
    assert refused.status_code == 400
    assert "مسجّل من قبل" in str(refused.data) and "college" not in str(refused.data["errors"])


def test_whoever_may_not_edit_the_structure_makes_no_college(api, make_user):
    client = api(make_user(Role.ACADEMIC_AFFAIRS))
    body = {"code": "IT", "name_ar": "تقنية"}
    assert client.post("/api/v1/departments", body, format="json").status_code == 403
    assert not College.objects.exists()


def test_a_refused_first_department_leaves_no_college(api, make_user):
    client = api(make_user(Role.SYSTEM_ADMIN))
    assert client.post("/api/v1/departments", {"code": "IT"}, format="json").status_code == 400
    assert not College.objects.exists()
