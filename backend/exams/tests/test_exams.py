"""Exams: building, permissions, server-timed attempts, grading, visibility (Phase 5)."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from accounts.rbac import Role
from exams import services
from exams.models import Exam, ExamAttempt, StudentAnswer
from exams.question_types import normalize

URL = "/api/v1/exams"
ATT = "/api/v1/exam-attempts"


def _exam_body(offering, **extra):
    now = timezone.now()
    return {
        "offering": offering.pk,
        "title": "اختبار قصير 1",
        "opens_at": (now - timedelta(minutes=5)).isoformat(),
        "closes_at": (now + timedelta(hours=2)).isoformat(),
        "duration_minutes": 30,
        "pass_marks": "3",
        **extra,
    }


QUESTIONS = [
    {
        "type": "single",
        "text": "أي هيكل يناسب LIFO؟",
        "marks": "2",
        "choices": [
            {"text": "الطابور"},
            {"text": "المكدس", "is_correct": True},
            {"text": "الشجرة"},
        ],
    },
    {
        "type": "multiple",
        "text": "اختر المشكلات",
        "marks": "2",
        "config": {"partial": True},
        "choices": [
            {"text": "إدراج", "is_correct": True},
            {"text": "حذف", "is_correct": True},
            {"text": "فهرسة"},
        ],
    },
    {"type": "true_false", "text": "المكدس LIFO", "marks": "1", "config": {"answer": True}},
    {
        "type": "fill_blank",
        "text": "المفتاح ___",
        "marks": "1",
        "config": {"accepted": ["الأجنبي", "foreign"]},
    },
    {"type": "short_answer", "text": "لماذا البحث الثنائي سريع؟", "marks": "4"},
]


@pytest.fixture
def exam(api, classroom, django_capture_on_commit_callbacks):
    """A published, open exam with one question of each type."""
    teacher = api(classroom.teacher)
    created = teacher.post(URL, _exam_body(classroom.offering, show_answers=True), format="json")
    assert created.status_code == 201, created.data
    public_id = created.data["public_id"]
    for q in QUESTIONS:
        assert teacher.post(f"{URL}/{public_id}/questions", q, format="json").status_code == 201
    with django_capture_on_commit_callbacks(execute=True):
        published = teacher.post(f"{URL}/{public_id}/publish")
    assert published.status_code == 200, published.data
    return Exam.objects.get(public_id=public_id)


def _ids(exam):
    return {q.type: q for q in exam.questions.prefetch_related("choices")}


def test_builder_permissions_and_publishing(
    api, classroom, make_user, it_dept, django_capture_on_commit_callbacks
):
    teacher, ta = api(classroom.teacher), api(classroom.ta)
    draft = teacher.post(URL, _exam_body(classroom.offering, pass_marks="1"), format="json").data[
        "public_id"
    ]
    bad = {"type": "single", "text": "بلا إجابة", "choices": [{"text": "أ"}, {"text": "ب"}]}
    assert ta.post(f"{URL}/{draft}/questions", bad, format="json").status_code == 201  # TA builds
    problems = teacher.get(f"{URL}/{draft}/problems").data["problems"]
    assert any("خيارًا صحيحًا واحدًا بالضبط" in p for p in problems)
    blocked = teacher.post(f"{URL}/{draft}/publish")
    assert blocked.status_code == 400 and blocked.data["code"] == "not_ready"
    question = classroom.offering.exams.get().questions.get()
    fixed = teacher.patch(
        f"{URL}/{draft}/questions/{question.pk}",
        {"choices": [{"text": "أ", "is_correct": True}, {"text": "ب"}]},
        format="json",
    )
    assert fixed.status_code == 200
    assert ta.post(f"{URL}/{draft}/publish").status_code == 403  # TAs never publish
    affairs = make_user(Role.ACADEMIC_AFFAIRS)
    assert api(affairs).get(f"{URL}/{draft}").status_code == 200
    assert api(affairs).patch(f"{URL}/{draft}", {"title": "x"}, format="json").status_code == 403
    assert api(classroom.student).get(f"{URL}/{draft}").status_code == 404  # drafts are hidden
    with django_capture_on_commit_callbacks(execute=True):
        assert teacher.post(f"{URL}/{draft}/publish").status_code == 200
    assert (
        api(classroom.student)
        .get("/api/v1/notifications")
        .data["results"][0]["title"]
        .startswith("اختبار جديد")
    )
    supervisor = make_user(Role.DEPARTMENT_SUPERVISOR, department=it_dept)
    assert api(supervisor).delete(f"{URL}/{draft}").status_code == 403
    assert teacher.delete(f"{URL}/{draft}").status_code == 204


def test_student_takes_the_exam(api, classroom, exam):
    student = api(classroom.student)
    started = student.post(f"{URL}/{exam.public_id}/start")
    assert started.status_code == 201, started.data
    attempt = started.data
    blob = str(attempt["questions"])
    assert "is_correct" not in blob and "accepted" not in blob and "الأجنبي" not in blob
    assert (
        student.post(f"{URL}/{exam.public_id}/start").data["public_id"] == attempt["public_id"]
    )  # resume

    q = _ids(exam)
    single_right = next(c.pk for c in q["single"].choices.all() if c.is_correct)
    multi = [c.pk for c in q["multiple"].choices.all()]
    url = f"{ATT}/{attempt['public_id']}"
    answers = {
        q["single"].pk: single_right,
        q["multiple"].pk: [multi[0], multi[2]],  # one right, one wrong → 0 partial credit
        q["true_false"].pk: True,
        q["fill_blank"].pk: "  الاجنبي ",
        q["short_answer"].pk: "لأنه ينصّف النطاق",
    }
    for qid, value in answers.items():
        assert (
            student.put(f"{url}/answers/{qid}", {"answer": value}, format="json").status_code == 204
        )
    assert (
        student.put(f"{url}/answers/{q['single'].pk}", {"answer": 999}, format="json").status_code
        == 400
    )

    submitted = student.post(f"{url}/submit")
    assert submitted.data["status"] == "submitted"
    assert student.post(f"{url}/submit").data["status"] == "submitted"  # idempotent
    row = ExamAttempt.objects.get(public_id=attempt["public_id"])
    assert row.score == Decimal("4.00") and row.passed is None  # essay awaits the teacher
    result = student.get(f"{url}/result").data
    assert result["pending_review"] == 1 and result["correct"] == 3
    assert result["review"] is None and result["answers_pending"]  # the exam is still open
    assert student.post(f"{URL}/{exam.public_id}/start").status_code == 409  # one attempt only
    # Exam test 2026-11-01: an answer waiting for the teacher is neither failed nor 0% right.
    stats = api(classroom.teacher).get(f"{URL}/{exam.public_id}/stats").data
    rates = {r["question"]: r["correct_rate"] for r in stats["questions"]}
    assert stats["pass_rate"] is None and rates[q["short_answer"].pk] is None

    ta_grade = api(classroom.ta).post(f"{url}/answers/{q['short_answer'].pk}/grade", {"marks": "3"})
    assert ta_grade.status_code == 403
    graded = api(classroom.teacher).post(
        f"{url}/answers/{q['short_answer'].pk}/grade", {"marks": "3"}
    )
    assert (
        graded.status_code == 200
        and graded.data["score"] == "7.00"
        and graded.data["passed"] is True
    )
    # 3 of 4 on the essay is part of the marks, not «خطأ»; the multiple choice earned none.
    Exam.objects.filter(pk=exam.pk).update(closes_at=timezone.now() - timedelta(seconds=1))
    result = student.get(f"{url}/result").data
    assert (result["correct"], result["partial"], result["wrong"]) == (3, 1, 1)
    assert [r["partial"] for r in result["review"]].count(True) == 1
    assert result["review"][0]["correct_answer"] is not None  # nobody can sit it any more
    stats = api(classroom.teacher).get(f"{URL}/{exam.public_id}/stats").data
    assert stats["pass_rate"] == 1.0


def test_time_limits_are_the_servers(api, classroom, exam):
    student = api(classroom.student)
    attempt = student.post(f"{URL}/{exam.public_id}/start").data
    row = ExamAttempt.objects.get(public_id=attempt["public_id"])
    row.deadline_at = timezone.now() - timedelta(seconds=exam.grace_seconds + 1)
    row.save()
    qid = exam.questions.first().pk
    late = student.put(f"{ATT}/{row.public_id}/answers/{qid}", {"answer": True}, format="json")
    assert late.status_code == 400 and late.data["code"] == "time_up"
    assert services.close_expired() == 1
    row.refresh_from_db()
    assert row.status == "auto_submitted" and row.score is not None
    # In the log once, like a student's own submission (review 2026-10-25 R25).
    from audit.models import AuditLog

    assert services.close_expired() == 0
    assert AuditLog.objects.filter(action="exam.attempt_auto_submit").count() == 1
    Exam.objects.filter(pk=exam.pk).update(
        opens_at=timezone.now() - timedelta(hours=2),
        closes_at=timezone.now() - timedelta(minutes=6),
    )
    services.close_expired()
    services.close_expired()
    assert AuditLog.objects.filter(action="exam.auto_close").count() == 1


def test_window_and_other_courses(
    api, classroom, exam, make_user, make_student, ba_offering, ba_program
):
    from academic.models import Enrollment

    Exam.objects.filter(pk=exam.pk).update(
        opens_at=timezone.now() + timedelta(hours=1), closes_at=timezone.now() + timedelta(hours=3)
    )
    early = api(classroom.student).post(f"{URL}/{exam.public_id}/start")
    assert early.status_code == 400 and early.data["code"] == "not_open"
    outsider = make_user(Role.STUDENT)
    Enrollment.objects.create(
        offering=ba_offering, student_record=make_student(ba_program, "26-BA-0700", user=outsider)
    )
    assert api(outsider).get(f"{URL}/{exam.public_id}").status_code == 404
    assert api(outsider).post(f"{URL}/{exam.public_id}/start").status_code == 404


def test_no_backtrack_and_shuffle(api, classroom, exam):
    Exam.objects.filter(pk=exam.pk).update(
        allow_backtrack=False, shuffle_questions=True, shuffle_choices=True
    )
    student = api(classroom.student)
    attempt = student.post(f"{URL}/{exam.public_id}/start").data
    order = [q["id"] for q in attempt["questions"]]
    assert sorted(order) == sorted(exam.questions.values_list("pk", flat=True))
    url = f"{ATT}/{attempt['public_id']}/answers"
    assert student.put(f"{url}/{order[1]}", {"answer": None}, format="json").status_code == 204
    back = student.put(f"{url}/{order[0]}", {"answer": None}, format="json")
    assert back.status_code == 400 and back.data["code"] == "no_backtrack"


def test_visibility_modes(api, classroom, exam):
    Exam.objects.filter(pk=exam.pk).update(result_visibility="manual")
    student = api(classroom.student)
    attempt = student.post(f"{URL}/{exam.public_id}/start").data
    student.post(f"{ATT}/{attempt['public_id']}/submit")
    assert student.get(f"{ATT}/{attempt['public_id']}/result").status_code == 404
    assert (
        api(classroom.ta).post(f"{URL}/{exam.public_id}/release", {"released": True}).status_code
        == 403
    )
    assert (
        api(classroom.teacher)
        .post(f"{URL}/{exam.public_id}/release", {"released": True})
        .status_code
        == 200
    )
    assert student.get(f"{ATT}/{attempt['public_id']}/result").status_code == 200


def test_monitor_extend_reopen_invalidate_and_stats(api, classroom, exam):
    student = api(classroom.student)
    attempt = student.post(f"{URL}/{exam.public_id}/start").data
    url = f"{ATT}/{attempt['public_id']}"
    teacher = api(classroom.teacher)
    monitor = teacher.get(f"{URL}/{exam.public_id}/attempts").data["results"]
    assert monitor[0]["status"] == "in_progress" and monitor[0]["remaining_seconds"] > 0
    # The monitor's figures come from the server, one state at a time (review 2026-09-29, P3).
    by_state = {
        s: teacher.get(f"{URL}/{exam.public_id}/attempts", {"state": s, "page_size": 1}).data[
            "count"
        ]
        for s in ("in_progress", "done", "invalidated")
    }
    assert by_state == {"in_progress": 1, "done": 0, "invalidated": 0}
    assert student.get(f"{URL}/{exam.public_id}/attempts").status_code == 403
    before = ExamAttempt.objects.get(public_id=attempt["public_id"]).deadline_at
    assert teacher.post(f"{url}/extend", {"minutes": 5}).status_code == 200
    assert ExamAttempt.objects.get(
        public_id=attempt["public_id"]
    ).deadline_at == before + timedelta(minutes=5)
    student.post(f"{url}/signals", {"kind": "blur"})
    assert ExamAttempt.objects.get(public_id=attempt["public_id"]).client_meta == {"blur": 1}
    student.post(f"{url}/submit")
    assert teacher.post(f"{url}/reopen", {"minutes": 10, "reason": ""}).status_code == 400
    assert (
        api(classroom.ta).post(f"{url}/reopen", {"minutes": 10, "reason": "انقطاع"}).status_code
        == 403
    )
    assert (
        teacher.post(f"{url}/reopen", {"minutes": 10, "reason": "انقطاع الكهرباء"}).data["status"]
        == "in_progress"
    )
    student.post(f"{url}/submit")
    assert teacher.post(f"{url}/invalidate", {"reason": "بلاغ غش"}).data["status"] == "invalidated"
    stats = teacher.get(f"{URL}/{exam.public_id}/stats").data
    assert stats["students"] == 1 and len(stats["questions"]) == 5


def test_questions_lock_once_students_start(api, classroom, exam):
    api(classroom.student).post(f"{URL}/{exam.public_id}/start")
    question = exam.questions.first()
    locked = api(classroom.teacher).patch(
        f"{URL}/{exam.public_id}/questions/{question.pk}", {"text": "تعديل"}, format="json"
    )
    assert locked.status_code == 409
    assert api(classroom.teacher).delete(f"{URL}/{exam.public_id}").status_code == 409


def test_misconduct_report_can_link_an_attempt(api, classroom, exam):
    attempt = api(classroom.student).post(f"{URL}/{exam.public_id}/start").data
    body = {
        "offering": classroom.offering.pk,
        "student_record": str(classroom.record.public_id),
        "attempt": attempt["public_id"],
        "evidence": "تطابق إجابات",
    }
    report = api(classroom.teacher).post("/api/v1/misconduct-reports", body, format="json")
    assert report.status_code == 201, report.data
    assert str(report.data["attempt"]) == str(attempt["public_id"])


def test_arabic_answers_are_normalized():
    assert normalize("  الأجْنبيّ ") == normalize("الاجنبي")
    assert normalize("مدرسة") == normalize("مدرسه")


def test_close_submits_running_attempts(api, classroom, exam):
    attempt = api(classroom.student).post(f"{URL}/{exam.public_id}/start").data
    assert api(classroom.ta).post(f"{URL}/{exam.public_id}/close").status_code == 403
    assert api(classroom.teacher).post(f"{URL}/{exam.public_id}/close").data["status"] == "closed"
    assert ExamAttempt.objects.get(public_id=attempt["public_id"]).status == "auto_submitted"


def test_reorder_questions(api, classroom):
    teacher = api(classroom.teacher)
    exam = teacher.post(URL, _exam_body(classroom.offering), format="json").data["public_id"]
    ids = [
        teacher.post(f"{URL}/{exam}/questions", q, format="json").data["id"] for q in QUESTIONS[:3]
    ]
    assert (
        teacher.post(f"{URL}/{exam}/questions-order", {"order": ids[:2]}, format="json").status_code
        == 400
    )
    assert (
        teacher.post(
            f"{URL}/{exam}/questions-order", {"order": list(reversed(ids))}, format="json"
        ).status_code
        == 204
    )
    assert [q["id"] for q in teacher.get(f"{URL}/{exam}/questions").data] == list(reversed(ids))
    from audit.models import AuditLog

    assert AuditLog.objects.filter(action="exam.reorder").count() == 1  # the refused one is not


def test_the_monitor_counts_who_has_not_started(api, classroom, exam):
    """Review 2026-09-29 PR 7: «لم يبدأ» = enrolled students without an attempt."""
    teacher = api(classroom.teacher)
    detail = teacher.get(f"{URL}/{exam.public_id}").data
    enrolled = detail["students_count"]
    assert enrolled >= 1 and detail["started_count"] == 0
    api(classroom.student).post(f"{URL}/{exam.public_id}/start")
    assert teacher.get(f"{URL}/{exam.public_id}").data["started_count"] == 1
    # Lists and students don't get (or pay for) the figures.
    listed = next(
        e for e in teacher.get(URL).data["results"] if e["public_id"] == str(exam.public_id)
    )
    assert listed["students_count"] is None
    assert api(classroom.student).get(f"{URL}/{exam.public_id}").data["students_count"] is None


def test_a_save_that_loses_the_race_to_submit_is_refused(classroom, exam):
    """Review 2026-10-04 C1: an autosave read before the submit committed must not change the
    graded answer afterwards (it was saved, while the mark stayed on the old answer)."""
    from audit.services import RequestMeta
    from core.errors import Conflict

    meta = RequestMeta(actor=classroom.student)
    attempt = services.start(meta, exam)
    stale = ExamAttempt.objects.get(pk=attempt.pk)  # the autosave request's copy
    question = exam.questions.get(type="true_false")
    services.save_answer(meta, attempt, question.pk, True)
    done = services.submit(meta, attempt)
    with pytest.raises(Conflict):
        services.save_answer(meta, stale, question.pk, False)
    answer = done.answers.get(question=question)
    assert answer.answer is True and answer.marks_awarded == Decimal("1")


def test_teacher_actions_recheck_the_attempt_they_act_on(api, classroom, exam, make_user):
    """Extend and reopen re-read the attempt under the lock (C8): a stale copy cannot extend a
    submitted attempt or reopen one twice."""
    from audit.services import RequestMeta
    from core.errors import Conflict

    meta = RequestMeta(actor=classroom.student)
    attempt = services.start(meta, exam)
    stale = ExamAttempt.objects.get(pk=attempt.pk)
    services.submit(meta, attempt)
    teacher = RequestMeta(actor=classroom.teacher)
    with pytest.raises(Conflict):
        services.extend(teacher, stale, 10)  # still "in progress" in the stale copy
    reopened = services.reopen(teacher, ExamAttempt.objects.get(pk=attempt.pk), 10, "انقطاع")
    with pytest.raises(Conflict):
        services.reopen(teacher, stale, 10, "مرة ثانية")  # stale copy says "submitted"
    assert ExamAttempt.objects.get(pk=reopened.pk).status == "in_progress"


def test_the_student_exam_list_does_not_query_per_exam(api, classroom):
    """Review 2026-10-04 D1: 5 exams took 9 queries and 20 took 24 (one per exam)."""
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    now = timezone.now()

    def add(n):
        for i in range(n):
            Exam.objects.create(
                offering=classroom.offering,
                title=f"اختبار {i}",
                opens_at=now - timedelta(hours=1),
                closes_at=now + timedelta(hours=1),
                duration_minutes=30,
                status="published",
                created_by=classroom.teacher,
            )

    student = api(classroom.student)
    add(5)
    student.get(URL, {"page_size": 100})
    with CaptureQueriesContext(connection) as small:
        assert student.get(URL, {"page_size": 100}).status_code == 200
    add(15)
    with CaptureQueriesContext(connection) as large:
        response = student.get(URL, {"page_size": 100})
    assert response.status_code == 200 and response.data["count"] == 20
    assert len(large) == len(small)
    assert all(row["my_attempts"] == [] for row in response.data["results"])


def test_a_suspended_student_cannot_start_or_keep_answering(api, classroom, exam, make_user):
    """Owner decision 2026-10-04 (review C2): suspension closes exams; saved answers stay."""
    student = api(classroom.student)
    attempt = student.post(f"{URL}/{exam.public_id}/start").data
    question = exam.questions.get(type="true_false").pk
    answers = f"/api/v1/exam-attempts/{attempt['public_id']}/answers/{question}"
    assert student.put(answers, {"answer": True}, format="json").status_code == 204
    affairs = api(make_user(Role.STUDENT_AFFAIRS))
    status = f"/api/v1/students/{classroom.record.public_id}/status"
    assert affairs.post(status, {"status": "suspended", "reason": "قرار لجنة"}).status_code == 200
    assert student.put(answers, {"answer": False}, format="json").status_code == 403
    stored = ExamAttempt.objects.get(public_id=attempt["public_id"]).answers.get(
        question_id=question
    )
    assert stored.answer is True


def test_closing_the_exam_keeps_an_invalidated_attempt(classroom, exam):
    """Review 2026-10-08 R03: an attempt invalidated after the close read its list stays
    invalidated (and failed); the close no longer finishes it from a stale copy."""
    from unittest.mock import patch

    from audit.services import RequestMeta

    attempt = services.start(RequestMeta(actor=classroom.student), exam)
    question = exam.questions.get(type="true_false")
    services.save_answer(RequestMeta(actor=classroom.student), attempt, question.pk, True)
    real_locked = services._locked
    invalidated = []

    def invalidate_first(row):
        # The teacher's invalidation commits between the close's list and its write.
        if not invalidated:
            invalidated.append(row.pk)
            services.invalidate(
                RequestMeta(actor=classroom.teacher), ExamAttempt.objects.get(pk=row.pk), "غش"
            )
        return real_locked(row)

    with patch.object(services, "_locked", side_effect=invalidate_first):
        services.close(RequestMeta(actor=classroom.teacher), exam)
    attempt.refresh_from_db()
    assert attempt.status == "invalidated" and attempt.passed is False
    assert attempt.invalidation_reason == "غش"


def test_a_withdrawn_student_cannot_keep_answering(api, classroom, exam):
    """Review 2026-10-08, R04: dropping the course closes the exam like a suspension."""
    student = api(classroom.student)
    attempt = student.post(f"{URL}/{exam.public_id}/start").data
    question = exam.questions.get(type="true_false").pk
    answers = f"{ATT}/{attempt['public_id']}/answers/{question}"
    assert student.put(answers, {"answer": True}, format="json").status_code == 204
    classroom.record.enrollments.filter(offering=classroom.offering).update(status="dropped")
    assert student.put(answers, {"answer": False}, format="json").status_code == 403
    stored = ExamAttempt.objects.get(public_id=attempt["public_id"]).answers.get(
        question_id=question
    )
    assert stored.answer is True  # what was saved stays


def test_a_replay_in_the_attempts_order_passes_no_backtrack(api, classroom, exam):
    """Review 2026-10-08, R11: answers queued offline replay in the attempt's shuffled order,
    so «no going back» accepts every one of them."""
    Exam.objects.filter(pk=exam.pk).update(allow_backtrack=False, shuffle_questions=True)
    student = api(classroom.student)
    attempt = student.post(f"{URL}/{exam.public_id}/start").data
    order = [q["id"] for q in attempt["questions"]]
    ExamAttempt.objects.filter(public_id=attempt["public_id"]).update(
        question_order=sorted(order, reverse=True)  # never the numeric order
    )
    attempt = student.get(f"{ATT}/{attempt['public_id']}").data
    url = f"{ATT}/{attempt['public_id']}/answers"
    for question in attempt["questions"]:
        assert (
            student.put(f"{url}/{question['id']}", {"answer": None}, format="json").status_code
            == 204
        )


def test_the_exam_page_sees_an_extension_and_a_close(api, classroom, exam, make_user):
    """Review 2026-10-08, R10: the clock the exam page polls follows the teacher's actions."""
    student = api(classroom.student)
    attempt = student.post(f"{URL}/{exam.public_id}/start").data
    clock = f"{ATT}/{attempt['public_id']}/clock"
    first = student.get(clock).data
    assert first["status"] == "in_progress" and set(first) == {
        "status",
        "deadline_at",
        "server_time",
    }
    teacher = api(classroom.teacher)
    assert teacher.post(f"{ATT}/{attempt['public_id']}/extend", {"minutes": 5}).status_code == 200
    later = student.get(clock).data
    assert later["deadline_at"] != first["deadline_at"]
    assert teacher.post(f"{URL}/{exam.public_id}/close").status_code == 200
    assert student.get(clock).data["status"] == "auto_submitted"
    assert api(make_user(Role.STUDENT)).get(clock).status_code == 404  # only the owner


def test_only_who_may_delete_the_exam_deletes_its_questions(api, classroom, make_user, it_dept):
    """Review 2026-10-25 R14: a supervisor and a TA build questions but never delete one; the
    teacher deletes in their own exam, the department manager in any of the department's."""
    from exams.models import Question

    body = {
        "type": "single",
        "text": "س",
        "choices": [{"text": "أ", "is_correct": True}, {"text": "ب"}],
    }
    manager = make_user(Role.DEPARTMENT_MANAGER, department=it_dept)
    supervisor = make_user(Role.DEPARTMENT_SUPERVISOR, department=it_dept)

    def exam_with_questions(author, count=2):
        made = api(author).post(URL, _exam_body(classroom.offering), format="json")
        exam = made.data["public_id"]
        for _ in range(count):
            assert (
                api(author).post(f"{URL}/{exam}/questions", body, format="json").status_code == 201
            )
        ids = Question.objects.filter(exam__public_id=exam).values_list("pk", flat=True)
        return [f"{URL}/{exam}/questions/{pk}" for pk in ids]

    first, second = exam_with_questions(classroom.teacher)
    assert api(classroom.ta).delete(first).status_code == 403
    assert api(supervisor).delete(first).status_code == 403
    assert api(classroom.teacher).delete(first).status_code == 204
    assert api(manager).delete(second).status_code == 204
    # The teacher does not delete in an exam the manager wrote for their course.
    managers = exam_with_questions(manager, count=1)[0]
    assert api(classroom.teacher).delete(managers).status_code == 403


def test_a_grade_from_a_stale_copy_never_revives_an_invalidated_attempt(api, classroom, exam):
    """Review 2026-10-25 R16: the teacher's grading page loaded the essay of a submitted
    attempt; the attempt was then invalidated; the late grade must be refused, and the attempt
    stays invalidated and failed."""
    from audit.services import RequestMeta
    from core.errors import Conflict

    student = RequestMeta(actor=classroom.student)
    attempt = services.start(student, exam)
    services.save_answer(student, attempt, _ids(exam)["short_answer"].pk, "إجابة")
    services.submit(student, attempt)
    stale = StudentAnswer.objects.select_related("attempt", "question").get(
        attempt=attempt, question=_ids(exam)["short_answer"]
    )
    teacher = RequestMeta(actor=classroom.teacher)
    services.invalidate(teacher, ExamAttempt.objects.get(pk=attempt.pk), "غش")
    with pytest.raises(Conflict):
        services.grade_answer(teacher, stale, stale.question.marks)
    row = ExamAttempt.objects.get(pk=attempt.pk)
    assert row.status == "invalidated" and row.passed is False
    assert StudentAnswer.objects.get(pk=stale.pk).marks_awarded is None


def test_after_close_waits_for_a_student_still_writing(
    api, classroom, exam, make_user, make_student, it_program
):
    """Review 2026-12-16 L1-001: «after close» opens when the window ends — unless the teacher
    gave someone extra time, who could otherwise read the answer key from a classmate."""
    from academic.models import Enrollment

    Exam.objects.filter(pk=exam.pk).update(result_visibility="after_close")
    other = make_user(Role.STUDENT)
    record = make_student(it_program, "26-IT-0101", name="سارة علي", user=other)
    Enrollment.objects.create(offering=classroom.offering, student_record=record)
    done = api(classroom.student).post(f"{URL}/{exam.public_id}/start").data
    api(classroom.student).post(f"{ATT}/{done['public_id']}/submit")
    late = api(other).post(f"{URL}/{exam.public_id}/start").data
    assert (
        api(classroom.teacher)
        .post(f"{ATT}/{late['public_id']}/extend", {"minutes": 60})
        .status_code
        == 200
    )
    # The window has ended for everyone but the student with extra time.
    Exam.objects.filter(pk=exam.pk).update(closes_at=timezone.now() - timedelta(minutes=1))
    result = f"{ATT}/{done['public_id']}/result"
    assert api(classroom.student).get(result).status_code == 404
    api(other).post(f"{ATT}/{late['public_id']}/submit")
    assert api(classroom.student).get(result).status_code == 200


def test_students_hear_once_that_an_exam_opens_within_the_hour(classroom, exam):
    """Review 2026-12-16: the 1-hour reminder had no test (BUSINESS_LOGIC.md). Once per exam,
    to its course — even when a second run starts while the first is sending (L2-011)."""
    from unittest.mock import patch

    from exams import tasks
    from notifications import services as notifications
    from notifications.models import Notification

    Exam.objects.filter(pk=exam.pk).update(opens_at=timezone.now() + timedelta(minutes=30))
    real = notifications.notify_audience
    overlapping = []

    def notify_audience(audience, **kwargs):
        if not overlapping:  # the beat starts again while this run is between send and mark
            overlapping.append(None)
            overlapping[0] = tasks.remind_exams_starting()
        return real(audience, **kwargs)

    with patch.object(notifications, "notify_audience", side_effect=notify_audience):
        assert tasks.remind_exams_starting() == 1
    assert overlapping == [0]
    assert tasks.remind_exams_starting() == 0
    sent = Notification.objects.filter(title__startswith="يبدأ خلال ساعة")
    assert sent.count() == 1
    assert sent.get().audience == {"type": "offering", "ids": [exam.offering_id]}


def test_exam_stats_take_the_same_queries_however_many_questions(api, classroom, exam):
    """Review 2026-12-16 (L5-001): the per-question rates come from one grouped query; they
    used to cost two queries per question, 200 for a 100-question exam."""
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    student = api(classroom.student)
    attempt = student.post(f"{URL}/{exam.public_id}/start").data
    assert student.post(f"{ATT}/{attempt['public_id']}/submit").status_code == 200
    services.stats(exam)  # the first call also loads the offering, cached after it
    with CaptureQueriesContext(connection) as few:
        before = services.stats(exam)
    for extra in range(5):
        exam.questions.create(type="true_false", text=f"سؤال {extra}", marks=1, order=50 + extra)
    with CaptureQueriesContext(connection) as many:
        after = services.stats(exam)
    assert len(after["questions"]) == len(before["questions"]) + 5
    assert len(many) == len(few)


def test_a_submitted_attempt_has_one_graded_row_per_question(api, classroom, exam):
    """Review 2026-12-16 (L5-002, now written in bulk): an unanswered question still gets its
    row, wrong and worth 0; an answered one is graded in place, not duplicated."""
    student = api(classroom.student)
    attempt = student.post(f"{URL}/{exam.public_id}/start").data
    q = _ids(exam)
    url = f"{ATT}/{attempt['public_id']}"
    assert student.put(f"{url}/answers/{q['true_false'].pk}", {"answer": False}).status_code == 204
    assert student.post(f"{url}/submit").status_code == 200
    rows = StudentAnswer.objects.filter(attempt__public_id=attempt["public_id"])
    assert rows.count() == exam.questions.count()
    blank = rows.exclude(question=q["true_false"])
    assert all(r.is_correct is False and r.marks_awarded == 0 for r in blank)
    answered = rows.get(question=q["true_false"])
    assert answered.answer is False and answered.is_correct is False  # the key is True


def test_the_deploy_sees_a_student_writing_an_exam(api, classroom, exam):
    """Review 2026-12-16 (L2-013): `manage.py maintenance --exams-running` exits 3 while an
    attempt is in progress, so the auto-deploy waits; 0 once it is submitted."""
    from django.core.management import call_command

    call_command("maintenance", "--exams-running")  # nobody is writing: returns
    student = api(classroom.student)
    attempt = student.post(f"{URL}/{exam.public_id}/start").data
    with pytest.raises(SystemExit) as stopped:
        call_command("maintenance", "--exams-running")
    assert stopped.value.code == 3
    assert student.post(f"{ATT}/{attempt['public_id']}/submit").status_code == 200
    call_command("maintenance", "--exams-running")


def test_a_suspended_student_no_longer_reads_their_attempts_questions(api, classroom, exam):
    """docs/03 §3.14: the exams are closed to them, the questions of a started one too."""
    student = api(classroom.student)
    attempt = student.post(f"{URL}/{exam.public_id}/start").data
    url = f"/api/v1/exam-attempts/{attempt['public_id']}"
    assert student.get(url).status_code == 200

    enrollment = classroom.record.enrollments.get()
    enrollment.status = "dropped"
    enrollment.save()
    assert student.get(url).status_code == 403  # left the course while it runs
    enrollment.status = "active"
    enrollment.save()
    assert student.get(url).status_code == 200

    classroom.record.status = "suspended"
    classroom.record.save()
    refused = student.get(url)
    assert refused.status_code == 403 and "questions" not in refused.data
    # Nor once it is handed in; the course's staff still open it.
    ExamAttempt.objects.filter(public_id=attempt["public_id"]).update(status="auto_submitted")
    assert student.get(url).status_code == 403
    assert api(classroom.teacher).get(url).status_code == 200
