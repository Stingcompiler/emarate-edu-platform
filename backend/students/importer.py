"""Student-record import: parse → validate → preview → commit (docs/02 D3).

Rules:
* The college owns the file; the platform never invents records.
* A blank cell never erases an existing value (blank = "keep").
* Existing records are updated only in the fields that differ; the preview
  shows old → new for every change before anything is written.
* Rows with errors are reported and skipped; valid rows can still be committed.
* Account status (``status``) and the link to a user are never touched here.
"""

from __future__ import annotations

import csv
import hashlib
import hmac
import io
from datetime import date, datetime
from zipfile import BadZipFile

import phonenumbers
from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext, gettext_lazy
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from audit.services import RequestMeta, record
from core.text import clean_number, normalize_name
from organization.models import Program

from .models import StudentImportBatch, StudentImportRow, StudentRecord
from .services import current_semester

MAX_ROWS = 10_000
MAX_BYTES = 5 * 1024 * 1024

# How a column is named in messages (translated; the file may use either language).
COLUMN_LABELS = {
    "university_number": gettext_lazy("University number"),
    "full_name_ar": gettext_lazy("Name in Arabic"),
    "program_code": gettext_lazy("Program code"),
    "program": gettext_lazy("Program"),
    "level": gettext_lazy("Level"),
    "semester": gettext_lazy("Semester"),
    "course_code": gettext_lazy("Course code"),
    "course_name": gettext_lazy("Course name"),
    "credit_hours": gettext_lazy("Credit hours"),
    "tracks": gettext_lazy("Track"),
}


def column_label(field: str) -> str:
    return str(COLUMN_LABELS.get(field, field))


# Accepted headers (Arabic or English) → field name.
HEADERS = {
    "university_number": "university_number",
    # The portal says «رقم النظام» only (owner, 2026-12-02): the old name is gone.
    "رقم النظام": "university_number",
    "system number": "university_number",
    "full_name_ar": "full_name_ar",
    # Plain English headers too (owner, 2026-12-02: the template's columns in English).
    "student name": "full_name_ar",
    "name": "full_name_ar",
    "full name": "full_name_ar",
    "الاسم": "full_name_ar",
    "الاسم بالعربية": "full_name_ar",
    "full_name_en": "full_name_en",
    "الاسم بالإنجليزية": "full_name_en",
    # The programme by its name, Arabic or English, or by its code (owner, 2026-12-02: the
    # college's file names the programme; the code is found from it).
    "program": "program",
    "program_name": "program",
    "program name": "program",
    "programme": "program",
    "programme name": "program",
    "program_code": "program",
    "البرنامج": "program",
    "اسم البرنامج": "program",
    "رمز البرنامج": "program",
    "level": "level",
    "المستوى": "level",
    "semester": "semester",
    "الفصل": "semester",
    "الفصل الدراسي": "semester",
    "email": "email",
    "البريد": "email",
    "البريد الإلكتروني": "email",
    "phone": "phone",
    "الهاتف": "phone",
    "gender": "gender",
    "الجنس": "gender",
    "birth_date": "birth_date",
    "تاريخ الميلاد": "birth_date",
    "national_id": "national_id",
    "الرقم الوطني": "national_id",
}
# What the college's file must hold (owner, 2026-12-02): the number, the name and the programme
# — what a student types to register. The level is optional: blank keeps an existing record's,
# and a new record starts at level 1.
REQUIRED = ("university_number", "full_name_ar", "program")
# The study plan's semesters run through the programme (owner, 2026-11-07): level 1 holds 1–2,
# level 2 holds 3–4 … level 5 holds 9–10. Written as the number or its Arabic ordinal.
ORDINALS = {
    "الأول": 1,
    "الاول": 1,
    "الثاني": 2,
    "الثالث": 3,
    "الرابع": 4,
    "الخامس": 5,
    "السادس": 6,
    "السابع": 7,
    "الثامن": 8,
    "التاسع": 9,
    "العاشر": 10,
}


def plan_semester(value: str) -> int | None:
    """«3», «3.0», «الثالث» or «الفصل الثالث» → 3; anything else → None."""
    text = " ".join(value.split()).removeprefix("الفصل الدراسي").removeprefix("الفصل").strip()
    if text in ORDINALS:
        return ORDINALS[text]
    try:
        number = float(text)
    except ValueError:
        return None
    return int(number) if number.is_integer() and 1 <= number <= 10 else None


def semester_in_level(number: int, level: int) -> int | None:
    """The plan's semester → 1 or 2 within ``level``: level 2 takes 3 → 1 and 4 → 2. A file of
    the earlier form (1 or 2 within the level) still reads."""
    if number in (2 * level - 1, 2 * level):
        return number - 2 * (level - 1)
    if number in (1, 2):
        return number
    return None


GENDERS = {
    "male": "male",
    "m": "male",
    "ذكر": "male",
    "female": "female",
    "f": "female",
    "أنثى": "female",
    "انثى": "female",
}
# Fields compared/updated on existing records (status and user are never imported).
UPDATABLE = (
    "full_name_ar",
    "full_name_en",
    "program_id",
    "level",
    "semester",
    "email",
    "phone_e164",
    "gender",
    "birth_date",
    "national_id_hash",
)


class ImportFileError(ValueError):
    """The file as a whole is unusable (format, size, headers)."""


def _hash_national_id(value: str) -> str:
    key = settings.SECRET_KEY.encode()
    return hmac.new(key, value.strip().encode(), hashlib.sha256).hexdigest()


def read_rows(name: str, content: bytes) -> list[dict[str, str]]:
    rows, _ = read_table(name, content, HEADERS, REQUIRED)
    return rows


def read_table(
    name: str,
    content: bytes,
    headers: dict[str, str],
    required: tuple[str, ...],
    fallbacks: dict[str, str] | None = None,
) -> tuple[list[dict], list[str]]:
    """Read the first sheet (xlsx) or a UTF-8 CSV into dicts keyed by field name.

    ``fallbacks`` {field: other}: a column read as ``other`` stands for ``field`` only when the
    file has no ``field`` column (a results file with the course's name but not its code).
    Returns the rows and the detected field columns. Blank lines are skipped.
    """
    if len(content) > MAX_BYTES:
        raise ImportFileError(gettext("The file is larger than 5 MB."))
    lower = name.lower()
    if lower.endswith(".csv"):
        text = content.decode("utf-8-sig")
        table = list(csv.reader(io.StringIO(text)))
    elif lower.endswith((".xlsx", ".xlsm")):
        try:
            workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        except (BadZipFile, InvalidFileException, KeyError, ValueError, OSError):
            # Another kind of file renamed, or one cut short.
            raise ImportFileError(
                gettext("The file cannot be read. Save it again as Excel (.xlsx) and upload it.")
            ) from None
        sheet = workbook.worksheets[0]
        table = [["" if c is None else c for c in row] for row in sheet.iter_rows(values_only=True)]
    else:
        raise ImportFileError(gettext("Upload an Excel (.xlsx) or CSV file."))
    if not table:
        raise ImportFileError(gettext("The file is empty."))
    header = [headers.get(str(h).strip().lower(), headers.get(str(h).strip())) for h in table[0]]
    for field, other in (fallbacks or {}).items():
        if field not in header:
            header = [field if h == other else h for h in header]
    missing = [f for f in required if f not in header]
    if missing:
        raise ImportFileError(
            gettext("Missing required columns: %(join)s.")
            % {"join": "، ".join(column_label(f) for f in missing)}
        )
    rows = []
    for values in table[1:]:
        if not any(str(v).strip() for v in values):
            continue  # skip blank lines
        row = {}
        for field, value in zip(header, values, strict=False):
            if field:
                row[field] = value if isinstance(value, (date, datetime)) else str(value).strip()
        rows.append(row)
    if len(rows) > MAX_ROWS:
        raise ImportFileError(
            gettext("The file has more than %(MAX_ROWS)s rows.") % {"MAX_ROWS": MAX_ROWS}
        )
    return rows, [h for h in header if h]


def _parse_date(value) -> str | None:
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(value, fmt).date().isoformat()
        except ValueError:
            continue
    raise ValueError


class Programs:
    """Finds a programme by its code or its name (Arabic or English), spelt in any of the ways
    ``normalize_name`` folds together. A name two programmes share is not guessed."""

    def __init__(self, programs):
        self.by_code: dict[str, Program] = {}
        self.by_name: dict[str, list[Program]] = {}
        for program in programs:
            self.by_code[program.code.upper()] = program
            for name in {normalize_name(program.name_ar), normalize_name(program.name_en)} - {""}:
                self.by_name.setdefault(name, []).append(program)

    def find(self, value: str) -> tuple[Program | None, str]:
        """The programme, or None and why."""
        text = " ".join(value.split())
        if program := self.by_code.get(text.upper()):
            return program, ""
        found = self.by_name.get(normalize_name(text), [])
        if len(found) == 1:
            return found[0], ""
        if found:
            return None, gettext(
                "program: %(name)s is the name of several programmes; write its code (%(codes)s)"
            ) % {"name": repr(text), "codes": "، ".join(sorted(p.code for p in found))}
        return None, gettext("program: unknown programme %(get)s") % {"get": repr(text)}


def _normalize(
    raw: dict, programs: Programs, known_level: int | None = None
) -> tuple[dict, list[str]]:
    errors: list[str] = []
    out: dict = {}
    for field in REQUIRED:
        if not str(raw.get(field, "")).strip():
            errors.append(gettext("%(field)s: required") % {"field": column_label(field)})
    # Upper case, as the add form stores it: «26-it-0001» is «26-IT-0001» (review 2026-11-10,
    # R78: the import made a second record).
    number = clean_number(str(raw.get("university_number", ""))).upper()
    out["university_number"] = number
    out["full_name_ar"] = " ".join(str(raw.get("full_name_ar", "")).split())
    out["full_name_en"] = " ".join(str(raw.get("full_name_en", "")).split())

    typed = str(raw.get("program", "")).strip()
    program = None
    if typed:
        program, problem = programs.find(typed)
        if problem:
            errors.append(problem)
    out["program_id"] = program.pk if program else None
    out["program_code"] = program.code if program else typed

    level_raw = str(raw.get("level", "")).strip()
    try:
        level = int(float(level_raw)) if level_raw else None
    except ValueError:
        level = None
        errors.append(gettext("level: must be a number"))
    if level is not None and program is not None and not 1 <= level <= program.levels_count:
        errors.append(
            gettext("level: must be between 1 and %(levels_count)s")
            % {"levels_count": program.levels_count}
        )
    out["level"] = level

    # Optional (owner, 2026-11-05): blank keeps an existing record's semester, and a new
    # record takes the current term's.
    semester_raw = str(raw.get("semester", "")).strip()
    out["semester"] = None
    if semester_raw:
        number = plan_semester(semester_raw)
        if number is None:
            errors.append(gettext("semester: a number from 1 to 10 (الأول … العاشر)"))
        else:
            # A blank level: the record's own, or 1 for a new one.
            within = level or known_level or 1
            out["semester"] = semester_in_level(number, within)
            if out["semester"] is None:
                errors.append(
                    gettext("semester: level %(level)s holds semesters %(first)s and %(second)s")
                    % {"level": within, "first": 2 * within - 1, "second": 2 * within}
                )

    email = str(raw.get("email", "")).strip().lower()
    if email:
        try:
            validate_email(email)
        except DjangoValidationError:
            errors.append(gettext("email: invalid"))
    out["email"] = email

    phone = str(raw.get("phone", "")).strip()
    out["phone_e164"] = ""
    if phone:
        try:
            parsed = phonenumbers.parse(phone, "SD")
            if not phonenumbers.is_valid_number(parsed):
                raise phonenumbers.NumberParseException(0, "invalid")
            out["phone_e164"] = phonenumbers.format_number(
                parsed, phonenumbers.PhoneNumberFormat.E164
            )
        except phonenumbers.NumberParseException:
            errors.append(gettext("phone: invalid"))

    gender = str(raw.get("gender", "")).strip().lower()
    out["gender"] = GENDERS.get(gender, "") if gender else ""
    if gender and not out["gender"]:
        errors.append(gettext("gender: use male/female (ذكر/أنثى)"))

    birth = raw.get("birth_date", "")
    out["birth_date"] = None
    if birth:
        try:
            out["birth_date"] = _parse_date(birth)
        except ValueError:
            errors.append(gettext("birth_date: use YYYY-MM-DD or DD/MM/YYYY"))

    national_id = str(raw.get("national_id", "")).strip()
    out["national_id_hash"] = _hash_national_id(national_id) if national_id else ""
    return out, errors


def _diff(record_: StudentRecord, data: dict) -> dict:
    changes = {}
    for field in UPDATABLE:
        new = data.get(field)
        if new in ("", None):
            continue  # blank keeps the existing value
        old = getattr(record_, field)
        old_cmp = old.isoformat() if isinstance(old, date) else old
        if old_cmp != new:
            changes[field] = [
                "••••" if field == "national_id_hash" else old_cmp,
                "••••" if field == "national_id_hash" else new,
            ]
    return changes


def validate_file(meta: RequestMeta, name: str, uploaded) -> StudentImportBatch:
    content = uploaded.read()
    rows = read_rows(name, content)
    uploaded.seek(0)
    programs = Programs(Program.objects.all())
    existing = {
        r.university_number: r
        for r in StudentRecord.objects.filter(
            university_number__in=[
                clean_number(str(r.get("university_number", ""))).upper() for r in rows
            ]
        )
    }
    seen: set[str] = set()
    counts = {"create": 0, "update": 0, "skip": 0, "error": 0}
    row_objects = []
    for index, raw in enumerate(rows, start=2):  # row 1 is the header
        number = clean_number(str(raw.get("university_number", ""))).upper()
        current = existing.get(number)
        normalized, errors = _normalize(raw, programs, current.level if current else None)
        if number and number in seen:
            errors.append(gettext("university_number: duplicated in this file"))
        seen.add(number)
        changes = {}
        if errors:
            action = StudentImportRow.Action.ERROR
        elif number in existing:
            changes = _diff(existing[number], normalized)
            action = StudentImportRow.Action.UPDATE if changes else StudentImportRow.Action.SKIP
        else:
            action = StudentImportRow.Action.CREATE
            if normalized["level"] is None:
                normalized["level"] = 1
        counts[action] += 1
        row_objects.append(
            StudentImportRow(
                row_no=index,
                raw={
                    k: (v.isoformat() if isinstance(v, (date, datetime)) else v)
                    for k, v in raw.items()
                    if k != "national_id"
                },
                normalized=normalized,
                action=action,
                changes=changes,
                errors=errors,
            )
        )
    with transaction.atomic():
        batch = StudentImportBatch.objects.create(
            file_name=name[:255],
            file=uploaded,
            uploaded_by=meta.actor,
            status=(
                StudentImportBatch.Status.HAS_ERRORS
                if counts["error"]
                else StudentImportBatch.Status.VALIDATED
            ),
            summary={"rows": len(rows), **counts},
        )
        for row in row_objects:
            row.batch = batch
        StudentImportRow.objects.bulk_create(row_objects)
        record(meta, "students.import_validate", batch, new=batch.summary)
    return batch


def commit(meta: RequestMeta, batch: StudentImportBatch) -> StudentImportBatch:
    """Apply create/update rows; error rows are skipped. One transaction."""
    created = updated = 0
    with transaction.atomic():
        batch = _locked_open(batch)
        rows = batch.rows.exclude(
            action__in=[StudentImportRow.Action.ERROR, StudentImportRow.Action.SKIP]
        )
        numbers = [r.normalized["university_number"] for r in rows]
        existing = {
            r.university_number: r
            for r in StudentRecord.objects.select_for_update().filter(university_number__in=numbers)
        }
        programs = {p.pk: p for p in Program.objects.all()}
        semester = current_semester()
        for row in rows:
            data = row.normalized
            current = existing.get(data["university_number"])
            if current is None:
                StudentRecord.objects.create(
                    university_number=data["university_number"],
                    full_name_ar=data["full_name_ar"],
                    full_name_en=data["full_name_en"],
                    program=programs[data["program_id"]],
                    level=data["level"] or 1,
                    semester=data.get("semester") or semester,
                    email=data["email"],
                    phone_e164=data["phone_e164"],
                    gender=data["gender"],
                    birth_date=data["birth_date"],
                    national_id_hash=data["national_id_hash"],
                )
                created += 1
            else:
                changes = _diff(current, data)
                for field in changes:
                    setattr(current, field, data[field])
                if changes:
                    current.save()
                    updated += 1
        batch.status = StudentImportBatch.Status.COMMITTED
        batch.committed_at = timezone.now()
        batch.committed_by = meta.actor
        batch.summary = {**batch.summary, "created": created, "updated": updated}
        batch.save(
            update_fields=["status", "committed_at", "committed_by", "summary", "updated_at"]
        )
        record(meta, "students.import_commit", batch, new=batch.summary)
    return batch


def reject(meta: RequestMeta, batch: StudentImportBatch) -> StudentImportBatch:
    with transaction.atomic():
        batch = _locked_open(batch)
        batch.status = StudentImportBatch.Status.REJECTED
        batch.save(update_fields=["status", "updated_at"])
        record(meta, "students.import_reject", batch)
    return batch


class BatchClosed(ValueError):
    """The batch was committed or rejected already (409 «batch_closed»). Its own class, so a
    real error inside a commit is not reported as «already committed» (review 2026-12-16
    L3-001)."""


def _locked_open(batch: StudentImportBatch) -> StudentImportBatch:
    """The batch row, locked and read again (review 2026-10-25 R18): commit and reject decide on
    the state they hold the lock on, never on the copy a page loaded earlier."""
    batch = StudentImportBatch.objects.select_for_update().get(pk=batch.pk)
    if batch.status not in (
        StudentImportBatch.Status.VALIDATED,
        StudentImportBatch.Status.HAS_ERRORS,
    ):
        raise BatchClosed(gettext("This batch was already committed or rejected."))
    return batch
