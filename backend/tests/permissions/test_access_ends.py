"""Access ends with the right that gave it (audit 2026-12-21): a revoked role, a published exam,
a hidden contact, a file whose uploader left, an account above the one deciding."""

from datetime import timedelta

import pytest
from django.utils import timezone

from academic.models import OfferingInstructor
from accounts.models import IdentityReport, RoleAssignment, User
from accounts.rbac import Role as R
from audit.models import AuditLog
from conftest import pdf_upload
from exams.models import Exam


def fresh(user):
    return User.objects.get(pk=user.pk)


def revoke(api, make_user, user, role):
    row = RoleAssignment.objects.get(user=user, role=role)
    r = api(make_user(R.SYSTEM_ADMIN)).delete(f"/api/v1/role-assignments/{row.pk}")
    assert r.status_code == 204, r.data


def make_exam(classroom, **extra):
    now = timezone.now()
    return Exam.objects.create(
        **{
            "offering": classroom.offering,
            "title": "اختبار",
            "opens_at": now - timedelta(hours=1),
            "closes_at": now + timedelta(hours=2),
            "duration_minutes": 30,
            "status": "published",
            "created_by": classroom.teacher,
            **extra,
        }
    )


# ─── A revoked teaching role ──────────────────────────────────────────────


@pytest.mark.parametrize("who", ["teacher", "ta"])
def test_a_revoked_role_ends_the_open_courses(api, classroom, make_user, who):
    person = getattr(classroom, who)
    exam = make_exam(classroom, status="draft")
    pk = classroom.offering.pk
    assert api(person).get(f"/api/v1/gradebooks/{pk}").status_code == 200
    revoke(api, make_user, person, R(who))
    assert not OfferingInstructor.objects.filter(user=person).exists()
    assert AuditLog.objects.filter(action="offering.instructor_remove").exists()
    client = api(fresh(person))
    assert client.get(f"/api/v1/gradebooks/{pk}").status_code in (403, 404)
    url = f"/api/v1/exams/{exam.public_id}"
    assert client.get(url).status_code in (403, 404)
    assert client.patch(url, {"title": "x"}, format="json").status_code in (403, 404)
    sent = client.post(
        "/api/v1/notifications/sent",
        {"title": "x", "category": "course", "audience": {"type": "offering", "ids": [pk]}},
        format="json",
    )
    assert sent.status_code == 403
    announced = client.post(
        "/api/v1/announcements",
        {"scope": "offering", "scope_id": pk, "audience": "students", "title": "x", "body": "x"},
        format="json",
    )
    assert announced.status_code == 403


def test_an_assignment_without_its_role_opens_nothing(api, classroom, make_user):
    """A closed course keeps who taught it, and so do rows left from before this rule."""
    classroom.offering.status = "closed"
    classroom.offering.save()
    revoke(api, make_user, classroom.teacher, R.TEACHER)
    assert OfferingInstructor.objects.filter(user=classroom.teacher).exists()
    client = api(fresh(classroom.teacher))
    assert client.get(f"/api/v1/gradebooks/{classroom.offering.pk}").status_code in (403, 404)
    assert (
        client.get("/api/v1/results").status_code == 403
        or not client.get("/api/v1/results").data["count"]
    )


def test_the_other_teaching_role_stays(api, classroom, make_user):
    RoleAssignment.objects.create(user=classroom.teacher, role=R.TA)
    revoke(api, make_user, classroom.teacher, R.TA)
    client = api(fresh(classroom.teacher))
    assert client.get(f"/api/v1/gradebooks/{classroom.offering.pk}").status_code == 200


# ─── An identity report on a staff account ────────────────────────────────


@pytest.mark.parametrize(
    ("holds", "decider", "still_active"),
    [
        (R.SYSTEM_ADMIN, R.DEPARTMENT_SUPERVISOR, True),
        (R.TEACHER, R.DEPARTMENT_SUPERVISOR, True),
        (R.HR, R.SYSTEM_ADMIN, False),
        (None, R.DEPARTMENT_SUPERVISOR, False),
    ],
)
def test_upholding_a_report_disables_only_what_the_decider_may(
    api, make_user, make_student, it_dept, it_program, holds, decider, still_active
):
    account = make_user(holds) if holds else make_user()
    RoleAssignment.objects.create(user=account, role=R.STUDENT)
    record = make_student(it_program, "26-IT-0500", user=account)
    report = IdentityReport.objects.create(
        student_record=record, account=account, contact_email="someone@x.test"
    )
    scope = {"department": it_dept} if decider == R.DEPARTMENT_SUPERVISOR else {}
    r = api(make_user(decider, **scope)).post(
        f"/api/v1/identity-reports/{report.public_id}/decide", {"uphold": True}, format="json"
    )
    assert r.status_code == 200, r.data
    account, record = fresh(account), type(record).objects.get(pk=record.pk)
    assert account.is_active is still_active
    assert record.user_id is None  # freed either way
    assert not account.role_assignments.filter(role=R.STUDENT).exists()
    log = AuditLog.objects.get(action="registration.identity_upheld")
    assert log.new["account_disabled"] is not still_active


# ─── A TA and a published exam ────────────────────────────────────────────


@pytest.mark.parametrize(
    "change",
    [
        {"closes_at": "2020-01-02T00:00:00Z", "opens_at": "2020-01-01T00:00:00Z"},
        {"result_visibility": "immediate"},
        {"show_answers": True},
        {"duration_minutes": 1},
        {"max_attempts": 5},
        {"pass_marks": "0"},
    ],
)
def test_a_ta_does_not_change_a_published_exam(api, classroom, change):
    exam = make_exam(classroom, result_visibility="manual", pass_marks=9)
    url = f"/api/v1/exams/{exam.public_id}"
    assert api(classroom.ta).patch(url, change, format="json").status_code == 403
    assert api(classroom.teacher).patch(url, change, format="json").status_code == 200


def test_a_ta_still_edits_a_draft_and_a_published_name(api, classroom):
    draft = make_exam(classroom, status="draft")
    ta = api(classroom.ta)
    url = f"/api/v1/exams/{draft.public_id}"
    assert ta.patch(url, {"duration_minutes": 20}, format="json").status_code == 200
    live = make_exam(classroom)
    url = f"/api/v1/exams/{live.public_id}"
    # The whole form sent back unchanged but for the name.
    same = {"title": "اسم أوضح", "duration_minutes": 30, "closes_at": live.closes_at.isoformat()}
    assert ta.patch(url, same, format="json").status_code == 200


# ─── Applicants' contact details ──────────────────────────────────────────


@pytest.fixture
def applications(term, it_program, ba_program):
    from admissions.models import AdmissionCycle, Application, ProgramIntake
    from contacts.models import Contact

    now = timezone.now()
    cycle = AdmissionCycle.objects.create(
        academic_year=term.academic_year,
        name="c",
        opens_at=now - timedelta(days=1),
        closes_at=now + timedelta(days=1),
    )
    out = {}
    for key, program, mail, phone in (
        ("it", it_program, "zz-secret@x.test", "+249912345678"),
        ("ba", ba_program, "aa-other@x.test", "+249912345679"),
    ):
        out[key] = Application.objects.create(
            reference_no=f"APP-2026-{key}",
            full_name=f"متقدم {key}",
            intake=ProgramIntake.objects.create(cycle=cycle, program=program),
            contact=Contact.objects.create(name="م", email=mail),
            email=mail,
            phone_e164=phone,
            status="submitted",
        )
    return out


def _found(client, search):
    rows = client.get("/api/v1/applications", {"search": search}).data["results"]
    return {r["reference_no"] for r in rows}


@pytest.mark.parametrize(
    "role",
    [R.DEPARTMENT_MANAGER, R.DEPARTMENT_SUPERVISOR, R.PROGRAM_MANAGER, R.PROGRAM_SUPERVISOR],
)
def test_readers_do_not_search_or_sort_by_a_hidden_contact(
    api, make_user, it_dept, it_program, applications, role
):
    programme = role in (R.PROGRAM_MANAGER, R.PROGRAM_SUPERVISOR)
    user = make_user(role, **({"program": it_program} if programme else {"department": it_dept}))
    client = api(user)
    assert _found(client, "24991234") == set()
    assert _found(client, "zz-secret") == set()
    assert _found(client, "متقدم") == {"APP-2026-it"}
    assert _found(client, "APP-2026-it") == {"APP-2026-it"}


def test_sorting_by_a_hidden_contact_is_ignored(api, make_user, applications):
    client = api(make_user(R.SYSTEM_ADMIN))
    up = client.get("/api/v1/applications?ordering=email").data["results"]
    down = client.get("/api/v1/applications?ordering=-email").data["results"]
    assert [r["reference_no"] for r in up] == [r["reference_no"] for r in down]


def test_the_reviewer_searches_contacts_only_where_they_review(
    api, make_user, it_dept, ba_dept, applications
):
    user = make_user(R.REGISTRAR, department=it_dept)
    RoleAssignment.objects.create(user=user, role=R.DEPARTMENT_MANAGER, department=ba_dept)
    client = api(user)
    assert _found(client, "24991234") == {"APP-2026-it"}
    assert _found(client, "متقدم") == {"APP-2026-it", "APP-2026-ba"}


# ─── Files after their uploader leaves ────────────────────────────────────


def test_a_case_file_closes_with_the_role(api, make_user):
    officer = make_user(R.STUDENT_AFFAIRS)
    up = api(officer).post(
        "/api/v1/files", {"file": pdf_upload("m.pdf"), "purpose": "case"}, format="multipart"
    )
    url = f"/api/v1/files/{up.data['public_id']}/url"
    assert api(officer).get(url).status_code == 200
    revoke(api, make_user, officer, R.STUDENT_AFFAIRS)
    assert api(fresh(officer)).get(url).status_code == 404


def test_a_lecture_file_closes_with_the_course(api, classroom):
    up = api(classroom.teacher).post(
        "/api/v1/files",
        {"file": pdf_upload(), "purpose": "lecture", "offering": classroom.offering.pk},
        format="multipart",
    )
    url = f"/api/v1/files/{up.data['public_id']}/url"
    assert api(classroom.teacher).get(url).status_code == 200
    classroom.offering.instructors.filter(user=classroom.teacher).delete()
    assert api(fresh(classroom.teacher)).get(url).status_code == 404


def test_a_student_keeps_their_own_submission(api, classroom):
    up = api(classroom.student).post(
        "/api/v1/files",
        {"file": pdf_upload(), "purpose": "submission", "offering": classroom.offering.pk},
        format="multipart",
    )
    assert up.status_code == 201, up.data
    classroom.record.enrollments.update(status="dropped")
    url = f"/api/v1/files/{up.data['public_id']}/url"
    assert api(classroom.student).get(url).status_code == 200
