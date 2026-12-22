"""What changes after it was announced is announced again, and an answer reaches whoever waits
for it (audit 2026-12-21)."""

from datetime import timedelta

import pytest
from django.utils import timezone

from accounts.models import User
from accounts.rbac import Role
from exams.models import Exam
from learning.models import Assignment
from live.models import LiveSession
from notifications.models import NotificationRecipient, Outbox

V = "/api/v1"


@pytest.fixture
def commit(django_capture_on_commit_callbacks):
    return lambda: django_capture_on_commit_callbacks(execute=True)


def titles(user):
    return list(
        NotificationRecipient.objects.filter(user=user)
        .order_by("id")
        .values_list("notification__title", flat=True)
    )


def ok(response):
    assert response.status_code < 300, response.data
    return response.data


# ─── A date that moved ────────────────────────────────────────────────────


@pytest.fixture
def dated(classroom):
    """A published session, assignment and exam whose reminders have gone out."""
    now = timezone.now()
    common = {"offering": classroom.offering, "reminder_sent_at": now}
    return {
        "live-sessions": LiveSession.objects.create(
            title="بث",
            host=classroom.teacher,
            scope="offering",
            join_url_encrypted="x",
            starts_at=now + timedelta(minutes=20),
            ends_at=now + timedelta(minutes=80),
            **common,
        ),
        "assignments": Assignment.objects.create(
            title="واجب",
            due_at=now + timedelta(hours=5),
            status="published",
            created_by=classroom.teacher,
            submission_types=["text"],
            **common,
        ),
        "exams": Exam.objects.create(
            title="اختبار",
            opens_at=now + timedelta(minutes=30),
            closes_at=now + timedelta(hours=2),
            duration_minutes=30,
            status="published",
            created_by=classroom.teacher,
            **common,
        ),
    }


DATES = {
    "live-sessions": ("starts_at", "ends_at"),
    "assignments": ("due_at",),
    "exams": ("opens_at", "closes_at"),
}


@pytest.mark.parametrize("kind", list(DATES))
def test_a_moved_date_is_announced_and_reminded_again(api, classroom, dated, commit, kind):
    item, teacher = dated[kind], api(classroom.teacher)
    url = f"{V}/{kind}/{item.public_id}"

    def shift(**by):
        body = {f: (getattr(item, f) + timedelta(**by)).isoformat() for f in DATES[kind]}
        with commit():
            ok(teacher.patch(url, body, format="json"))
        item.refresh_from_db()

    shift(days=0)  # the form sent back as it was
    with commit():
        ok(teacher.patch(url, {"title": "اسم أوضح"}, format="json"))
    assert titles(classroom.student) == [] and item.reminder_sent_at is not None
    shift(days=3)
    assert len(titles(classroom.student)) == 1
    assert titles(classroom.student)[0].startswith("تغيّر موعد")
    assert item.reminder_sent_at is None  # a reminder is due for the new date


def test_a_date_moved_a_little_needs_no_second_reminder(api, classroom, dated, commit):
    item = dated["assignments"]
    with commit():
        due = (item.due_at + timedelta(hours=1)).isoformat()
        ok(
            api(classroom.teacher).patch(
                f"{V}/assignments/{item.public_id}", {"due_at": due}, format="json"
            )
        )
    item.refresh_from_db()
    assert len(titles(classroom.student)) == 1 and item.reminder_sent_at is not None


@pytest.mark.parametrize(("kind", "state"), [("assignments", "draft"), ("exams", "draft")])
def test_a_draft_moves_in_silence(api, classroom, dated, commit, kind, state):
    item = dated[kind]
    type(item).objects.filter(pk=item.pk).update(status=state)
    body = {f: (getattr(item, f) + timedelta(days=3)).isoformat() for f in DATES[kind]}
    with commit():
        ok(api(classroom.teacher).patch(f"{V}/{kind}/{item.public_id}", body, format="json"))
    assert titles(classroom.student) == []


# ─── Cases ────────────────────────────────────────────────────────────────


def test_the_heads_hear_of_cheating_and_suspension(api, users, classroom, commit):
    affairs = api(users[Role.STUDENT_AFFAIRS])
    heads = (users[Role.DEPARTMENT_MANAGER], users[Role.PROGRAM_MANAGER])
    student = classroom.record.public_id
    with commit():
        report = ok(
            api(classroom.teacher).post(
                f"{V}/misconduct-reports",
                {
                    "offering": classroom.offering.pk,
                    "student_record": str(student),
                    "evidence": "ورقة",
                },
            )
        )
        resolve = f"{V}/misconduct-reports/{report['public_id']}/resolve"
        ok(affairs.post(resolve, {"convert": True}))
        case = ok(affairs.get(f"{V}/cases"))["results"][0]["public_id"]
        ok(affairs.post(f"{V}/cases/{case}/decide", {"decision": "إنذار"}))
        for status in ("suspended", "active"):
            ok(affairs.post(f"{V}/students/{student}/status", {"status": status, "reason": "س"}))
    for head in heads:
        assert titles(head) == [
            "حالة غش لطالب لديكم",
            "قرار في حالة غش لطالب لديكم",
            "أُوقف طالب لديكم",
            "رُفع إيقاف طالب لديكم",
        ]
        assert ok(api(head).get(f"{V}/cases/{case}"))["public_id"] == case  # its link opens
        assert not Outbox.objects.filter(to=head.email).exists()  # in the portal only
    assert titles(classroom.student) == []


def test_other_cases_stay_with_student_affairs(api, users, classroom, commit):
    with commit():
        _case(api(users[Role.STUDENT_AFFAIRS]), classroom, "welfare")
    assert titles(users[Role.DEPARTMENT_MANAGER]) == []


def _case(affairs, classroom, kind="conduct"):
    body = {"student_record": str(classroom.record.public_id), "kind": kind, "title": "مخالفة"}
    return f"{V}/cases/{ok(affairs.post(f'{V}/cases', body))['public_id']}"


def test_a_changed_decision_reaches_the_student(api, users, classroom, commit):
    affairs = api(users[Role.STUDENT_AFFAIRS])
    url = _case(affairs, classroom)
    refused = affairs.post(f"{url}/publish")
    assert refused.status_code == 409 and refused.data["code"] == "undecided"
    with commit():
        ok(affairs.post(f"{url}/decide", {"decision": "إنذار"}))
    assert titles(classroom.student) == []  # not published yet
    with commit():
        ok(affairs.post(f"{url}/publish"))
        ok(affairs.post(f"{url}/decide", {"decision": "إنذار"}))  # the same again
    assert titles(classroom.student) == ["قرار من شؤون الطلاب"]
    with commit():
        ok(affairs.post(f"{url}/decide", {"decision": "فصل نهائي"}))
    assert titles(classroom.student)[1:] == ["تغيّر قرار شؤون الطلاب في حالتك"]


# ─── The visitor's answer ─────────────────────────────────────────────────


@pytest.fixture
def contact(db):
    from contacts.models import Contact

    return Contact.objects.create(name="أمل", email="amal@x.test")


def visitor(contact):
    from rest_framework.test import APIClient

    from contacts.visitor import VisitorSession, _hash

    VisitorSession.objects.create(
        contact=contact, token_hash=_hash("t"), expires_at=timezone.now() + timedelta(minutes=5)
    )
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION="Visitor t")
    return client


@pytest.mark.parametrize("status", ["resolved", "waiting_for_user", "in_progress"])
def test_a_visitors_reply_reopens_the_inquiry(users, it_dept, contact, commit, status):
    from inquiries.models import Inquiry

    inquiry = Inquiry.objects.create(
        reference_no="INQ-26-000001",
        contact=contact,
        type="admission",
        department=it_dept,
        subject="الشروط",
        message="م",
        status=status,
    )
    url = f"/api/visitor/inquiries/{inquiry.public_id}/messages"
    client = visitor(contact)
    with commit():
        assert client.post(url, {"body": "لم يُحل"}).status_code == 201
    inquiry.refresh_from_db()
    assert inquiry.status == "in_progress" and inquiry.messages.count() == 1
    assert titles(users[Role.REGISTRAR]) == ["رد من الزائر: الشروط"]
    assert titles(users[Role.SITE_MANAGER]) == []
    Inquiry.objects.filter(pk=inquiry.pk).update(status="closed")
    assert client.post(url, {"body": "x"}).status_code == 403


def test_an_applicants_message_before_anyone_took_the_application(
    users, term, it_dept, it_program, contact, commit
):
    from admissions.models import AdmissionCycle, Application, ProgramIntake

    now = timezone.now()
    cycle = AdmissionCycle.objects.create(
        academic_year=term.academic_year, name="c", opens_at=now, closes_at=now + timedelta(days=1)
    )
    application = Application.objects.create(
        reference_no="APP-1",
        full_name="أمل",
        intake=ProgramIntake.objects.create(cycle=cycle, program=it_program),
        contact=contact,
        email=contact.email,
        status="submitted",
    )
    url = f"/api/visitor/applications/{application.public_id}/messages"
    client = visitor(contact)
    with commit():
        assert client.post(url, {"body": "سؤال"}).status_code == 201
    registrar, head = users[Role.REGISTRAR], users[Role.HEAD_REGISTRAR]
    assert titles(registrar) == ["رد من المتقدم أمل"] and titles(head) == []
    # Taken by someone who has left since: the department's registrars hear of it again.
    gone = User.objects.create(email="gone@x.test", full_name_ar="غادر", is_active=False)
    Application.objects.filter(pk=application.pk).update(assigned_registrar=gone)
    with commit():
        assert client.post(url, {"body": "سؤال"}).status_code == 201
    assert len(titles(registrar)) == 2
