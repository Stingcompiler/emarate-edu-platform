"""Student self-registration: record match → OTP → password → (approval)."""

import pytest
from django.core import mail
from django.db import IntegrityError
from django.db.models.query import QuerySet

from accounts.models import RegistrationRequest, User
from accounts.rbac import Role
from conftest import PASSWORD, last_code
from organization.models import SystemSettings

START = "/api/public/registration/start"
VERIFY = "/api/public/registration/verify"
COMPLETE = "/api/public/registration/complete"
LOGIN = "/api/v1/auth/login"


@pytest.fixture(autouse=True)
def _no_semester_asked(db):
    """These tests are about identity and accounts; the semester a student picks while
    registering has its own module (test_registration_semester)."""
    config = SystemSettings.load()
    config.registration_requires_semester = False
    config.save()


@pytest.fixture
def student(make_student, it_program):
    return make_student(it_program, "26-IT-0001", name="أحمد محمد علي", email="ahmed@college.test")


def _start(api, capture, number, name, email, program="BIT"):
    with capture(execute=True):
        response = api().post(
            START,
            {"university_number": number, "full_name": name, "program": program, "email": email},
        )
    assert response.status_code == 200
    return response.data["request_id"]


def _register(api, capture, email, name="احمد محمد علي"):
    request_id = _start(api, capture, "26-IT-0001", name, email)
    assert api().post(VERIFY, {"request_id": request_id, "code": last_code()}).status_code == 200
    with capture(execute=True):
        response = api().post(COMPLETE, {"request_id": request_id, "password": PASSWORD})
    assert response.status_code == 201, response.data
    return str(request_id), response.data["status"]


def test_a_wrong_detail_is_named_at_once_and_gets_no_email(
    api, django_capture_on_commit_callbacks, student
):
    """Owner, 2026-12-06: one answer for every case left a student waiting for a code that was
    never sent. Each wrong detail is named on its own field; only a match gets the email."""

    def start(number, name, email, program="BIT"):
        body = {"university_number": number, "full_name": name, "program": program}
        return api().post(START, {**body, "email": email})

    with django_capture_on_commit_callbacks(execute=True):
        real = start("26-IT-0001", "أحمد محمد علي", "a@x.test")
        fake = start("99-XX-0000", "لا أحد", "b@x.test")
        wrong_name = start("26-IT-0001", "سارة عمر", "c@x.test")
        # The programme is checked too (owner, 2026-11-07).
        wrong_program = start("26-IT-0001", "أحمد محمد علي", "d@x.test", program="BBA")
    assert real.status_code == 200
    for response, code, field in [
        (fake, "unknown_number", "university_number"),
        (wrong_name, "name_mismatch", "full_name"),
        (wrong_program, "program_mismatch", "program"),
    ]:
        assert response.status_code == 400, response.data
        assert response.data["code"] == code
        assert list(response.data["errors"]) == [field]
    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == ["a@x.test"]
    # Nothing is kept for details that named no record.
    assert RegistrationRequest.objects.count() == 1


@pytest.mark.parametrize(
    "typed",
    [
        "عبد الله محمد علي حمدنا الله",  # the lists write «عبدالله», «محمدعلي», «حمدناالله»
        "عبدالله محمدعلي حمدناالله",
        "عبدالله  محمد على حمدنا اللة",
    ],
)
def test_the_name_matches_however_its_words_are_spaced(
    api, django_capture_on_commit_callbacks, make_student, it_program, typed
):
    make_student(it_program, "32220219", name="عبدالله محمدعلي حمدناالله")
    _start(api, django_capture_on_commit_callbacks, "32220219", typed, "a@x.test")
    assert mail.outbox[-1].to == ["a@x.test"]


@pytest.mark.parametrize(
    "typed",
    [
        "٣٢٢٢٠٢١٩",  # a phone's Arabic keyboard
        "۳۲۲۲۰۲۱۹",  # a Persian one
        " 3222 0219 ",
        "\u206632220219\u2069",  # copied out of a PDF, with its direction marks
        "\u200f32220219",
    ],
)
def test_the_number_matches_however_it_is_typed(
    api, django_capture_on_commit_callbacks, make_student, it_program, typed
):
    """Production, 2026-12-08: every student who tried to register from a phone heard «رقم
    النظام ليس في سجلات الكلية»; the stored numbers are eight Western digits."""
    make_student(it_program, "32220219", name="عبدالله محمد علي")
    _start(api, django_capture_on_commit_callbacks, typed, "عبدالله محمد علي", "a@x.test")
    assert mail.outbox[-1].to == ["a@x.test"]


def test_a_student_signs_in_with_the_number_in_arabic_digits(
    api, django_capture_on_commit_callbacks, make_student, it_program
):
    make_student(it_program, "32220219", name="منى حسن", email="mona@college.test")
    capture = django_capture_on_commit_callbacks
    request_id = _start(api, capture, "32220219", "منى حسن", "mona@college.test")
    assert api().post(VERIFY, {"request_id": request_id, "code": last_code()}).status_code == 200
    with capture(execute=True):
        done = api().post(COMPLETE, {"request_id": request_id, "password": PASSWORD})
    assert done.status_code == 201 and done.data["status"] == "active", done.data
    response = api().post(LOGIN, {"identifier": " ٣٢٢٢٠٢١٩ ", "password": PASSWORD})
    assert response.status_code == 200, response.data
    assert response.data["student"]["university_number"] == "32220219"


@pytest.mark.parametrize("status", ["suspended", "graduated", "withdrawn"])
def test_a_record_off_the_rolls_is_told_to_ask_the_department(
    api, django_capture_on_commit_callbacks, student, status
):
    from students.models import StudentRecord

    StudentRecord.objects.filter(pk=student.pk).update(status=status)
    with django_capture_on_commit_callbacks(execute=True):
        body = {"university_number": "26-IT-0001", "full_name": "أحمد محمد علي", "program": "BIT"}
        response = api().post(START, {**body, "email": "a@x.test"})
    assert response.status_code == 400 and response.data["code"] == "record_closed"
    assert mail.outbox == []


def test_the_programme_is_required(api, student):
    body = {"university_number": "26-IT-0001", "full_name": "أحمد محمد علي", "email": "a@x.test"}
    response = api().post(START, body)
    assert response.status_code == 400
    assert "program" in str(response.data)


def test_the_name_may_be_typed_as_in_the_record_in_english(
    api, django_capture_on_commit_callbacks, student
):
    student.full_name_en = "Ahmed Mohamed Ali"
    student.save()
    _start(api, django_capture_on_commit_callbacks, "26-IT-0001", "ahmed  mohamed ali", "a@x.test")
    assert mail.outbox[-1].to == ["a@x.test"]


def test_an_account_with_another_email_alerts_the_official_address(
    api, django_capture_on_commit_callbacks, student
):
    _register(api, django_capture_on_commit_callbacks, "someone@gmail.test")
    alert = next(m for m in mail.outbox if m.to == ["ahmed@college.test"])
    assert "so***@gmail.test" in alert.body and "someone@" not in alert.body
    assert "/register" in alert.body


def test_the_official_address_is_not_alerted_when_it_registers(
    api, django_capture_on_commit_callbacks, student
):
    _register(api, django_capture_on_commit_callbacks, "ahmed@college.test")
    assert all("أُنشئ حساب" not in m.subject for m in mail.outbox)


def test_a_request_with_no_record_can_never_be_verified(api, db):
    """None is made any more, but one left from before, or made by hand, proves nothing."""
    request = RegistrationRequest.objects.create(student_record=None, email="b@x.test")
    response = api().post(VERIFY, {"request_id": request.public_id, "code": "123456"})
    assert response.status_code == 400


def test_official_email_activates_immediately(api, django_capture_on_commit_callbacks, student):
    _, status = _register(api, django_capture_on_commit_callbacks, "Ahmed@College.test")
    assert status == "active"
    user = User.objects.get(email="ahmed@college.test")
    assert user.is_active
    assert user.role_assignments.filter(role=Role.STUDENT).exists()
    student.refresh_from_db()
    assert student.user == user
    # Signs in with the university number too.
    response = api().post(LOGIN, {"identifier": "26-it-0001", "password": PASSWORD})
    assert response.status_code == 200
    assert response.data["student"]["university_number"] == "26-IT-0001"


def test_other_email_waits_for_the_department(
    api, django_capture_on_commit_callbacks, student, make_user, it_dept, ba_dept
):
    request_id, status = _register(api, django_capture_on_commit_callbacks, "me@gmail.test")
    assert status == "pending_approval"
    pending = api().post(LOGIN, {"identifier": "me@gmail.test", "password": PASSWORD})
    assert pending.status_code == 403
    assert pending.data["code"] == "pending_approval"

    other_manager = make_user(Role.DEPARTMENT_MANAGER, department=ba_dept)
    url = f"/api/v1/registration-requests/{request_id}"
    assert api(other_manager).get(url).status_code == 404

    manager = make_user(Role.DEPARTMENT_MANAGER, department=it_dept)
    listing = api(manager).get("/api/v1/registration-requests")
    assert [r["public_id"] for r in listing.data["results"]] == [request_id]
    with django_capture_on_commit_callbacks(execute=True):
        decided = api(manager).post(f"{url}/decide", {"approve": True})
    assert decided.status_code == 200
    assert "اعتُمد" in mail.outbox[-1].body
    assert (
        api().post(LOGIN, {"identifier": "me@gmail.test", "password": PASSWORD}).status_code == 200
    )

    again = api(manager).post(f"{url}/decide", {"approve": True})
    assert again.status_code == 409


def test_rejection_frees_the_record(api, django_capture_on_commit_callbacks, student, make_user):
    request_id, _ = _register(api, django_capture_on_commit_callbacks, "me@gmail.test")
    head = make_user(Role.HEAD_REGISTRAR)
    response = api(head).post(
        f"/api/v1/registration-requests/{request_id}/decide",
        {"approve": False, "reason": "الاسم لا يطابق"},
    )
    assert response.status_code == 200
    assert not User.objects.filter(email="me@gmail.test").exists()
    student.refresh_from_db()
    assert student.user is None
    # The student can register again.
    _, status = _register(api, django_capture_on_commit_callbacks, "ahmed@college.test")
    assert status == "active"


def test_approval_switch_off_activates_everyone(api, django_capture_on_commit_callbacks, student):
    config = SystemSettings.load()
    config.student_registration_requires_approval = False
    config.save()
    _, status = _register(api, django_capture_on_commit_callbacks, "me@gmail.test")
    assert status == "active"


def test_wrong_codes_lock_the_request(api, django_capture_on_commit_callbacks, student):
    request_id = _start(
        api, django_capture_on_commit_callbacks, "26-IT-0001", "أحمد محمد علي", "a@x.test"
    )
    real = last_code()
    wrong = "000000" if real != "000000" else "111111"
    statuses = [
        api().post(VERIFY, {"request_id": request_id, "code": wrong}).status_code
        for _ in range(SystemSettings.load().otp_max_attempts)
    ]
    assert statuses[:-1] == [400] * (len(statuses) - 1)
    assert statuses[-1] == 429
    assert api().post(VERIFY, {"request_id": request_id, "code": real}).status_code == 429


def test_cannot_complete_before_verifying(api, django_capture_on_commit_callbacks, student):
    request_id = _start(
        api, django_capture_on_commit_callbacks, "26-IT-0001", "أحمد محمد علي", "a@x.test"
    )
    response = api().post(COMPLETE, {"request_id": request_id, "password": PASSWORD})
    assert response.status_code == 400
    assert RegistrationRequest.objects.get(public_id=request_id).status == "otp_pending"


def test_registered_student_cannot_register_twice(api, django_capture_on_commit_callbacks, student):
    _register(api, django_capture_on_commit_callbacks, "ahmed@college.test")
    mail.outbox.clear()
    body = {"university_number": "26-IT-0001", "full_name": "أحمد محمد علي", "program": "BIT"}
    response = api().post(START, {**body, "email": "new@x.test"})
    assert response.status_code == 409
    assert response.data["code"] == "already_registered"
    assert mail.outbox == []


def test_unrelated_integrity_failure_is_not_reported_as_an_existing_account(
    api, django_capture_on_commit_callbacks, student, monkeypatch
):
    request_id = _start(
        api, django_capture_on_commit_callbacks, "26-IT-0001", "أحمد محمد علي", "a@x.test"
    )
    assert api().post(VERIFY, {"request_id": request_id, "code": last_code()}).status_code == 200
    other = User.objects.create_user(email="other@x.test", password=PASSWORD)
    create_user = User.objects.create_user

    def conflicting_public_id(**kwargs):
        return create_user(public_id=other.public_id, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(User.objects, "create_user", conflicting_public_id)
        with pytest.raises(IntegrityError):
            api().post(COMPLETE, {"request_id": request_id, "password": PASSWORD})

    student.refresh_from_db()
    assert student.user_id is None
    assert not User.objects.filter(email="a@x.test").exists()
    assert RegistrationRequest.objects.get(public_id=request_id).status == "verified"
    # A failed insert leaves the verified request usable after the underlying issue is fixed.
    with django_capture_on_commit_callbacks(execute=True):
        response = api().post(COMPLETE, {"request_id": request_id, "password": PASSWORD})
    assert response.status_code == 201


def test_email_insert_race_still_reports_email_taken(
    api, django_capture_on_commit_callbacks, student, monkeypatch
):
    request_id = _start(
        api, django_capture_on_commit_callbacks, "26-IT-0001", "أحمد محمد علي", "a@x.test"
    )
    assert api().post(VERIFY, {"request_id": request_id, "code": last_code()}).status_code == 200
    other = User.objects.create_user(email="a@x.test", password=PASSWORD)
    original_first = QuerySet.first

    def before_concurrent_insert(queryset):
        # Model the email lookup just before another transaction creates that account.
        return None if queryset.model is User else original_first(queryset)

    with monkeypatch.context() as patch:
        patch.setattr(QuerySet, "first", before_concurrent_insert)
        response = api().post(COMPLETE, {"request_id": request_id, "password": PASSWORD})

    assert response.status_code == 409
    assert response.data["code"] == "email_taken"
    student.refresh_from_db()
    assert student.user_id is None
    assert User.objects.get(email="a@x.test").pk == other.pk
    assert RegistrationRequest.objects.get(public_id=request_id).status == "verified"


REPORT = "/api/public/registration/report"
REPORTS = "/api/v1/identity-reports"
DETAILS = {"university_number": "26-IT-0001", "full_name": "أحمد محمد علي", "program": "BIT"}


def test_a_stolen_record_is_reported_and_freed(
    api, django_capture_on_commit_callbacks, student, make_user, it_dept, ba_dept
):
    """Owner, 2026-11-07: a classmate registers on someone else's record; its student reports
    it and the department disables that account, so the student can register."""
    config = SystemSettings.load()
    config.student_registration_requires_approval = False
    config.save()
    _register(api, django_capture_on_commit_callbacks, "classmate@gmail.test")
    impostor = User.objects.get(email="classmate@gmail.test")
    assert impostor.is_active
    manager = make_user(Role.DEPARTMENT_MANAGER, department=it_dept)

    with django_capture_on_commit_callbacks(execute=True):
        sent = api().post(REPORT, {**DETAILS, "email": "ahmed@me.test", "note": "ليس حسابي"})
        api().post(REPORT, {**DETAILS, "email": "ahmed@me.test"})  # sent twice
    assert sent.status_code == 201
    listing = api(manager).get(REPORTS, {"status": "open"})
    assert listing.data["count"] == 1
    row = listing.data["results"][0]
    assert row["account_email"] == "classmate@gmail.test"
    assert row["contact_email"] == "ahmed@me.test" and row["note"] == "ليس حسابي"
    notified = api(manager).get("/api/v1/notifications").data["results"]
    assert notified[0]["title"] == "بلاغ انتحال على حساب طالب"

    url = f"{REPORTS}/{row['public_id']}"
    other_manager = make_user(Role.DEPARTMENT_MANAGER, department=ba_dept)
    assert api(other_manager).get(url).status_code == 404
    assert api(other_manager).post(f"{url}/decide", {"uphold": True}).status_code == 404

    with django_capture_on_commit_callbacks(execute=True):
        decided = api(manager).post(f"{url}/decide", {"uphold": True})
    assert decided.status_code == 200 and decided.data["status"] == "upheld"
    assert mail.outbox[-1].to == ["ahmed@me.test"] and "/register" in mail.outbox[-1].body
    impostor.refresh_from_db()
    student.refresh_from_db()
    assert not impostor.is_active and student.user is None
    assert not impostor.role_assignments.filter(role=Role.STUDENT).exists()
    assert (
        api().post(LOGIN, {"identifier": "classmate@gmail.test", "password": PASSWORD}).status_code
        != 200
    )
    assert api(manager).post(f"{url}/decide", {"uphold": True}).status_code == 409

    _, status = _register(api, django_capture_on_commit_callbacks, "ahmed@college.test")
    assert status == "active"


def test_a_report_is_dismissed_with_a_reason(
    api, django_capture_on_commit_callbacks, student, make_user
):
    _register(api, django_capture_on_commit_callbacks, "me@gmail.test")
    head = make_user(Role.HEAD_REGISTRAR)
    api().post(REPORT, {**DETAILS, "email": "other@x.test"})
    url = f"{REPORTS}/{api(head).get(REPORTS).data['results'][0]['public_id']}"
    assert api(head).post(f"{url}/decide", {"uphold": False}).status_code == 400
    with django_capture_on_commit_callbacks(execute=True):
        decided = api(head).post(f"{url}/decide", {"uphold": False, "reason": "تحققنا منه حضوريًا"})
    assert decided.data["status"] == "dismissed"
    assert "تحققنا منه حضوريًا" in mail.outbox[-1].body
    student.refresh_from_db()
    assert student.user.email == "me@gmail.test"


def test_a_report_needs_details_of_an_existing_account(api, student):
    response = api().post(REPORT, {**DETAILS, "email": "a@x.test"})
    assert response.status_code == 400
    wrong = api().post(REPORT, {**DETAILS, "program": "BBA", "email": "a@x.test"})
    assert wrong.status_code == 400


def test_students_and_teachers_cannot_read_reports(api, make_user):
    for role in (Role.STUDENT, Role.TEACHER):
        assert api(make_user(role)).get(REPORTS).status_code == 403


def test_a_stale_rejection_cannot_delete_an_approved_account(make_user, make_student, it_program):
    """Review 2026-10-08 R02: a rejection decided on a page read before the approval gets 409;
    the approved account stays."""
    from accounts import services
    from audit.services import RequestMeta
    from core.errors import Conflict

    manager = make_user(Role.HEAD_REGISTRAR)
    pending = make_user(is_active=False)
    record_ = make_student(it_program, "R02-0001", user=pending)
    request = RegistrationRequest.objects.create(
        student_record=record_, email=pending.email, status="pending_approval"
    )
    stale = RegistrationRequest.objects.select_related("student_record__user").get(pk=request.pk)
    services.decide_registration(RequestMeta(actor=manager), request, True)
    with pytest.raises(Conflict):
        services.decide_registration(RequestMeta(actor=manager), stale, False, "رفض متأخر")
    pending.refresh_from_db()
    record_.refresh_from_db()
    assert pending.is_active and record_.user_id == pending.pk
    assert RegistrationRequest.objects.get(pk=request.pk).status == "approved"


# ─── Review 2026-11-08 ────────────────────────────────────────────────────


def test_a_paused_programmes_students_still_register(
    api, django_capture_on_commit_callbacks, student, it_program, make_user, it_dept
):
    from organization.models import Program

    it_program.is_active = False
    it_program.save()
    empty = Program.objects.create(
        department=it_dept,
        code="OLD",
        name_ar="برنامج متوقف بلا طلاب",
        degree=Program.Degree.DIPLOMA,
        levels_count=2,
        duration_terms=4,
        is_active=False,
    )
    codes = [p["code"] for p in api().get("/api/public/registration/programs").data]
    assert "BIT" in codes and empty.code not in codes
    _, status = _register(api, django_capture_on_commit_callbacks, "ahmed@college.test")
    assert status == "active"


def test_an_own_pending_account_is_named_as_waiting(
    api, django_capture_on_commit_callbacks, student
):
    _register(api, django_capture_on_commit_callbacks, "me@gmail.test")
    response = api().post(START, {**DETAILS, "email": "me@gmail.test"})
    assert response.status_code == 409 and response.data["code"] == "pending_approval"


def test_upholding_closes_the_impostors_pending_registration(
    api, django_capture_on_commit_callbacks, student, make_user, it_dept
):
    impostor_request, status = _register(
        api, django_capture_on_commit_callbacks, "classmate@gmail.test"
    )
    assert status == "pending_approval"
    manager = make_user(Role.DEPARTMENT_MANAGER, department=it_dept)
    api().post(REPORT, {**DETAILS, "email": "real@me.test"})
    report = api(manager).get(REPORTS).data["results"][0]["public_id"]
    assert api(manager).post(f"{REPORTS}/{report}/decide", {"uphold": True}).status_code == 200

    stale = RegistrationRequest.objects.get(public_id=impostor_request)
    assert stale.status == "rejected"
    pending = api(manager).get("/api/v1/registration-requests", {"status": "pending_approval"})
    assert pending.data["count"] == 0

    # The real student registers; an old card approved now would not activate their account.
    _register(api, django_capture_on_commit_callbacks, "real@me.test")
    stale.status = "pending_approval"
    stale.save()
    url = f"/api/v1/registration-requests/{impostor_request}/decide"
    assert api(manager).post(url, {"approve": True}).status_code == 409
    assert not User.objects.get(email="real@me.test").is_active


def test_every_reporter_hears_the_decision(
    api, django_capture_on_commit_callbacks, student, make_user
):
    from audit.models import AuditLog

    _register(api, django_capture_on_commit_callbacks, "classmate@gmail.test")
    head = make_user(Role.HEAD_REGISTRAR)
    api().post(REPORT, {**DETAILS, "email": "one@x.test"})
    api().post(REPORT, {**DETAILS, "email": "two@x.test"})
    first = api(head).get(REPORTS, {"status": "open"}).data["results"][0]["public_id"]
    mail.outbox.clear()
    with django_capture_on_commit_callbacks(execute=True):
        api(head).post(f"{REPORTS}/{first}/decide", {"uphold": True})
    assert sorted(m.to[0] for m in mail.outbox) == ["one@x.test", "two@x.test"]
    assert api(head).get(REPORTS, {"status": "open"}).data["count"] == 0
    assert AuditLog.objects.filter(action="registration.identity_upheld").count() == 2


@pytest.fixture
def masters(make_student, it_dept):
    """A graduate's master's record, added by hand with a new university number."""
    from organization.models import Program

    program = Program.objects.create(
        department=it_dept,
        code="MIT",
        name_ar="ماجستير تقانة المعلومات",
        degree=Program.Degree.MASTER,
        levels_count=2,
        duration_terms=4,
    )
    # The college's file has the student's email: the move needs no approval.
    return make_student(program, "27-IT-M-0001", name="أحمد محمد علي", email="ahmed@college.test")


NEW_PASSWORD = "Masters-pass-2027"


def _on_masters(api, capture, email, password=NEW_PASSWORD):
    request_id = _start(api, capture, "27-IT-M-0001", "أحمد محمد علي", email, program="MIT")
    assert api().post(VERIFY, {"request_id": request_id, "code": last_code()}).status_code == 200
    with capture(execute=True):
        return api().post(COMPLETE, {"request_id": request_id, "password": password})


def test_a_graduates_account_moves_to_the_masters_record(
    api, django_capture_on_commit_callbacks, student, masters
):
    """Owner, 2026-11-08: the master's is a new stage on a new record with a new number; the
    graduate registers on it with their own email and their account moves there, carrying
    nothing over from the bachelor's record, which stays in the archive."""
    from audit.models import AuditLog
    from students.models import StudentRecord

    capture = django_capture_on_commit_callbacks
    _register(api, capture, "ahmed@college.test")
    account = User.objects.get(email="ahmed@college.test")
    student.status = StudentRecord.Status.GRADUATED
    student.save(update_fields=["status"])

    mail.outbox.clear()
    response = _on_masters(api, capture, "Ahmed@College.test")
    assert response.status_code == 201, response.data
    assert response.data["status"] == "moved"
    assert User.objects.filter(email="ahmed@college.test").count() == 1
    masters.refresh_from_db()
    student.refresh_from_db()
    assert masters.user_id == account.pk and student.user_id is None
    assert student.status == StudentRecord.Status.GRADUATED  # the bachelor's record is untouched
    assert student.account_moved_to_id == masters.pk

    # The new number and the new password sign in; the old number no longer does.
    signed = api().post(LOGIN, {"identifier": "27-IT-M-0001", "password": NEW_PASSWORD})
    assert signed.status_code == 200
    assert signed.data["student"]["university_number"] == "27-IT-M-0001"
    assert (
        api().post(LOGIN, {"identifier": "26-IT-0001", "password": NEW_PASSWORD}).status_code != 200
    )
    entry = AuditLog.objects.get(action="registration.account_moved")
    assert entry.old["university_number"] == "26-IT-0001"
    assert entry.new["university_number"] == "27-IT-M-0001"
    assert any("انتقل حسابك" in m.subject for m in mail.outbox)


def test_an_account_moves_only_from_a_finished_stage_of_the_same_student(
    api, django_capture_on_commit_callbacks, student, masters, make_user
):
    from students.models import StudentRecord

    capture = django_capture_on_commit_callbacks
    _register(api, capture, "ahmed@college.test")

    # Still studying the bachelor's: the email is taken, as before.
    refused = _on_masters(api, capture, "ahmed@college.test")
    assert refused.status_code == 409 and refused.data["code"] == "email_taken"

    # Graduated, but the account was disabled by staff: not turned back on by a visitor.
    student.status = StudentRecord.Status.GRADUATED
    student.save(update_fields=["status"])
    User.objects.filter(email="ahmed@college.test").update(is_active=False)
    disabled = _on_masters(api, capture, "ahmed@college.test")
    assert disabled.status_code == 409 and disabled.data["code"] == "account_disabled"
    masters.refresh_from_db()
    assert masters.user_id is None

    # Another person's name on the master's record: never someone else's account.
    User.objects.filter(email="ahmed@college.test").update(is_active=True)
    masters.full_name_ar = "سارة عمر"
    masters.save(update_fields=["full_name_ar"])
    request_id = _start(api, capture, "27-IT-M-0001", "سارة عمر", "ahmed@college.test", "MIT")
    assert api().post(VERIFY, {"request_id": request_id, "code": last_code()}).status_code == 200
    other = api().post(COMPLETE, {"request_id": request_id, "password": NEW_PASSWORD})
    assert other.status_code == 409 and other.data["code"] == "email_taken"

    # A staff account's email is never moved onto a student record.
    make_user(Role.TEACHER, email="teacher@college.test")
    masters.full_name_ar = "أحمد محمد علي"
    masters.save(update_fields=["full_name_ar"])
    staff = _on_masters(api, capture, "teacher@college.test")
    assert staff.status_code == 409 and staff.data["code"] == "email_taken"


def test_the_department_hears_of_a_move_with_no_card(
    api, django_capture_on_commit_callbacks, student, masters, make_user, it_dept
):
    """Review 2026-11-08: a move on the official email needs no approval, but the department
    still hears of it."""
    from notifications.models import Notification
    from students.models import StudentRecord

    manager = make_user(Role.DEPARTMENT_MANAGER, department=it_dept)
    capture = django_capture_on_commit_callbacks
    _register(api, capture, "ahmed@college.test")
    StudentRecord.objects.filter(pk=student.pk).update(status=StudentRecord.Status.GRADUATED)
    assert _on_masters(api, capture, "ahmed@college.test").data["status"] == "moved"
    assert Notification.objects.filter(
        recipients__user=manager, title__contains="انتقل حساب خريج"
    ).exists()


def test_a_move_on_another_email_waits_for_the_department(
    api, django_capture_on_commit_callbacks, student, masters, make_user, it_dept
):
    """Review 2026-11-08: two students may share a name, so a move on an email other than the
    new record's official one waits for approval, like a new account; the account stays where
    it is until then, and a rejection leaves it there."""
    from students.models import StudentRecord

    capture = django_capture_on_commit_callbacks
    StudentRecord.objects.filter(pk=masters.pk).update(email="")  # no official email on file
    _register(api, capture, "ahmed@college.test")  # the bachelor's account (official email)
    account = User.objects.get(email="ahmed@college.test")
    StudentRecord.objects.filter(pk=student.pk).update(status=StudentRecord.Status.GRADUATED)

    pending = _on_masters(api, capture, "ahmed@college.test")
    assert pending.status_code == 201 and pending.data["status"] == "move_pending"
    masters.refresh_from_db()
    student.refresh_from_db()
    assert masters.user_id is None and student.user_id == account.pk
    # The new password works at once (the inbox is proven); the account is still the old one.
    signed = api().post(LOGIN, {"identifier": "ahmed@college.test", "password": NEW_PASSWORD})
    assert signed.status_code == 200
    assert signed.data["student"]["university_number"] == "26-IT-0001"
    # Nobody else registers on the master's record meanwhile.
    taken = api().post(
        START,
        {
            "university_number": "27-IT-M-0001",
            "full_name": "أحمد محمد علي",
            "program": "MIT",
            "email": "else@gmail.test",
        },
    )
    assert taken.status_code == 409 and taken.data["code"] == "pending_approval"

    manager = make_user(Role.DEPARTMENT_MANAGER, department=it_dept)
    cards = api(manager).get("/api/v1/registration-requests").data["results"]
    card = next(c for c in cards if c["university_number"] == "27-IT-M-0001")
    assert card["moves_account"] is True
    url = f"/api/v1/registration-requests/{card['public_id']}/decide"
    with capture(execute=True):
        assert api(manager).post(url, {"approve": True}).status_code == 200
    masters.refresh_from_db()
    student.refresh_from_db()
    assert masters.user_id == account.pk and student.user_id is None
    assert any("انتقل حسابك" in m.subject for m in mail.outbox)


def test_a_rejected_move_leaves_the_account_where_it_was(
    api, django_capture_on_commit_callbacks, student, masters, make_user, it_dept
):
    from students.models import StudentRecord

    capture = django_capture_on_commit_callbacks
    StudentRecord.objects.filter(pk=masters.pk).update(email="")
    _register(api, capture, "ahmed@college.test")
    account = User.objects.get(email="ahmed@college.test")
    StudentRecord.objects.filter(pk=student.pk).update(status=StudentRecord.Status.GRADUATED)
    assert _on_masters(api, capture, "ahmed@college.test").data["status"] == "move_pending"

    manager = make_user(Role.DEPARTMENT_MANAGER, department=it_dept)
    card = next(
        c
        for c in api(manager).get("/api/v1/registration-requests").data["results"]
        if c["moves_account"]
    )
    url = f"/api/v1/registration-requests/{card['public_id']}/decide"
    with capture(execute=True):
        decided = api(manager).post(url, {"approve": False, "reason": "ليس الطالب نفسه"})
    assert decided.status_code == 200, decided.data
    account.refresh_from_db()
    student.refresh_from_db()
    masters.refresh_from_db()
    assert account.is_active and student.user_id == account.pk and masters.user_id is None
    # The student is told the move was refused and that the account is fine — not to register
    # again (review 2026-11-10).
    body = mail.outbox[-1].body
    assert "لم يُعتمد نقل حسابك" in body and "حسابك باقٍ كما هو" in body
    assert "أعد التسجيل" not in body


def test_an_archived_record_is_never_offered_an_account_again(
    api, django_capture_on_commit_callbacks, student, masters
):
    """Review 2026-11-08: the bachelor's record left without an account stays archived even if
    its status is corrected back to active."""
    from students.models import StudentRecord

    capture = django_capture_on_commit_callbacks
    _register(api, capture, "ahmed@college.test")
    StudentRecord.objects.filter(pk=student.pk).update(status=StudentRecord.Status.GRADUATED)
    assert _on_masters(api, capture, "ahmed@college.test").data["status"] == "moved"
    StudentRecord.objects.filter(pk=student.pk).update(status=StudentRecord.Status.ACTIVE)

    mail.outbox.clear()
    with capture(execute=True):
        body = {"university_number": "26-IT-0001", "full_name": "أحمد محمد علي", "program": "BIT"}
        refused = api().post(START, {**body, "email": "thief@gmail.test"})
    assert refused.status_code == 400 and refused.data["code"] == "record_closed"
    assert mail.outbox == []


# --- Review 2026-11-10, axis 1.1 (probes R57–R60, R62 turned into tests) -------------------

REQUESTS = "/api/v1/registration-requests"


def _pending_move(api, capture, student, masters):
    """The bachelor's account, graduated, asks to move to a master's record whose file has no
    official email: the move waits for the department."""
    from students.models import StudentRecord

    StudentRecord.objects.filter(pk=masters.pk).update(email="")
    _register(api, capture, "ahmed@college.test")
    StudentRecord.objects.filter(pk=student.pk).update(status=StudentRecord.Status.GRADUATED)
    assert _on_masters(api, capture, "ahmed@college.test").data["status"] == "move_pending"
    return User.objects.get(email="ahmed@college.test")


def _move_card(api, manager, number="27-IT-M-0001"):
    cards = api(manager).get(REQUESTS).data["results"]
    return next(c for c in cards if c["university_number"] == number and c["moves_account"])


def test_a_request_verified_before_the_move_cannot_finish_over_it(
    api, django_capture_on_commit_callbacks, student, masters
):
    """R57: the start refuses a record with a pending move; a request that was verified before
    the move went pending is refused at the finish, and no second account is made."""
    from students.models import StudentRecord

    capture = django_capture_on_commit_callbacks
    StudentRecord.objects.filter(pk=masters.pk).update(email="")
    early = _start(api, capture, "27-IT-M-0001", "أحمد محمد علي", "other@gmail.test", "MIT")
    assert api().post(VERIFY, {"request_id": early, "code": last_code()}).status_code == 200
    _register(api, capture, "ahmed@college.test")
    StudentRecord.objects.filter(pk=student.pk).update(status=StudentRecord.Status.GRADUATED)
    assert _on_masters(api, capture, "ahmed@college.test").data["status"] == "move_pending"

    late = api().post(COMPLETE, {"request_id": early, "password": NEW_PASSWORD})
    assert late.status_code == 409 and late.data["code"] == "pending_approval"
    masters.refresh_from_db()
    assert masters.user_id is None
    assert not User.objects.filter(email="other@gmail.test").exists()


def test_a_stale_move_card_is_closed_by_rejecting_it(
    api, django_capture_on_commit_callbacks, student, masters, make_user, it_dept
):
    """R58: a card whose record got an account meanwhile cannot be approved, and rejecting it
    closes it — with no email telling a student with a working account that it was refused."""
    capture = django_capture_on_commit_callbacks
    _pending_move(api, capture, student, masters)
    other = make_user(Role.STUDENT, email="other@gmail.test")
    masters.user = other  # e.g. the registrar's correction, or an older request's account
    masters.save(update_fields=["user"])
    manager = make_user(Role.DEPARTMENT_MANAGER, department=it_dept)
    url = f"{REQUESTS}/{_move_card(api, manager)['public_id']}/decide"
    refused = api(manager).post(url, {"approve": True})
    assert refused.status_code == 409 and refused.data["code"] == "stale"
    mail.outbox.clear()
    with capture(execute=True):
        closed = api(manager).post(url, {"approve": False, "reason": "للسجل حساب آخر"})
    assert closed.status_code == 200 and closed.data["status"] == "rejected"
    assert mail.outbox == []
    masters.refresh_from_db()
    student.refresh_from_db()
    assert masters.user == other and student.user.email == "ahmed@college.test"


def test_an_upheld_report_closes_the_accounts_pending_move(
    api, django_capture_on_commit_callbacks, student, masters, make_user, it_dept
):
    """R59: stopping an account after a report closes the move it asked for on another record,
    so that record's real student can register."""
    capture = django_capture_on_commit_callbacks
    _pending_move(api, capture, student, masters)
    manager = make_user(Role.DEPARTMENT_MANAGER, department=it_dept)
    with capture(execute=True):
        assert api().post(REPORT, {**DETAILS, "email": "real@me.test"}).status_code == 201
    report = api(manager).get(REPORTS, {"status": "open"}).data["results"][0]
    with capture(execute=True):
        upheld = api(manager).post(f"{REPORTS}/{report['public_id']}/decide", {"uphold": True})
    assert upheld.status_code == 200
    cards = api(manager).get(REQUESTS, {"status": "pending_approval"}).data["results"]
    assert [c for c in cards if c["moves_account"]] == []
    # The master's record is open again to its student.
    again = _start(api, capture, "27-IT-M-0001", "أحمد محمد علي", "real@me.test", "MIT")
    assert api().post(VERIFY, {"request_id": again, "code": last_code()}).status_code == 200


def test_an_account_asks_for_one_move_at_a_time(
    api, django_capture_on_commit_callbacks, student, masters, make_student, it_dept
):
    """R60: a second pending move of the same account is refused when it is asked for, not
    when its card is approved."""
    from organization.models import Program

    capture = django_capture_on_commit_callbacks
    _pending_move(api, capture, student, masters)
    second = Program.objects.create(
        department=it_dept,
        code="MIS",
        name_ar="ماجستير نظم المعلومات",
        degree=Program.Degree.MASTER,
        levels_count=2,
        duration_terms=4,
    )
    other = make_student(second, "27-IS-M-0001", name="أحمد محمد علي")
    again = _start(api, capture, "27-IS-M-0001", "أحمد محمد علي", "ahmed@college.test", "MIS")
    assert api().post(VERIFY, {"request_id": again, "code": last_code()}).status_code == 200
    refused = api().post(COMPLETE, {"request_id": again, "password": NEW_PASSWORD})
    assert refused.status_code == 409 and refused.data["code"] == "move_pending"
    assert not other.registration_requests.filter(moves_account=True).exists()


def test_an_archived_record_stays_archived_when_the_new_record_is_deleted(
    api, django_capture_on_commit_callbacks, student, masters
):
    """R62: the archive mark is the time of the move, not the pointer to the new record: the
    pointer is cleared when that record is deleted, and the old record still gets no account."""
    from students.models import StudentRecord

    capture = django_capture_on_commit_callbacks
    _register(api, capture, "ahmed@college.test")
    StudentRecord.objects.filter(pk=student.pk).update(status=StudentRecord.Status.GRADUATED)
    assert _on_masters(api, capture, "ahmed@college.test").data["status"] == "moved"
    StudentRecord.objects.filter(pk=masters.pk).update(user=None)
    StudentRecord.objects.filter(pk=masters.pk).delete()
    student.refresh_from_db()
    assert student.account_moved_to_id is None and student.account_moved_at is not None
    StudentRecord.objects.filter(pk=student.pk).update(status=StudentRecord.Status.ACTIVE)
    mail.outbox.clear()
    with capture(execute=True):
        body = {"university_number": "26-IT-0001", "full_name": "أحمد محمد علي", "program": "BIT"}
        refused = api().post(START, {**body, "email": "thief@gmail.test"})
    assert refused.status_code == 400 and refused.data["code"] == "record_closed"
    assert mail.outbox == []


def test_an_approved_move_tells_the_student_about_the_move(
    api, django_capture_on_commit_callbacks, student, masters, make_user, it_dept
):
    """The notice says the move was approved, not «your account was approved»."""
    from notifications.models import Notification

    capture = django_capture_on_commit_callbacks
    account = _pending_move(api, capture, student, masters)
    manager = make_user(Role.DEPARTMENT_MANAGER, department=it_dept)
    url = f"{REQUESTS}/{_move_card(api, manager)['public_id']}/decide"
    with capture(execute=True):
        assert api(manager).post(url, {"approve": True}).status_code == 200
    titles = list(
        Notification.objects.filter(recipients__user=account).values_list("title", flat=True)
    )
    assert "اعتُمد نقل حسابك إلى برنامجك الجديد" in titles and "اعتُمد حسابك" not in titles


def test_a_number_typed_in_lower_case_is_found(api, django_capture_on_commit_callbacks, student):
    """Review 2026-11-10, R79: the student's own details with the number in lower case."""
    mail.outbox.clear()
    request_id = _start(
        api, django_capture_on_commit_callbacks, "26-it-0001", "أحمد محمد علي", "ahmed@me.test"
    )
    assert len(mail.outbox) == 1
    assert api().post(VERIFY, {"request_id": request_id, "code": last_code()}).status_code == 200


def test_the_approvers_hear_of_the_first_report_on_an_account(
    api, django_capture_on_commit_callbacks, student, make_user, it_dept
):
    """R80: later reports on the same account join the list without a notification each."""
    from notifications.models import Notification

    _register(api, django_capture_on_commit_callbacks, "classmate@gmail.test")
    manager = make_user(Role.DEPARTMENT_MANAGER, department=it_dept)
    with django_capture_on_commit_callbacks(execute=True):
        for n in range(5):
            assert api().post(REPORT, {**DETAILS, "email": f"r{n}@x.test"}).status_code == 201
    notified = Notification.objects.filter(
        recipients__user=manager, title="بلاغ انتحال على حساب طالب"
    )
    assert notified.count() == 1
    assert api(manager).get(REPORTS, {"status": "open"}).data["count"] == 5


def test_a_left_behind_student_account_is_taken_back(
    api, django_capture_on_commit_callbacks, student, make_user
):
    """Owner, 2026-12-02: after every step the last one said «the email is used», though no one
    used it — the student's earlier account, whose record had been deleted, still held it. A
    student-only account no record holds is the student's again: new password, this record."""
    from accounts.models import IdentityReport

    old = make_user(Role.STUDENT, email="ahmed@college.test")
    old.full_name_ar = "اسم قديم"
    old.save(update_fields=["full_name_ar"])
    request_id = _start(
        api, django_capture_on_commit_callbacks, "26-IT-0001", "أحمد محمد علي", "ahmed@college.test"
    )
    assert api().post(VERIFY, {"request_id": request_id, "code": last_code()}).status_code == 200
    with django_capture_on_commit_callbacks(execute=True):
        response = api().post(COMPLETE, {"request_id": request_id, "password": PASSWORD})
    assert response.status_code == 201, response.data
    student.refresh_from_db()
    old.refresh_from_db()
    assert student.user_id == old.pk and old.full_name_ar == student.full_name_ar
    assert (
        api().post(LOGIN, {"identifier": "ahmed@college.test", "password": PASSWORD}).status_code
        == 200
    )

    # Not a staff member's account, nor one stopped after an impersonation report.
    staff = make_user(Role.TEACHER, email="t@x.test")
    stopped = make_user(Role.STUDENT, email="s@x.test")
    IdentityReport.objects.create(
        student_record=student,
        account=stopped,
        contact_email="victim@x.test",
        status=IdentityReport.Status.UPHELD,
    )
    student.user = None
    student.save(update_fields=["user"])
    for email in ("t@x.test", "s@x.test"):
        request_id = _start(
            api, django_capture_on_commit_callbacks, "26-IT-0001", "أحمد محمد علي", email
        )
        api().post(VERIFY, {"request_id": request_id, "code": last_code()})
        refused = api().post(COMPLETE, {"request_id": request_id, "password": PASSWORD})
        assert refused.status_code == 409 and refused.data["code"] == "email_taken"
    assert staff.is_active


def test_deleting_a_pending_account_closes_its_card_and_frees_the_record(
    api, django_capture_on_commit_callbacks, student, make_user, it_dept
):
    """Review of the deletions, 2026-12-07: the admin deleted an account that waited for the
    department; its card stayed in the list for good (approving and rejecting both answered
    409), though the student could already register again."""
    capture = django_capture_on_commit_callbacks
    request_id, status = _register(api, capture, "me@gmail.test")
    assert status == "pending_approval"
    admin = make_user(Role.SYSTEM_ADMIN)
    manager = make_user(Role.DEPARTMENT_MANAGER, department=it_dept)
    account = User.objects.get(email="me@gmail.test")

    assert api(admin).delete(f"/api/v1/users/{account.public_id}").status_code == 204

    closed = RegistrationRequest.objects.get(public_id=request_id)
    assert closed.status == "rejected" and closed.decided_by_id == admin.pk
    waiting = api(manager).get("/api/v1/registration-requests", {"status": "pending_approval"})
    assert waiting.data["count"] == 0
    # The record is free: the student registers again, and this time is approved.
    again, status = _register(api, capture, "me@gmail.test")
    assert status == "pending_approval" and again != request_id
    with capture(execute=True):
        decided = api(manager).post(
            f"/api/v1/registration-requests/{again}/decide", {"approve": True}
        )
    assert decided.status_code == 200, decided.data
