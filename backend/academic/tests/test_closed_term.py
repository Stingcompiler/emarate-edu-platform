"""What closing a term stops (owner, 2026-12-25): what is new
in it, and only that. No section opens and no student is enrolled; grading and results go on."""

from datetime import date

import pytest

from academic.models import CourseOffering, DepartmentMembership, Enrollment, Term
from accounts.rbac import Role
from audit.services import RequestMeta
from students import placement
from students.models import StudentRecord

pytestmark = pytest.mark.django_db

OFFERINGS = "/api/v1/offerings"
ENROLL = "/api/v1/enrollments"


@pytest.fixture
def student(it_program):
    return StudentRecord.objects.create(
        university_number="C-1",
        full_name_ar="طالب",
        department=it_program.department,
        program=it_program,
        level=1,
        semester=1,
    )


@pytest.fixture
def head(api, make_user, it_dept):
    return api(make_user(Role.DEPARTMENT_MANAGER, department=it_dept))


@pytest.fixture
def closed(term):
    term.status = Term.Status.CLOSED
    term.save()
    return term


def test_no_section_opens_in_a_closed_term(head, it_course, it_offering, closed):
    body = {"course": it_course.pk, "term": closed.pk, "section": "N"}
    refused = head.post(OFFERINGS, body)
    assert refused.status_code == 400 and "term" in str(refused.data)
    assert head.post(OFFERINGS, {**body, "status": "draft"}).status_code == 400
    # One that was closed or a draft does not open again.
    for was in ("closed", "draft"):
        CourseOffering.objects.filter(pk=it_offering.pk).update(status=was)
        again = head.patch(f"{OFFERINGS}/{it_offering.pk}", {"status": "active"})
        assert again.status_code == 400
    assert CourseOffering.objects.count() == 1


def test_no_section_moves_into_a_closed_term(head, it_offering, closed):
    other = Term.objects.create(
        academic_year=closed.academic_year,
        order=2,
        name_ar="الفصل الثاني",
        starts_on=date(2027, 2, 1),
        ends_on=date(2027, 6, 30),
        status=Term.Status.ACTIVE,
    )
    CourseOffering.objects.filter(pk=it_offering.pk).update(term=other)
    moved = head.patch(f"{OFFERINGS}/{it_offering.pk}", {"term": closed.pk})
    assert moved.status_code == 400


def test_no_student_is_enrolled_in_a_closed_term(head, it_offering, it_program, student, closed):
    one = {"offering": it_offering.pk, "student_record": str(student.public_id)}
    assert head.post(ENROLL, one).status_code == 400
    level = {"term": closed.pk, "program": it_program.pk, "level": 1}
    assert head.post(f"{ENROLL}/bulk", level, format="json").status_code == 400
    # The semester a student picks is kept; the closed term's courses do not follow it.
    meta = RequestMeta(actor=None)
    assert placement.place(meta, student, 1)["enrolled"] == 0
    assert not Enrollment.objects.exists()


def test_a_dropped_student_does_not_come_back(head, it_offering, student, closed):
    Enrollment.objects.create(offering=it_offering, student_record=student, status="dropped")
    one = {"offering": it_offering.pk, "student_record": str(student.public_id)}
    assert head.post(ENROLL, one).status_code == 400
    assert Enrollment.objects.get().status == "dropped"


def test_what_is_there_goes_on(api, head, make_user, it_program, it_offering, student, closed):
    """The section stays editable and staffed, its student stays on it, and its teacher still
    reaches the gradebook."""
    Enrollment.objects.create(offering=it_offering, student_record=student)
    edit = {"section": "B", "status": "active", "term": closed.pk}
    assert head.patch(f"{OFFERINGS}/{it_offering.pk}", edit).status_code == 200
    teacher = make_user(Role.TEACHER)
    DepartmentMembership.objects.create(program=it_program, user=teacher, kind="teacher")
    assigned = head.post(
        f"{OFFERINGS}/{it_offering.pk}/instructors",
        {"user": str(teacher.public_id), "role": "teacher"},
        format="json",
    )
    assert assigned.status_code == 201
    book = api(teacher).get(f"/api/v1/gradebooks/{it_offering.pk}")
    assert book.status_code == 200 and student.university_number in str(book.data)


def test_the_term_opens_again(api, make_user, head, it_offering, student, closed):
    supervisor = api(make_user(Role.SYSTEM_SUPERVISOR))
    assert supervisor.patch(f"/api/v1/terms/{closed.pk}", {"status": "active"}).status_code == 200
    one = {"offering": it_offering.pk, "student_record": str(student.public_id)}
    assert head.post(ENROLL, one).status_code == 201


def test_the_system_admin_corrects_a_closed_term(api, make_user, it_offering, student, closed):
    admin = api(make_user(Role.SYSTEM_ADMIN))
    one = {"offering": it_offering.pk, "student_record": str(student.public_id)}
    assert admin.post(ENROLL, one).status_code == 201
