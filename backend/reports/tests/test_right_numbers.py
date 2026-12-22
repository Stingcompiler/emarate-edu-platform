"""The same question gets the same figure, whoever asks (audit 2026-12-21)."""

from datetime import timedelta

import pytest
from django.utils import timezone

from academic.models import Course, CourseOffering, DepartmentMembership, Enrollment
from accounts.models import RoleAssignment
from accounts.rbac import Role
from learning.models import Assignment, Lecture, Submission
from students.models import StudentRecord

V = "/api/v1"


def work(offering, teacher, due_in_days):
    return Assignment.objects.create(
        offering=offering,
        title="واجب",
        due_at=timezone.now() + timedelta(days=due_in_days),
        status="published",
        created_by=teacher,
    )


def hand_in(assignment, record):
    at = timezone.now() - timedelta(days=4)
    return Submission.objects.create(
        assignment=assignment, student_record=record, first_submitted_at=at
    )


def test_the_hand_in_rate_counts_due_work_of_the_enrolled_only(
    api, users, classroom, make_student, it_program
):
    second = make_student(it_program, "26-IT-0101")
    gone = make_student(it_program, "26-IT-0102")
    Enrollment.objects.create(offering=classroom.offering, student_record=second)
    Enrollment.objects.create(offering=classroom.offering, student_record=gone, status="dropped")
    due, early = (work(classroom.offering, classroom.teacher, d) for d in (-3, 5))
    for assignment, record in (
        (due, classroom.record),
        (due, gone),
        (early, classroom.record),
        (early, second),
    ):
        hand_in(assignment, record)
    report = api(users[Role.DEPARTMENT_MANAGER]).get(f"{V}/reports/department").data
    assert report["kpis"]["submission_percent"] == 50  # one of the two who had to
    assert report["rows"][0]["submission_percent"] == 50


def test_a_departments_teachers_are_the_same_for_hr_and_for_its_head(
    api, users, classroom, make_user, it_dept, ba_dept, ba_offering
):
    shared = make_user(Role.TEACHER, full_name_ar="د. مشترك")
    DepartmentMembership.objects.create(department=ba_dept, user=shared, kind="teacher")
    course = Course.objects.create(
        department=it_dept, program=classroom.offering.course.program, code="IT150", name_ar="ش"
    )
    it = CourseOffering.objects.create(course=course, term=classroom.offering.term)
    for offering, lectures in ((it, 1), (ba_offering, 3)):
        offering.instructors.create(user=shared, role="teacher")
        for n in range(lectures):
            Lecture.objects.create(
                offering=offering,
                title_ar=f"{n}",
                is_published=True,
                published_at=timezone.now(),
                created_by=shared,
            )
    hr = api(users[Role.HR])
    heads = {
        it_dept: api(users[Role.DEPARTMENT_MANAGER]),
        ba_dept: api(make_user(Role.DEPARTMENT_MANAGER, department=ba_dept)),
    }
    for department, head in heads.items():
        url = f"{V}/reports/teachers?department={department.pk}"
        asked, own = hr.get(url).data, head.get(url).data
        assert asked["rows"] == own["rows"] and asked["summary"] == own["summary"]
        row = next(r for r in asked["rows"] if r["name"] == shared.full_name_ar)
        assert row["department"] == department.name_ar
        assert (row["offerings"], row["lectures"]) == ((1, 1) if department == it_dept else (1, 3))
    # Without a department, one person is one row with all their courses.
    row = next(
        r for r in hr.get(f"{V}/reports/teachers").data["rows"] if r["name"] == shared.full_name_ar
    )
    assert (row["offerings"], row["lectures"]) == (2, 4)


@pytest.fixture
def inquiry(db, it_dept):
    from contacts.models import Contact
    from inquiries.models import Inquiry

    def make(n, department=it_dept, days=5, **extra):
        row = Inquiry.objects.create(
            reference_no=f"INQ-26-{n:06d}",
            contact=Contact.objects.create(name="أ", email=f"a{n}@x.test"),
            type=extra.pop("type", "admission"),
            department=department,
            subject="س",
            message="م",
            **extra,
        )
        Inquiry.objects.filter(pk=row.pk).update(created_at=timezone.now() - timedelta(days=days))
        return row

    return make


def test_late_inquiries_are_those_waiting_for_the_registrars_department(
    api, users, term, it_dept, ba_dept, it_program, inquiry
):
    from admissions.models import AdmissionCycle, ProgramIntake

    now = timezone.now()
    cycle = AdmissionCycle.objects.create(
        academic_year=term.academic_year,
        name="ق",
        opens_at=now - timedelta(days=9),
        closes_at=now + timedelta(days=9),
    )
    ProgramIntake.objects.create(cycle=cycle, program=it_program)
    inquiry(1)  # late
    inquiry(2, days=1)  # not yet
    inquiry(3, first_response_at=now)  # answered
    inquiry(4, status="closed")
    inquiry(5, type="general", department=None)  # the site manager's
    inquiry(6, department=ba_dept)  # another department's registrars
    registrar = users[Role.REGISTRAR]

    def late(role):
        rows = api(users[role]).get(f"{V}/reports/admissions").data["registrars"]
        return next(r["late_inquiries"] for r in rows if r["name"] == registrar.full_name_ar)

    assert late(Role.HEAD_REGISTRAR) == 1
    RoleAssignment.objects.create(user=registrar, role=Role.REGISTRAR, department=ba_dept)
    assert late(Role.HEAD_REGISTRAR) == 2
    # A department's report stays about that department.
    assert late(Role.DEPARTMENT_MANAGER) == 1

    # A registrar of two departments: the head of one is not told about the other.
    def places(role):
        rows = api(users[role]).get(f"{V}/reports/admissions").data["registrars"]
        return next(r["departments"] for r in rows if r["name"] == registrar.full_name_ar)

    assert places(Role.HEAD_REGISTRAR) == sorted([it_dept.code, ba_dept.code])
    for role in (Role.DEPARTMENT_MANAGER, Role.PROGRAM_MANAGER):
        assert places(role) == [it_dept.code]
        assert late(role) == 1


def test_acknowledgements_are_counted_like_the_report(
    api, users, classroom, make_user, make_student, it_program
):
    affairs = api(users[Role.STUDENT_AFFAIRS])
    made = affairs.post(
        f"{V}/regulations",
        {"title": "ل", "body": "…", "category": "exams", "requires_acknowledgement": True},
    )
    url = f"{V}/regulations/{made.data['public_id']}"
    assert affairs.post(f"{url}/publish").status_code == 200
    left = make_user(Role.STUDENT)
    record = make_student(it_program, "26-IT-0400", user=left)
    for user in (left, classroom.student):
        assert api(user).post(f"{url}/acknowledge").status_code == 201
    StudentRecord.objects.filter(pk=record.pk).update(status="graduated")
    report = affairs.get(f"{V}/reports/affairs").data
    assert affairs.get(url).data["acknowledgements_count"] == 1
    assert report["acknowledgements"][0]["acknowledged"] == 1


def test_open_cases_can_be_counted_by_age(api, users, classroom):
    from student_affairs.models import StudentCase

    affairs = users[Role.STUDENT_AFFAIRS]
    old, _ = (
        StudentCase.objects.create(
            student_record=classroom.record, kind="conduct", title=t, opened_by=affairs
        )
        for t in ("قديمة", "جديدة")
    )
    StudentCase.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=40))
    limit = (timezone.now() - timedelta(days=14)).isoformat()
    found = api(affairs).get(f"{V}/cases", {"status": "open", "created_at__lt": limit}).data
    assert [c["title"] for c in found["results"]] == ["قديمة"]
