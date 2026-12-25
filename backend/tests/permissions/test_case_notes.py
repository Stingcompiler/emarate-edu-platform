"""Who reads what student affairs writes for itself about a case (owner, 2026-12-25): student
affairs and the administration, who manage cases. The other readers of a case see its decision
and sanction — in the case, and in the log."""

import json

import pytest

from accounts.rbac import Role

pytestmark = pytest.mark.django_db

CASES = "/api/v1/cases"
SECRETS = ("وصف داخلي", "ملاحظة سرية")


@pytest.fixture
def case(api, users, classroom):
    affairs = api(users[Role.STUDENT_AFFAIRS])
    made = affairs.post(
        CASES,
        {
            "student_record": str(classroom.record.public_id),
            "kind": "welfare",
            "title": "حالة",
            "description": SECRETS[0],
        },
    )
    assert made.status_code == 201, made.data
    url = f"{CASES}/{made.data['public_id']}"
    assert affairs.post(f"{url}/notes", {"note": SECRETS[1]}).status_code < 300
    decision = {"decision": "تأجيل الفصل", "sanction": "لا عقوبة"}
    assert affairs.post(f"{url}/decide", decision).status_code < 300
    return url


@pytest.mark.parametrize(
    "role",
    [
        Role.HEAD_REGISTRAR,
        Role.ACADEMIC_AFFAIRS,
        Role.DEPARTMENT_MANAGER,
        Role.DEPARTMENT_SUPERVISOR,
        Role.PROGRAM_MANAGER,
        Role.PROGRAM_SUPERVISOR,
    ],
)
def test_a_reader_sees_the_decision_not_the_notes(role, api, users, case):
    client = api(users[role])
    one, listed = client.get(case), client.get(CASES)
    assert one.status_code == listed.status_code == 200
    assert listed.data["count"] == 1
    for data in (one.data, listed.data["results"][0]):
        assert (data["decision"], data["sanction"]) == ("تأجيل الفصل", "لا عقوبة")
        assert data["description"] == ""
        assert [e["kind"] for e in data["events"]] == ["opened", "decided"]
        assert not any(secret in json.dumps(data, default=str) for secret in SECRETS)
    # The log's copies of the case say no more than the case does.
    log = client.get("/api/v1/audit-logs?page_size=100")
    assert log.status_code == 200
    text = json.dumps(log.data, default=str, ensure_ascii=False)
    assert not any(secret in text for secret in SECRETS)


@pytest.mark.parametrize("role", [Role.STUDENT_AFFAIRS, Role.SYSTEM_ADMIN, Role.SYSTEM_SUPERVISOR])
def test_those_who_manage_cases_read_it_all(role, api, users, case):
    data = api(users[role]).get(case).data
    assert data["description"] == SECRETS[0]
    assert [e["kind"] for e in data["events"]] == ["opened", "note", "decided"]
    assert data["events"][1]["note"] == SECRETS[1]


def test_the_log_keeps_the_whole_entry_for_the_administration(api, users, case):
    def decided(role):
        rows = api(users[role]).get("/api/v1/audit-logs?action=case.decide").data["results"]
        assert len(rows) == 1
        return rows[0]["new"]

    assert decided(Role.SYSTEM_ADMIN)["description"] == SECRETS[0]
    seen = decided(Role.DEPARTMENT_MANAGER)
    assert "description" not in seen and seen["decision"] == "تأجيل الفصل"


def test_the_note_on_a_report_stays_with_student_affairs(api, users, classroom):
    report = api(classroom.teacher).post(
        "/api/v1/misconduct-reports",
        {
            "offering": classroom.offering.pk,
            "student_record": str(classroom.record.public_id),
            "evidence": "ورقة",
        },
    )
    assert report.status_code == 201, report.data
    done = api(users[Role.STUDENT_AFFAIRS]).post(
        f"/api/v1/misconduct-reports/{report.data['public_id']}/resolve",
        {"convert": False, "note": SECRETS[1]},
        format="json",
    )
    assert done.status_code == 200, done.data
    url = "/api/v1/audit-logs?action=misconduct.dismiss"
    assert api(users[Role.SYSTEM_ADMIN]).get(url).data["results"][0]["new"]["note"] == SECRETS[1]
    assert api(users[Role.DEPARTMENT_MANAGER]).get(url).data["results"][0]["new"] == {}
