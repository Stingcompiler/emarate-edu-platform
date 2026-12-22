"""A person who studies and works here: each course's work is asked of them, or managed by them,
by what they are in that course (docs/03 §2; audit 2026-12-21)."""

from datetime import timedelta

import pytest
from django.utils import timezone

from academic.models import Enrollment, OfferingInstructor
from accounts.models import RoleAssignment
from accounts.rbac import Role
from exams.models import Exam
from learning.models import Assignment

V = "/api/v1"


@pytest.fixture
def two_courses(classroom, ba_offering):
    """The student assists in ``ba_offering`` and studies the classroom's course."""
    student = classroom.student
    RoleAssignment.objects.create(user=student, role=Role.TA)
    OfferingInstructor.objects.create(offering=ba_offering, user=student, role="ta")
    now = timezone.now()
    for offering in (classroom.offering, ba_offering):
        Assignment.objects.create(
            offering=offering,
            title="و",
            due_at=now - timedelta(days=1),
            status="published",
            created_by=classroom.teacher,
        )
        Exam.objects.create(
            offering=offering,
            title="خ",
            opens_at=now - timedelta(hours=1),
            closes_at=now + timedelta(hours=1),
            duration_minutes=30,
            status="published",
            created_by=classroom.teacher,
        )
    return classroom.offering.pk, ba_offering.pk


def test_only_the_studied_course_asks_for_work(api, classroom, two_courses):
    studied, assisted = two_courses
    client = api(classroom.student)
    rows = client.get(f"{V}/assignments").data["results"]
    assert {r["offering"]: r["studied"] for r in rows} == {studied: True, assisted: False}
    rows = client.get(f"{V}/exams").data["results"]
    assert {r["offering"]: r["my_attempts"] for r in rows} == {studied: [], assisted: None}
    page = {r["offering"]: client.get(f"{V}/exams/{r['public_id']}").data for r in rows}
    # The exam they help run opens as its staff see it, with who is still to start.
    assert page[assisted]["students_count"] == 0 and page[studied]["students_count"] is None


def test_a_course_left_asks_nothing(api, classroom, two_courses):
    Enrollment.objects.filter(student_record=classroom.record).update(status="dropped")
    rows = api(classroom.student).get(f"{V}/assignments").data["results"]
    assert [r["studied"] for r in rows] == [False]


def test_staff_alone_study_nothing(api, classroom, two_courses):
    rows = api(classroom.teacher).get(f"{V}/assignments").data["results"]
    assert rows and not any(r["studied"] for r in rows)
