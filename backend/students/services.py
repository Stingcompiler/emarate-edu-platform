"""Writes on student records outside the import (owner 2026-09-29).

A department manager or supervisor adds, corrects and (manager only) deletes the
records of their own department; the head registrar and the system admin
everywhere. Every write is audited. Deleting is for a record added by mistake:
a record with an account or any academic history (enrolments, results, exam
attempts, an application) cannot be deleted.
"""

from __future__ import annotations

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.utils import timezone
from django.utils.translation import gettext
from rest_framework.exceptions import PermissionDenied, ValidationError

from accounts import rbac
from audit.services import RequestMeta, record, snapshot
from core.errors import Conflict

from .models import StudentRecord, UniversityNumberSequence


def issue_university_number(program) -> str:
    """The next number like 26-IT-0117 for ``program``'s department. Call inside a transaction."""
    department = program.department
    # The college's year, not UTC's: in Khartoum the new year starts two hours earlier (review
    # 2026-12-16 L3-002).
    year = timezone.localtime().year % 100
    sequence, _ = UniversityNumberSequence.objects.select_for_update().get_or_create(
        college=department.college, year=year, prefix=department.code
    )
    while True:
        sequence.last_value += 1
        number = f"{year:02d}-{department.code}-{sequence.last_value:04d}"
        if not StudentRecord.objects.filter(university_number=number).exists():
            sequence.save(update_fields=["last_value"])
            return number


def _require(
    meta: RequestMeta, capability: str, department_id: int, program_id: int | None = None
) -> None:
    """``program_id``: the student's programme — its head acts there (owner, 2026-11-13)."""
    if not rbac.can(meta.actor, capability, department_id, program_id):
        raise PermissionDenied(gettext("Outside your department scope."))


def _check_level(program, level: int) -> None:
    if not 1 <= level <= program.levels_count:
        raise ValidationError(
            {
                "level": gettext("level: must be between 1 and %(levels_count)s")
                % {"levels_count": program.levels_count}
            }
        )


def current_semester() -> int:
    """The semester of the current term (1 or 2); 1 when there is none."""
    from academic.models import Term

    term = Term.current()
    return 2 if term is not None and term.order == 2 else 1


def _check_semester(semester: int) -> None:
    if semester not in (1, 2):
        raise ValidationError({"semester": gettext("The semester is 1 or 2.")})


def create_record(meta: RequestMeta, **data) -> StudentRecord:
    program = data["program"]
    _require(meta, "students.manage", program.department_id, program.pk)
    _check_level(program, data["level"])
    data.setdefault("semester", current_semester())
    _check_semester(data["semester"])
    # Added by hand: the staff member chose the level and semester, so the student is not
    # asked for them at sign-in (owner, 2026-12-06; an imported record's student is).
    data.setdefault("semester_chosen_at", timezone.now())
    with transaction.atomic():
        number = data.pop("university_number", "") or issue_university_number(program)
        if StudentRecord.objects.filter(university_number=number).exists():
            raise ValidationError({"university_number": gettext("This number is already in use.")})
        try:
            obj = StudentRecord.objects.create(university_number=number, **data)
        except IntegrityError as error:
            raise ValidationError(
                {"university_number": gettext("This number is already in use.")}
            ) from error
        record(meta, "students.create", obj, new=snapshot(obj), department_id=obj.department_id)
    return obj


def update_record(meta: RequestMeta, obj: StudentRecord, **data) -> StudentRecord:
    _require(meta, "students.manage", obj.department_id, obj.program_id)
    program = data.get("program", obj.program)
    if program.pk != obj.program_id:
        # Moving a student to another programme needs scope there too: another department's
        # for a department role, another programme's for a programme head.
        _require(meta, "students.manage", program.department_id, program.pk)
    _check_level(program, data.get("level", obj.level))
    _check_semester(data.get("semester", obj.semester))
    number = data.pop("university_number", "")
    if number and number != obj.university_number:
        if obj.user_id is not None:
            # The number is how the student signs in; it changes only before activation.
            raise ValidationError(
                {"university_number": gettext("The student has activated an account with it.")}
            )
        if StudentRecord.objects.exclude(pk=obj.pk).filter(university_number=number).exists():
            raise ValidationError({"university_number": gettext("This number is already in use.")})
        data["university_number"] = number
    old = snapshot(obj)
    placed = (data.get("level", obj.level), data.get("semester", obj.semester)) != (
        obj.level,
        obj.semester,
    )
    with transaction.atomic():
        if program.pk != obj.program_id:
            # The track was the other programme's (owner, 2026-12-23).
            obj.track = obj.track_wish = None
        for field, value in data.items():
            setattr(obj, field, value)
        if placed and obj.semester_chosen_at is None:
            # Staff corrected the student's place: it is chosen, the student is not asked.
            obj.semester_chosen_at = timezone.now()
        obj.save()
        if obj.user_id is not None and {"full_name_ar", "full_name_en"} & set(data):
            # The account shows the record's name (owner, 2026-11-08): they never disagree.
            get_user_model().objects.filter(pk=obj.user_id).update(
                full_name_ar=obj.full_name_ar, full_name_en=obj.full_name_en
            )
        record(
            meta,
            "students.update",
            obj,
            old=old,
            new=snapshot(obj),
            department_id=obj.department_id,
        )
    return obj


def delete_record(meta: RequestMeta, obj: StudentRecord) -> None:
    _require(meta, "students.delete", obj.department_id, obj.program_id)
    history = (
        obj.user_id is not None
        or obj.enrollments.exists()
        or obj.results.exists()
        or obj.exam_attempts.exists()
    )
    if history:
        raise Conflict(
            gettext(
                "This student has an account or academic history; it cannot be deleted. "
                "Ask student affairs to change the status instead."
            ),
            code="has_history",
        )
    old = snapshot(obj)
    department_id = obj.department_id
    try:
        with transaction.atomic():
            record(meta, "students.delete", obj, old=old, department_id=department_id)
            obj.delete()
    except ProtectedError as error:
        raise Conflict(
            gettext(
                "This student has an account or academic history; it cannot be deleted. "
                "Ask student affairs to change the status instead."
            ),
            code="has_history",
        ) from error


FINISHED = frozenset({StudentRecord.Status.GRADUATED, StudentRecord.Status.WITHDRAWN})


def set_finished(
    meta: RequestMeta, student: StudentRecord, *, status: str, reason: str
) -> StudentRecord:
    """Record that a student graduated or withdrew, or that this was recorded by mistake
    (``active``): the head registrar's (owner, 2026-12-23). Suspending and reinstating stay with
    student affairs (``student_affairs.services.set_student_status``), so a suspended student is
    reinstated there first: nobody lifts a suspension by way of this."""
    from notifications import events

    if not rbac.can(meta.actor, "students.finish"):
        raise PermissionDenied()
    if status not in FINISHED | {StudentRecord.Status.ACTIVE}:
        raise ValidationError({"status": [gettext("Choose graduated, withdrawn or active.")]})
    if not reason.strip():
        raise ValidationError({"reason": [gettext("A reason is required.")]})
    with transaction.atomic():
        # Locked: the student may be moving the account to a new record right now
        # (accounts.services._check_move reads this status under the same lock).
        student = (
            StudentRecord.objects.select_for_update(of=("self",))
            .select_related("program", "department")
            .get(pk=student.pk)
        )
        old = student.status
        if old == status:
            raise Conflict(gettext("The student already has this status."), code="no_change")
        if old == StudentRecord.Status.SUSPENDED:
            raise Conflict(
                gettext("The student is suspended. Student affairs reinstates them first."),
                code="suspended",
            )
        if student.account_moved_at is not None:
            raise Conflict(
                gettext("The student's account has moved to a newer record; this one is closed."),
                code="account_moved",
            )
        student.status = status
        student.save(update_fields=["status", "updated_at"])
        record(
            meta,
            "students.finish" if status in FINISHED else "students.finish_undo",
            student,
            old={"status": old},
            new={"status": status, "reason": reason},
            department_id=student.department_id,
        )
        title = {
            StudentRecord.Status.GRADUATED: "سُجّل تخرّج طالب لديكم",
            StudentRecord.Status.WITHDRAWN: "سُجّل انسحاب طالب لديكم",
        }.get(status, "أُعيد طالب لديكم إلى «منتظم»")
        events.student_matter(student, title, f"/students/{student.public_id}", by=meta.actor)
    return student
