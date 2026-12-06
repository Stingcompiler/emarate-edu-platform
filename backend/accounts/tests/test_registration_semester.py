"""The semester of the plan a student picks while registering, at sign-in, or later
(owner, 2026-12-06): level 1 holds semesters 1–2, level 2 holds 3–4 …"""

import pytest
from django.core import mail

from academic.models import Course, CourseOffering, Enrollment
from accounts.models import RegistrationRequest
from accounts.rbac import Role
from audit.models import AuditLog
from conftest import PASSWORD, last_code
from notifications.models import Notification
from organization.models import SystemSettings

START = "/api/public/registration/start"
VERIFY = "/api/public/registration/verify"
COMPLETE = "/api/public/registration/complete"
OPTIONS = "/api/public/registration/options"
MINE = "/api/v1/me/semester"
DETAILS = {"university_number": "26-IT-0001", "full_name": "أحمد محمد علي", "program": "BIT"}


@pytest.fixture
def student(make_student, it_program):
    """As imported: level 1, nobody chose the semester."""
    return make_student(it_program, "26-IT-0001", name="أحمد محمد علي", email="ahmed@college.test")


@pytest.fixture
def second_year(it_dept, it_program, term):
    """A second-level course of the first semester (semester 3 of the plan), open this term."""
    course = Course.objects.create(
        department=it_dept,
        program=it_program,
        code="IT201",
        name_ar="هياكل البيانات",
        default_level=2,
        default_term_order=1,
    )
    return CourseOffering.objects.create(course=course, term=term)


def _settings(**values):
    config = SystemSettings.load()
    for name, value in values.items():
        setattr(config, name, value)
    config.save()


def _start(api, capture, email, **extra):
    with capture(execute=True):
        return api().post(START, {**DETAILS, "email": email, **extra})


def _register(api, capture, email, semester):
    started = _start(api, capture, email, semester=semester)
    assert started.status_code == 200, started.data
    request_id = started.data["request_id"]
    assert api().post(VERIFY, {"request_id": request_id, "code": last_code()}).status_code == 200
    with capture(execute=True):
        done = api().post(COMPLETE, {"request_id": request_id, "password": PASSWORD})
    assert done.status_code == 201, done.data
    return request_id, done.data["status"]


def test_the_page_learns_what_to_ask(api, term):
    assert api().get(OPTIONS).data == {"requires_semester": True}
    _settings(registration_requires_semester=False)
    assert api().get(OPTIONS).data == {"requires_semester": False}
    programs = api().get("/api/public/registration/programs").data
    assert all("levels_count" in p for p in programs)


def test_the_semester_is_required_and_named_on_its_field(
    api, django_capture_on_commit_callbacks, student, term
):
    capture = django_capture_on_commit_callbacks
    for body, code in [
        ({}, "semester_required"),
        ({"semester": 9}, "semester_invalid"),  # four levels: 1–8
    ]:
        refused = _start(api, capture, "a@x.test", **body)
        assert refused.status_code == 400 and refused.data["code"] == code, refused.data
        assert list(refused.data["errors"]) == ["semester"]
    assert mail.outbox == [] and not RegistrationRequest.objects.exists()


def test_the_admin_turns_the_question_off(api, django_capture_on_commit_callbacks, student):
    _settings(registration_requires_semester=False)
    started = _start(api, django_capture_on_commit_callbacks, "a@x.test")
    assert started.status_code == 200
    assert RegistrationRequest.objects.get().plan_semester is None


def test_a_place_the_staff_chose_is_not_asked_for_again(
    api, django_capture_on_commit_callbacks, student, term
):
    from django.utils import timezone

    type(student).objects.filter(pk=student.pk).update(level=3, semester_chosen_at=timezone.now())
    _request, status = _register(api, django_capture_on_commit_callbacks, "ahmed@college.test", 1)
    student.refresh_from_db()
    assert status == "active" and student.level == 3


def test_the_pick_places_the_student_and_the_courses_follow(
    api, django_capture_on_commit_callbacks, student, it_offering, second_year
):
    """Semester 3 = level 2, first semester: enrolled in that level's open courses."""
    _request, status = _register(api, django_capture_on_commit_callbacks, "ahmed@college.test", 3)
    student.refresh_from_db()
    assert status == "active"
    assert (student.level, student.semester) == (2, 1)
    assert student.semester_chosen_at is not None
    rows = Enrollment.objects.filter(student_record=student)
    assert [(r.offering_id, r.status, r.source) for r in rows] == [
        (second_year.pk, "active", "auto")
    ]
    entry = AuditLog.objects.get(action="students.semester_chosen")
    assert entry.new["plan_semester"] == 3 and entry.new["enrolled"] == 1


def test_any_semester_of_the_plan_may_be_picked(
    api, django_capture_on_commit_callbacks, student, it_offering, second_year, term
):
    """Owner, 2026-12-07: the even semesters too while the first term runs. The student is
    placed; no course of the term matches, so none is given until a term teaches it."""
    assert term.order == 1
    _request, status = _register(api, django_capture_on_commit_callbacks, "ahmed@college.test", 4)
    student.refresh_from_db()
    assert status == "active" and (student.level, student.semester) == (2, 2)
    assert not Enrollment.objects.filter(student_record=student, status="active").exists()


def test_a_pending_account_is_placed_only_when_approved(
    api, django_capture_on_commit_callbacks, student, second_year, make_user, it_dept
):
    capture = django_capture_on_commit_callbacks
    request_id, status = _register(api, capture, "me@gmail.test", 3)
    student.refresh_from_db()
    assert status == "pending_approval" and student.level == 1
    manager = make_user(Role.DEPARTMENT_MANAGER, department=it_dept)
    card = api(manager).get("/api/v1/registration-requests").data["results"][0]
    assert card["plan_semester"] == 3
    with capture(execute=True):
        decided = api(manager).post(
            f"/api/v1/registration-requests/{request_id}/decide", {"approve": True}
        )
    assert decided.status_code == 200, decided.data
    student.refresh_from_db()
    assert (student.level, student.semester) == (2, 1)
    assert Enrollment.objects.filter(student_record=student, offering=second_year).exists()


def test_a_rejected_request_changes_nothing(
    api, django_capture_on_commit_callbacks, student, second_year, make_user, it_dept
):
    capture = django_capture_on_commit_callbacks
    request_id, _status = _register(api, capture, "thief@gmail.test", 3)
    manager = make_user(Role.DEPARTMENT_MANAGER, department=it_dept)
    with capture(execute=True):
        api(manager).post(
            f"/api/v1/registration-requests/{request_id}/decide",
            {"approve": False, "reason": "ليس الطالب"},
        )
    student.refresh_from_db()
    assert student.level == 1 and student.semester_chosen_at is None
    assert not Enrollment.objects.exists()


# --- An account from before, and changing later ---------------------------------------------


@pytest.fixture
def account(student, make_user):
    user = make_user(Role.STUDENT)
    student.user = user
    student.save()
    # Read again: the object above keeps the fixture's copy of the record, as no request does.
    return type(user).objects.get(pk=user.pk)


def test_an_account_from_before_is_asked_once(api, account, student, it_offering, second_year):
    """Enrolled by a bulk run at level 1: picking semester 3 moves the courses with them."""
    Enrollment.objects.create(offering=it_offering, student_record=student, source="bulk")
    me = api(account).get("/api/v1/me").data["student"]
    assert me["semester_asked"] is True and me["semester_changeable"] is False
    assert me["levels_count"] == 4
    done = api(account).post(MINE, {"semester": 3})
    assert done.status_code == 200, done.data
    assert done.data["student"]["level"] == 2 and done.data["student"]["semester_asked"] is False
    states = dict(Enrollment.objects.values_list("offering_id", "status"))
    assert states == {it_offering.pk: "dropped", second_year.pk: "active"}
    # Asked once: a second answer is refused while changing is not allowed.
    again = api(account).post(MINE, {"semester": 1})
    assert again.status_code == 409 and again.data["code"] == "semester_locked"
    assert Notification.objects.count() == 0  # a first choice is no news for the department


def test_a_course_with_the_students_work_or_a_manual_enrolment_stays(
    api, account, student, it_offering, second_year, it_dept, it_program, term
):
    from exams.models import Exam, ExamAttempt

    by_hand = Course.objects.create(
        department=it_dept, program=it_program, code="IT102", name_ar="رياضيات"
    )
    carried = CourseOffering.objects.create(course=by_hand, term=term)
    Enrollment.objects.create(offering=carried, student_record=student, source="manual")
    Enrollment.objects.create(offering=it_offering, student_record=student, source="bulk")
    from datetime import timedelta

    from django.utils import timezone

    now = timezone.now()
    exam = Exam.objects.create(
        offering=it_offering,
        title="اختبار",
        opens_at=now,
        closes_at=now + timedelta(days=1),
        duration_minutes=30,
    )
    ExamAttempt.objects.create(
        exam=exam, student_record=student, started_at=timezone.now(), deadline_at=timezone.now()
    )
    assert api(account).post(MINE, {"semester": 3}).status_code == 200
    states = dict(Enrollment.objects.values_list("offering_id", "status"))
    assert states == {carried.pk: "active", it_offering.pk: "active", second_year.pk: "active"}
    assert AuditLog.objects.get(action="students.semester_chosen").new["kept"] == 1


def test_a_student_changes_once_a_term_when_the_admin_allows(
    api, account, student, second_year, make_user, it_dept, django_capture_on_commit_callbacks
):
    manager = make_user(Role.DEPARTMENT_MANAGER, department=it_dept)
    assert api(account).post(MINE, {"semester": 1}).status_code == 200  # asked: the first
    assert api(account).post(MINE, {"semester": 3}).status_code == 409
    _settings(students_change_semester=True)
    assert api(account).get("/api/v1/me").data["student"]["semester_changeable"] is True
    with django_capture_on_commit_callbacks(execute=True):
        changed = api(account).post(MINE, {"semester": 3})
    assert changed.status_code == 200, changed.data
    assert changed.data["student"]["semester_changeable"] is False
    student.refresh_from_db()
    assert (student.level, student.semester) == (2, 1)
    assert AuditLog.objects.filter(action="students.semester_changed").count() == 1
    assert "من الفصل 1 إلى الفصل 3" in Notification.objects.get().body
    heard = api(manager).get("/api/v1/notifications").data["results"][0]
    assert heard["title"] == "طالب بدّل فصله الدراسي"
    # Once a term.
    assert api(account).post(MINE, {"semester": 5}).status_code == 409


def test_only_a_student_with_a_record_sets_a_semester(api, make_user):
    teacher = make_user(Role.TEACHER)
    refused = api(teacher).post(MINE, {"semester": 1})
    assert refused.status_code == 409 and refused.data["code"] == "not_a_student"
    assert api().post(MINE, {"semester": 1}).status_code in (401, 403)


def test_a_record_added_by_staff_is_not_asked(api, make_user, it_dept, it_program):
    manager = make_user(Role.DEPARTMENT_MANAGER, department=it_dept)
    body = {"full_name_ar": "طالب جديد", "program": it_program.pk, "level": 2}
    made = api(manager).post("/api/v1/students", body)
    assert made.status_code == 201, made.data
    from students.models import StudentRecord

    assert StudentRecord.objects.get().semester_chosen_at is not None
