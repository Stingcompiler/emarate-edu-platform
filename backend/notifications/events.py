"""Automatic notifications fired by other apps (docs/02 §5.3).

Each function is called inside the caller's transaction; the fan-out runs on commit.
"""

from __future__ import annotations

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from .models import Category
from .services import claim_reminder, notify, notify_audience

DUE_SOON = timedelta(hours=24)  # the assignment reminder goes out this long before


def _num(value) -> str:
    """9.00 → 9, 8.50 → 8.5 (marks are stored with two decimals)."""
    text = f"{value:f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


def lecture_published(lecture) -> None:
    offering = lecture.offering
    notify_audience(
        {"type": "offering", "ids": [offering.pk]},
        category=Category.COURSE,
        title=f"محاضرة جديدة: {lecture.title_ar}",
        body=offering.course.name_ar,
        action_url=f"/lectures/{lecture.public_id}",
    )


def assignment_published(assignment) -> None:
    offering = assignment.offering
    due = timezone.localtime(assignment.due_at).strftime("%Y-%m-%d %H:%M")
    notify_audience(
        {"type": "offering", "ids": [offering.pk]},
        category=Category.COURSE,
        title=f"واجب جديد: {assignment.title}",
        body=f"{offering.course.name_ar} · التسليم حتى {due}",
        action_url=f"/assignments/{assignment.public_id}",
    )


def assignment_rescheduled(assignment) -> None:
    if assignment.due_at <= timezone.now():
        return
    due = timezone.localtime(assignment.due_at).strftime("%Y-%m-%d %H:%M")
    notify_audience(
        {"type": "offering", "ids": [assignment.offering_id]},
        category=Category.COURSE,
        title=f"تغيّر موعد تسليم: {assignment.title}",
        body=f"{assignment.offering.course.name_ar} · التسليم حتى {due}",
        action_url=f"/assignments/{assignment.public_id}",
    )


def grade_released(submission) -> None:
    user = submission.student_record.user
    if user is None:
        return
    grade = submission.grade
    notify(
        [user],
        category=Category.COURSE,
        title=f"تم تصحيح {submission.assignment.title}",
        body=f"الدرجة {_num(grade.final_score)} من {_num(submission.assignment.max_grade)}",
        action_url=f"/assignments/{submission.assignment.public_id}",
    )


def exam_results_released(exam) -> None:
    """The teacher opened the results: everyone who sat it and was not disqualified."""
    from exams.models import ExamAttempt

    S = ExamAttempt.Status
    sat = exam.attempts.filter(status__in=[S.SUBMITTED, S.AUTO_SUBMITTED])
    notify(
        list(get_user_model().objects.filter(student_record__exam_attempts__in=sat).distinct()),
        category=Category.COURSE,
        title=f"نتيجة {exam.title} متاحة",
        body=exam.offering.course.name_ar,
        action_url=f"/exams/{exam.public_id}",
    )


def exam_graded(attempt) -> None:
    user = attempt.student_record.user
    if user is None:
        return
    notify(
        [user],
        category=Category.COURSE,
        title=f"تم تصحيح {attempt.exam.title}",
        body=f"الدرجة {_num(attempt.score)} من {_num(attempt.exam.total_marks)}",
        action_url=f"/exam-attempts/{attempt.public_id}/result",
    )


def instructor_assigned(instructor) -> None:
    offering = instructor.offering
    notify(
        [instructor.user],
        category=Category.COURSE,
        title=f"عُيّنت على مادة {offering.course.code}",
        body=f"{offering.course.name_ar} · {offering.term.name_ar}",
        action_url=f"/courses/{offering.pk}",
    )


def _approvers(student):
    """Who decides a student's registration: the head and supervisor of the student's
    programme (owner, 2026-11-13), the manager and supervisor of the department that holds it,
    and the head registrar."""
    from accounts.rbac import Role

    User = get_user_model()
    return (
        User.objects.filter(
            is_active=True,
            role_assignments__role__in=[Role.DEPARTMENT_MANAGER, Role.DEPARTMENT_SUPERVISOR],
            role_assignments__department=student.department_id,
        )
        | User.objects.filter(
            is_active=True,
            role_assignments__role__in=[Role.PROGRAM_MANAGER, Role.PROGRAM_SUPERVISOR],
            role_assignments__program=student.program_id,
        )
        | User.objects.filter(is_active=True, role_assignments__role=Role.HEAD_REGISTRAR)
    ).distinct()


def registration_pending(request) -> None:
    student = request.student_record
    notify(
        _approvers(student),
        category=Category.ACCOUNT,
        title=(
            "طلب نقل حساب خريج بانتظار الاعتماد"
            if request.moves_account
            else "طلب تسجيل طالب بانتظار الاعتماد"
        ),
        body=f"{student.full_name_ar} · {student.university_number}",
        action_url="/department/approvals",
    )


def _heads(student):
    """Who leads the student's studies: the manager of their department and the head of their
    programme (a department led by programme heads alone has no manager; R109)."""
    from django.db.models import Q

    from accounts.rbac import Role

    return (
        get_user_model()
        .objects.filter(
            Q(
                role_assignments__role=Role.DEPARTMENT_MANAGER,
                role_assignments__department=student.department_id,
            )
            | Q(
                role_assignments__role=Role.PROGRAM_MANAGER,
                role_assignments__program=student.program_id,
            ),
            is_active=True,
        )
        .distinct()
    )


def student_matter(student, title: str, action_url: str, *, by=None) -> None:
    """The heads hear of a cheating case or a suspension of their student (docs/03 §3.14), in
    the portal only: the student's name does not leave it by email or to a phone's lock screen.
    Never the student's own matter to the student, nor to the one who did it."""
    skip = {student.user_id, getattr(by, "pk", None)}
    notify(
        [user for user in _heads(student) if user.pk not in skip],
        category=Category.COLLEGE,
        title=title,
        body=f"{student.full_name_ar} · {student.university_number}",
        action_url=action_url,
        channels=["inapp"],
    )


def semester_changed(record, before: int, after: int) -> None:
    """A student changed the semester they had chosen (owner, 2026-12-06): the department
    hears of it, for a wrong place to be corrected on the student's record."""
    notify(
        _approvers(record),
        category=Category.ACCOUNT,
        title="طالب بدّل فصله الدراسي",
        body=(
            f"{record.full_name_ar} · {record.university_number} · "
            f"من الفصل {before} إلى الفصل {after}"
        ),
        action_url=f"/students/{record.public_id}",
        channels=["inapp"],
    )


def account_moved(record) -> None:
    """A graduate's account moved to their new record with no card to decide (the official
    email): the department hears of it all the same (review 2026-11-08)."""
    notify(
        _approvers(record),
        category=Category.ACCOUNT,
        title="انتقل حساب خريج إلى سجله الجديد",
        body=f"{record.full_name_ar} · {record.university_number} · {record.program.name_ar}",
        action_url=f"/students/{record.public_id}",
    )


def account_move_approved(user, record) -> None:
    """To the student: the department approved the move (not «your account was approved»: the
    account was never waiting; review 2026-11-10)."""
    notify(
        [user],
        category=Category.ACCOUNT,
        title="اعتُمد نقل حسابك إلى برنامجك الجديد",
        body=f"{record.program.name_ar} · رقم النظام {record.university_number}",
        action_url="/",
        channels=["inapp"],
    )


def identity_reported(report) -> None:
    """Same approvers as a pending registration: they decide the report."""
    student = report.student_record
    notify(
        _approvers(student),
        category=Category.ACCOUNT,
        title="بلاغ انتحال على حساب طالب",
        body=f"{student.full_name_ar} · {student.university_number}",
        action_url="/department/approvals",
    )


def registration_approved(user) -> None:
    notify(
        [user],
        category=Category.ACCOUNT,
        title="اعتُمد حسابك",
        body="مرحبًا بك في بوابة كلية الإمارات.",
        action_url="/",
        channels=["inapp"],
    )


def hr_notice(notice):
    return notify(
        [notice.teacher],
        category=Category.HR,
        title=notice.subject,
        body=notice.body[:500],
        action_url=f"/hr-notices/{notice.public_id}",
        kind="hr_notice",
    )


def hr_notice_copy(notice):
    """Copy to the teacher's leaders when the sender asks for it: the managers of their
    departments and the heads of their programmes — in a department led by programme heads
    alone, the copy reached nobody (review 2026-11-15, R109)."""
    from django.db.models import Q

    from accounts.models import RoleAssignment
    from accounts.rbac import Role

    links = list(notice.teacher.department_memberships.values_list("department_id", "program_id"))
    departments = {department for department, _ in links}
    programs = {program for _, program in links if program is not None}
    leaders = RoleAssignment.objects.filter(
        Q(role=Role.DEPARTMENT_MANAGER, department_id__in=departments)
        | Q(role=Role.PROGRAM_MANAGER, program_id__in=programs),
        user__is_active=True,
    ).select_related("user")
    managers = list({ra.user_id: ra.user for ra in leaders}.values())
    return notify(
        managers,
        category=Category.HR,
        title=f"نسخة تنبيه: {notice.subject} — {notice.teacher.full_name_ar}",
        body=notice.body[:500],
        action_url=f"/hr/teachers/{notice.teacher.public_id}",
    )


def remind_due_assignments() -> int:
    from learning.models import Assignment, Submission

    now = timezone.now()
    due = Assignment.objects.filter(
        status=Assignment.Status.PUBLISHED,
        reminder_sent_at__isnull=True,
        due_at__gt=now,
        due_at__lte=now + DUE_SOON,
    ).select_related("offering__course")
    count = 0
    User = get_user_model()
    for assignment in due:
        submitted = Submission.objects.filter(assignment=assignment).values("student_record_id")
        students = User.objects.filter(
            is_active=True,
            # A suspended, withdrawn or graduated student cannot open it (review 2026-12-23).
            student_record__status="active",
            student_record__enrollments__offering=assignment.offering,
            student_record__enrollments__status="active",
        ).exclude(student_record__in=submitted)
        with transaction.atomic():
            if not claim_reminder(Assignment, assignment.pk, now):
                continue
            notify(
                students,
                category=Category.COURSE,
                title=f"تذكير: موعد تسليم {assignment.title} خلال 24 ساعة",
                body=assignment.offering.course.name_ar,
                action_url=f"/assignments/{assignment.public_id}",
            )
        count += 1
    return count
