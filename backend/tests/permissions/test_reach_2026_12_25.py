"""Who reaches what, and what ends with a role (review 2026-12-25)."""

import re
from datetime import timedelta

import pytest
from django.core import mail
from django.utils import timezone
from rest_framework.test import APIClient

from academic.models import (
    DepartmentMembership,
    Enrollment,
)
from accounts.models import RegistrationRequest, RoleAssignment, User
from accounts.rbac import Role
from admissions.models import (
    AdmissionCycle,
    Application,
    ApplicationFormTemplate,
    ProgramIntake,
)
from audit.models import AuditLog
from conftest import PASSWORD, last_code
from contacts.models import Contact
from content.models import (
    Announcement,
    MediaAsset,
    News,
    Page,
    Redirect,
    SiteSettings,
)
from content.tests.test_content import _png
from inquiries.models import Inquiry
from learning import access
from notifications.models import NotificationRecipient
from results.models import AcademicResult, ResultImportBatch, TermResultRelease

pytestmark = pytest.mark.django_db

R = Role
A = Announcement
AUDIT = "/api/v1/audit-logs"
ANN = "/api/v1/announcements"


@pytest.fixture
def as_(api):
    """The account as the next request loads it: no roles cached on the instance."""
    return lambda user: api(User.objects.get(pk=user.pk))


def _rows(response):
    assert response.status_code == 200, response.data
    return response.data["results"]


def _assign(client, offering, user, role="teacher"):
    return client.post(
        f"/api/v1/offerings/{offering.pk}/instructors",
        {"user": str(user.public_id), "role": role},
        format="json",
    )


@pytest.mark.parametrize("scoped", [R.DEPARTMENT_MANAGER, R.PROGRAM_MANAGER])
def test_student_affairs_with_a_department_role_enrolls_only_its_own(
    scoped, as_, make_user, make_student, it_dept, it_program, ba_program, it_offering
):
    client = as_(make_user(scoped, R.STUDENT_AFFAIRS, department=it_dept, program=it_program))
    own, outsider = make_student(it_program, "26-IT-1"), make_student(ba_program, "26-BA-1")

    def enroll(student):
        return client.post(
            "/api/v1/enrollments",
            {"offering": it_offering.pk, "student_record": str(student.public_id)},
            format="json",
        )

    assert enroll(own).status_code == 201
    assert enroll(outsider).status_code == 403
    # Enrolled by the head registrar, they are not dropped from here either.
    row = Enrollment.objects.create(offering=it_offering, student_record=outsider)
    assert client.post(f"/api/v1/enrollments/{row.pk}/drop").status_code == 403


def test_academic_affairs_does_not_assign_itself(as_, make_user, ba_offering):
    secretary, other = make_user(R.ACADEMIC_AFFAIRS, R.TEACHER), make_user(R.TEACHER)
    assert _assign(as_(secretary), ba_offering, secretary).status_code == 403
    assert not access.for_offering(secretary, ba_offering).edit
    assert _assign(as_(secretary), ba_offering, other).status_code == 201  # others, as before


def test_a_head_who_teaches_takes_a_course_of_their_department(
    as_, make_user, it_dept, it_program, it_offering
):
    head = make_user(R.DEPARTMENT_MANAGER, R.TEACHER, department=it_dept)
    DepartmentMembership.objects.create(
        department=it_dept, program=it_program, user=head, kind="teacher"
    )
    assert _assign(as_(head), it_offering, head).status_code == 201


@pytest.mark.parametrize(
    ("roles", "kind", "revoked"),
    [((R.TEACHER,), "teacher", R.TEACHER), ((R.TA, R.STUDENT), "ta", R.TA)],
)
def test_a_revoked_teaching_role_takes_its_holder_off_the_site(
    roles, kind, revoked, as_, api, users, make_user, it_dept, django_capture_on_commit_callbacks
):
    from django.core.cache import cache

    person = make_user(*roles, full_name_ar="سلمى الخضر", public_profile=True)
    DepartmentMembership.objects.create(department=it_dept, user=person, kind=kind)

    def faculty():
        cache.clear()
        return [
            f["name_ar"] for f in api().get("/api/public/departments/IT").data["faculty"]
        ], api().get("/api/public/stats").data["teachers"]

    assert faculty() == (["سلمى الخضر"], 1)
    held = RoleAssignment.objects.get(user=person, role=revoked)
    admin = as_(users[R.SYSTEM_ADMIN])
    assert admin.delete(f"/api/v1/role-assignments/{held.pk}").status_code == 204
    assert faculty() == ([], 0)
    assert "سلمى الخضر" not in str(api().get("/api/public/staff").data)

    # They may still withdraw their consent, and nothing else.
    url, mine = "/api/v1/me/public-profile", as_(person)
    assert mine.patch(url, {"research_interests": "x"}, format="json").status_code == 403
    assert mine.patch(url, {"public_profile": True}, format="json").status_code == 403
    assert mine.patch(url, {"public_profile": False}, format="json").status_code == 200
    person.refresh_from_db()
    assert person.public_profile is False


def _register(capture, number, email):
    start = "/api/public/registration/start"
    body = {
        "university_number": number,
        "full_name": "سالم عمر حسن",
        "program": "BIT",
        "email": email,
        "semester": 1,
    }
    with capture(execute=True):
        started = APIClient().post(start, body, format="json")
    assert started.status_code == 200, started.data
    code = re.search(r"\b(\d{6})\b", mail.outbox[-1].body).group(1)
    ids = {"request_id": started.data["request_id"]}
    verify, complete = "/api/public/registration/verify", "/api/public/registration/complete"
    assert APIClient().post(verify, {**ids, "code": code}, format="json").status_code == 200
    return APIClient().post(complete, {**ids, "password": "Back-again-2026"}, format="json")


def test_a_disabled_staff_account_does_not_come_back_by_registering(
    make_user, make_student, it_program, django_capture_on_commit_callbacks
):
    staff = make_user(R.TEACHER, R.ACADEMIC_AFFAIRS, email="gone@ecst.test", is_active=False)
    make_student(it_program, "26-IT-9501", name="سالم عمر حسن", email="gone@ecst.test")
    done = _register(django_capture_on_commit_callbacks, "26-IT-9501", "gone@ecst.test")
    assert done.status_code == 409 and done.data["code"] == "email_taken"
    staff.refresh_from_db()
    assert staff.is_active is False
    assert set(staff.role_assignments.values_list("role", flat=True)) == {
        "teacher",
        "academic_affairs",
    }


def test_a_students_left_behind_account_is_still_taken_back(
    make_user, make_student, it_program, django_capture_on_commit_callbacks
):
    account = make_user(R.STUDENT, email="left@ecst.test", is_active=False)
    make_student(it_program, "26-IT-9502", name="سالم عمر حسن", email="left@ecst.test")
    done = _register(django_capture_on_commit_callbacks, "26-IT-9502", "left@ecst.test")
    assert done.status_code == 201
    account.refresh_from_db()
    assert account.is_active is True


@pytest.fixture
def deleted_student(as_, users, make_student, it_program):
    """A student of IT, deleted with everything by the system admin."""
    student = make_student(it_program, "26-IT-9401", notes="ملاحظة داخلية")
    body = {
        "kind": "student",
        "ids": [str(student.public_id)],
        "confirm": "26-IT-9401",
        "password": PASSWORD,
    }
    done = as_(users[R.SYSTEM_ADMIN]).post("/api/v1/deletions", body, format="json")
    assert done.status_code == 200, done.data


@pytest.mark.parametrize(
    "role",
    [
        R.DEPARTMENT_MANAGER,
        R.DEPARTMENT_SUPERVISOR,
        R.PROGRAM_MANAGER,
        R.PROGRAM_SUPERVISOR,
        R.HEAD_REGISTRAR,
        R.ACADEMIC_AFFAIRS,
    ],
)
def test_the_copy_of_a_deleted_student_is_the_administrations(role, as_, users, deleted_student):
    query = {"action": "students.delete_all"}
    assert _rows(as_(users[role]).get(AUDIT, query)) == []
    kept = _rows(as_(users[R.SYSTEM_ADMIN]).get(AUDIT, query))
    assert kept[0]["old"]["notes"] == "ملاحظة داخلية"


def test_the_log_hides_what_the_students_pages_hide(as_, users, make_student, it_program):
    record = make_student(
        it_program, "26-IT-0001", nationality="سودانية", national_id_hash="deadbeef", notes="سر"
    )
    head = as_(users[R.DEPARTMENT_MANAGER])
    url = f"/api/v1/students/{record.public_id}"
    assert head.patch(url, {"full_name_en": "Sara"}, format="json").status_code == 200
    query = {"action": "students.update"}
    hidden = {"national_id_hash", "nationality", "notes"}
    for role in (R.DEPARTMENT_MANAGER, R.PROGRAM_MANAGER, R.HEAD_REGISTRAR, R.SYSTEM_SUPERVISOR):
        entry = _rows(as_(users[role]).get(AUDIT, query))[0]
        assert entry["new"]["full_name_en"] == "Sara"
        assert not hidden & (set(entry["new"]) | set(entry["old"]))
    entry = _rows(as_(users[R.SYSTEM_ADMIN]).get(AUDIT, query))[0]
    assert entry["new"]["national_id_hash"] == "deadbeef"


@pytest.fixture
def intake(term, it_program, make_user):
    now = timezone.now()
    cycle = AdmissionCycle.objects.create(
        academic_year=term.academic_year,
        name="خريف",
        opens_at=now - timedelta(days=1),
        closes_at=now + timedelta(days=9),
    )
    ApplicationFormTemplate.objects.create(
        name="default",
        status="published",
        schema={"steps": []},
        created_by=make_user(R.HEAD_REGISTRAR),
    )
    return ProgramIntake.objects.create(cycle=cycle, program=it_program)


def _application(intake, email="ap@example.test", **fields):
    return Application.objects.create(
        reference_no="APP-2026-90001",
        contact=Contact.objects.create(email=email, name="متقدم"),
        intake=intake,
        form_template=ApplicationFormTemplate.objects.get(),
        full_name="هدى المتقدمة",
        email=email,
        submitted_at=timezone.now(),
        **{"status": "under_review", **fields},
    )


def _application_done(intake, registrar):
    return Application.objects.create(
        reference_no="APP-2026-90002",
        contact=Contact.objects.create(email="done@example.test", name="م"),
        intake=intake,
        form_template=ApplicationFormTemplate.objects.get(),
        full_name="م",
        status="rejected",
        assigned_registrar=registrar,
    )


def _visitor(capture, email, name=""):
    client = APIClient()
    with capture(execute=True):
        assert client.post("/api/public/visitor/otp", {"email": email}).status_code == 200
    body = {"email": email, "code": last_code(), "name": name}
    verified = client.post("/api/public/visitor/verify", body)
    assert verified.status_code == 200, verified.data
    client.credentials(HTTP_AUTHORIZATION=f"Visitor {verified.data['token']}")
    return client


def _told():
    return set(NotificationRecipient.objects.values_list("user_id", flat=True))


def test_a_revoked_registrar_gives_up_the_application_and_its_notices(
    as_, make_user, it_dept, intake, django_capture_on_commit_callbacks
):
    cap = django_capture_on_commit_callbacks
    gone, stays = (make_user(R.REGISTRAR, department=it_dept) for _ in range(2))
    app = _application(intake, assigned_registrar=gone)
    done = _application_done(intake, gone)
    held = Inquiry.objects.create(
        reference_no="INQ-26-000001",
        contact=app.contact,
        type="admission",
        department=it_dept,
        subject="س",
        message="م",
        assigned_to=gone,
    )
    assignment = gone.role_assignments.get()
    admin = as_(make_user(R.SYSTEM_ADMIN))
    assert admin.delete(f"/api/v1/role-assignments/{assignment.pk}").status_code == 204
    for row in (app, done, held):
        row.refresh_from_db()
    assert app.assigned_registrar_id is None and held.assigned_to_id is None
    assert done.assigned_registrar_id == gone.pk  # who decided it stays on record
    assert AuditLog.objects.filter(action="admissions.assign").exists()
    NotificationRecipient.objects.all().delete()
    applicant = _visitor(cap, "ap@example.test")
    url = f"/api/visitor/applications/{app.public_id}/messages"
    with cap(execute=True):
        assert applicant.post(url, {"body": "هل وصل؟"}).status_code == 201
    assert _told() == {stays.pk}


def test_a_pending_account_is_switched_on_by_its_approval_alone(
    as_, users, make_student, it_program
):
    account = User.objects.create_user(
        email="pending@x.test", password=PASSWORD, full_name_ar="م", is_active=False
    )
    record = make_student(it_program, "26-IT-0002", user=account)
    request = RegistrationRequest.objects.create(
        student_record=record, email=account.email, status="pending_approval"
    )
    admin = as_(users[R.SYSTEM_ADMIN])
    url = f"/api/v1/users/{account.public_id}/set-active"
    refused = admin.post(url, {"is_active": True}, format="json")
    assert refused.status_code == 409 and refused.data["code"] == "awaits_approval"
    head = as_(users[R.DEPARTMENT_MANAGER])
    decide = f"/api/v1/registration-requests/{request.public_id}/decide"
    assert head.post(decide, {"approve": True}, format="json").status_code == 200
    account.refresh_from_db()
    assert account.is_active and account.role_assignments.get().role == R.STUDENT
    # Decided: the admin disables and enables it as any other.
    for active in (False, True):
        assert admin.post(url, {"is_active": active}, format="json").status_code == 200


def _announce(author, scope, scope_id=None, audience="students", title="خبر", **extra):
    return Announcement.objects.create(
        scope=scope,
        scope_id=scope_id,
        audience=audience,
        title=title,
        body="نص",
        created_by=author,
        **{"status": "published", "publish_at": timezone.now(), **extra},
    )


@pytest.fixture
def make_department_program(it_dept):
    return it_dept.programs.create(code="DIT", name_ar="دبلوم", levels_count=2, duration_terms=4)


def test_a_student_sees_the_teachers_name_not_their_email(as_, classroom):
    course = as_(classroom.student).get("/api/v1/me/courses").data[0]
    assert course["instructors"]
    assert classroom.teacher.email not in str(course)


def test_a_student_no_longer_studying_lists_no_course(as_, classroom):
    assert len(as_(classroom.student).get("/api/v1/me/courses").data) == 1
    for state in ("suspended", "withdrawn", "graduated"):
        type(classroom.record).objects.filter(pk=classroom.record.pk).update(status=state)
        assert as_(classroom.student).get("/api/v1/me/courses").data == []


def test_whoever_manages_an_announcement_finds_it(as_, users, classroom, ba_offering):
    ours = _announce(classroom.ta, "offering", classroom.offering.pk)
    draft = _announce(classroom.ta, "offering", classroom.offering.pk, status="draft")
    theirs = _announce(users[R.SYSTEM_ADMIN], "offering", ba_offering.pk)
    managers = (
        users[R.SYSTEM_ADMIN],
        users[R.SYSTEM_SUPERVISOR],
        users[R.DEPARTMENT_MANAGER],
        users[R.PROGRAM_MANAGER],
        classroom.teacher,
    )
    for user in managers:
        client = as_(user)
        assert client.get(f"{ANN}/{ours.public_id}").status_code == 200, user
        assert client.get(f"{ANN}/{draft.public_id}").status_code == 404, user
    for user in managers[2:]:
        assert as_(user).get(f"{ANN}/{theirs.public_id}").status_code == 404
    for role in (R.HR, R.REGISTRAR, R.SITE_MANAGER):
        assert as_(users[role]).get(f"{ANN}/{ours.public_id}").status_code == 404
    # The course's teacher corrects their TA's words; taking them down for good is not theirs
    # alone (202: a request).
    url, edit = f"{ANN}/{ours.public_id}", {"title": "خبر مصحّح"}
    assert as_(classroom.teacher).patch(url, edit, format="json").status_code == 200
    assert as_(users[R.DEPARTMENT_MANAGER]).delete(url).status_code == 202


def test_a_suspended_student_is_not_among_the_students(as_, users, classroom):
    _announce(users[R.SYSTEM_ADMIN], "college")
    _announce(users[R.SYSTEM_ADMIN], "offering", classroom.offering.pk)
    assert len(_rows(as_(classroom.student).get(ANN))) == 2
    type(classroom.record).objects.filter(pk=classroom.record.pk).update(status="suspended")
    assert _rows(as_(classroom.student).get(ANN)) == []


@pytest.mark.parametrize("bad", ["javascript:alert(1)", "//evil.example", "/\\evil.example"])
def test_a_redirect_stays_on_the_site_or_on_https(bad, as_, api, users):
    manager = as_(users[R.SITE_MANAGER])
    body = {"from_path": "/old", "to_path": bad}
    assert manager.post("/api/v1/content/redirects", body, format="json").status_code == 400
    Redirect.objects.create(from_path="/before", to_path=bad)
    assert api().get("/api/public/redirects", {"path": "/before"}).status_code == 404
    Redirect.objects.create(from_path="/good", to_path="/ar/news")
    assert api().get("/api/public/redirects", {"path": "/good"}).data["to_path"] == "/ar/news"


def test_a_picture_in_use_is_not_deleted(as_, users):
    author = users[R.SITE_MANAGER]
    sent = as_(author).post("/api/v1/content/media", {"file": _png()}, format="multipart")
    asset = MediaAsset.objects.get(public_id=sent.data["public_id"])
    url = f"/api/v1/content/media/{asset.public_id}"
    site = SiteSettings.load()
    site.hero_image = asset
    site.save()
    assert as_(author).delete(url).status_code == 409
    site.hero_image = None
    site.save()
    news = News.objects.create(title="خبر", slug="n", author=author, cover=asset)
    refused = as_(author).delete(url)
    assert refused.status_code == 409 and "خبر" in str(refused.data)
    news.delete()
    page = Page.objects.create(
        title_ar="عن الكلية",
        slug="about-us",
        author=author,
        blocks=[{"type": "image", "url": sent.data["url"]}],
    )
    refused = as_(author).delete(url)
    assert refused.status_code == 409 and "عن الكلية" in str(refused.data)
    page.delete()
    assert as_(author).delete(url).status_code == 204


def _result(classroom, **extra):
    batch = ResultImportBatch.objects.create(term=classroom.offering.term, status="published")
    return AcademicResult.objects.create(
        import_batch=batch,
        student_record=classroom.record,
        offering=classroom.offering,
        term=classroom.offering.term,
        score=80,
        letter="B",
        status="pass",
        **{"is_published": True, "published_at": timezone.now(), **extra},
    )


def test_a_moved_student_does_not_escape_the_hide(as_, classroom, make_department_program):
    _result(classroom)
    TermResultRelease.objects.create(
        term=classroom.offering.term, program=classroom.record.program, is_visible=False
    )
    type(classroom.record).objects.filter(pk=classroom.record.pk).update(
        program=make_department_program
    )
    assert as_(classroom.student).get("/api/v1/me/results").data["terms"] == []


def test_one_college_wide_release_per_term(as_, users, term, it_program):
    officer, url = as_(users[R.RESULTS_OFFICER]), "/api/v1/results/term-releases"
    body = {"term": term.pk, "is_visible": False}
    first = officer.post(url, body, format="json")
    assert first.status_code == 201, first.data
    assert officer.post(url, body, format="json").status_code == 400
    own = officer.put(f"{url}/{first.data['id']}", {**body, "is_visible": True}, format="json")
    assert own.status_code == 200
    assert officer.post(url, {**body, "program": it_program.pk}, format="json").status_code == 201


def test_correcting_a_hidden_result_tells_the_student_nothing(
    as_, users, classroom, django_capture_on_commit_callbacks
):
    result = _result(classroom)
    TermResultRelease.objects.create(term=classroom.offering.term, is_visible=False)
    asked = as_(users[R.RESULTS_OFFICER]).post(
        f"/api/v1/results/{result.pk}/corrections",
        {"score": "85", "reason": "خطأ جمع"},
        format="json",
    )
    assert asked.status_code == 201, asked.data
    with django_capture_on_commit_callbacks(execute=True):
        done = as_(users[R.ACADEMIC_AFFAIRS]).post(
            f"/api/v1/result-corrections/{asked.data['public_id']}/decide",
            {"approve": True},
            format="json",
        )
    assert done.status_code == 200, done.data
    assert not NotificationRecipient.objects.filter(user=classroom.student).exists()
