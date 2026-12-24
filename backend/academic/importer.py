"""A programme's courses from the college's file (Excel or CSV).

One call reads the file and says, row by row, what it would do; the same file sent again with
that answer's ``digest`` applies it. Nothing is stored in between, and a plan that changed
meanwhile no longer has that digest, so what is written is what was shown.

A blank cell keeps what the course has. Rows with errors are left out; the others are applied.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass, field

from django.db import IntegrityError, transaction
from django.utils.translation import gettext

from audit.services import RequestMeta, record, snapshot
from core.errors import Conflict
from core.text import clean_number, normalize_name
from organization.models import Program
from students.importer import (
    ImportFileError,
    column_label,
    plan_semester,
    read_table,
    semester_in_level,
)

from .models import Course
from .serializers import CourseSerializer

MAX_COURSES = 500

HEADERS = {
    "course_code": "course_code",
    "course code": "course_code",
    "code": "course_code",
    "رمز المادة": "course_code",
    "الرمز": "course_code",
    "course_name": "course_name",
    "course name": "course_name",
    "course": "course_name",
    "name": "course_name",
    "اسم المادة": "course_name",
    "المادة": "course_name",
    "الاسم": "course_name",
    "name_en": "name_en",
    "english name": "name_en",
    "الاسم بالإنجليزية": "name_en",
    "credit_hours": "credit_hours",
    "credit hours": "credit_hours",
    "hours": "credit_hours",
    "الساعات": "credit_hours",
    "ساعات": "credit_hours",
    "الساعات المعتمدة": "credit_hours",
    "level": "level",
    "المستوى": "level",
    "semester": "semester",
    "الفصل": "semester",
    "الفصل الدراسي": "semester",
    "track": "tracks",
    "tracks": "tracks",
    "التخصص": "tracks",
    "التخصصات": "tracks",
}
REQUIRED = ("course_code", "course_name")
# The file's column for each of the course's fields, to name it in an error.
COLUMN_OF = {
    "code": "course_code",
    "name_ar": "course_name",
    "default_level": "level",
    "default_term_order": "semester",
}
# «الكل» in the track's column: the course is for every student of the programme.
EVERYONE = {normalize_name(word) for word in ("الكل", "كل التخصصات", "all")}


@dataclass
class Row:
    row_no: int
    code: str
    name_ar: str
    action: str = "error"  # create | update | skip | error
    credit_hours: int | None = None
    level: int | None = None
    semester: int | None = None  # 1 or 2 within the level
    tracks: list[str] = field(default_factory=list)
    stopped: bool = False  # the course is not in use, and stays so
    changes: list[dict] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def _code(value) -> str:
    return " ".join(clean_number(part) for part in str(value).split()).upper()


def _key(code: str) -> str:
    """«it 101» and «IT101» are one course."""
    return _code(code).replace(" ", "")


def _whole(value: str) -> int | None:
    try:
        number = float(clean_number(value))
    except ValueError:
        return None
    return int(number) if number.is_integer() else None


def _place(raw: dict, current: Course | None, errors: list[str]) -> dict:
    """The level and the semester within it. The semester counts through the programme (3 is
    level 2's first); beside a level, 1 and 2 are that level's own too."""
    level_text = str(raw.get("level", "")).strip()
    semester_text = str(raw.get("semester", "")).strip()
    level = semester = None
    if level_text:
        level = plan_semester(clean_number(level_text.removeprefix("المستوى")))
        if level is None:
            errors.append(gettext("level: must be a number"))
    if semester_text:
        words = [clean_number(word) for word in semester_text.split()]
        semester = plan_semester(" ".join(words))
        if semester is None:
            errors.append(gettext("semester: a number from 1 to 10 (الأول … العاشر)"))
    elif current is None:
        errors.append(gettext("%(field)s: required") % {"field": column_label("semester")})
    if errors:
        return {}
    if semester is None:
        return {} if level is None else {"default_level": level}
    if level is None:
        return {"default_level": (semester + 1) // 2, "default_term_order": 2 - semester % 2}
    order = semester_in_level(semester, level)
    if order is None:
        errors.append(
            gettext("semester: level %(level)s holds semesters %(first)s and %(second)s")
            % {"level": level, "first": 2 * level - 1, "second": 2 * level}
        )
        return {}
    return {"default_level": level, "default_term_order": order}


def _tracks(raw: dict, known: dict, errors: list[str]) -> list[int] | None:
    text = str(raw.get("tracks", "")).strip()
    if not text:
        return None
    if normalize_name(text) in EVERYONE:
        return []
    found = []
    for name in filter(None, (part.strip() for part in re.split(r"[،,;؛/\n]", text))):
        track = known.get(normalize_name(name))
        if track is None:
            errors.append(gettext("track: this programme has no track %(name)s") % {"name": name})
        elif track.pk not in found:
            found.append(track.pk)
    return found


def _values(course: Course | None, data: dict) -> dict:
    """What the course will hold, as the preview shows it."""
    now = {
        "name_ar": "",
        "name_en": "",
        "credit_hours": 3,
        "default_level": 1,
        "default_term_order": 1,
        "tracks": [],
    }
    if course is not None:
        now = {k: getattr(course, k) for k in now if k != "tracks"}
        now["tracks"] = sorted(t.pk for t in course.tracks.all())
    return {**now, **{k: v for k, v in data.items() if k in now}}


def _read(program: Program, name: str, content: bytes) -> list[tuple[Row, CourseSerializer | None]]:
    table, _ = read_table(name, content, HEADERS, REQUIRED)
    if len(table) > MAX_COURSES:
        raise ImportFileError(
            gettext("The file has more than %(MAX_ROWS)s rows.") % {"MAX_ROWS": MAX_COURSES}
        )
    existing = {_key(c.code): c for c in program.courses.prefetch_related("tracks")}
    tracks = list(program.tracks.all())
    names = {t.pk: t.name_ar for t in tracks}
    known = {
        key: t for t in tracks for key in map(normalize_name, (t.name_ar, t.name_en or "")) if key
    }
    seen: set[str] = set()
    out = []
    for index, raw in enumerate(table, start=2):  # row 1 is the header
        code = _code(raw.get("course_code", ""))
        title = " ".join(str(raw.get("course_name", "")).split())
        current = existing.get(_key(code))
        row = Row(row_no=index, code=current.code if current else code, name_ar=title)
        row.stopped = current is not None and not current.is_active
        errors = row.errors
        if not code:
            errors.append(gettext("%(field)s: required") % {"field": column_label("course_code")})
        elif _key(code) in seen:
            errors.append(gettext("course code: duplicated in this file"))
        seen.add(_key(code))
        if not title and current is None:
            errors.append(gettext("%(field)s: required") % {"field": column_label("course_name")})
        data: dict = {"name_ar": title} if title else {}
        if english := " ".join(str(raw.get("name_en", "")).split()):
            data["name_en"] = english
        if hours := str(raw.get("credit_hours", "")).strip():
            data["credit_hours"] = _whole(hours)
            if data["credit_hours"] is None or not 1 <= data["credit_hours"] <= 12:
                errors.append(gettext("credit hours: a whole number from 1 to 12"))
        data.update(_place(raw, current, errors))
        if (chosen := _tracks(raw, known, errors)) is not None:
            data["tracks"] = sorted(chosen)

        serializer = None
        if not errors:
            before = _values(current, {})
            after = _values(current, data)
            changed = [k for k in after if after[k] != before[k]]
            if current is not None:
                data = {k: after[k] for k in changed}
            else:
                data = {**data, "program": program.pk, "code": code}
            if data:
                serializer = CourseSerializer(current, data=data, partial=current is not None)
                if not serializer.is_valid():
                    errors.extend(
                        f"{column_label(COLUMN_OF.get(key, key))}: {message}"
                        for key, messages in serializer.errors.items()
                        for message in messages
                    )
            shown = {**after, "tracks": [names[pk] for pk in after["tracks"]]}
            row.name_ar = shown["name_ar"]
            row.credit_hours = shown["credit_hours"]
            row.level = shown["default_level"]
            row.semester = shown["default_term_order"]
            row.tracks = shown["tracks"]
            if not errors:
                row.action = "create" if current is None else "update" if data else "skip"
            if row.action == "update":
                was = {**before, "tracks": [names[pk] for pk in before["tracks"]]}
                row.changes = [
                    {
                        "field": k,
                        **{
                            side: "، ".join(v[k]) if k == "tracks" else str(v[k])
                            for side, v in (("old", was), ("new", shown))
                        },
                    }
                    for k in changed
                ]
        out.append((row, serializer if row.action in ("create", "update") else None))
    return out


def _digest(rows: list[Row]) -> str:
    text = json.dumps([asdict(r) for r in rows], ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(text.encode()).hexdigest()


def import_courses(
    meta: RequestMeta, program: Program, name: str, content: bytes, digest: str = ""
) -> dict:
    """What the file would do to the programme's courses; with ``digest``, does it."""
    if not digest:
        rows = [row for row, _ in _read(program, name, content)]
        return _answer(rows, applied=False)
    try:
        with transaction.atomic():
            # One import of a programme at a time: the plan is read again under the lock.
            Program.objects.select_for_update().get(pk=program.pk)
            read = _read(program, name, content)
            rows = [row for row, _ in read]
            if _digest(rows) != digest:
                raise Conflict(
                    gettext("The programme's courses changed meanwhile. Check the file again."),
                    code="plan_changed",
                )
            for row, serializer in read:
                if serializer is None:
                    continue
                old = _snapshot(serializer.instance) if serializer.instance else None
                course = serializer.save()
                record(
                    meta,
                    f"course.{row.action}",
                    course,
                    old=old,
                    new=_snapshot(course),
                    department_id=course.department_id,
                )
    except IntegrityError:
        raise Conflict(
            gettext("The programme's courses changed meanwhile. Check the file again."),
            code="plan_changed",
        ) from None
    return _answer(rows, applied=True)


def _snapshot(course: Course) -> dict:
    names = course.tracks.order_by("pk").values_list("name_ar", flat=True)
    return {**snapshot(course), "tracks": list(names)}


def _answer(rows: list[Row], *, applied: bool) -> dict:
    counts = {a: sum(r.action == a for r in rows) for a in ("create", "update", "skip", "error")}
    return {
        "applied": applied,
        "digest": _digest(rows),
        **counts,
        "rows": [asdict(r) for r in rows],
    }
