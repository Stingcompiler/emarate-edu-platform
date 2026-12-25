"""Exam building, server-timed attempts, grading and statistics (docs/05 §8.5)."""

from __future__ import annotations

import logging
import random
import statistics
from datetime import timedelta
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.db.models import Count, Max, Q
from django.utils import timezone
from django.utils.translation import gettext
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from academic.models import Enrollment
from audit.services import SYSTEM, RequestMeta, record, snapshot
from core.errors import Conflict, Invalid
from learning.access import for_offering
from learning.services import require
from notifications import events
from notifications.models import Category
from notifications.services import moved, notify_audience, renew_reminder
from students.models import StudentRecord

from .models import Choice, Exam, ExamAttempt, Question, StudentAnswer
from .question_types import REGISTRY

A = ExamAttempt.Status
OPEN_STATES = (A.IN_PROGRESS,)
DONE_STATES = (A.SUBMITTED, A.AUTO_SUBMITTED)


REMIND_BEFORE = timedelta(hours=1)  # exams.tasks.remind_exams_starting

log = logging.getLogger(__name__)


def _dept(exam: Exam) -> int:
    return exam.offering.course.department_id


def _editable(exam: Exam) -> None:
    # Questions change only while the exam is a draft (review 2026-11): publishing checked them
    # (problems()), and an edit after it could leave a question no attempt can be graded on.
    if exam.status != Exam.Status.DRAFT:
        raise Conflict(gettext("The exam is published; its questions are locked."), code="locked")


# ─── Building ─────────────────────────────────────────────────────────────


# After publishing, only these stay with whoever edits the course: anything else (the window,
# the length, when results and answers show) is closing or releasing the exam by another way,
# and a TA does neither (docs/03 §3.9).
_TEXT_FIELDS = {"title", "description"}


def _check_published(exam: Exam, changed: set[str], data: dict) -> None:
    """What publishing checked still holds after a change to a published exam; and the pass mark
    holds from the first attempt on, or students would pass and fail by different marks (owner,
    2026-12-25)."""
    if "pass_marks" in changed:
        if exam.attempts.exists():
            raise Conflict(
                gettext("Students have started this exam; its pass mark is locked."),
                code="pass_marks_locked",
            )
        if data["pass_marks"] > exam.total_marks:
            raise ValidationError(
                {"pass_marks": [gettext("The pass mark is above the total marks.")]}
            )
    if changed & {"duration_minutes", "opens_at", "closes_at"}:
        now = lambda field: data.get(field, getattr(exam, field))  # noqa: E731
        if now("duration_minutes") > (now("closes_at") - now("opens_at")).total_seconds() / 60:
            raise ValidationError(
                {"duration_minutes": [gettext("The attempt is longer than the window.")]}
            )


def save_exam(meta: RequestMeta, exam: Exam | None, **data) -> Exam:
    offering = data.get("offering") or exam.offering
    require(meta.actor, offering, "edit")
    with transaction.atomic():
        if exam is None:
            exam = Exam.objects.create(created_by=meta.actor, **data)
            record(meta, "exam.create", exam, new=snapshot(exam), department_id=_dept(exam))
            return exam
        if exam.status in (Exam.Status.CLOSED, Exam.Status.ARCHIVED):
            raise Conflict(gettext("A closed exam cannot change."), code="closed")
        changed = {field for field, value in data.items() if getattr(exam, field) != value}
        if (
            exam.status == Exam.Status.PUBLISHED
            and changed - _TEXT_FIELDS
            and not for_offering(meta.actor, exam.offering).publish
        ):
            raise PermissionDenied(
                gettext("The exam is published; its teacher changes its settings.")
            )
        if exam.status == Exam.Status.PUBLISHED:
            _check_published(exam, changed, data)
        old, opens, closes = snapshot(exam), exam.opens_at, exam.closes_at
        for field, value in data.items():
            setattr(exam, field, value)
        opening_moved = moved(opens, exam.opens_at)
        if opening_moved:
            renew_reminder(exam, exam.opens_at, REMIND_BEFORE)
        exam.save()
        record(meta, "exam.update", exam, old=old, new=snapshot(exam), department_id=_dept(exam))
        if (
            exam.status == Exam.Status.PUBLISHED
            and (opening_moved or moved(closes, exam.closes_at))
            and exam.closes_at > timezone.now()
        ):
            window = " إلى ".join(
                timezone.localtime(at).strftime("%Y-%m-%d %H:%M")
                for at in (exam.opens_at, exam.closes_at)
            )
            notify_audience(
                {"type": "offering", "ids": [exam.offering_id]},
                category=Category.COURSE,
                title=f"تغيّر موعد اختبار: {exam.title}",
                body=f"{exam.offering.course.name_ar} · من {window}",
                action_url=f"/exams/{exam.public_id}",
            )
    return exam


def save_question(
    meta: RequestMeta, exam: Exam, question: Question | None, *, choices=None, **data
) -> Question:
    require(meta.actor, exam.offering, "edit")
    require_questions(meta.actor, exam)
    _editable(exam)
    with transaction.atomic():
        if question is None:
            order = (exam.questions.aggregate(m=Max("order"))["m"] or 0) + 1
            question = Question.objects.create(exam=exam, order=data.pop("order", order), **data)
        else:
            for field, value in data.items():
                setattr(question, field, value)
            question.save()
        if choices is not None:
            question.choices.all().delete()
            Choice.objects.bulk_create(
                [Choice(question=question, order=i, **c) for i, c in enumerate(choices, start=1)]
            )
        record(
            meta,
            "exam.question_save",
            exam,
            new={"question": question.pk},
            department_id=_dept(exam),
        )
    return question


def delete_question(meta: RequestMeta, question: Question) -> None:
    exam = question.exam
    # A question goes with its exam: whoever may delete the exam (review 2026-10-25 R14; a
    # supervisor or a TA edits but never deletes, docs/03 §3.7, §3.9).
    found = require(meta.actor, exam.offering, "edit")
    if not found.can_delete(meta.actor, exam):
        raise PermissionDenied(gettext("You cannot delete questions of this exam."))
    _editable(exam)
    with transaction.atomic():
        record(
            meta,
            "exam.question_delete",
            exam,
            old={"question": question.pk},
            department_id=_dept(exam),
        )
        question.delete()


def reorder(meta: RequestMeta, exam: Exam, ids: list[int]) -> None:
    require(meta.actor, exam.offering, "edit")
    _editable(exam)
    existing = set(exam.questions.values_list("pk", flat=True))
    if set(ids) != existing or len(ids) != len(existing):
        raise ValidationError({"order": [gettext("List every question exactly once.")]})
    with transaction.atomic():
        for position, pk in enumerate(ids, start=1):
            Question.objects.filter(pk=pk).update(order=position)
        record(meta, "exam.reorder", exam, new={"order": ids}, department_id=_dept(exam))


def problems(exam: Exam) -> list[str]:
    """What stops publishing (shown in the builder as warnings)."""
    found = []
    questions = list(exam.questions.prefetch_related("choices"))
    if not questions:
        found.append(gettext("Add at least one question."))
    for index, q in enumerate(questions, start=1):
        for message in REGISTRY[q.type].validate(q, list(q.choices.all())):
            found.append(
                gettext("Question %(number)s: %(problem)s") % {"number": index, "problem": message}
            )
    total = sum((q.marks for q in questions), Decimal(0))
    if exam.pass_marks > total:
        found.append(gettext("The pass mark is above the total marks."))
    if exam.duration_minutes > (exam.closes_at - exam.opens_at).total_seconds() / 60:
        found.append(gettext("The attempt is longer than the window."))
    return found


def publish(meta: RequestMeta, exam: Exam) -> Exam:
    require(meta.actor, exam.offering, "publish")
    if exam.status != Exam.Status.DRAFT:
        raise Conflict(gettext("Only a draft can be published."), code="not_draft")
    found = problems(exam)
    if found:
        raise Invalid({"detail": found}, code="not_ready")
    with transaction.atomic():
        exam.status = Exam.Status.PUBLISHED
        exam.save(update_fields=["status", "updated_at"])
        record(meta, "exam.publish", exam, department_id=_dept(exam))
        opens = timezone.localtime(exam.opens_at).strftime("%Y-%m-%d %H:%M")
        notify_audience(
            {"type": "offering", "ids": [exam.offering_id]},
            category=Category.COURSE,
            title=f"اختبار جديد: {exam.title}",
            body=f"{exam.offering.course.name_ar} · يفتح {opens}",
            action_url=f"/exams/{exam.public_id}",
        )
    return exam


def close(meta: RequestMeta, exam: Exam) -> Exam:
    require(meta.actor, exam.offering, "publish")
    if exam.status != Exam.Status.PUBLISHED:
        raise Conflict(gettext("Only a published exam can be closed."), code="not_published")
    with transaction.atomic():
        for attempt in exam.attempts.filter(status=A.IN_PROGRESS):
            # Re-checked under the lock: an attempt invalidated or submitted since the list
            # was read keeps its state (review 2026-10-08, R03).
            locked = _locked(attempt)
            if locked.status == A.IN_PROGRESS:
                _finish(locked, A.AUTO_SUBMITTED)
        exam.status = Exam.Status.CLOSED
        exam.save(update_fields=["status", "updated_at"])
        record(meta, "exam.close", exam, department_id=_dept(exam))
    return exam


def release_results(meta: RequestMeta, exam: Exam, released: bool) -> Exam:
    require(meta.actor, exam.offering, "publish")
    opened = released and not exam.results_released
    with transaction.atomic():
        exam.results_released = released
        exam.save(update_fields=["results_released", "updated_at"])
        record(meta, "exam.release" if released else "exam.hide", exam, department_id=_dept(exam))
        # The other two modes show the result by themselves; this one waited for the teacher.
        if opened and exam.result_visibility == Exam.Visibility.MANUAL:
            events.exam_results_released(exam)
    return exam


def delete_exam(meta: RequestMeta, exam: Exam) -> None:
    found = require(meta.actor, exam.offering, "view_all")
    if not found.can_delete(meta.actor, exam):
        raise PermissionDenied(gettext("You cannot delete this exam."))
    if exam.attempts.exists():
        raise Conflict(gettext("Students attempted this exam; archive it instead."), code="in_use")
    with transaction.atomic():
        record(meta, "exam.delete", exam, old=snapshot(exam), department_id=_dept(exam))
        exam.delete()


# ─── Attempts ─────────────────────────────────────────────────────────────


def _student(user) -> StudentRecord:
    record_ = StudentRecord.objects.filter(user=user).first()
    if record_ is None:
        raise NotFound()
    return record_


def start(meta: RequestMeta, exam: Exam) -> ExamAttempt:
    require(meta.actor, exam.offering, "submit")
    student = _student(meta.actor)
    now = timezone.now()
    current = ExamAttempt.objects.filter(
        exam=exam, student_record=student, status=A.IN_PROGRESS
    ).first()
    if current is not None:
        return current  # resume after a closed tab or a lost connection
    if exam.status != Exam.Status.PUBLISHED:
        raise Invalid({"detail": [gettext("This exam is not open.")]}, code="not_open")
    if now < exam.opens_at:
        raise Invalid({"detail": [gettext("The exam has not opened yet.")]}, code="not_open")
    if now >= exam.closes_at:
        raise Invalid({"detail": [gettext("The exam window has closed.")]}, code="closed")
    used = ExamAttempt.objects.filter(exam=exam, student_record=student).count()
    if used >= exam.max_attempts:
        raise Conflict(gettext("No attempts left."), code="no_attempts")
    questions = list(exam.questions.prefetch_related("choices"))
    order = [q.pk for q in questions]
    rng = random.SystemRandom()
    if exam.shuffle_questions:
        rng.shuffle(order)
    choice_orders = {}
    for q in questions:
        ids = [c.pk for c in q.choices.all()]
        if exam.shuffle_choices:
            rng.shuffle(ids)
        choice_orders[str(q.pk)] = ids
    try:
        with transaction.atomic():
            attempt = ExamAttempt.objects.create(
                exam=exam,
                student_record=student,
                attempt_no=used + 1,
                started_at=now,
                deadline_at=min(now + timedelta(minutes=exam.duration_minutes), exam.closes_at),
                question_order=order,
                choice_orders=choice_orders,
            )
            record(meta, "exam.attempt_start", attempt, department_id=_dept(exam))
    except IntegrityError:
        # A double tap raced us: return the attempt the other request created.
        return ExamAttempt.objects.get(exam=exam, student_record=student, status=A.IN_PROGRESS)
    return attempt


def own_attempt(user, public_id) -> ExamAttempt:
    attempt = (
        ExamAttempt.objects.select_related("exam__offering__course", "student_record")
        .filter(public_id=public_id, student_record__user=user)
        .first()
    )
    if attempt is None:
        raise NotFound()
    return attempt


def require_readable(attempt: ExamAttempt) -> None:
    """The student's own copy of the questions: closed with the exams while they are suspended
    (docs/03 §3.14), and once a course they left has their attempt still running."""
    if attempt.student_record.status != StudentRecord.Status.ACTIVE:
        raise PermissionDenied(gettext("Your student record is suspended."))
    if (
        attempt.status == A.IN_PROGRESS
        and not Enrollment.objects.filter(
            offering_id=attempt.exam.offering_id,
            student_record=attempt.student_record,
            status=Enrollment.Status.ACTIVE,
        ).exists()
    ):
        raise PermissionDenied(gettext("You are no longer enrolled in this course."))


def _open_for_writing(attempt: ExamAttempt, now) -> None:
    if attempt.status != A.IN_PROGRESS:
        raise Conflict(gettext("This attempt was already submitted."), code="submitted")
    if now > attempt.deadline_at + timedelta(seconds=attempt.exam.grace_seconds):
        raise Invalid({"detail": [gettext("Time is up.")]}, code="time_up")


def _locked(attempt: ExamAttempt) -> ExamAttempt:
    """The attempt row, locked for this transaction and re-read: every writer (save, submit,
    close, extend, reopen) takes this lock, so none acts on a state another just changed
    (review 2026-10-04, C1/C8)."""
    return (
        ExamAttempt.objects.select_for_update()
        .select_related("exam", "student_record")
        .get(pk=attempt.pk)
    )


def save_answer(meta: RequestMeta, attempt: ExamAttempt, question_id: int, answer) -> StudentAnswer:
    with transaction.atomic():
        return _save_answer(_locked(attempt), question_id, answer)


def _save_answer(attempt: ExamAttempt, question_id: int, answer) -> StudentAnswer:
    now = timezone.now()
    if attempt.student_record.status != StudentRecord.Status.ACTIVE:
        # Suspended mid-exam: no more answers (review C2); what was saved stays.
        raise PermissionDenied(gettext("Your student record is suspended."))
    if not Enrollment.objects.filter(
        offering_id=attempt.exam.offering_id,
        student_record=attempt.student_record,
        status=Enrollment.Status.ACTIVE,
    ).exists():
        # Withdrawn from the course mid-exam: same rule as a suspension (review 2026-10-08, R04).
        raise PermissionDenied(gettext("You are no longer enrolled in this course."))
    # Checked after the lock: a submit that committed first wins and this save is refused.
    _open_for_writing(attempt, now)
    if question_id not in attempt.question_order:
        raise NotFound()
    question = Question.objects.prefetch_related("choices").get(pk=question_id)
    if not attempt.exam.allow_backtrack:
        position = attempt.question_order.index(question_id)
        answered = attempt.answers.values_list("question_id", flat=True)
        furthest = max((attempt.question_order.index(q) for q in answered), default=-1)
        if position < furthest:
            raise Invalid(
                {"detail": [gettext("Going back is not allowed in this exam.")]},
                code="no_backtrack",
            )
    try:
        clean = None if answer is None else REGISTRY[question.type].clean_answer(question, answer)
    except ValueError as error:
        raise ValidationError({"answer": [str(error)]}) from None
    row, _ = StudentAnswer.objects.update_or_create(
        attempt=attempt, question=question, defaults={"answer": clean, "saved_at": now}
    )
    ExamAttempt.objects.filter(pk=attempt.pk).update(last_saved_at=now)
    return row


def record_signal(attempt: ExamAttempt, kind: str) -> ExamAttempt:
    if kind not in ("blur", "offline"):
        raise ValidationError({"kind": [gettext("Unknown signal.")]})
    if attempt.status == A.IN_PROGRESS:
        meta = dict(attempt.client_meta)
        meta[kind] = int(meta.get(kind, 0)) + 1
        attempt.client_meta = meta
        attempt.save(update_fields=["client_meta", "updated_at"])
    return attempt


def _grade(attempt: ExamAttempt) -> None:
    questions = {q.pk: q for q in attempt.exam.questions.prefetch_related("choices")}
    answers = {a.question_id: a for a in attempt.answers.all()}
    # Written in two statements, not one save per question (review 2026-12-16, L5-002): a
    # 100-question exam submitted by hundreds of students at the bell was ~100 writes each.
    created, changed = [], []
    for qid in attempt.question_order:
        question = questions.get(qid)
        if question is None:
            continue
        row = answers.get(qid) or StudentAnswer(
            attempt=attempt, question=question, saved_at=timezone.now()
        )
        if row.graded_by_id:  # a teacher's manual mark stays
            continue
        graded = (
            REGISTRY[question.type].grade(question, row.answer) if row.answer is not None else None
        )
        row.is_correct = graded.is_correct if graded else False
        row.marks_awarded = graded.marks if graded else Decimal(0)
        row.needs_manual = bool(graded and graded.needs_manual)
        (changed if row.pk else created).append(row)
    StudentAnswer.objects.bulk_create(created)
    StudentAnswer.objects.bulk_update(changed, ["is_correct", "marks_awarded", "needs_manual"])
    _total(attempt)


def _total(attempt: ExamAttempt) -> None:
    rows = list(attempt.answers.all())
    attempt.score = sum((r.marks_awarded or Decimal(0) for r in rows), Decimal(0))
    pending = any(r.needs_manual for r in rows)
    attempt.passed = None if pending else attempt.score >= attempt.exam.pass_marks
    attempt.save(update_fields=["score", "passed", "updated_at"])


def _finish(attempt: ExamAttempt, status: str) -> ExamAttempt:
    attempt.status = status
    attempt.submitted_at = timezone.now()
    attempt.save(update_fields=["status", "submitted_at", "updated_at"])
    _grade(attempt)
    return attempt


def submit(meta: RequestMeta, attempt: ExamAttempt) -> ExamAttempt:
    """Idempotent: submitting twice returns the same graded attempt."""
    if attempt.status in DONE_STATES:
        return attempt
    if attempt.status != A.IN_PROGRESS:
        raise Conflict(gettext("This attempt is closed."), code="closed")
    with transaction.atomic():
        locked = ExamAttempt.objects.select_for_update().get(pk=attempt.pk)
        if locked.status != A.IN_PROGRESS:
            return locked
        late = timezone.now() > locked.deadline_at + timedelta(seconds=locked.exam.grace_seconds)
        _finish(locked, A.AUTO_SUBMITTED if late else A.SUBMITTED)
        record(
            meta,
            "exam.attempt_submit",
            locked,
            new={"score": str(locked.score)},
            department_id=_dept(locked.exam),
        )
    return locked


def _auto_submit(attempt: ExamAttempt, now) -> int:
    with transaction.atomic():
        locked = _locked(attempt)
        # Re-checked under the lock: the student may have submitted, or the teacher extended
        # the time, since the list was read.
        grace = timedelta(seconds=locked.exam.grace_seconds)
        if locked.status != A.IN_PROGRESS or now <= locked.deadline_at + grace:
            return 0
        _finish(locked, A.AUTO_SUBMITTED)
        # In the log like a student's own submission (review 2026-10-25 R25).
        record(
            SYSTEM,
            "exam.attempt_auto_submit",
            locked,
            new={"score": str(locked.score)},
            department_id=_dept(locked.exam),
        )
    return 1


def close_expired() -> int:
    """Beat, every minute: submit attempts past deadline + grace; close ended exams."""
    now = timezone.now()
    count = 0
    # Only attempts already past their deadline are read (the deadline_at index; review
    # 2026-12-16 L2-004): grace is never negative, so none past deadline + grace is left out.
    overdue = ExamAttempt.objects.filter(status=A.IN_PROGRESS, deadline_at__lt=now)
    for attempt in overdue.select_related("exam"):
        if now > attempt.deadline_at + timedelta(seconds=attempt.exam.grace_seconds):
            try:
                count += _auto_submit(attempt, now)
            except Exception:
                # One attempt that cannot be graded never holds up the others or the closing
                # of ended exams (review 2026-11): logged, retried on the next run.
                log.exception("auto-submit failed for attempt %s", attempt.pk)
    ended = Exam.objects.filter(
        status=Exam.Status.PUBLISHED, closes_at__lt=now - timedelta(minutes=5)
    ).select_related("offering__course")
    for exam in ended:
        with transaction.atomic():
            if Exam.objects.filter(pk=exam.pk, status=Exam.Status.PUBLISHED).update(
                status=Exam.Status.CLOSED
            ):
                record(SYSTEM, "exam.auto_close", exam, department_id=_dept(exam))
    return count


# ─── Teacher actions on an attempt ────────────────────────────────────────


def extend(meta: RequestMeta, attempt: ExamAttempt, minutes: int) -> ExamAttempt:
    require(meta.actor, attempt.exam.offering, "edit")
    with transaction.atomic():
        attempt = _locked(attempt)
        if attempt.status != A.IN_PROGRESS:
            raise Conflict(gettext("Only a running attempt can be extended."), code="not_running")
        attempt.deadline_at += timedelta(minutes=minutes)
        attempt.save(update_fields=["deadline_at", "updated_at"])
        record(
            meta,
            "exam.attempt_extend",
            attempt,
            new={"minutes": minutes},
            department_id=_dept(attempt.exam),
        )
    return attempt


def reopen(meta: RequestMeta, attempt: ExamAttempt, minutes: int, reason: str) -> ExamAttempt:
    require(meta.actor, attempt.exam.offering, "publish")
    if not reason.strip():
        raise ValidationError({"reason": [gettext("A reason is required.")]})
    with transaction.atomic():
        attempt = _locked(attempt)
        if attempt.status not in DONE_STATES:
            raise Conflict(
                gettext("Only a submitted attempt can be reopened."), code="not_submitted"
            )
        if ExamAttempt.objects.filter(
            exam=attempt.exam, student_record=attempt.student_record, status=A.IN_PROGRESS
        ).exists():
            raise Conflict(gettext("The student has another attempt running."), code="running")
        attempt.status = A.IN_PROGRESS
        attempt.submitted_at = None
        attempt.deadline_at = timezone.now() + timedelta(minutes=minutes)
        attempt.save(update_fields=["status", "submitted_at", "deadline_at", "updated_at"])
        record(
            meta,
            "exam.attempt_reopen",
            attempt,
            new={"minutes": minutes, "reason": reason},
            department_id=_dept(attempt.exam),
        )
    return attempt


def invalidate(meta: RequestMeta, attempt: ExamAttempt, reason: str) -> ExamAttempt:
    require(meta.actor, attempt.exam.offering, "publish")
    if not reason.strip():
        raise ValidationError({"reason": [gettext("A reason is required.")]})
    with transaction.atomic():
        attempt = _locked(attempt)  # the same lock as save, submit, close and extend (R03)
        attempt.status = A.INVALIDATED
        attempt.invalidation_reason = reason
        attempt.passed = False
        attempt.save(update_fields=["status", "invalidation_reason", "passed", "updated_at"])
        record(
            meta,
            "exam.attempt_invalidate",
            attempt,
            new={"reason": reason},
            department_id=_dept(attempt.exam),
        )
    return attempt


def grade_answer(meta: RequestMeta, answer: StudentAnswer, marks: Decimal) -> StudentAnswer:
    attempt = answer.attempt
    require(meta.actor, attempt.exam.offering, "grade")
    require_questions(meta.actor, attempt.exam)
    if not 0 <= marks <= answer.question.marks:
        raise ValidationError(
            {"marks": [gettext("Between 0 and %(marks)s.") % {"marks": answer.question.marks}]}
        )
    with transaction.atomic():
        # The same lock as invalidate (R03), and the state read under it (review 2026-10-25 R16):
        # a grade made from a copy loaded before an invalidation never makes that attempt pass.
        attempt = _locked(attempt)
        if attempt.status == A.INVALIDATED:
            raise Conflict(gettext("This attempt was invalidated."), code="invalidated")
        if attempt.status not in DONE_STATES:
            raise Conflict(gettext("Grade after the attempt is submitted."), code="not_submitted")
        answer = StudentAnswer.objects.select_related("question").get(pk=answer.pk)
        waited = answer.needs_manual
        answer.marks_awarded = marks
        answer.is_correct = marks == answer.question.marks
        answer.needs_manual = False
        answer.graded_by = meta.actor
        answer.graded_at = timezone.now()
        answer.save()
        _total(attempt)
        record(
            meta,
            "exam.answer_grade",
            attempt,
            new={"question": answer.question_id, "marks": str(marks)},
            department_id=_dept(attempt.exam),
        )
        # Told once, when the last answer waiting for the teacher is graded, and only when the
        # student can open the result (docs/03 §8 «تصحيح»).
        if waited and attempt.passed is not None and result_visible(attempt):
            events.exam_graded(attempt)
    return answer


# ─── What students may see; statistics ────────────────────────────────────


def result_visible(attempt: ExamAttempt) -> bool:
    exam = attempt.exam
    if attempt.status not in DONE_STATES:
        return False
    if exam.result_visibility == Exam.Visibility.IMMEDIATE:
        return True
    if exam.result_visibility == Exam.Visibility.AFTER_CLOSE:
        return is_over(exam)
    return exam.results_released


def still_open(exam: Exam) -> bool:
    return exam.status == Exam.Status.PUBLISHED and timezone.now() < exam.closes_at


def is_over(exam: Exam) -> bool:
    """Nobody can sit the exam any more: it has closed, and whoever was given more time or a
    reopened attempt has finished. The correct answers show only then, whatever the visibility
    of the result (owner, 2026-12-25)."""
    if exam.status == Exam.Status.DRAFT or still_open(exam):
        return False
    # One past deadline + grace can no longer write and does not hold the others back.
    over = timezone.now() - timedelta(seconds=exam.grace_seconds)
    return not exam.attempts.filter(status=A.IN_PROGRESS, deadline_at__gte=over).exists()


def require_questions(user, exam: Exam) -> None:
    """A TA who studies the course sits its exams: its questions and answers open to them, to
    read, write or grade, once it is over (owner, 2026-12-25). They grade as before after that."""
    found = for_offering(user, exam.offering)
    if found.submit and not found.publish and not is_over(exam):
        raise PermissionDenied(
            gettext("You study this course: its exam opens to you as staff once it is over.")
        )


def stats(exam: Exam) -> dict:
    attempts = [a for a in exam.attempts.all() if a.status in DONE_STATES and a.score is not None]
    scores = [a.score for a in attempts]
    durations = [
        (a.submitted_at - a.started_at).total_seconds() for a in attempts if a.submitted_at
    ]
    decided = [a for a in attempts if a.passed is not None]
    questions = list(exam.questions.all())
    # One grouped query for every question (review 2026-12-16, L5-001: it was two per question).
    # An answer still waiting for the teacher is neither right nor wrong yet (exam test
    # 2026-11-01: an ungraded essay read as the hardest question, 0%).
    counts = {
        row["question"]: (row["total"], row["right"])
        for row in StudentAnswer.objects.filter(attempt__in=attempts, needs_manual=False)
        .values("question")
        .annotate(total=Count("id"), right=Count("id", filter=Q(is_correct=True)))
    }
    rates = []
    for q in questions:
        total, right = counts.get(q.pk, (0, 0))
        rates.append(
            {
                "question": q.pk,
                "order": q.order,
                "text": q.text[:120],
                "correct_rate": round(right / total, 3) if total else None,
            }
        )
    return {
        "attempts": len(attempts),
        "students": exam.offering.enrollments.filter(status="active").count(),
        "average": round(sum(scores) / len(scores), 2) if scores else None,
        "median": statistics.median(scores) if scores else None,
        # Of the attempts already decided: one waiting for grading has not failed.
        "pass_rate": round(sum(1 for a in decided if a.passed) / len(decided), 3)
        if decided
        else None,
        "average_seconds": round(sum(durations) / len(durations)) if durations else None,
        "questions": sorted(
            rates, key=lambda r: (r["correct_rate"] is None, r["correct_rate"] or 0)
        ),
        "needs_manual": StudentAnswer.objects.filter(attempt__exam=exam, needs_manual=True).count(),
    }
