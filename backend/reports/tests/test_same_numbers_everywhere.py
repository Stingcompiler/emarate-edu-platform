"""One number on the dashboard and in the reports, and each reader's own share of it (medium
round of the roles and data review: RD-025, RD-030 to RD-034)."""

from datetime import date, timedelta

import pytest
from django.utils import timezone

from academic.models import Course, CourseOffering, Term
from accounts.models import RegistrationRequest, RoleAssignment
from accounts.rbac import Role
from content.models import Announcement
from exams.models import Exam, ExamAttempt, Question, StudentAnswer
from notifications.models import NotificationRecipient

V = "/api/v1"


def got(response):
    assert response.status_code == 200, response.data
    return response.data


# ─── Reports ──────────────────────────────────────────────────────────────


def test_a_manager_who_heads_another_departments_programme_reads_both(
    api, make_user, it_program, ba_dept, classroom
):
    user = make_user(
        Role.PROGRAM_MANAGER, Role.DEPARTMENT_MANAGER, department=ba_dept, program=it_program
    )
    report = got(api(user).get(f"{V}/reports/department"))
    assert report["departments"] == [ba_dept.name_ar, it_program.name_ar]
    assert [r["code"] for r in report["rows"]] == [classroom.offering.course.code]
    assert report["kpis"]["students"] == 1
    # One department asked for is that department (or its programme) alone.
    alone = got(api(user).get(f"{V}/reports/department", {"department": ba_dept.pk}))
    assert alone["departments"] == [ba_dept.name_ar] and alone["rows"] == []
    # Both together are no department's saved report.
    saved = api(user).post(f"{V}/report-snapshots", {"kind": "department"}, format="json")
    assert saved.status_code == 403


def test_a_programme_of_ones_own_department_is_counted_once(
    api, make_user, it_dept, it_program, classroom
):
    user = make_user(
        Role.PROGRAM_MANAGER, Role.DEPARTMENT_MANAGER, department=it_dept, program=it_program
    )
    report = got(api(user).get(f"{V}/reports/department"))
    assert report["departments"] == [it_dept.name_ar]
    assert len(report["rows"]) == 1


def test_a_teachers_page_leaves_out_draft_courses_like_its_count(api, classroom, it_dept):
    draft = Course.objects.create(department=it_dept, code="IT190", name_ar="مسودة")
    offering = CourseOffering.objects.create(
        course=draft, term=classroom.offering.term, status="draft"
    )
    offering.instructors.create(user=classroom.teacher, role="teacher")
    page = got(api(classroom.teacher).get(f"{V}/reports/me/teaching"))
    assert page["row"]["offerings"] == len(page["offerings"]) == 1


def test_between_two_terms_the_reports_are_of_the_last_one_begun(api, users, classroom, term):
    today = timezone.localdate()
    Term.objects.filter(pk=term.pk).update(
        is_current=False, starts_on=today - timedelta(days=90), ends_on=today - timedelta(days=5)
    )
    Term.objects.create(
        academic_year=term.academic_year,
        name_ar="فصل لم يبدأ",
        order=2,
        starts_on=today + timedelta(days=30),
        ends_on=today + timedelta(days=120),
    )
    report = got(api(users[Role.DEPARTMENT_MANAGER]).get(f"{V}/reports/department"))
    assert report["term"]["name"] == term.name_ar and report["kpis"]["offerings"] == 1


def test_before_the_first_term_the_reports_still_open(api, users, term):
    Term.objects.filter(pk=term.pk).update(
        is_current=False, starts_on=date(2099, 1, 1), ends_on=date(2099, 5, 1)
    )
    assert got(api(users[Role.DEPARTMENT_MANAGER]).get(f"{V}/reports/department"))["rows"] == []


# ─── One department of several ────────────────────────────────────────────


def test_registration_requests_of_one_department(
    api, make_user, make_student, it_dept, ba_dept, it_program, ba_program
):
    head = make_user(Role.DEPARTMENT_MANAGER, department=it_dept)
    RoleAssignment.objects.create(user=head, role=Role.DEPARTMENT_MANAGER, department=ba_dept)
    for program, number in ((it_program, "26-IT-0301"), (ba_program, "26-BA-0302")):
        RegistrationRequest.objects.create(
            student_record=make_student(program, number),
            email=f"{number}@x.test",
            status="pending_approval",
        )
    client = api(type(head).objects.get(pk=head.pk))
    url = f"{V}/registration-requests"
    assert got(client.get(url))["count"] == 2
    one = got(client.get(url, {"student_record__department": it_dept.pk}))
    assert one["count"] == 1
    # Another department's stays closed however it is asked for.
    other = api(make_user(Role.DEPARTMENT_MANAGER, department=it_dept))
    assert got(other.get(url, {"student_record__department": ba_dept.pk}))["count"] == 0


# ─── The department's announcements ───────────────────────────────────────


@pytest.fixture
def notices(classroom, it_program, users):
    def make(scope, scope_id, title, author, **extra):
        return Announcement.objects.create(
            scope=scope,
            scope_id=scope_id,
            audience=extra.pop("audience", "students"),
            title=title,
            body="<p>نص</p>",
            status=extra.pop("status", "published"),
            created_by=author,
        )

    return {
        "course": make("offering", classroom.offering.pk, "مادة", classroom.teacher),
        "program": make("program", it_program.pk, "برنامج", users[Role.PROGRAM_MANAGER]),
        "draft": make(
            "offering", classroom.offering.pk, "مسودة", classroom.teacher, status="draft"
        ),
    }


def test_the_heads_keep_their_departments_announcements(
    api, users, make_user, notices, ba_dept, classroom
):
    def seen(user):
        rows = got(api(user).get(f"{V}/announcements"))["results"]
        return {r["title"]: r["can_delete"] for r in rows}

    # A manager deletes (or asks to); a supervisor only edits. Drafts stay their author's.
    assert seen(users[Role.DEPARTMENT_MANAGER]) == {"مادة": True, "برنامج": True}
    assert seen(users[Role.DEPARTMENT_SUPERVISOR]) == {"مادة": False, "برنامج": False}
    assert seen(users[Role.PROGRAM_MANAGER]) == {"مادة": True, "برنامج": True}
    assert seen(classroom.teacher) == {"مادة": True, "مسودة": True}
    assert seen(classroom.student) == {"مادة": False, "برنامج": False}
    assert seen(make_user(Role.DEPARTMENT_MANAGER, department=ba_dept)) == {}

    url = f"{V}/announcements/{notices['course'].public_id}"
    supervisor = api(users[Role.DEPARTMENT_SUPERVISOR])
    assert supervisor.patch(url, {"title": "تصحيح"}, format="json").status_code == 200
    assert supervisor.delete(url).status_code == 403
    # Asked, then decided by the system admin (owner, 2026-11-05).
    assert api(users[Role.DEPARTMENT_MANAGER]).delete(url).status_code == 202


def test_a_long_list_of_announcements_asks_no_more_questions(
    api, users, classroom, notices, count_queries
):
    user = users[Role.DEPARTMENT_MANAGER]
    few = count_queries(user, f"{V}/announcements")
    for n in range(8):
        Announcement.objects.create(
            scope="offering",
            scope_id=classroom.offering.pk,
            audience="students",
            title=f"ن{n}",
            body="",
            status="published",
            created_by=classroom.teacher,
        )
    assert count_queries(user, f"{V}/announcements") == few


# ─── An exam's result ─────────────────────────────────────────────────────


@pytest.fixture
def essay(classroom):
    """An exam with one essay, handed in and waiting for its mark."""
    now = timezone.now()
    exam = Exam.objects.create(
        offering=classroom.offering,
        title="اختبار مقالي",
        opens_at=now - timedelta(hours=2),
        closes_at=now + timedelta(hours=1),
        duration_minutes=30,
        status="published",
        result_visibility="manual",
        created_by=classroom.teacher,
    )
    question = Question.objects.create(exam=exam, type="essay", text="اشرح", marks=5, order=1)
    attempt = ExamAttempt.objects.create(
        exam=exam,
        student_record=classroom.record,
        started_at=now - timedelta(hours=1),
        deadline_at=now - timedelta(minutes=30),
        submitted_at=now - timedelta(minutes=40),
        status="submitted",
        question_order=[question.pk],
        score=0,
    )
    StudentAnswer.objects.create(
        attempt=attempt, question=question, answer="لأنه", needs_manual=True, saved_at=now
    )
    return exam, question, attempt


@pytest.mark.parametrize("mode", ["manual", "immediate"])
def test_the_student_hears_of_the_exams_result(
    api, classroom, essay, mode, django_capture_on_commit_callbacks
):
    exam, question, attempt = essay
    Exam.objects.filter(pk=exam.pk).update(result_visibility=mode)
    teacher = api(classroom.teacher)

    def titles():
        return sorted(
            NotificationRecipient.objects.filter(user=classroom.student).values_list(
                "notification__title", flat=True
            )
        )

    def grade(marks):
        with django_capture_on_commit_callbacks(execute=True):
            got(
                teacher.post(
                    f"{V}/exam-attempts/{attempt.public_id}/answers/{question.pk}/grade",
                    {"marks": marks},
                )
            )

    def release(value):
        with django_capture_on_commit_callbacks(execute=True):
            got(teacher.post(f"{V}/exams/{exam.public_id}/release", {"released": value}))

    grade("3")
    graded = f"تم تصحيح {exam.title}"
    # Not told of a result they cannot open yet.
    assert titles() == ([] if mode == "manual" else [graded])
    grade("4")  # a changed mark is not graded a second time
    release(True)
    release(True)
    opened = f"نتيجة {exam.title} متاحة"
    assert titles() == ([opened] if mode == "manual" else [graded])
