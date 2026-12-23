"""The programme's tracks: what a student asks for, and who decides (owner, 2026-12-23).

Administrative sciences, for one, studies semesters 1–4 together; from the fifth, some take
management and some accounting. The student stays in the programme. They name the track they want
from the semester before it starts; whoever manages them (``students.manage``: the programme's or
the department's head, the head registrar) decides, one student or many at once. Until then they
take the common courses, and wait on the list this module gives.
"""

from __future__ import annotations

from django.db import transaction
from django.db.models import F, Q
from django.utils.translation import gettext
from rest_framework.exceptions import PermissionDenied, ValidationError

from accounts import rbac
from audit.services import RequestMeta, record
from core.errors import Conflict
from organization.models import ProgramTrack

from . import placement
from .models import StudentRecord


def due(record_: StudentRecord) -> bool:
    """Whether it is time for this student's track: from the semester before the tracks start."""
    start = record_.program.tracks_from_semester
    return (
        start is not None
        and record_.status == StudentRecord.Status.ACTIVE
        and placement.number_of(record_.level, record_.semester) >= start - 1
    )


def may_wish(record_: StudentRecord) -> bool:
    return record_.track_id is None and due(record_)


def wish(meta: RequestMeta, record_: StudentRecord | None, track: ProgramTrack | None) -> None:
    """The signed-in student names the track they want, or takes it back, until it is decided."""
    if record_ is None:
        raise Conflict(gettext("This account has no student record."), code="not_a_student")
    with transaction.atomic():
        locked = (
            StudentRecord.objects.select_for_update(of=("self",))
            .select_related("program", "track_wish")
            .get(pk=record_.pk)
        )
        if locked.track_id is not None:
            raise Conflict(
                gettext("Your track is decided. Ask your department to change it."),
                code="track_decided",
            )
        if not due(locked):
            raise Conflict(gettext("It is not time to choose a track yet."), code="track_not_due")
        if track is not None and track.program_id != locked.program_id:
            raise ValidationError({"track": [gettext("This track belongs to another programme.")]})
        old = locked.track_wish
        if old == track:
            return
        locked.track_wish = track
        locked.save(update_fields=["track_wish", "updated_at"])
        record(
            meta,
            "students.track_wish",
            locked,
            old={"track": old.name_ar if old else None},
            new={"track": track.name_ar if track else None},
            department_id=locked.department_id,
        )


def of_age(queryset):
    """The active students whose programme's tracks have started or start next semester."""
    return queryset.annotate(plan_semester=F("level") * 2 - 2 + F("semester")).filter(
        status=StudentRecord.Status.ACTIVE,
        program__tracks_from_semester__isnull=False,
        plan_semester__gte=F("program__tracks_from_semester") - 1,
    )


def listed(user, *, program: int | None = None, state: str = "waiting", search: str = ""):
    """The students this user may decide for: waiting for a track, or with one."""
    rows = rbac.scope_for(user, "students.manage").filter(
        StudentRecord.objects.select_related("program", "track", "track_wish"),
        "department",
        "program",
    )
    rows = of_age(rows).filter(track__isnull=state == "waiting")
    if program is not None:
        rows = rows.filter(program=program)
    if search:
        rows = rows.filter(
            Q(full_name_ar__icontains=search) | Q(university_number__icontains=search)
        )
    return rows.order_by("program__name_ar", "university_number")


def _term_follows(student: StudentRecord) -> dict:
    """The current term's courses follow the track: into its own, out of the other tracks' the
    platform had enrolled them in. The common ones are left alone, whatever semester they are
    of: after promotion the student already stands in the next one."""
    from academic.models import Course, Enrollment, Term

    term = Term.current()
    if term is None or term.status == Term.Status.CLOSED:
        return {"enrolled": 0, "dropped": 0}
    dropped = 0
    others = Enrollment.objects.filter(
        student_record=student,
        offering__term=term,
        offering__course__in=Course.objects.filter(tracks__isnull=False),
        status=Enrollment.Status.ACTIVE,
        source__in=[Enrollment.Source.BULK, Enrollment.Source.AUTO],
    ).exclude(offering__course__in=Course.objects.filter(tracks=student.track_id))
    for row in others.select_related("offering"):
        if not placement.has_work(row):
            row.status = Enrollment.Status.DROPPED
            row.save(update_fields=["status", "updated_at"])
            dropped += 1
    return {"enrolled": placement.enroll_in_place(student, term), "dropped": dropped}


def decide(meta: RequestMeta, ids: list, track: ProgramTrack | None) -> int:
    """Puts these students in ``track``, or back among those waiting (None). All or none."""
    from notifications import events

    with transaction.atomic():
        students = list(
            StudentRecord.objects.select_for_update(of=("self",))
            .select_related("program", "track", "user")
            .filter(public_id__in=ids)
            .order_by("pk")
        )
        # One who is not theirs reads as one who does not exist.
        if len(students) != len({str(i) for i in ids}) or not all(
            rbac.can_for(meta.actor, "students.manage", s) for s in students
        ):
            raise PermissionDenied(gettext("Some of these students are not yours to manage."))
        for student in students:
            if track is not None and track.program_id != student.program_id:
                raise ValidationError(
                    {"track": [gettext("This track belongs to another programme.")]}
                )
            if track is not None and not due(student):
                raise ValidationError(
                    {
                        "students": [
                            gettext("It is not time to choose a track for %(name)s yet.")
                            % {"name": student.full_name_ar}
                        ]
                    }
                )
        changed = [s for s in students if s.track_id != (track.pk if track else None)]
        for student in changed:
            old = student.track
            student.track = track
            student.track_wish = None
            student.save(update_fields=["track", "track_wish", "updated_at"])
            courses = _term_follows(student)
            record(
                meta,
                "students.track",
                student,
                old={"track": old.name_ar if old else None},
                new={"track": track.name_ar if track else None, **courses},
                department_id=student.department_id,
            )
            if track is not None:
                events.track_decided(student)
    return len(changed)
