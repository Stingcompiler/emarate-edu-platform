"""Contacts, invitations and coursework belong to their owners (review 2026-12-25)."""

import re
from datetime import timedelta

import pytest
from django.core import mail
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import ActivationToken, User
from accounts.rbac import Role
from admissions.models import AdmissionCycle, ApplicationFormTemplate, ProgramIntake
from conftest import last_code
from contacts.models import Contact
from inquiries.models import Inquiry
from learning.models import Assignment, Lecture, Submission, SubmissionVersion

pytestmark = pytest.mark.django_db

R = Role
LOGIN = "/api/v1/auth/login"
USERS = "/api/v1/users"
REFUSED = (403, 404)


@pytest.fixture
def as_(api):
    """The account as the next request loads it: no roles cached on the instance."""
    return lambda user: api(User.objects.get(pk=user.pk))


def _link(message) -> str:
    return message.body.split("/activate/")[1].split()[0]


def test_correcting_the_email_voids_the_old_invitation_and_sends_a_new_one(
    as_, make_user, django_capture_on_commit_callbacks
):
    admin = make_user(Role.SYSTEM_ADMIN)
    with django_capture_on_commit_callbacks(execute=True):
        made = as_(admin).post(
            USERS,
            {"email": "ahmad@gmial.test", "full_name_ar": "د. أحمد", "role": "academic_affairs"},
            format="json",
        )
    assert made.status_code == 201, made.data
    old_link = _link(mail.outbox[-1])
    mail.outbox.clear()

    with django_capture_on_commit_callbacks(execute=True):
        fixed = as_(admin).patch(
            f"{USERS}/{made.data['public_id']}", {"email": "ahmad@gmail.test"}, format="json"
        )
    assert fixed.status_code == 200

    # The right inbox gets a link of its own; the wrong one only hears of the change.
    invitations = [m for m in mail.outbox if "/activate/" in m.body]
    assert [m.to for m in invitations] == [["ahmad@gmail.test"]]
    notices = [m for m in mail.outbox if "/activate/" not in m.body]
    assert [m.to for m in notices] == [["ahmad@gmial.test"]]
    new_link = _link(invitations[0])
    assert new_link != old_link

    taken = APIClient().post(
        "/api/public/activate", {"token": old_link, "password": "Stranger-2026-pw"}
    )
    assert taken.status_code == 400
    assert not User.objects.get(email="ahmad@gmail.test").has_usable_password()
    mine = APIClient().post(
        "/api/public/activate", {"token": new_link, "password": "Owner-pass-2026"}
    )
    assert mine.status_code == 200, mine.data
    signed_in = APIClient().post(
        LOGIN, {"identifier": "ahmad@gmail.test", "password": "Owner-pass-2026"}
    )
    assert signed_in.status_code == 200


def test_the_old_invitation_is_void_even_after_the_owner_set_a_password_another_way(
    as_, make_user, django_capture_on_commit_callbacks
):
    """The probe's own path: the owner comes in by «forgot password» on the right address."""
    admin = make_user(Role.SYSTEM_ADMIN)
    with django_capture_on_commit_callbacks(execute=True):
        made = as_(admin).post(
            USERS,
            {"email": "sara@gmial.test", "full_name_ar": "د. سارة", "role": "hr"},
            format="json",
        )
    old_link = _link(mail.outbox[-1])
    with django_capture_on_commit_callbacks(execute=True):
        as_(admin).patch(
            f"{USERS}/{made.data['public_id']}", {"email": "sara@gmail.test"}, format="json"
        )
    with django_capture_on_commit_callbacks(execute=True):
        APIClient().post("/api/public/password/forgot", {"email": "sara@gmail.test"})
    code = re.search(r"\b(\d{6})\b", mail.outbox[-1].body).group(1)
    owner = APIClient().post(
        "/api/public/password/reset",
        {"email": "sara@gmail.test", "code": code, "new_password": "Owner-pass-2026"},
    )
    assert owner.status_code == 200

    taken = APIClient().post(
        "/api/public/activate", {"token": old_link, "password": "Stranger-2026-pw"}
    )

    assert taken.status_code == 400
    assert (
        APIClient()
        .post(LOGIN, {"identifier": "sara@gmail.test", "password": "Stranger-2026-pw"})
        .status_code
        != 200
    )


def test_an_activated_account_gets_no_invitation_when_its_email_changes(
    as_, make_user, django_capture_on_commit_callbacks
):
    admin = make_user(Role.SYSTEM_ADMIN)
    teacher = make_user(Role.TEACHER, email="old@ecst.test")
    mail.outbox.clear()
    with django_capture_on_commit_callbacks(execute=True):
        fixed = as_(admin).patch(
            f"{USERS}/{teacher.public_id}", {"email": "new@ecst.test"}, format="json"
        )
    assert fixed.status_code == 200
    assert [m.to for m in mail.outbox] == [["old@ecst.test"]]
    assert not ActivationToken.objects.filter(user=teacher).exists()


def test_a_name_correction_leaves_the_invitation_alone(
    as_, make_user, django_capture_on_commit_callbacks
):
    admin = make_user(Role.SYSTEM_ADMIN)
    with django_capture_on_commit_callbacks(execute=True):
        made = as_(admin).post(
            USERS,
            {"email": "new.staff@ecst.test", "full_name_ar": "اسم ناقص", "role": "hr"},
            format="json",
        )
    link = _link(mail.outbox[-1])
    assert (
        as_(admin)
        .patch(f"{USERS}/{made.data['public_id']}", {"full_name_ar": "الاسم الكامل"}, format="json")
        .status_code
        == 200
    )
    used = APIClient().post("/api/public/activate", {"token": link, "password": "Owner-pass-2026"})
    assert used.status_code == 200


def _inquiry(api, capture, **body) -> Inquiry:
    with capture(execute=True):
        response = api().post(
            "/api/public/inquiries",
            {"type": "general", "subject": "سؤال", "message": "نص", **body},
            format="json",
        )
    assert response.status_code == 201, response.data
    return Inquiry.objects.get(reference_no=response.data["reference_no"])


def _visitor(capture, email, name="زائر") -> APIClient:
    client = APIClient()
    with capture(execute=True):
        assert client.post("/api/public/visitor/otp", {"email": email}).status_code == 200
    verified = client.post(
        "/api/public/visitor/verify", {"email": email, "code": last_code(), "name": name}
    )
    assert verified.status_code == 200, verified.data
    client.credentials(HTTP_AUTHORIZATION=f"Visitor {verified.data['token']}")
    return client


def test_a_phone_typed_by_a_stranger_does_not_capture_the_owners_inquiries(
    api, django_capture_on_commit_callbacks
):
    cap = django_capture_on_commit_callbacks
    phone = "0912345678"
    stranger = _inquiry(api, cap, name="منتحل", email="stranger@example.test", phone=phone)

    theirs = _inquiry(
        api, cap, name="فاطمة صاحبة الرقم", phone=phone, subject="منحة لابنتي: ظرف خاص"
    )

    assert theirs.contact_id != stranger.contact_id
    assert theirs.contact.name == "فاطمة صاحبة الرقم"
    assert theirs.contact.email is None
    assert theirs.contact.phone_e164 == "+249912345678"
    # The stranger proves only their own email: the owner's inquiry is not theirs to read or
    # to answer.
    session = _visitor(cap, "stranger@example.test", "منتحل")
    subjects = [i["subject"] for i in session.get("/api/visitor/me").data["inquiries"]]
    assert subjects == ["سؤال"]
    answered = session.post(
        f"/api/visitor/inquiries/{theirs.public_id}/messages", {"body": "أنا صاحبة الرقم"}
    )
    assert answered.status_code in REFUSED


def test_the_same_phone_alone_still_finds_its_own_contact(api, django_capture_on_commit_callbacks):
    cap = django_capture_on_commit_callbacks
    first = _inquiry(api, cap, name="فاطمة", phone="0912345678")
    # Someone else types the number beside their email in between.
    _inquiry(api, cap, name="آخر", email="other@example.test", phone="0912345678")
    again = _inquiry(api, cap, name="فاطمة", phone="0912345678", subject="سؤال ثانٍ")

    assert again.contact_id == first.contact_id
    assert Contact.objects.filter(phone_e164="+249912345678", email__isnull=True).count() == 1
    # The earlier rule stands: a new email does not take a phone that
    # is already someone's.
    assert Contact.objects.get(email="other@example.test").phone_e164 is None


@pytest.fixture
def intake(term, it_program, make_user):
    now = timezone.now()
    cycle = AdmissionCycle.objects.create(
        academic_year=term.academic_year,
        name="خريف",
        opens_at=now - timedelta(days=1),
        closes_at=now + timedelta(days=9),
    )
    ApplicationFormTemplate.objects.create(
        name="default",
        status="published",
        schema={"steps": []},
        created_by=make_user(R.HEAD_REGISTRAR),
    )
    return ProgramIntake.objects.create(cycle=cycle, program=it_program)


@pytest.mark.parametrize("given", ["سارة الحقيقية", ""])
def test_a_strangers_message_does_not_name_the_applicant(
    given, intake, django_capture_on_commit_callbacks
):
    cap = django_capture_on_commit_callbacks
    body = {
        "type": "general",
        "subject": "س",
        "message": "م",
        "name": "اسم مدسوس",
        "email": "later@example.test",
        "phone": "0999000111",
    }
    sent = APIClient().post("/api/public/inquiries", body, format="json")
    assert sent.status_code == 201
    owner = _visitor(cap, "later@example.test", given)
    started = owner.post("/api/visitor/applications", {"intake": intake.pk})
    assert started.status_code == 201, started.data
    assert started.data["full_name"] == given
    assert started.data["phone_e164"] == ""


def test_checking_a_status_and_asking_for_a_code_have_their_own_limits():
    from accounts.throttles import OTPIPThrottle, OTPTargetThrottle
    from admissions.views import PublicApplicationStatusView, VisitorOTPView
    from inquiries.views import ContactStatusThrottle

    assert PublicApplicationStatusView.throttle_classes == [ContactStatusThrottle]
    assert VisitorOTPView.throttle_classes == [OTPIPThrottle, OTPTargetThrottle]


@pytest.fixture
def handed_in(classroom):
    """The teacher's assignment, with a student's work in it."""
    assignment = Assignment.objects.create(
        offering=classroom.offering,
        title="واجب",
        due_at=timezone.now() + timedelta(days=3),
        status="published",
        submission_types=["text"],
        created_by=classroom.teacher,
    )
    now = timezone.now()
    work = Submission.objects.create(
        assignment=assignment, student_record=classroom.record, first_submitted_at=now
    )
    version = SubmissionVersion.objects.create(submission=work, version_no=1, submitted_at=now)
    work.current_version = version
    work.save()
    return assignment


def _hang(client, assignment, lecture, **extra):
    return client.patch(
        f"/api/v1/assignments/{assignment.public_id}",
        {"lecture": str(lecture.public_id), **extra},
        format="json",
    )


def test_an_assignment_does_not_hang_on_another_courses_lecture(
    as_, classroom, handed_in, make_user, ba_offering
):
    person = make_user(R.TEACHER, R.TA)
    classroom.offering.instructors.create(user=person, role="ta")
    ba_offering.instructors.create(user=person, role="teacher")
    lecture = Lecture.objects.create(offering=ba_offering, title_ar="محاضرتي", created_by=person)
    client = as_(person)
    assert _hang(client, handed_in, lecture, offering=ba_offering.pk).status_code == 400

    # One linked that way before is let go when the lecture is deleted, not taken with it.
    Assignment.objects.filter(pk=handed_in.pk).update(lecture=lecture)
    assert (
        client.delete(f"/api/v1/lectures/{lecture.public_id}?with_submissions=1").status_code == 204
    )
    handed_in.refresh_from_db()
    assert handed_in.lecture_id is None and handed_in.submissions.count() == 1


def test_a_colleagues_assignment_does_not_hang_on_ones_own_lecture(
    as_, classroom, handed_in, make_user
):
    """"""
    second = make_user(R.TEACHER)
    classroom.offering.instructors.create(user=second, role="teacher")
    mine = Lecture.objects.create(offering=classroom.offering, title_ar="أ", created_by=second)
    theirs = Lecture.objects.create(
        offering=classroom.offering, title_ar="ب", created_by=classroom.teacher
    )
    assert _hang(as_(second), handed_in, mine).status_code == 403
    assert _hang(as_(second), handed_in, theirs).status_code == 200
    assert _hang(as_(classroom.teacher), handed_in, theirs).status_code == 200
