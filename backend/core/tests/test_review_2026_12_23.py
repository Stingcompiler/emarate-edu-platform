"""Roles and data review 2026-12-23, the low-severity round: one test per finding on the server.
The lists that answer 403 instead of nothing are rows of test_permission_matrix."""

from datetime import timedelta
from pathlib import Path

import pytest
from django.conf import settings
from django.utils import timezone

from academic.models import Course, CourseOffering, Enrollment
from accounts import rbac
from accounts.rbac import Role
from content.models import DeletionRequest, Event, News

R = Role


@pytest.mark.parametrize("role", [R.DEPARTMENT_MANAGER, R.PROGRAM_MANAGER])
def test_a_code_of_another_department_is_not_told(
    api, users, role, it_course, ba_program, ba_course
):
    """The answer is the same whether the other programme uses the code or not."""
    client = api(users[role])
    for code in (ba_course.code, "BA999"):
        new = {"program": ba_program.pk, "code": code, "name_ar": "x"}
        assert client.post("/api/v1/courses", new, format="json").status_code == 403, code
        moved = client.patch(
            f"/api/v1/courses/{it_course.pk}",
            {"program": ba_program.pk, "code": code},
            format="json",
        )
        assert moved.status_code == 403, code
    assert not Course.objects.filter(code="BA999").exists()


def test_a_course_from_before_programmes_does_not_tell_either(api, users, it_dept, ba_dept):
    old = Course.objects.create(department=it_dept, code="OLD1", name_ar="قديمة", credit_hours=3)
    Course.objects.create(department=ba_dept, code="OLD2", name_ar="قديمة", credit_hours=3)
    client = api(users[R.DEPARTMENT_MANAGER])
    for code in ("OLD2", "OLD3"):
        body = {"department": ba_dept.pk, "code": code}
        response = client.patch(f"/api/v1/courses/{old.pk}", body, format="json")
        assert response.status_code == 403, code


def test_a_section_of_another_department_is_not_told(api, users, ba_offering, term):
    client = api(users[R.DEPARTMENT_MANAGER])
    for section in (ba_offering.section, "ZZ"):
        body = {"course": ba_offering.course_id, "term": term.pk, "section": section}
        assert client.post("/api/v1/offerings", body, format="json").status_code == 403, section
    assert CourseOffering.objects.count() == 1


def test_a_code_taken_at_home_still_says_so(api, users, it_course, it_program):
    body = {"program": it_program.pk, "code": it_course.code, "name_ar": "x"}
    response = api(users[R.DEPARTMENT_MANAGER]).post("/api/v1/courses", body, format="json")
    assert response.status_code == 400 and "code" in response.data["errors"], response.data


def test_public_news_does_not_name_a_draft_event(api, db):
    now = timezone.now()
    later = now + timedelta(days=1)
    event = Event.objects.create(
        slug="secret",
        title="لم يُعلن بعد",
        description="",
        starts_at=now,
        ends_at=later,
    )
    News.objects.create(slug="n1", title="خبر", body="", status="published", event=event)

    def read():
        one = api().get("/api/public/news/n1").data
        listed = api().get("/api/public/news").data[0]
        assert one["event_title"] == listed["event_title"] and one["event"] == listed["event"]
        return one["event_title"], one["event"]

    assert read() == (None, None)
    event.status = Event.EventStatus.PUBLISHED
    event.save()
    assert read() == ("لم يُعلن بعد", event.public_id)


@pytest.mark.parametrize("status", ["suspended", "withdrawn", "graduated"])
def test_no_reminder_of_work_a_student_cannot_open(
    api, classroom, make_user, make_student, it_program, status, django_capture_on_commit_callbacks
):
    from learning.models import Assignment
    from notifications.tasks import remind_due_assignments

    away = make_user(R.STUDENT)
    record = make_student(it_program, "26-IT-0401", user=away, status=status)
    Enrollment.objects.create(offering=classroom.offering, student_record=record)
    Assignment.objects.create(
        offering=classroom.offering,
        title="قريب",
        due_at=timezone.now() + timedelta(hours=10),
        submission_types=["text"],
        status="published",
        created_by=classroom.teacher,
    )
    with django_capture_on_commit_callbacks(execute=True):
        assert remind_due_assignments() == 1
    assert api(classroom.student).get("/api/v1/notifications").data["count"] == 1
    assert api(away).get("/api/v1/notifications").data["count"] == 0


def test_decidable_requests_are_the_readers_own_to_decide(api, users):
    admin, supervisor = users[R.SYSTEM_ADMIN], users[R.SYSTEM_SUPERVISOR]

    def ask(kind, by, state="pending"):
        DeletionRequest.objects.create(
            kind=kind,
            object_id=DeletionRequest.objects.count() + 1,
            title=kind,
            requested_by=by,
            state=state,
        )

    ask("announcement", users[R.SITE_MANAGER])
    ask("announcement", None)  # who asked has no account any more
    ask("notification", supervisor)  # no one decides their own
    ask("student", users[R.DEPARTMENT_MANAGER])  # the system admin alone decides records
    ask("announcement", users[R.SITE_MANAGER], state="rejected")

    def count(user):
        return api(user).get("/api/v1/deletion-requests?decidable=1&page_size=1").data["count"]

    assert count(admin) == 4
    assert count(supervisor) == 2
    assert api(supervisor).get("/api/v1/deletion-requests").data["count"] == 5


def test_an_admins_profile_is_not_offered_to_the_supervisor(api, users):
    """The page shows the form only where the server saves it."""

    def offered(reader, account):
        return (
            api(users[reader])
            .get(f"/api/v1/users/{users[account].public_id}")
            .data["can"]["edit_profile"]
        )

    for account in (R.SYSTEM_ADMIN, R.SYSTEM_SUPERVISOR, R.TEACHER):
        for reader in (R.SYSTEM_ADMIN, R.SYSTEM_SUPERVISOR):
            saved = api(users[reader]).patch(
                f"/api/v1/users/{users[account].public_id}",
                {"academic_title_ar": "د."},
                format="json",
            )
            assert offered(reader, account) == (saved.status_code == 200), (reader, account)
    assert not offered(R.SYSTEM_SUPERVISOR, R.SYSTEM_ADMIN)
    assert not offered(R.HEAD_REGISTRAR, R.TEACHER)


def test_every_capability_has_an_arabic_name_on_the_roles_page():
    """«الأدوار والصلاحيات» showed «students.promote» as it is written in the code."""
    page = Path(settings.BASE_DIR).parent / "apps/portal/src/routes/admin/RolesMatrix.tsx"
    text = page.read_text(encoding="utf-8")
    missing = sorted(name for name in rbac.CAPABILITIES if f'"{name}":' not in text)
    assert not missing, missing
