"""Results: import → commit → publish, corrections, display rules, GPA (Phase 4)."""

from datetime import date
from decimal import Decimal

import pytest

from academic.models import Course, CourseOffering, Enrollment, Term
from accounts.rbac import Role
from audit.models import AuditLog
from conftest import csv_upload, pdf_upload
from notifications.models import Notification
from results.models import AcademicResult, GradingScale, ResultCorrection, TermResultRelease

URL = "/api/v1/result-imports"
HEADER = "رقم النظام,رمز المقرر,الدرجة,التقدير,الحالة"


@pytest.fixture
def officer(make_user):
    return make_user(Role.RESULTS_OFFICER)


def _upload(client, term, *lines, department=None):
    body = {"file": csv_upload("results.csv", HEADER, *lines), "term": term.pk}
    if department is not None:
        body["department"] = department.pk
    return client.post(URL, body, format="multipart")


def _publish(api, user, term, *lines, capture):
    batch = _upload(api(user), term, *lines).data["public_id"]
    assert api(user).post(f"{URL}/{batch}/commit").status_code == 200
    with capture(execute=True):
        assert api(user).post(f"{URL}/{batch}/publish").status_code == 200
    return batch


def test_import_preview_commit_publish(
    api, officer, classroom, term, make_student, it_program, django_capture_on_commit_callbacks
):
    stranger = make_student(it_program, "26-IT-0999")  # not enrolled
    response = _upload(
        api(officer),
        term,
        "26-IT-0100,it101,91,,",
        "26-IT-0100,IT101,80,,",  # duplicate
        "26-XX-0000,IT101,50,,",
        f"{stranger.university_number},IT101,70,,",
        "26-IT-0100,NOPE,70,,",
        "26-IT-0100,IT101,,,",
    )
    assert response.status_code == 201, response.data
    batch = response.data
    assert batch["summary"] == {"rows": 6, "create": 1, "error": 5}
    errors = (
        api(officer).get(f"{URL}/{batch['public_id']}/rows", {"action": "error"}).data["results"]
    )
    messages = " | ".join(" ".join(r["errors"]) for r in errors)
    for text in ("مكرر", "لا يوجد طالب", "غير مسجل", "لا توجد شعبة", "الدرجة: مطلوبة"):
        assert text in messages
    assert not AcademicResult.objects.exists()

    assert api(officer).post(f"{URL}/{batch['public_id']}/commit").status_code == 200
    result = AcademicResult.objects.get()
    assert (result.letter, result.grade_points, result.status) == ("A", Decimal("4.00"), "pass")
    student = api(classroom.student)
    assert student.get("/api/v1/me/results").data["terms"] == []

    with django_capture_on_commit_callbacks(execute=True):
        assert api(officer).post(f"{URL}/{batch['public_id']}/publish").status_code == 200
    mine = student.get("/api/v1/me/results").data
    assert mine["terms"][0]["results"][0]["letter"] == "A"
    assert mine["cumulative_gpa"] == "4.00"
    assert Notification.objects.filter(category="results").exists()
    assert api(classroom.student).get("/api/v1/notifications").data["count"] == 1

    assert api(officer).post(f"{URL}/{batch['public_id']}/unpublish").status_code == 200
    assert student.get("/api/v1/me/results").data["terms"] == []
    assert api(officer).delete(f"{URL}/{batch['public_id']}").status_code == 409
    assert {"results.commit", "results.publish", "results.unpublish"} <= set(
        AuditLog.objects.values_list("action", flat=True)
    )


def test_existing_results_need_a_correction(
    api, officer, classroom, term, django_capture_on_commit_callbacks
):
    _publish(
        api, officer, term, "26-IT-0100,IT101,91,,", capture=django_capture_on_commit_callbacks
    )
    again = _upload(api(officer), term, "26-IT-0100,IT101,60,,").data
    assert again["summary"]["error"] == 1


def test_letter_must_match_the_scale_and_statuses(api, officer, classroom, term):
    batch = _upload(api(officer), term, "26-IT-0100,IT101,91,B,").data
    assert batch["summary"]["error"] == 1
    absent = _upload(api(officer), term, "26-IT-0100,IT101,,,غائب").data
    assert absent["summary"]["create"] == 1


def test_department_uploads_stay_in_the_department(
    api, make_user, classroom, term, it_dept, ba_dept, ba_offering, make_student, ba_program
):
    manager = make_user(Role.DEPARTMENT_MANAGER, department=it_dept)
    body = {"file": csv_upload("r.csv", HEADER, "26-IT-0100,IT101,70,,"), "term": term.pk}
    assert (
        api(manager).post(URL, body, format="multipart").status_code == 400
    )  # department required
    assert (
        _upload(api(manager), term, "26-IT-0100,IT101,70,,", department=ba_dept).status_code == 403
    )
    ba_student = make_student(ba_program, "26-BA-0500")
    Enrollment.objects.create(offering=ba_offering, student_record=ba_student)
    batch = _upload(
        api(manager), term, "26-IT-0100,IT101,70,,", "26-BA-0500,BA101,70,,", department=it_dept
    ).data
    assert batch["summary"] == {"rows": 2, "create": 1, "error": 1}
    other = make_user(Role.DEPARTMENT_MANAGER, department=ba_dept)
    assert api(other).get(f"{URL}/{batch['public_id']}").status_code == 404
    assert api(other).post(f"{URL}/{batch['public_id']}/commit").status_code == 404
    # The supervisor deletes nothing (docs/03 §3.7); the manager removes the uncommitted batch.
    assert (
        api(make_user(Role.DEPARTMENT_SUPERVISOR, department=it_dept))
        .delete(f"{URL}/{batch['public_id']}")
        .status_code
        == 403
    )
    assert api(manager).delete(f"{URL}/{batch['public_id']}").status_code == 204


def test_corrections_need_academic_affairs(
    api, officer, classroom, term, make_user, it_dept, django_capture_on_commit_callbacks
):
    _publish(
        api, officer, term, "26-IT-0100,IT101,58,,", capture=django_capture_on_commit_callbacks
    )
    result = AcademicResult.objects.get()
    assert result.letter == "F"
    url = f"/api/v1/results/{result.pk}/corrections"
    manager = make_user(Role.DEPARTMENT_MANAGER, department=it_dept)
    assert api(manager).post(url, {"score": "62", "reason": "خطأ رصد"}).status_code == 403
    assert api(officer).post(url, {"score": "62", "reason": ""}).status_code == 400
    created = api(officer).post(url, {"score": "62", "reason": "خطأ في الرصد"})
    assert created.status_code == 201, created.data
    assert created.data["new"]["letter"] == "C"
    assert api(officer).post(url, {"score": "70", "reason": "مرة أخرى"}).status_code == 409

    decide = f"/api/v1/result-corrections/{created.data['public_id']}/decide"
    assert api(officer).post(decide, {"approve": True}).status_code == 403
    affairs = make_user(Role.ACADEMIC_AFFAIRS)
    # Rejecting needs a reason (review 2026-09-29); nothing changes without one.
    assert api(affairs).post(decide, {"approve": False, "note": " "}).status_code == 400
    with django_capture_on_commit_callbacks(execute=True):
        assert api(affairs).post(decide, {"approve": True, "note": "موافق"}).status_code == 200
    result.refresh_from_db()
    assert (result.score, result.letter, result.status, result.version) == (
        Decimal("62.00"),
        "C",
        "pass",
        2,
    )
    titles = [
        n["title"] for n in api(classroom.student).get("/api/v1/notifications").data["results"]
    ]
    assert titles[0].startswith("عُدّلت نتيجة")
    assert api(affairs).post(decide, {"approve": False}).status_code == 409


@pytest.mark.parametrize("status", ["pass", "fail"])
def test_a_pass_or_fail_correction_needs_the_score(
    api, officer, classroom, term, status, django_capture_on_commit_callbacks
):
    """L3-003 (owner, 2026-12-16): pass or fail follows from the score, so a status-only
    correction to either would keep the old letter and points; it is refused on ``score``."""
    _publish(
        api, officer, term, "26-IT-0100,IT101,,,غائب", capture=django_capture_on_commit_callbacks
    )
    result = AcademicResult.objects.get()
    url = f"/api/v1/results/{result.pk}/corrections"
    refused = api(officer).post(url, {"status": status, "reason": "خطأ رصد"})
    assert refused.status_code == 400, refused.data
    assert "score" in refused.data["errors"]
    assert not ResultCorrection.objects.exists()
    # With the score it goes through, and the status follows from it.
    given = api(officer).post(url, {"score": "75", "status": status, "reason": "خطأ رصد"})
    assert given.status_code == 201, given.data
    assert given.data["new"]["letter"] != "" and given.data["new"]["score"] == "75.00"


@pytest.mark.parametrize("status", ["absent", "withdrawn", "incomplete"])
def test_a_status_only_correction_still_clears_the_score(
    api, officer, classroom, term, status, django_capture_on_commit_callbacks
):
    """L3-003: absent, withdrawn and incomplete need no score; the correction clears it."""
    _publish(
        api, officer, term, "26-IT-0100,IT101,77,,", capture=django_capture_on_commit_callbacks
    )
    result = AcademicResult.objects.get()
    created = api(officer).post(
        f"/api/v1/results/{result.pk}/corrections", {"status": status, "reason": "قرار"}
    )
    assert created.status_code == 201, created.data
    assert created.data["new"] == {
        "score": None,
        "letter": "",
        "grade_points": "0.00",
        "status": status,
    }


def test_display_rules(
    api, officer, classroom, term, make_user, django_capture_on_commit_callbacks
):
    _publish(
        api, officer, term, "26-IT-0100,IT101,77,,", capture=django_capture_on_commit_callbacks
    )
    assert (
        api(officer)
        .patch("/api/v1/results/settings", {"show_score": False, "show_gpa": False}, format="json")
        .status_code
        == 200
    )
    view = api(classroom.student).get("/api/v1/me/results").data
    row = view["terms"][0]["results"][0]
    assert row["score"] is None and row["letter"] == "B+" and view["cumulative_gpa"] is None
    assert (
        api(make_user(Role.HEAD_REGISTRAR))
        .patch("/api/v1/results/settings", {"show_score": True}, format="json")
        .status_code
        == 403
    )
    release = api(officer).post(
        "/api/v1/results/term-releases",
        {"term": term.pk, "program": None, "is_visible": False},
        format="json",
    )
    assert release.status_code == 201, release.data
    assert api(classroom.student).get("/api/v1/me/results").data["terms"] == []


def test_gpa_uses_credit_hours_and_program_scale(
    api, officer, classroom, term, it_program, it_dept, django_capture_on_commit_callbacks
):
    lab = Course.objects.create(
        department=it_dept, program=it_program, code="IT150", name_ar="مختبر", credit_hours=2
    )
    offering = CourseOffering.objects.create(course=lab, term=term)
    Enrollment.objects.create(offering=offering, student_record=classroom.record)
    GradingScale.objects.create(
        program=it_program,
        ranges=[
            {"min": 90, "letter": "A", "points": "4"},
            {"min": 60, "letter": "C", "points": "2"},
            {"min": 0, "letter": "F", "points": "0"},
        ],
    )
    _publish(
        api,
        officer,
        term,
        "26-IT-0100,IT101,95,,",
        "26-IT-0100,IT150,65,,",
        capture=django_capture_on_commit_callbacks,
    )
    view = api(classroom.student).get("/api/v1/me/results").data
    assert view["terms"][0]["gpa"] == "3.20"  # (4×3 + 2×2) / 5


def test_teachers_see_their_courses_and_export(
    api, officer, classroom, term, make_user, django_capture_on_commit_callbacks
):
    _publish(
        api, officer, term, "26-IT-0100,IT101,91,,", capture=django_capture_on_commit_callbacks
    )
    assert api(classroom.teacher).get("/api/v1/results").data["count"] == 1
    assert api(make_user(Role.TEACHER)).get("/api/v1/results").data["count"] == 0
    export = api(classroom.teacher).get("/api/v1/results/export", {"term": term.pk})
    assert export.status_code == 200
    body = export.content.decode("utf-8")
    assert body.startswith("﻿") and "26-IT-0100" in body
    assert body.splitlines()[0].lstrip("﻿").startswith("رقم النظام,الاسم,رمز المادة,المادة")
    assert (
        api(classroom.student).get("/api/v1/results/export", {"term": term.pk}).status_code == 403
    )


def test_a_file_may_say_the_course_either_way(api, officer, classroom, term):
    """The interface says «رمز المادة» (L4-009); files with the old «رمز المقرر» still import."""
    for header in ("رقم النظام,رمز المادة,الدرجة", "رقم النظام,رمز المقرر,الدرجة"):
        body = {"file": csv_upload("results.csv", header, "26-IT-0100,IT101,91"), "term": term.pk}
        response = api(officer).post(URL, body, format="multipart")
        assert response.status_code == 201, response.data
        assert response.data["summary"]["error"] == 0, header


def test_an_exported_file_imports_back(
    api, officer, classroom, term, django_capture_on_commit_callbacks
):
    """The export carries the course's code and its name side by side: the name is not read as
    the code (it overwrote it, so an exported file could not come back), and the section
    travels with it."""
    _publish(
        api, officer, term, "26-IT-0100,IT101,91,,", capture=django_capture_on_commit_callbacks
    )
    exported = api(officer).get("/api/v1/results/export", {"term": term.pk}).content
    assert (
        exported.decode("utf-8")
        .splitlines()[0]
        .lstrip("\ufeff")
        .startswith("رقم النظام,الاسم,رمز المادة,المادة,الشعبة,الدرجة")
    )

    def upload():
        body = {"file": csv_upload("results.csv", exported.decode("utf-8-sig")), "term": term.pk}
        response = api(officer).post(URL, body, format="multipart")
        assert response.status_code == 201, response.data
        return response.data

    # Already there: the one complaint is that, not an unknown course.
    again = upload()
    assert again["summary"]["error"] == 1
    errors = [
        e
        for row in api(officer).get(f"{URL}/{again['public_id']}/rows").data["results"]
        for e in row["errors"]
    ]
    assert errors == ["له نتيجة بالفعل؛ اطلب تعديلًا بدلًا من ذلك"], errors
    # Gone (say, another copy of the portal): it imports as it was exported.
    AcademicResult.objects.all().delete()
    fresh = upload()
    assert fresh["summary"] == {**fresh["summary"], "create": 1, "error": 0}


def test_a_file_with_only_the_course_column_still_gives_the_code(api, officer, classroom, term):
    """«المادة» alone (no «رمز المادة» beside it) holds the code, as files did before."""
    body = {
        "file": csv_upload("results.csv", "رقم النظام,المادة,الدرجة", "26-IT-0100,IT101,91"),
        "term": term.pk,
    }
    response = api(officer).post(URL, body, format="multipart")
    assert response.status_code == 201, response.data
    assert response.data["summary"]["error"] == 0


def test_delete_needs_an_uncommitted_batch_and_release_is_audited(api, officer, classroom, term):
    batch = _upload(api(officer), term, "26-IT-0100,IT101,91,,").data["public_id"]
    assert api(officer).delete(f"{URL}/{batch}").status_code == 204
    assert not TermResultRelease.objects.exists()


def test_plan_progress_per_level(
    api, officer, classroom, term, it_dept, it_program, django_capture_on_commit_callbacks
):
    """Board DesktopStudentResults «التقدم في الخطة»: hours earned against the plan, per level."""
    # Plan: IT101 (level 1, 3h, the fixture), a shared department course (level 1, 2h), a level 2
    # course (4h); an inactive course and another department's course don't count.
    shared = Course.objects.create(
        department=it_dept, code="GEN1", name_ar="مهارات", credit_hours=2, default_term_order=2
    )
    Course.objects.create(
        department=it_dept,
        program=it_program,
        code="IT201",
        name_ar="هياكل",
        default_level=2,
        credit_hours=4,
    )
    Course.objects.create(
        department=it_dept, program=it_program, code="OLD1", name_ar="قديم", is_active=False
    )
    mine = api(classroom.student).get("/api/v1/me/results").data
    assert mine["plan"] == {
        "total_hours": 9,
        "earned_hours": 0,
        "levels": [
            {
                "level": 1,
                "required": 5,
                "earned": 0,
                "semesters": [
                    {"semester": 1, "required": 3, "earned": 0},
                    {"semester": 2, "required": 2, "earned": 0},
                ],
            },
            {
                "level": 2,
                "required": 4,
                "earned": 0,
                "semesters": [{"semester": 1, "required": 4, "earned": 0}],
            },
        ],
    }
    # A published pass counts once even with a retake; a fail doesn't count.
    record_ = classroom.record
    later = Term.objects.create(
        academic_year=term.academic_year,
        order=2,
        name_ar="الفصل الثاني",
        starts_on=date(2027, 2, 1),
        ends_on=date(2027, 6, 30),
    )
    retake = CourseOffering.objects.create(course=classroom.offering.course, term=later)
    gen = CourseOffering.objects.create(course=shared, term=term)
    for offering in (retake, gen):
        Enrollment.objects.create(offering=offering, student_record=record_)
    capture = django_capture_on_commit_callbacks
    _publish(api, officer, term, "26-IT-0100,IT101,80,,", "26-IT-0100,GEN1,30,,", capture=capture)
    _publish(api, officer, later, "26-IT-0100,IT101,85,,", capture=capture)
    it_program.total_credit_hours = 132
    it_program.save()
    plan = api(classroom.student).get("/api/v1/me/results").data["plan"]
    assert (plan["total_hours"], plan["earned_hours"]) == (132, 3)
    assert plan["levels"][0]["earned"] == 3
    assert plan["levels"][0]["semesters"][0] == {"semester": 1, "required": 3, "earned": 3}
    # A term the results officer has hidden doesn't count.
    TermResultRelease.objects.create(term=term, is_visible=False)
    TermResultRelease.objects.create(term=later, is_visible=False)
    assert api(classroom.student).get("/api/v1/me/results").data["plan"]["earned_hours"] == 0


def test_plan_progress_is_null_without_courses(api, make_user, make_student, ba_program):
    student = make_user(Role.STUDENT)
    make_student(ba_program, "26-BA-0001", user=student)
    assert api(student).get("/api/v1/me/results").data["plan"] is None


def test_a_second_decision_on_a_correction_cannot_reverse_the_first(
    api, officer, classroom, term, make_user
):
    """Review 2026-10-04 C4: an approval then a stale rejection left the correction "rejected"
    while the result kept the approved score."""
    from audit.services import RequestMeta
    from core.errors import Conflict
    from results import services
    from results.models import ResultCorrection

    batch = _upload(api(officer), term, "26-IT-0100,IT101,58,,").data["public_id"]
    assert api(officer).post(f"/api/v1/result-imports/{batch}/commit").status_code == 200
    result = AcademicResult.objects.get()
    correction = services.request_correction(
        RequestMeta(actor=officer), result, score=62, reason="خطأ إدخال"
    )
    stale = ResultCorrection.objects.get(pk=correction.pk)
    meta = RequestMeta(actor=make_user(Role.ACADEMIC_AFFAIRS))
    services.decide_correction(meta, correction, approve=True)
    with pytest.raises(Conflict):
        services.decide_correction(meta, stale, approve=False, note="طلب ثانٍ")
    correction.refresh_from_db()
    result.refresh_from_db()
    assert correction.status == "approved" and result.score == Decimal("62")
    assert result.version == 2  # one new version, not two


def test_only_one_default_grading_scale(api, make_user, it_program):
    """Review 2026-10-08 R06: a second default (program empty) was accepted and ignored."""
    from django.db import IntegrityError, transaction

    client = api(make_user(Role.SYSTEM_ADMIN))
    url = "/api/v1/results/grading-scales"
    body = {"program": None, "ranges": [{"min": "0", "letter": "F", "points": "0"}]}
    first = client.post(url, body, format="json")
    assert first.status_code == 201, first.data
    again = client.post(
        url, {"ranges": [{"min": "0", "letter": "A", "points": "4"}]}, format="json"
    )
    assert again.status_code == 400 and "program" in again.data["errors"]
    assert GradingScale.objects.filter(program__isnull=True).count() == 1
    # Editing the default itself is fine; a programme gets its own scale once.
    edited = client.put(f"{url}/{first.data['id']}", body, format="json")
    assert edited.status_code == 200, edited.data
    own = {**body, "program": it_program.pk}
    assert client.post(url, own, format="json").status_code == 201
    assert client.post(url, own, format="json").status_code == 400
    # The database refuses a second default too, whatever writes it.
    with pytest.raises(IntegrityError), transaction.atomic():
        GradingScale.objects.create(program=None, ranges=[])


def test_a_second_publish_from_a_stale_copy_is_refused(api, officer, classroom, term):
    """Review 2026-12-16 L1-003: two publish requests at once (a double click) read the batch
    before either saved; the second must be refused, not publish and notify everyone again."""
    from audit.services import RequestMeta
    from core.errors import Conflict
    from notifications.models import Notification
    from results import services
    from results.models import ResultImportBatch

    batch = _upload(api(officer), term, "26-IT-0100,IT101,91,,").data["public_id"]
    first, second = (ResultImportBatch.objects.get(public_id=batch) for _ in range(2))
    meta = RequestMeta(actor=officer)
    services.commit(meta, first)
    with pytest.raises(Conflict):
        services.commit(meta, second)  # read before the commit was saved
    first, second = (ResultImportBatch.objects.get(public_id=batch) for _ in range(2))
    services.set_published(meta, first, True)
    with pytest.raises(Conflict):
        services.set_published(meta, second, True)
    assert Notification.objects.filter(category="results").count() == 1


def test_gpa_leaves_out_absent_withdrawn_and_incomplete(
    api, officer, classroom, term, it_program, it_dept, django_capture_on_commit_callbacks
):
    """Review 2026-12-16 (BUSINESS_LOGIC.md, untested rule): only pass and fail count in the
    GPA; an absent, withdrawn or incomplete course neither adds points nor hours."""
    codes = []
    for code in ("IT150", "IT151", "IT152"):
        course = Course.objects.create(
            department=it_dept, program=it_program, code=code, name_ar=code, credit_hours=2
        )
        offering = CourseOffering.objects.create(course=course, term=term)
        Enrollment.objects.create(offering=offering, student_record=classroom.record)
        codes.append(code)
    _publish(
        api,
        officer,
        term,
        "26-IT-0100,IT101,95,,",
        f"26-IT-0100,{codes[0]},,,absent",
        f"26-IT-0100,{codes[1]},,,withdrawn",
        f"26-IT-0100,{codes[2]},,,incomplete",
        capture=django_capture_on_commit_callbacks,
    )
    view = api(classroom.student).get("/api/v1/me/results").data
    assert len(view["terms"][0]["results"]) == 4
    assert view["terms"][0]["gpa"] == "4.00"  # IT101 alone (A); 2.40 if absent counted as 0
    assert view["cumulative_gpa"] == "4.00"


def test_a_closed_history_shows_the_latest_term_only(
    api,
    officer,
    classroom,
    term,
    it_course,
    it_dept,
    it_program,
    django_capture_on_commit_callbacks,
):
    """Review 2026-12-16 (BUSINESS_LOGIC.md, untested rule): with «history_open» off a student
    sees only the latest term, and the cumulative GPA is then that term's (as it is today —
    whether «cumulative» should still cover hidden terms is an open question, REVIEW_REPORT
    L3-004). The earlier term holds another course: a retaken one counts by its latest
    attempt only (L3-004), which would hide the difference."""
    from academic.models import AcademicYear

    year = AcademicYear.objects.create(
        name="2025/2026", starts_on=date(2025, 9, 1), ends_on=date(2026, 7, 31)
    )
    earlier = Term.objects.create(
        academic_year=year,
        order=2,
        name_ar="الفصل الثاني",
        starts_on=date(2026, 2, 1),
        ends_on=date(2026, 6, 30),
    )
    other = Course.objects.create(
        department=it_dept, program=it_program, code="IT150", name_ar="IT150", credit_hours=3
    )
    old = CourseOffering.objects.create(course=other, term=earlier)
    Enrollment.objects.create(offering=old, student_record=classroom.record)
    capture = django_capture_on_commit_callbacks
    _publish(api, officer, earlier, "26-IT-0100,IT150,65,,", capture=capture)  # C+ 2.50
    _publish(api, officer, term, "26-IT-0100,IT101,95,,", capture=capture)  # A 4.00
    view = api(classroom.student).get("/api/v1/me/results").data
    assert len(view["terms"]) == 2 and view["cumulative_gpa"] == "3.25"
    assert (
        api(officer)
        .patch("/api/v1/results/settings", {"history_open": False}, format="json")
        .status_code
        == 200
    )
    view = api(classroom.student).get("/api/v1/me/results").data
    assert len(view["terms"]) == 1 and view["terms"][0]["gpa"] == "4.00"
    assert view["cumulative_gpa"] == "4.00"


def _earlier_term():
    from academic.models import AcademicYear

    year = AcademicYear.objects.create(
        name="2025/2026", starts_on=date(2025, 9, 1), ends_on=date(2026, 7, 31)
    )
    return Term.objects.create(
        academic_year=year,
        order=2,
        name_ar="الفصل الثاني",
        starts_on=date(2026, 2, 1),
        ends_on=date(2026, 6, 30),
    )


def test_a_retaken_course_counts_its_latest_attempt_only(
    api,
    officer,
    classroom,
    term,
    it_course,
    it_program,
    it_dept,
    django_capture_on_commit_callbacks,
):
    """L3-004 (owner, 2026-12-16): a course taken again counts once, by its latest attempt, in
    the cumulative GPA, the transcript's earned hours and the plan's progress; each term's own
    GPA still shows that term's rows."""
    earlier = _earlier_term()
    courses = [it_course] + [
        Course.objects.create(
            department=it_dept, program=it_program, code=code, name_ar=code, credit_hours=3
        )
        for code in ("IT150", "IT151", "IT152")
    ]
    for course in courses:
        for when in (earlier, term):
            if course.code == "IT152" and when == term:
                continue  # taken once only
            offering, _ = CourseOffering.objects.get_or_create(course=course, term=when)
            Enrollment.objects.get_or_create(offering=offering, student_record=classroom.record)
    capture = django_capture_on_commit_callbacks
    _publish(
        api,
        officer,
        earlier,
        "26-IT-0100,IT101,50,,",  # F 0.00, retaken and passed
        "26-IT-0100,IT150,65,,",  # C+ 2.50, retaken for a better mark
        "26-IT-0100,IT151,90,,",  # A 4.00, retaken and failed
        "26-IT-0100,IT152,80,,",  # B+ 3.50, taken once
        capture=capture,
    )
    _publish(
        api,
        officer,
        term,
        "26-IT-0100,IT101,95,,",  # A 4.00
        "26-IT-0100,IT150,90,,",  # A 4.00
        "26-IT-0100,IT151,40,,",  # F 0.00
        capture=capture,
    )
    view = api(classroom.student).get("/api/v1/me/results").data
    assert [t["gpa"] for t in view["terms"]] == ["2.67", "2.50"]  # each term its own rows
    # Latest attempts: IT101 A, IT150 A, IT151 F, IT152 B+ → 11.5 / 4 = 2.875. Every row
    # would give 2.57.
    assert view["cumulative_gpa"] == "2.88"
    # Passed once each, by the latest attempt: IT101, IT150, IT152 (not IT151, failed last).
    assert view["plan"]["earned_hours"] == 9
    transcript = api(officer).get("/api/v1/transcripts/26-IT-0100").data
    assert transcript["cumulative_gpa"] == "2.88"
    assert transcript["earned_hours"] == 9  # 15 if every passed row counted
    assert [t["gpa"] for t in transcript["terms"]] == ["2.50", "2.67"]


def test_two_attempts_in_one_term_count_the_later_one(classroom, term, it_course, it_offering):
    """L3-004: two published attempts of a course in the same term (two sections): the later
    row (by its id) is the one that counts."""
    from results import services
    from results.models import ResultImportBatch

    batch = ResultImportBatch.objects.create(
        file=pdf_upload("r.csv"),
        file_name="r.csv",
        scope="department",
        department=it_course.department,
        term=term,
        status="published",
    )
    other = CourseOffering.objects.create(course=it_course, term=term, section="B")
    for offering, score, letter, points, status in (
        (it_offering, 95, "A", "4.00", "pass"),
        (other, 40, "F", "0.00", "fail"),
    ):
        AcademicResult.objects.create(
            import_batch=batch,
            student_record=classroom.record,
            offering=offering,
            term=term,
            score=Decimal(score),
            letter=letter,
            grade_points=Decimal(points),
            status=status,
            is_published=True,
        )
    view = services.transcript(classroom.record)
    assert view["cumulative_gpa"] == Decimal("0.00") and view["earned_hours"] == 0
    assert view["terms"][0]["gpa"] == Decimal("2.00")  # the term still shows both rows
