"""A student's own place in the plan: the semester they pick, and the courses that follow it.

The plan's semesters run through the programme (owner, 2026-11-07): level 1 holds 1–2, level 2
holds 3–4 … The college's lists carry no levels, so the student picks the semester when
creating the account, an account from before is asked once at sign-in, and — when the system
admin allows it — a student changes it once a term (owner, 2026-12-06).
"""

from __future__ import annotations

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext

from audit.services import RequestMeta, record
from core.errors import Conflict, Invalid
from organization.models import SystemSettings

from .models import StudentRecord


def split(number: int) -> tuple[int, int]:
    """The plan's semester → (level, semester within it): 3 → (2, 1), 4 → (2, 2)."""
    return (number + 1) // 2, 2 - number % 2


def number_of(level: int, semester: int) -> int:
    return (level - 1) * 2 + semester


def check(program, number: int | None) -> int:
    """``number`` if it is a semester of ``program``'s plan; else a 400 on ``semester``. Every
    semester of the plan may be picked, whichever the current term teaches (owner, 2026-12-07:
    the student says where they are; the term's courses follow when the term teaches it)."""
    if number is None:
        raise Invalid(
            {"semester": [gettext("Choose your semester.")]},
            code="semester_required",
        )
    if not 1 <= number <= 2 * program.levels_count:
        raise Invalid(
            {"semester": [gettext("Your programme has no such semester.")]},
            code="semester_invalid",
        )
    return number


def asked(record_: StudentRecord | None, config: SystemSettings | None = None) -> bool:
    """Whether the student is asked for their semester at sign-in: nobody chose it yet."""
    if record_ is None or record_.status != StudentRecord.Status.ACTIVE:
        return False
    config = config or SystemSettings.load()
    return config.registration_requires_semester and record_.semester_chosen_at is None


def may_change(record_: StudentRecord | None, config: SystemSettings | None = None) -> bool:
    """Whether the student may change a semester already chosen: the switch is on, a term is
    current, and they have not changed it in this term."""
    from academic.models import Term

    if record_ is None or record_.status != StudentRecord.Status.ACTIVE:
        return False
    config = config or SystemSettings.load()
    if not config.students_change_semester or record_.semester_chosen_at is None:
        return False
    term = Term.current()
    return term is not None and record_.semester_changed_term_id != term.pk


def has_work(enrollment) -> bool:
    """Whether the student did anything in the course: it then stays theirs."""
    from exams.models import ExamAttempt
    from learning.models import Submission
    from results.models import AcademicResult

    student, offering = enrollment.student_record_id, enrollment.offering_id
    return (
        Submission.objects.filter(student_record=student, assignment__offering=offering).exists()
        or ExamAttempt.objects.filter(student_record=student, exam__offering=offering).exists()
        or AcademicResult.objects.filter(student_record=student, offering=offering).exists()
    )


def enroll_in_place(record_: StudentRecord, term) -> int:
    """Enrolled in the open courses of ``term`` that are of the student's (programme, level,
    semester) and of their track; how many were added."""
    from academic.models import CourseOffering, Enrollment, for_track

    # In a closed term nobody is enrolled (owner, 2026-12-25).
    if term.is_closed or record_.semester != term.order:
        return 0
    enrolled = 0
    # The programme's courses, and the department's from before programmes (none): what a
    # bulk enrolment by the department gives this level.
    offerings = CourseOffering.objects.filter(
        for_track(record_.track_id, "course__"),
        Q(course__program=record_.program_id)
        | Q(course__program__isnull=True, course__department=record_.department_id),
        course__default_level=record_.level,
        course__default_term_order=record_.semester,
        term=term,
        status=CourseOffering.Status.ACTIVE,
    )
    for offering in offerings:
        row, created = Enrollment.objects.get_or_create(
            offering=offering,
            student_record=record_,
            defaults={"source": Enrollment.Source.AUTO},
        )
        if created:
            enrolled += 1
        elif row.status == Enrollment.Status.DROPPED and row.source != Enrollment.Source.MANUAL:
            row.status = Enrollment.Status.ACTIVE
            row.save(update_fields=["status", "updated_at"])
            enrolled += 1
    return enrolled


def follow_courses(record_: StudentRecord) -> dict:
    """The current term's courses follow the student's place: enrolled in the open courses of
    their (programme, level, semester, track), and dropped from the ones another level, semester
    or track gave them — unless staff enrolled them by hand or they already worked in the course."""
    from academic.models import Course, Enrollment, Term, for_track

    term = Term.current()
    if term is None:
        return {"enrolled": 0, "dropped": 0, "kept": 0}
    enrolled = enroll_in_place(record_, term)
    dropped = kept = 0
    others = (
        Enrollment.objects.filter(
            student_record=record_,
            offering__term=term,
            status=Enrollment.Status.ACTIVE,
            source__in=[Enrollment.Source.BULK, Enrollment.Source.AUTO],
        )
        .exclude(
            offering__course__in=Course.objects.filter(
                for_track(record_.track_id),
                default_level=record_.level,
                default_term_order=record_.semester,
            )
        )
        .select_related("offering")
    )
    for row in others:
        if has_work(row):
            kept += 1
            continue
        row.status = Enrollment.Status.DROPPED
        row.save(update_fields=["status", "updated_at"])
        dropped += 1
    return {"enrolled": enrolled, "dropped": dropped, "kept": kept}


def place(meta: RequestMeta, record_: StudentRecord, number: int, *, change: bool = False) -> dict:
    """Puts the student in semester ``number`` of their plan and lets the term's courses
    follow. ``change``: the student changes a semester already chosen (once a term)."""
    from academic.models import Term

    level, semester = split(number)
    with transaction.atomic():
        locked = (
            StudentRecord.objects.select_for_update().select_related("program").get(pk=record_.pk)
        )
        old = {"level": locked.level, "semester": locked.semester}
        locked.level, locked.semester = level, semester
        locked.semester_chosen_at = timezone.now()
        fields = ["level", "semester", "semester_chosen_at", "updated_at"]
        if change:
            locked.semester_changed_term = Term.current()
            fields.append("semester_changed_term")
        locked.save(update_fields=fields)
        courses = follow_courses(locked)
        record(
            meta,
            "students.semester_changed" if change else "students.semester_chosen",
            locked,
            old=old,
            new={"level": level, "semester": semester, "plan_semester": number, **courses},
            department_id=locked.department_id,
        )
    return {"level": level, "semester": semester, **courses}


def choose(meta: RequestMeta, record_: StudentRecord | None, number: int) -> dict:
    """The signed-in student sets their own semester: the first time when asked, later only as
    a change the system admin allows, once a term. The department hears of a change."""
    from notifications import events

    if record_ is None:
        raise Conflict(gettext("This account has no student record."), code="not_a_student")
    config = SystemSettings.load()
    first = asked(record_, config)
    if not first and not may_change(record_, config):
        raise Conflict(
            gettext("You cannot change your semester now. Ask your department."),
            code="semester_locked",
        )
    check(record_.program, number)
    before = number_of(record_.level, record_.semester)
    result = place(meta, record_, number, change=not first)
    if not first and before != number:
        record_.refresh_from_db()
        events.semester_changed(record_, before, number)
    return result
