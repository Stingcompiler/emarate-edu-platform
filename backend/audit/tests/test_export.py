"""The export of «سجل العمليات» holds the whole log, not one page (review 2026-12-24, P7)."""

import csv
import io

import pytest

from accounts.rbac import Role
from audit.models import AuditLog

pytestmark = pytest.mark.django_db

URL = "/api/v1/audit-logs/export"


def _rows(response) -> list[list[str]]:
    assert response.status_code == 200
    text = b"".join(response.streaming_content).decode()
    assert text.startswith("\ufeff")
    return list(csv.reader(io.StringIO(text[1:])))[1:]


def _entry(name="x", action="course.create", **fields):
    return AuditLog.objects.create(
        action=action, target_type="x", target_id="1", target_repr=name, **fields
    )


def test_every_entry_is_in_the_file_and_the_export_is_on_the_record(api, make_user):
    admin = make_user(Role.SYSTEM_ADMIN)
    for n in range(230):  # more than the largest page
        _entry(f"مادة {n}")
    rows = _rows(api(admin).get(URL))
    assert [r[3] for r in rows] == [f"مادة {n}" for n in reversed(range(230))]
    entry = AuditLog.objects.get(action="audit.export")
    assert entry.actor == admin and entry.new == {"search": "", "rows": 230}


def test_only_what_the_search_finds(api, make_user):
    _entry("أحمد", old={"level": 1}, new={"level": 2})
    _entry("سارة")
    [row] = _rows(api(make_user(Role.SYSTEM_ADMIN)).get(URL, {"search": "أحمد"}))
    assert row[2:] == ["course.create", "أحمد", '{"level": 1}', '{"level": 2}']


def test_a_department_exports_its_own_and_no_hidden_column(api, make_user, it_dept, ba_dept):
    _entry("it", action="student.update", department=it_dept, new={"level": 2, "notes": "سر"})
    _entry("ba", department=ba_dept)
    _entry("college")
    [row] = _rows(api(make_user(Role.DEPARTMENT_MANAGER, department=it_dept)).get(URL))
    assert row[3] == "it" and "سر" not in row[5] and "level" in row[5]


def test_a_name_that_looks_like_a_formula_stays_text(api, make_user):
    _entry('=HYPERLINK("http://x")')
    [row] = _rows(api(make_user(Role.SYSTEM_ADMIN)).get(URL))
    assert row[3].startswith("'=")
