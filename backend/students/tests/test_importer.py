"""Student-file import: validate → preview → commit (docs/02 D3)."""

import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from openpyxl import Workbook

from accounts.rbac import Role
from audit.models import AuditLog
from students.models import StudentImportBatch, StudentRecord

URL = "/api/v1/student-imports"


def _csv(*lines: str, name="students.csv") -> SimpleUploadedFile:
    return SimpleUploadedFile(name, ("\n".join(lines) + "\n").encode("utf-8-sig"), "text/csv")


def _upload(client, file):
    return client.post(URL, {"file": file}, format="multipart")


@pytest.fixture
def head(make_user):
    return make_user(Role.HEAD_REGISTRAR)


def test_preview_then_commit(api, head, it_program):
    file = _csv(
        "رقم النظام,الاسم,رمز البرنامج,المستوى,البريد الإلكتروني,الهاتف,الجنس,الرقم الوطني",
        "26-IT-0001,أحمد  محمد علي,bit,1,Ahmed@X.test,0912345678,ذكر,1234",
        "26-IT-0002,سارة عمر,BIT,9,,,,",
        "26-IT-0003,,BIT,1,,,,",
        "26-IT-0004,منى حسن,NOPE,1,bad-email,,,",
        "26-IT-0001,مكرر,BIT,1,,,,",
    )
    response = _upload(api(head), file)
    assert response.status_code == 201, response.data
    batch = response.data
    assert batch["status"] == "has_errors"
    assert batch["summary"] == {"rows": 5, "create": 1, "update": 0, "skip": 0, "error": 4}
    assert StudentRecord.objects.count() == 0  # nothing written before commit

    rows = api(head).get(f"{URL}/{batch['public_id']}/rows", {"action": "error"}).data["results"]
    errors = {row["row_no"]: " ".join(row["errors"]) for row in rows}
    assert "المستوى" in errors[3]
    assert "الاسم بالعربية" in errors[4]
    assert "لا يوجد برنامج" in errors[5] and "البريد" in errors[5]
    assert "مكرر" in errors[6]

    committed = api(head).post(f"{URL}/{batch['public_id']}/commit")
    assert committed.status_code == 200
    assert committed.data["summary"]["created"] == 1
    record = StudentRecord.objects.get()
    assert record.full_name_ar == "أحمد محمد علي"  # whitespace normalized
    assert record.email == "ahmed@x.test"
    assert record.phone_e164 == "+249912345678"
    assert record.gender == "male"
    assert record.department == it_program.department
    assert record.national_id_hash and "1234" not in record.national_id_hash
    assert AuditLog.objects.filter(action="students.import_commit").exists()

    again = api(head).post(f"{URL}/{batch['public_id']}/commit")
    assert again.status_code == 409


def test_update_shows_changes_and_blank_keeps(api, head, it_program, make_student):
    existing = make_student(
        it_program, "26-IT-0001", name="أحمد محمد", email="old@x.test", status="suspended"
    )
    file = _csv(
        "university_number,full_name_ar,program_code,level,email",
        "26-IT-0001,أحمد محمد,BIT,2,",
        "26-IT-0002,سارة عمر,BIT,1,sara@x.test",
    )
    batch = _upload(api(head), file).data
    assert batch["summary"]["update"] == 1
    rows = api(head).get(f"{URL}/{batch['public_id']}/rows", {"action": "update"}).data["results"]
    assert rows[0]["changes"] == {"level": [1, 2]}
    api(head).post(f"{URL}/{batch['public_id']}/commit")
    existing.refresh_from_db()
    assert existing.level == 2
    assert existing.email == "old@x.test"  # blank cell kept the value
    assert existing.status == "suspended"  # status is never imported


def test_unchanged_rows_are_skipped(api, head, it_program, make_student):
    make_student(it_program, "26-IT-0001", name="أحمد محمد")
    batch = _upload(
        api(head),
        _csv("university_number,full_name_ar,program_code,level", "26-IT-0001,أحمد محمد,BIT,1"),
    ).data
    assert batch["status"] == "validated"
    assert batch["summary"]["skip"] == 1


def test_xlsx_upload(api, head, it_program):
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["university_number", "full_name_ar", "program_code", "level", "birth_date"])
    sheet.append(["26-IT-0009", "خالد يوسف", "BIT", 3, "2004-05-01"])
    buffer = io.BytesIO()
    workbook.save(buffer)
    file = SimpleUploadedFile("list.xlsx", buffer.getvalue())
    batch = _upload(api(head), file).data
    assert batch["summary"]["create"] == 1
    api(head).post(f"{URL}/{batch['public_id']}/commit")
    assert StudentRecord.objects.get().birth_date.isoformat() == "2004-05-01"


@pytest.mark.parametrize(
    ("file", "message"),
    [
        (SimpleUploadedFile("x.pdf", b"%PDF"), "Excel"),
        (SimpleUploadedFile("x.csv", b"name,level\nx,1\n"), "أعمدة مطلوبة ناقصة"),
        (SimpleUploadedFile("x.csv", "university_number\n".encode("utf-16")), "UTF-8"),
    ],
)
def test_unusable_files_are_rejected(api, head, db, file, message):
    response = _upload(api(head), file)
    assert response.status_code == 400
    assert message in response.data["errors"]["file"][0]
    assert not StudentImportBatch.objects.exists()


def test_reject_closes_the_batch(api, head, it_program):
    batch = _upload(
        api(head),
        _csv("university_number,full_name_ar,program_code,level", "26-IT-0001,أحمد,BIT,1"),
    ).data
    assert api(head).post(f"{URL}/{batch['public_id']}/reject").status_code == 200
    assert api(head).post(f"{URL}/{batch['public_id']}/commit").status_code == 409
    assert not StudentRecord.objects.exists()


@pytest.mark.parametrize(
    "role", [Role.DEPARTMENT_MANAGER, Role.REGISTRAR, Role.STUDENT_AFFAIRS, Role.RESULTS_OFFICER]
)
def test_only_head_registrar_and_admin_import(api, make_user, it_dept, it_program, role):
    user = make_user(role, department=it_dept)
    file = _csv("university_number,full_name_ar,program_code,level", "26-IT-0001,أحمد,BIT,1")
    assert _upload(api(user), file).status_code == 403


def test_commit_and_reject_decide_on_the_batch_they_lock(api, head, it_program, make_student):
    """Review 2026-10-25 R18: a page loaded the batch while it was ready. Rejected since, its
    old copy must not commit it (an update row would rewrite an existing student); committed
    since, its old copy must not reject it."""
    from audit.services import RequestMeta
    from students import importer

    make_student(it_program, "26-IT-0001", name="أحمد محمد")
    meta = RequestMeta(actor=head)

    def ready_batch():
        file = _csv(
            "university_number,full_name_ar,program_code,level",
            "26-IT-0001,أحمد محمد,BIT,3",
        )
        made = _upload(api(head), file).data
        return StudentImportBatch.objects.get(public_id=made["public_id"])

    rejected = ready_batch()
    stale = StudentImportBatch.objects.get(pk=rejected.pk)
    importer.reject(meta, rejected)
    with pytest.raises(ValueError):
        importer.commit(meta, stale)
    assert StudentRecord.objects.get(university_number="26-IT-0001").level == 1
    assert StudentImportBatch.objects.get(pk=rejected.pk).status == "rejected"

    committed = ready_batch()
    stale = StudentImportBatch.objects.get(pk=committed.pk)
    importer.commit(meta, committed)
    with pytest.raises(ValueError):
        importer.reject(meta, stale)
    assert StudentImportBatch.objects.get(pk=committed.pk).status == "committed"
    assert AuditLog.objects.filter(action="students.import_reject").count() == 1


def test_an_import_finds_a_number_in_another_case(api, head, it_program):
    """Review 2026-11-10, R78: «26-it-0001» is «26-IT-0001», as the add form stores it; the
    import used to make a second record."""
    StudentRecord.objects.create(
        program=it_program, university_number="26-IT-0001", full_name_ar="أحمد", level=1
    )
    batch = _upload(
        api(head), _csv("رقم النظام,الاسم,رمز البرنامج,المستوى", "26-it-0001,أحمد محمد,BIT,2")
    ).data
    assert batch["summary"]["create"] == 0 and batch["summary"]["update"] == 1, batch["summary"]
    assert api(head).post(f"{URL}/{batch['public_id']}/commit").status_code == 200
    assert list(StudentRecord.objects.values_list("university_number", "level")) == [
        ("26-IT-0001", 2)
    ]


def test_an_import_stores_the_number_as_a_student_types_it(api, head, it_program):
    """Production, 2026-12-08: one of 1,515 numbers copied out of the college's PDFs began
    with a direction mark nobody sees, so its student could never match it."""
    batch = _upload(
        api(head),
        _csv(
            "رقم النظام,الاسم,رمز البرنامج",
            "\u206632220219,أحمد محمد,BIT",
            "٣٢٢٢٠٢٢٠,سارة عمر,BIT",
            "3222 0219,أحمد محمد,BIT",  # the first one again
        ),
    ).data
    assert batch["summary"]["create"] == 2 and batch["summary"]["error"] == 1, batch["summary"]
    assert api(head).post(f"{URL}/{batch['public_id']}/commit").status_code == 200
    assert sorted(StudentRecord.objects.values_list("university_number", flat=True)) == [
        "32220219",
        "32220220",
    ]


def test_the_three_columns_the_owner_asked_for(api, head, it_program, make_student):
    """Owner, 2026-12-02: the file needs the number, the name and the programme's name only;
    the programme's code is found from its name, and the level is optional."""
    make_student(it_program, "26-IT-0009", name="منى حسن", level=3)
    file = _csv(
        "رقم النظام,الاسم,البرنامج",
        "26-it-0001,أحمد محمد,بكالوريوس تقانة المعلومات",
        "26-IT-0002,سارة عمر,  بكالوريوس  تقانه المعلومات ",  # spacing and ة/ه folded
        "26-IT-0003,علي حسن,BIT",  # the code still works
        "26-IT-0009,منى حسن,بكالوريوس تقانة المعلومات",  # blank level keeps the record's
    )
    batch = _upload(api(head), file).data
    assert batch["status"] == "validated", batch
    assert batch["summary"] == {"rows": 4, "create": 3, "update": 0, "skip": 1, "error": 0}
    api(head).post(f"{URL}/{batch['public_id']}/commit")
    records = StudentRecord.objects.order_by("university_number")
    assert [(r.university_number, r.program_id, r.level) for r in records] == [
        ("26-IT-0001", it_program.pk, 1),
        ("26-IT-0002", it_program.pk, 1),
        ("26-IT-0003", it_program.pk, 1),
        ("26-IT-0009", it_program.pk, 3),
    ]


def test_a_name_two_programmes_share_asks_for_the_code(api, head, it_program, it_dept):
    from organization.models import Program

    Program.objects.create(
        department=it_dept,
        code="DIT",
        name_ar="بكالوريوس تقانة المعلومات",
        degree=Program.Degree.DIPLOMA,
        levels_count=3,
        duration_terms=6,
    )
    file = _csv(
        "رقم النظام,الاسم,اسم البرنامج",
        "26-IT-0001,أحمد,بكالوريوس تقانة المعلومات",
        "26-IT-0002,سارة,DIT",
    )
    batch = _upload(api(head), file).data
    assert batch["summary"]["create"] == 1 and batch["summary"]["error"] == 1
    rows = api(head).get(f"{URL}/{batch['public_id']}/rows", {"action": "error"}).data["results"]
    assert "BIT" in rows[0]["errors"][0] and "DIT" in rows[0]["errors"][0]


def test_a_file_without_the_programme_is_refused(api, head, db):
    response = _upload(api(head), _csv("رقم النظام,الاسم,المستوى", "26-IT-0001,أحمد,1"))
    assert response.status_code == 400
    assert "البرنامج" in response.data["errors"]["file"][0]


def test_a_semester_without_a_level_reads_within_level_one(api, head, it_program):
    file = _csv("رقم النظام,الاسم,البرنامج,الفصل الدراسي", "26-IT-0001,أحمد,BIT,2")
    batch = _upload(api(head), file).data
    api(head).post(f"{URL}/{batch['public_id']}/commit")
    record = StudentRecord.objects.get()
    assert (record.level, record.semester) == (1, 2)


def test_plain_english_headers(api, head, it_program):
    file = _csv("System Number,Student Name,Program", "26-IT-0001,أحمد,بكالوريوس تقانة المعلومات")
    batch = _upload(api(head), file).data
    assert batch["summary"]["create"] == 1, batch


def test_the_portals_word_for_the_number_is_a_header(api, head, it_program):
    """Owner, 2026-12-02: the portal says «رقم النظام» only; the old name is not a header."""
    file = _csv("رقم النظام,الاسم,البرنامج", "202600001,أحمد,BIT")
    assert _upload(api(head), file).data["summary"]["create"] == 1
    old = _upload(api(head), _csv("الرقم" + " الجامعي,الاسم,البرنامج", "202600002,سارة,BIT"))
    assert old.status_code == 400 and "رقم النظام" in old.data["errors"]["file"][0]


def test_a_real_error_in_a_commit_is_not_called_already_committed(
    api, head, it_program, monkeypatch
):
    """Review 2026-12-16 L3-001: only a closed batch answers 409 «batch_closed»; any other
    error inside the commit surfaces as the error it is (and rolls back)."""
    from students import importer

    file = _csv("university_number,full_name_ar,program_code,level", "26-IT-0009,منى,BIT,1")
    batch = _upload(api(head), file).data["public_id"]
    assert api(head).post(f"{URL}/{batch}/commit").status_code == 200
    again = api(head).post(f"{URL}/{batch}/commit")
    assert (again.status_code, again.data["code"]) == (409, "batch_closed")

    def broken():
        raise ValueError("a bug, not a closed batch")

    other = _upload(
        api(head), _csv("university_number,full_name_ar,program_code,level", "26-IT-0010,هند,BIT,1")
    ).data["public_id"]
    monkeypatch.setattr(importer, "current_semester", broken)
    with pytest.raises(ValueError, match="a bug"):
        api(head).post(f"{URL}/{other}/commit")
    assert not StudentRecord.objects.filter(university_number="26-IT-0010").exists()
