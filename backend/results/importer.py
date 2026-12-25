"""Results file import: parse → validate → preview (docs/05 §8.4).

Columns (Arabic or English): system number (رقم النظام), course code, optional
section, score, optional letter, optional status. Each row must name a
student enrolled in that course's offering for the batch's term.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.utils.translation import gettext

from academic.models import CourseOffering, Enrollment
from audit.services import RequestMeta, record
from core.text import clean_number
from students.importer import ImportFileError, column_label, read_table
from students.models import StudentRecord

from .models import AcademicResult, GradingScale, ResultImportBatch, ResultImportRow

HEADERS = {
    "university_number": "university_number",
    # The portal says «رقم النظام» only (owner, 2026-12-02): the old name is gone.
    "رقم النظام": "university_number",
    "system number": "university_number",
    "course_code": "course_code",
    "course": "course_code",
    # The interface says «المادة» (L4-009); files made with the old word still import.
    "رمز المادة": "course_code",
    "رمز المقرر": "course_code",
    # The course's name. The portal's own export carries it next to the code, so it is not
    # the code (it overwrote it, and an exported file could not come back); a file with only
    # this column still gives the code in it (FALLBACKS).
    "المادة": "course_name",
    "المقرر": "course_name",
    "course_name": "course_name",
    "section": "section",
    "الشعبة": "section",
    "score": "score",
    "mark": "score",
    "الدرجة": "score",
    "letter": "letter",
    "grade": "letter",
    "التقدير": "letter",
    "status": "status",
    "الحالة": "status",
}
REQUIRED = ("university_number", "course_code")
FALLBACKS = {"course_code": "course_name"}
STATUSES = {
    "pass": "pass",
    "ناجح": "pass",
    "fail": "fail",
    "راسب": "fail",
    "absent": "absent",
    "غائب": "absent",
    "withdrawn": "withdrawn",
    "منسحب": "withdrawn",
    "incomplete": "incomplete",
    "غير مكتمل": "incomplete",
}
NO_SCORE = {"absent", "withdrawn", "incomplete"}


def _number(value) -> str:
    return clean_number(_norm(value)).upper()


def _norm(value) -> str:
    return " ".join(str(value if value is not None else "").split())


def _offering(cache, code: str, section: str, student):
    """The offering a row names. A department's file may hold two programmes' courses with the
    same code (each programme numbers its own, owner 2026-11-13): then it is the one the
    student is enrolled in, else the one of the student's programme (review 2026-11-15,
    R100)."""
    found = cache["offerings"].get((code, section), [])
    if len(found) <= 1:
        return found[0] if found else None
    if student is not None:
        for choose in (
            lambda o: (student.pk, o.pk) in cache["enrolled"],
            lambda o: o.course.program_id == student.program_id,
        ):
            chosen = [o for o in found if choose(o)]
            if len(chosen) == 1:
                return chosen[0]
    return found[0]


def _normalize(raw: dict, term, scope, cache) -> tuple[dict, list[str], tuple]:
    errors: list[str] = []
    # Cleaned as the students import and the registration clean it (R78, R90; review
    # 2026-12-16 L1-002: Arabic digits, invisible marks copied from a PDF, stray spaces).
    number = _number(raw.get("university_number"))
    code = _norm(raw.get("course_code")).upper()
    section = _norm(raw.get("section")) or "A"
    for field in REQUIRED:
        if not _norm(raw.get(field)):
            errors.append(gettext("%(field)s: required") % {"field": column_label(field)})

    student = cache["students"].get(number)
    if number and student is None:
        errors.append(gettext("university_number: no such student"))
    offering = _offering(cache, code, section, student)
    if code and offering is None:
        errors.append(
            gettext("course_code: no offering %(code)s-%(section)s in this term")
            % {"code": code, "section": section}
        )
    # A department's role uploads its department's courses, a programme's head their
    # programme's (owner, 2026-11-13).
    if offering is not None and not scope.allows(
        offering.course.department_id, offering.course.program_id
    ):
        errors.append(gettext("course_code: outside your department"))
    if student and offering and (student.pk, offering.pk) not in cache["enrolled"]:
        errors.append(gettext("university_number: not enrolled in this course"))

    status = STATUSES.get(_norm(raw.get("status")).lower()) if raw.get("status") else None
    if raw.get("status") and status is None:
        errors.append(gettext("status: use pass/fail/absent/withdrawn/incomplete"))
    score = None
    score_raw = _norm(raw.get("score"))
    if score_raw:
        try:
            score = Decimal(score_raw)
        except InvalidOperation:
            errors.append(gettext("score: must be a number"))
        else:
            if not 0 <= score <= 100:
                errors.append(gettext("score: must be between 0 and 100"))
    elif status not in NO_SCORE:
        errors.append(gettext("score: required"))

    letter, points, failed = "", Decimal(0), False
    if score is not None and not errors and student is not None:
        # Looked up once per programme: setdefault evaluated its argument on every row (R23).
        if student.program_id not in cache["scales"]:
            cache["scales"][student.program_id] = GradingScale.for_program(student.program_id)
        ranges = cache["scales"][student.program_id]
        letter, points = GradingScale.grade(ranges, score)
        failed = GradingScale.fails(ranges, letter)
        given = _norm(raw.get("letter")).upper()
        if given and given != letter.upper():
            errors.append(
                gettext("letter: %(given)s does not match the scale (%(letter)s for %(score)s)")
                % {"given": given, "letter": letter, "score": score}
            )
    if status is None and score is not None:
        status = "fail" if failed else "pass"
    key = (student.pk if student else None, offering.pk if offering else None)
    normalized = {
        "university_number": number,
        "course_code": code,
        "section": section,
        "score": str(score) if score is not None else None,
        "letter": letter,
        "grade_points": str(points),
        "status": status,
    }
    return normalized, errors, key


def _by_code(offerings) -> dict[tuple[str, str], list]:
    found: dict[tuple[str, str], list] = {}
    for offering in offerings:
        found.setdefault((offering.course.code.upper(), offering.section), []).append(offering)
    return found


def validate_file(meta: RequestMeta, *, term, department, scope, name, uploaded, program=None):
    """``scope``: where the uploader holds results.manage. ``program``: the file is this
    programme's (its department is then the programme's)."""
    table_rows, columns = read_table(name, uploaded.read(), HEADERS, REQUIRED, FALLBACKS)
    uploaded.seek(0)
    numbers = {_number(r.get("university_number")) for r in table_rows}
    offerings = CourseOffering.objects.filter(term=term).select_related("course")
    if program is not None:
        offerings = offerings.filter(course__program=program)
    elif department is not None:
        offerings = offerings.filter(course__department=department)
    cache = {
        "students": {
            s.university_number: s
            for s in StudentRecord.objects.filter(university_number__in=numbers)
        },
        "offerings": _by_code(offerings),
        "enrolled": set(
            Enrollment.objects.filter(offering__term=term)
            .exclude(status=Enrollment.Status.DROPPED)
            .values_list("student_record_id", "offering_id")
        ),
        "scales": {},
    }
    existing = set(
        AcademicResult.objects.filter(term=term).values_list("student_record_id", "offering_id")
    )
    seen: set[tuple] = set()
    rows, counts = [], {"create": 0, "error": 0}
    for index, raw in enumerate(table_rows, start=2):
        normalized, errors, key = _normalize(raw, term, scope, cache)
        if None not in key:
            if key in seen:
                errors.append(gettext("duplicated in this file"))
            elif key in existing:
                errors.append(gettext("already has a result; request a correction instead"))
            seen.add(key)
        action = ResultImportRow.Action.ERROR if errors else ResultImportRow.Action.CREATE
        counts[action] += 1
        rows.append(
            ResultImportRow(
                row_no=index,
                raw={k: _norm(v) for k, v in raw.items()},
                student_record_id=key[0],
                offering_id=key[1],
                normalized=normalized,
                action=action,
                errors=errors,
            )
        )
    with transaction.atomic():
        batch = ResultImportBatch.objects.create(
            file=uploaded,
            file_name=name[:255],
            scope=(
                ResultImportBatch.Scope.PROGRAM
                if program
                else ResultImportBatch.Scope.DEPARTMENT
                if department
                else ResultImportBatch.Scope.COLLEGE
            ),
            department=department,
            program=program,
            term=term,
            uploaded_by=meta.actor,
            status=(
                ResultImportBatch.Status.HAS_ERRORS
                if counts["error"]
                else ResultImportBatch.Status.VALIDATED
            ),
            detected_columns=columns,
            summary={"rows": len(rows), **counts},
        )
        for row in rows:
            row.batch = batch
        ResultImportRow.objects.bulk_create(rows)
        record(
            meta,
            "results.import_validate",
            batch,
            new=batch.summary,
            department_id=department.pk if department else None,
        )
    return batch


__all__ = ["ImportFileError", "validate_file"]
