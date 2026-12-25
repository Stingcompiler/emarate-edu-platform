"""Before an exam is over: the correct answers wait until nobody can sit it, the pass mark holds
from the first attempt on, a published exam keeps what publishing checked, and a TA who studies
the course does not open its questions (owner, 2026-12-25)."""

from datetime import timedelta

import pytest
from django.utils import timezone

from academic.models import Enrollment
from exams import services
from exams.models import Exam, ExamAttempt

from .test_exams import ATT, URL, _exam_body, exam  # noqa: F401  (the fixture)

# ─── The correct answers ─────────────────────────────────────────────────────


@pytest.fixture
def done(api, classroom, exam):  # noqa: F811
    """The student has submitted; the exam shows the answers and is still open."""
    student = api(classroom.student)
    attempt = student.post(f"{URL}/{exam.public_id}/start").data
    student.post(f"{ATT}/{attempt['public_id']}/submit")

    def result():
        return student.get(f"{ATT}/{attempt['public_id']}/result").data

    return result


def _running(exam, make_student, minutes):  # noqa: F811
    now = timezone.now()
    return ExamAttempt.objects.create(
        exam=exam,
        student_record=make_student(exam.offering.course.program, "26-IT-0777"),
        started_at=now,
        deadline_at=now + timedelta(minutes=minutes),
    )


@pytest.mark.parametrize("visibility", ["immediate", "manual"])
def test_the_score_shows_at_once_and_the_answers_after_the_exam(exam, done, visibility):  # noqa: F811
    Exam.objects.filter(pk=exam.pk).update(result_visibility=visibility, results_released=True)
    open_ = done()
    assert open_["score"] is not None and open_["review"] is None
    assert open_["answers_pending"] is True and open_["answers_after"] is not None
    past = timezone.now() - timedelta(seconds=1)
    Exam.objects.filter(pk=exam.pk).update(closes_at=past)
    closed = done()
    assert closed["review"][0]["correct_answer"] is not None
    assert closed["answers_pending"] is False and closed["answers_after"] is None


def test_the_answers_wait_for_whoever_was_given_more_time(exam, done, make_student):  # noqa: F811
    extended = _running(exam, make_student, minutes=20)
    Exam.objects.filter(pk=exam.pk).update(closes_at=timezone.now() - timedelta(seconds=1))
    waiting = done()
    assert waiting["review"] is None and waiting["answers_pending"] is True
    assert waiting["answers_after"] is None  # no hour to promise
    # Their time and grace are over: nobody waits for the minute's task to say so.
    ExamAttempt.objects.filter(pk=extended.pk).update(
        deadline_at=timezone.now() - timedelta(seconds=exam.grace_seconds + 1)
    )
    assert done()["review"]


def test_an_exam_that_shows_no_answers_promises_none(exam, done):  # noqa: F811
    Exam.objects.filter(pk=exam.pk).update(show_answers=False)
    assert done()["review"] is None and done()["answers_pending"] is False
    Exam.objects.filter(pk=exam.pk).update(status=Exam.Status.CLOSED)
    assert done()["review"] is None and done()["answers_pending"] is False


# ─── The pass mark ───────────────────────────────────────────────────────────


def test_the_pass_mark_holds_from_the_first_attempt(api, classroom, exam):  # noqa: F811
    teacher, url = api(classroom.teacher), f"{URL}/{exam.public_id}"
    above = teacher.patch(url, {"pass_marks": "999"}, format="json")
    assert above.status_code == 400 and "pass_marks" in above.data["errors"]
    assert teacher.patch(url, {"pass_marks": "4"}, format="json").status_code == 200

    api(classroom.student).post(f"{url}/start")
    locked = teacher.patch(url, {"pass_marks": "1"}, format="json")
    assert locked.status_code == 409 and locked.data["code"] == "pass_marks_locked"
    assert "درجة النجاح" in locked.data["detail"]
    # The page sends every setting back: the same mark is no change, and the rest still saves.
    kept = teacher.patch(url, {"pass_marks": "4.00", "title": "اسم أوضح"}, format="json")
    assert kept.status_code == 200 and kept.data["title"] == "اسم أوضح"
    exam.refresh_from_db()
    assert exam.pass_marks == 4


def test_a_draft_takes_any_pass_mark_until_it_is_published(api, classroom):
    teacher = api(classroom.teacher)
    made = teacher.post(URL, _exam_body(classroom.offering), format="json").data["public_id"]
    assert teacher.patch(f"{URL}/{made}", {"pass_marks": "50"}, format="json").status_code == 200
    assert services.problems(Exam.objects.get(public_id=made))


def test_a_published_exam_keeps_its_length_within_the_window(api, classroom, exam):  # noqa: F811
    teacher, url = api(classroom.teacher), f"{URL}/{exam.public_id}"
    longer = teacher.patch(url, {"duration_minutes": 9999}, format="json")
    assert longer.status_code == 400 and "duration_minutes" in longer.data["errors"]
    soon = (exam.opens_at + timedelta(minutes=1)).isoformat()
    assert teacher.patch(url, {"closes_at": soon}, format="json").status_code == 400


# ─── A TA who studies the course ─────────────────────────────────────────────


def test_a_ta_who_studies_the_course_waits_for_the_exam_to_be_over(
    api,
    classroom,
    exam,  # noqa: F811
    make_student,
):
    record = make_student(exam.offering.course.program, "26-IT-0778", user=classroom.ta)
    Enrollment.objects.create(offering=exam.offering, student_record=record)
    ta, url = api(classroom.ta), f"{URL}/{exam.public_id}"
    reads = ("questions", "problems", "stats")
    assert [ta.get(f"{url}/{r}").status_code for r in reads] == [403] * 3
    teacher = api(classroom.teacher)
    assert [teacher.get(f"{url}/{r}").status_code for r in reads] == [200] * 3
    Exam.objects.filter(pk=exam.pk).update(closes_at=timezone.now() - timedelta(seconds=1))
    assert [ta.get(f"{url}/{r}").status_code for r in reads] == [200] * 3


def test_a_ta_who_does_not_study_it_opens_it_as_before(api, classroom, exam):  # noqa: F811
    assert api(classroom.ta).get(f"{URL}/{exam.public_id}/questions").status_code == 200


def test_a_ta_who_studies_it_grades_once_it_is_over(
    api,
    classroom,
    exam,  # noqa: F811
    done,
    make_student,
):
    record = make_student(exam.offering.course.program, "26-IT-0779", user=classroom.ta)
    Enrollment.objects.create(offering=exam.offering, student_record=record)
    type(exam.offering).objects.filter(pk=exam.offering_id).update(ta_can_grade=True)
    done()
    attempt = ExamAttempt.objects.get(exam=exam)
    question = attempt.question_order[0]
    url = f"{ATT}/{attempt.public_id}/answers/{question}/grade"
    attempt.answers.get_or_create(question_id=question)
    ta = api(classroom.ta)
    assert ta.post(url, {"marks": "0"}, format="json").status_code == 403
    Exam.objects.filter(pk=exam.pk).update(closes_at=timezone.now() - timedelta(seconds=1))
    assert ta.post(url, {"marks": "0"}, format="json").status_code == 200
