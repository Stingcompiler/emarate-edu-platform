"""Commit, publish and correct results; the student's view with GPA."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from django.db import IntegrityError, models, transaction
from django.utils import timezone
from django.utils.translation import gettext
from rest_framework.exceptions import PermissionDenied, ValidationError

from academic.models import Course, for_track
from accounts import rbac
from audit.services import RequestMeta, record
from core.errors import Conflict
from notifications import events
from notifications.models import Category
from notifications.services import notify

from .models import (
    AcademicResult,
    GradingScale,
    ResultCorrection,
    ResultDisplaySettings,
    ResultImportBatch,
    ResultImportRow,
    TermResultRelease,
)

B = ResultImportBatch.Status


def _dept(batch: ResultImportBatch) -> int | None:
    return batch.department_id


def require_batch_scope(user, batch: ResultImportBatch, capability: str = "results.manage") -> None:
    scope = rbac.scope_for(user, capability)
    allowed = (
        scope.everything
        if batch.department_id is None
        else scope.allows(batch.department_id, batch.program_id)
    )
    if not allowed:
        raise PermissionDenied(gettext("Outside your results scope."))


def _locked(batch: ResultImportBatch, allowed, message: str, code: str) -> ResultImportBatch:
    """The batch row, locked, in one of ``allowed``: a double click or two people at once see
    the second request refused instead of publishing (and notifying) twice, or a commit racing a
    delete (review 2026-12-16 L1-003; the students import does the same, R18). Call inside a
    transaction."""
    locked = ResultImportBatch.objects.select_for_update().filter(pk=batch.pk).first()
    if locked is None or locked.status not in allowed:
        raise Conflict(message, code=code)
    return locked


def commit(meta: RequestMeta, batch: ResultImportBatch) -> ResultImportBatch:
    require_batch_scope(meta.actor, batch)
    closed = gettext("This batch was already committed or rejected.")
    if batch.status not in (B.VALIDATED, B.HAS_ERRORS):
        raise Conflict(closed, code="batch_closed")
    try:
        with transaction.atomic():
            batch = _locked(batch, (B.VALIDATED, B.HAS_ERRORS), closed, "batch_closed")
            rows = batch.rows.filter(action=ResultImportRow.Action.CREATE).select_related(
                "offering"
            )
            results = [
                AcademicResult(
                    student_record_id=row.student_record_id,
                    offering_id=row.offering_id,
                    term_id=batch.term_id,
                    score=Decimal(row.normalized["score"])
                    if row.normalized["score"] is not None
                    else None,
                    letter=row.normalized["letter"],
                    grade_points=Decimal(row.normalized["grade_points"]),
                    status=row.normalized["status"],
                    import_batch=batch,
                )
                for row in rows
            ]
            AcademicResult.objects.bulk_create(results, batch_size=1000)
            batch.status = B.COMMITTED
            batch.committed_at = timezone.now()
            batch.summary = {**batch.summary, "committed": len(results)}
            batch.save(update_fields=["status", "committed_at", "summary", "updated_at"])
            record(meta, "results.commit", batch, new=batch.summary, department_id=_dept(batch))
    except IntegrityError:
        raise Conflict(
            gettext(
                "Some students got a result from another batch meanwhile. Upload the file again."
            ),
            code="conflict",
        ) from None
    return batch


def set_published(
    meta: RequestMeta, batch: ResultImportBatch, published: bool
) -> ResultImportBatch:
    require_batch_scope(meta.actor, batch)
    allowed = (B.COMMITTED, B.UNPUBLISHED) if published else (B.PUBLISHED,)
    message = gettext("Commit the batch first.") if published else gettext("Not published.")
    if batch.status not in allowed:
        raise Conflict(message, code="bad_state")
    now = timezone.now()
    with transaction.atomic():
        batch = _locked(batch, allowed, message, "bad_state")
        results = AcademicResult.objects.filter(import_batch=batch)
        if published:
            results.update(is_published=True, published_at=now, published_by=meta.actor)
        else:
            results.update(is_published=False)
        batch.status = B.PUBLISHED if published else B.UNPUBLISHED
        batch.published_at = now if published else batch.published_at
        batch.save(update_fields=["status", "published_at", "updated_at"])
        record(
            meta,
            "results.publish" if published else "results.unpublish",
            batch,
            department_id=_dept(batch),
        )
        if published:
            from django.contrib.auth import get_user_model

            # Only those who find something when they open the page.
            readers = visible_to_students(results).values("student_record__user_id")
            users = get_user_model().objects.filter(pk__in=readers, is_active=True)
            notify(
                users,
                category=Category.RESULTS,
                title=f"نُشرت نتائج {batch.term.name_ar}",
                body="اطّلع على نتائجك في البوابة.",
                action_url="/results",
                channels=["inapp", "push", "email"],
            )
    return batch


def reject(meta: RequestMeta, batch: ResultImportBatch) -> None:
    """Only an uncommitted batch can be removed (docs/03 §3.4), and not by a supervisor."""
    require_batch_scope(meta.actor, batch, "results.delete")
    message = gettext("A committed batch cannot be deleted; unpublish it instead.")
    if batch.status not in (B.VALIDATED, B.HAS_ERRORS):
        raise Conflict(message, code="committed")
    with transaction.atomic():
        batch = _locked(batch, (B.VALIDATED, B.HAS_ERRORS), message, "committed")
        record(meta, "results.import_delete", batch, old=batch.summary, department_id=_dept(batch))
        batch.delete()


# ─── Corrections ──────────────────────────────────────────────────────────


def _values(result: AcademicResult) -> dict:
    return {
        "score": str(result.score) if result.score is not None else None,
        "letter": result.letter,
        "grade_points": str(result.grade_points),
        "status": result.status,
    }


def request_correction(
    meta: RequestMeta, result: AcademicResult, *, score=None, status=None, reason: str
) -> ResultCorrection:
    if not rbac.can(meta.actor, "results.correct"):
        raise PermissionDenied()
    if not reason.strip():
        raise ValidationError({"reason": [gettext("A reason is required.")]})
    if score is None and status in ("pass", "fail"):
        # L3-003 (owner, 2026-12-16): the letter and points come from the score; a status-only
        # move to pass or fail would keep the old ones (absent -> pass at 0.00 points).
        raise ValidationError(
            {"score": [gettext("Enter the score: pass or fail follows from it.")]}
        )
    new = _values(result)
    if score is not None:
        ranges = GradingScale.for_program(result.student_record.program_id)
        letter, points = GradingScale.grade(ranges, Decimal(score))
        new.update(score=str(Decimal(score)), letter=letter, grade_points=str(points))
        new["status"] = "fail" if GradingScale.fails(ranges, letter) else "pass"
    if status is not None:
        new["status"] = status
        if status in ("absent", "withdrawn", "incomplete") and score is None:
            new.update(score=None, letter="", grade_points="0.00")
    if new == _values(result):
        raise ValidationError({"detail": [gettext("Nothing would change.")]})
    try:
        with transaction.atomic():
            correction = ResultCorrection.objects.create(
                result=result, requested_by=meta.actor, old=_values(result), new=new, reason=reason
            )
            record(
                meta,
                "results.correction_request",
                result,
                old=correction.old,
                new=correction.new,
                department_id=result.offering.course.department_id,
            )
            events.correction_requested(correction)
    except IntegrityError:
        raise Conflict(
            gettext("This result already has a pending correction."), code="pending"
        ) from None
    return correction


def decide_correction(
    meta: RequestMeta, correction: ResultCorrection, *, approve: bool, note: str = ""
) -> ResultCorrection:
    if not rbac.can(meta.actor, "results.approve"):
        raise PermissionDenied()
    if correction.status != ResultCorrection.Status.PENDING:
        raise Conflict(gettext("Already decided."), code="already_decided")
    if not approve and not note.strip():
        # The results officer must learn why (review 2026-09-29).
        raise ValidationError({"note": [gettext("Give the reason for rejecting.")]})
    with transaction.atomic():
        # Re-read under a lock: a decision made meanwhile wins and this one gets 409 instead
        # of marking an applied correction "rejected" (review 2026-10-04, C4). The result row
        # is locked too, so one version and one notice come out of it.
        correction = (
            ResultCorrection.objects.select_for_update()
            .select_related("result")
            .get(pk=correction.pk)
        )
        if correction.status != ResultCorrection.Status.PENDING:
            raise Conflict(gettext("Already decided."), code="already_decided")
        if correction.requested_by_id == meta.actor.pk:
            # Separation of duties (roles review 2026-11-06, owner's decision).
            raise PermissionDenied(gettext("Someone else decides on your own request."))
        result = AcademicResult.objects.select_for_update().get(pk=correction.result_id)
        correction.status = (
            ResultCorrection.Status.APPROVED if approve else ResultCorrection.Status.REJECTED
        )
        correction.decided_by = meta.actor
        correction.decided_at = timezone.now()
        correction.decision_note = note
        correction.save()
        if approve:
            new = correction.new
            result.score = Decimal(new["score"]) if new["score"] is not None else None
            result.letter = new["letter"]
            result.grade_points = Decimal(new["grade_points"])
            result.status = new["status"]
            result.version += 1
            result.save()
            shown = AcademicResult.objects.filter(pk=result.pk, is_published=True)
            if result.student_record.user_id and visible_to_students(shown).exists():
                notify(
                    [result.student_record.user],
                    category=Category.RESULTS,
                    title=f"عُدّلت نتيجة {result.offering.course.code}",
                    body=f"{result.offering.course.name_ar}",
                    action_url="/results",
                    channels=["inapp", "push", "email"],
                )
        record(
            meta,
            "results.correction_approve" if approve else "results.correction_reject",
            result,
            old=correction.old,
            new=correction.new if approve else None,
            department_id=result.offering.course.department_id,
        )
        events.correction_decided(correction)
    return correction


# ─── What a student sees ──────────────────────────────────────────────────

GPA_STATUSES = {AcademicResult.Status.PASS, AcademicResult.Status.FAIL}


def _gpa(rows) -> Decimal | None:
    credits = sum(r.offering.course.credit_hours for r in rows if r.status in GPA_STATUSES)
    if not credits:
        return None
    points = sum(
        r.grade_points * r.offering.course.credit_hours for r in rows if r.status in GPA_STATUSES
    )
    return (points / credits).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def cumulative_gpas(records) -> dict[int, Decimal | None]:
    """Each student's average over every published result, as the transcript counts it."""
    rows: dict[int, list] = {r.pk: [] for r in records}
    for result in AcademicResult.objects.filter(
        student_record__in=rows, is_published=True
    ).select_related("offering__course", "term"):
        rows[result.student_record_id].append(result)
    return {pk: _gpa(latest_attempts(results)) for pk, results in rows.items()}


def latest_attempts(rows) -> list:
    """Each course's latest pass or fail row: the one a retaken course counts by.

    L3-004 (owner, 2026-12-16): only the latest attempt of a course counts in the cumulative
    GPA and the earned hours; latest = the term that starts last, then the higher id. Rows
    need ``offering`` and ``term`` loaded. A term's own GPA still uses all of its rows.
    """
    latest: dict[int, AcademicResult] = {}
    for row in rows:
        if row.status not in GPA_STATUSES:
            continue
        course_id = row.offering.course_id
        held = latest.get(course_id)
        if held is None or (row.term.starts_on, row.pk) > (held.term.starts_on, held.pk):
            latest[course_id] = row
    return list(latest.values())


def _earned_hours(rows) -> int:
    """Hours of the courses passed, each once, by its latest attempt (L3-004)."""
    return sum(
        r.offering.course.credit_hours
        for r in latest_attempts(rows)
        if r.status == AcademicResult.Status.PASS
    )


def visible_to_students(results):
    """``results`` without those the results officer hides from students: the whole term's, or
    one programme's — the course's programme as well as the student's own today, so a student who
    moved does not read what their old classmates cannot yet."""
    hidden = TermResultRelease.objects.filter(is_visible=False, term=models.OuterRef("term_id"))
    return results.exclude(models.Exists(hidden.filter(program__isnull=True))).exclude(
        models.Exists(
            hidden.filter(
                models.Q(program=models.OuterRef("offering__course__program_id"))
                | models.Q(program=models.OuterRef("student_record__program_id"))
            )
        )
    )


def plan_progress(record_) -> dict | None:
    """Credit hours earned against the study plan, per level and its two semesters.

    (Board DesktopStudentResults.)

    The plan is the program's active courses plus the department's shared ones, by their
    ``default_level``: the common ones and those of the student's track (owner, 2026-12-23).
    Earned hours count each passed course once, from published results in
    terms the results officer has released; they reveal no marks. A retaken course counts by
    its latest attempt (L3-004), as the cumulative GPA does. ``None`` when the program has no
    courses entered yet.
    """
    program = record_.program
    plan = Course.objects.filter(is_active=True, department_id=program.department_id).filter(
        models.Q(program=program) | models.Q(program__isnull=True),
        for_track(record_.track_id),
    )
    # Keyed (level, semester): a level is a year of two semesters (owner, 2026-11-05).
    required: dict[tuple[int, int], int] = {}
    for level, semester, hours in plan.values_list(
        "default_level", "default_term_order", "credit_hours"
    ):
        required[(level, semester)] = required.get((level, semester), 0) + hours
    if not required:
        return None
    attempts = visible_to_students(
        AcademicResult.objects.filter(
            student_record=record_, is_published=True, status__in=GPA_STATUSES
        )
    ).select_related("offering", "term")
    passed = {
        r.offering.course_id
        for r in latest_attempts(attempts)
        if r.status == AcademicResult.Status.PASS
    }
    place = {
        pk: (level, semester)
        for pk, level, semester in plan.values_list("pk", "default_level", "default_term_order")
    }
    hours_of = dict(plan.values_list("pk", "credit_hours"))
    earned: dict[tuple[int, int], int] = {}
    for course_id in passed:
        if course_id in hours_of:
            earned[place[course_id]] = earned.get(place[course_id], 0) + hours_of[course_id]
    rows = []
    for level in sorted({lv for lv, _ in required}):
        semesters = [
            {
                "semester": sem,
                "required": required[(level, sem)],
                "earned": earned.get((level, sem), 0),
            }
            for sem in (1, 2)
            if (level, sem) in required
        ]
        rows.append(
            {
                "level": level,
                "required": sum(x["required"] for x in semesters),
                "earned": sum(x["earned"] for x in semesters),
                "semesters": semesters,
            }
        )
    return {
        "total_hours": program.total_credit_hours or sum(required.values()),
        "earned_hours": sum(earned.values()),
        "levels": rows,
    }


def student_view(record_) -> dict:
    display = ResultDisplaySettings.load()
    results = (
        visible_to_students(
            AcademicResult.objects.filter(student_record=record_, is_published=True)
        )
        .select_related("offering__course", "term")
        .order_by("-term__starts_on", "offering__course__code")
    )
    terms: dict[int, dict] = {}
    for result in results:
        entry = terms.setdefault(result.term_id, {"term": result.term, "rows": []})
        entry["rows"].append(result)
    ordered = list(terms.values())
    # Over every released term: closing the history hides the earlier terms, not what they did
    # to the average.
    cumulative = _gpa(latest_attempts([r for t in ordered for r in t["rows"]]))
    if not display.history_open:
        ordered = ordered[:1]
    all_rows = [r for t in ordered for r in t["rows"]]
    pending = set(
        ResultCorrection.objects.filter(
            result__in=all_rows, status=ResultCorrection.Status.PENDING
        ).values_list("result_id", flat=True)
    )
    return {
        "pending": pending,
        "display": display,
        "terms": [{"term": t["term"], "rows": t["rows"], "gpa": _gpa(t["rows"])} for t in ordered],
        "cumulative_gpa": cumulative,
        "plan": plan_progress(record_),
    }


def transcript(record_) -> dict:
    """The official record: every published result, oldest term first (staff export).

    Unlike ``student_view`` it ignores the student display settings; it is only
    served to staff who hold ``results.view`` for the student's department.
    """
    results = (
        AcademicResult.objects.filter(student_record=record_, is_published=True)
        .select_related("offering__course", "term")
        .order_by("term__starts_on", "offering__course__code")
    )
    terms: dict[int, dict] = {}
    for result in results:
        terms.setdefault(result.term_id, {"term": result.term, "rows": []})["rows"].append(result)
    ordered = list(terms.values())
    all_rows = [r for t in ordered for r in t["rows"]]
    return {
        "record": record_,
        "terms": [
            {
                "term": t["term"],
                "rows": t["rows"],
                "gpa": _gpa(t["rows"]),
                "credit_hours": sum(r.offering.course.credit_hours for r in t["rows"]),
            }
            for t in ordered
        ],
        "cumulative_gpa": _gpa(latest_attempts(all_rows)),
        "earned_hours": _earned_hours(all_rows),
    }
