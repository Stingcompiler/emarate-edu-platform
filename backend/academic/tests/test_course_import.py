"""A programme's courses from the college's file (2026-12-25): shown first, then applied."""

import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from openpyxl import Workbook

from academic.models import Course
from accounts.rbac import Role
from audit.models import AuditLog
from organization.models import Program, ProgramTrack

URL = "/api/v1/courses/import"
HEADER = ["رمز المادة", "اسم المادة", "الساعات", "المستوى", "الفصل الدراسي", "التخصص"]


def sheet(*rows, header=HEADER) -> bytes:
    book = Workbook()
    book.active.append(header)
    for row in rows:
        book.active.append(row)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def send(client, program, content, digest="", name="plan.xlsx"):
    return client.post(
        URL,
        {"program": program.pk, "file": SimpleUploadedFile(name, content), "digest": digest},
        format="multipart",
    )


@pytest.fixture
def head(make_user, it_dept):
    return make_user(Role.DEPARTMENT_MANAGER, department=it_dept)


def test_the_file_is_shown_then_applied(api, head, it_program):
    client = api(head)
    content = sheet(
        ["it 201", "تراكيب البيانات", 3, 2, 3, None],
        ["IT٢٠٢", "قواعد البيانات", None, None, "الفصل الرابع", None],
    )
    shown = send(client, it_program, content)
    assert shown.status_code == 200, shown.data
    assert (shown.data["create"], shown.data["error"], shown.data["applied"]) == (2, 0, False)
    assert not Course.objects.filter(program=it_program, name_ar="تراكيب البيانات").exists()

    done = send(client, it_program, content, shown.data["digest"])
    assert done.status_code == 200, done.data
    assert done.data["applied"] is True
    first = Course.objects.get(program=it_program, code="IT 201")
    assert (first.default_level, first.default_term_order, first.credit_hours) == (2, 1, 3)
    second = Course.objects.get(program=it_program, code="IT202")
    # The fourth semester alone says the level; the hours left blank are the usual three.
    assert (second.default_level, second.default_term_order, second.credit_hours) == (2, 2, 3)
    assert second.department_id == it_program.department_id
    entry = AuditLog.objects.get(action="course.create", target_id=str(first.pk))
    assert entry.actor == head and entry.new["code"] == "IT 201"

    # The same file again changes nothing.
    again = send(client, it_program, content)
    assert (again.data["create"], again.data["update"], again.data["skip"]) == (0, 0, 2)


def test_a_known_course_changes_only_where_the_file_says(api, head, it_program):
    course = Course.objects.create(
        program=it_program,
        code="IT301",
        name_ar="شبكات",
        name_en="Networks",
        credit_hours=4,
        default_level=3,
        default_term_order=2,
        is_active=False,
    )
    content = sheet(["it301", "شبكات الحاسوب", None, None, None, None])
    shown = send(api(head), it_program, content)
    row = shown.data["rows"][0]
    assert row["action"] == "update" and row["stopped"] is True
    assert [dict(c) for c in row["changes"]] == [
        {"field": "name_ar", "old": "شبكات", "new": "شبكات الحاسوب"}
    ]
    assert send(api(head), it_program, content, shown.data["digest"]).status_code == 200
    course.refresh_from_db()
    assert (course.name_ar, course.name_en, course.credit_hours) == ("شبكات الحاسوب", "Networks", 4)
    assert (course.default_level, course.default_term_order, course.is_active) == (3, 2, False)
    entry = AuditLog.objects.get(action="course.update", target_id=str(course.pk))
    assert entry.old["name_ar"] == "شبكات"


def test_tracks_by_name(api, head, it_program):
    it_program.tracks_from_semester = 3
    it_program.save()
    software = ProgramTrack.objects.create(program=it_program, name_ar="برمجيات")
    networks = ProgramTrack.objects.create(program=it_program, name_ar="شبكات", name_en="Networks")
    content = sheet(
        ["T1", "أولى", 3, 2, 3, "برمجيات، networks"],
        ["T2", "ثانية", 3, 2, 3, "الكل"],
        ["T3", "ثالثة", 3, 2, 3, "محاسبة"],
        ["T4", "رابعة", 3, 1, 1, "برمجيات"],  # before the tracks start
    )
    shown = send(api(head), it_program, content)
    assert [r["action"] for r in shown.data["rows"]] == ["create", "create", "error", "error"]
    assert "محاسبة" in shown.data["rows"][2]["errors"][0]
    send(api(head), it_program, content, shown.data["digest"])
    assert set(Course.objects.get(code="T1").tracks.all()) == {software, networks}
    assert not Course.objects.get(code="T2").tracks.exists()
    # A blank cell keeps the tracks; «الكل» gives the course to everyone.
    for cell, left in ((None, 2), ("الكل", 0)):
        content = sheet(["T1", "أولى", 3, 2, 3, cell])
        shown = send(api(head), it_program, content)
        send(api(head), it_program, content, shown.data["digest"])
        assert Course.objects.get(code="T1").tracks.count() == left


@pytest.mark.parametrize(
    "row",
    [
        ["", "بلا رمز", 3, 1, 1, None],
        ["E1", "", 3, 1, 1, None],
        ["E1", "بلا فصل", 3, 1, None, None],
        ["E1", "ساعات كثيرة", 13, 1, 1, None],
        ["E1", "نصف ساعة", 2.5, 1, 1, None],
        ["E1", "فصل خارج المستوى", 3, 1, 5, None],
        ["E1", "مستوى نصي", 3, "أول", 1, None],
        ["E1", "بعد آخر مستوى", 3, 9, 1, None],
        ["E" * 21, "رمز طويل", 3, 1, 1, None],
    ],
)
def test_a_wrong_row_is_left_out_and_named(api, head, it_program, row):
    content = sheet(row, ["OK1", "سليمة", 3, 1, 1, None])
    shown = send(api(head), it_program, content)
    wrong, right = shown.data["rows"]
    assert wrong["action"] == "error" and wrong["errors"] and wrong["row_no"] == 2
    assert right["action"] == "create"
    before = Course.objects.count()
    send(api(head), it_program, content, shown.data["digest"])
    assert Course.objects.count() == before + 1


def test_a_code_written_twice_is_refused_the_second_time(api, head, it_program):
    content = sheet(["D 1", "أولى", 3, 1, 1, None], ["d1", "ثانية", 3, 1, 1, None])
    shown = send(api(head), it_program, content)
    assert [r["action"] for r in shown.data["rows"]] == ["create", "error"]


def test_what_was_not_shown_is_not_applied(api, head, it_program):
    content = sheet(["C1", "أولى", 3, 1, 1, None])
    shown = send(api(head), it_program, content)
    Course.objects.create(program=it_program, code="C1", name_ar="سبقت")
    late = send(api(head), it_program, content, shown.data["digest"])
    assert late.status_code == 409 and late.data["code"] == "plan_changed"
    assert Course.objects.get(program=it_program, code="C1").name_ar == "سبقت"


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("plan.xlsx", b"not a workbook"),
        ("plan.xlsx", b"PK\x03\x04cut short"),
        ("plan.pdf", b"%PDF"),
        ("plan.csv", "رمز المادة,اسم المادة\nX,ص".encode("cp1256")),
        ("plan.csv", "رمز المادة,الساعات\nX,3".encode()),  # no name column
    ],
)
def test_a_file_that_cannot_be_used_says_so(api, head, it_program, name, content):
    refused = send(api(head), it_program, content, name=name)
    assert refused.status_code == 400 and "file" in refused.data["errors"]


def test_who_may_import(api, make_user, it_dept, ba_dept, it_program):
    content = sheet(["W1", "مادة", 3, 1, 1, None])
    other = Program.objects.create(
        department=it_dept,
        code="OTH",
        name_ar="آخر",
        degree="diploma",
        levels_count=2,
        duration_terms=4,
    )
    allowed = {
        Role.SYSTEM_ADMIN: {},
        Role.ACADEMIC_AFFAIRS: {},
        Role.DEPARTMENT_MANAGER: {"department": it_dept},
        Role.PROGRAM_MANAGER: {"program": it_program},
    }
    for role, scope in allowed.items():
        assert send(api(make_user(role, **scope)), it_program, content).status_code == 200, role
    refused = [
        (Role.DEPARTMENT_MANAGER, {"department": ba_dept}, it_program),
        (Role.PROGRAM_MANAGER, {"program": it_program}, other),
        (Role.HEAD_REGISTRAR, {}, it_program),
        (Role.TEACHER, {}, it_program),
        (Role.STUDENT, {}, it_program),
    ]
    for role, scope, program in refused:
        assert send(api(make_user(role, **scope)), program, content).status_code == 403, role
