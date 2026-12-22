"""Admissions (Phase 7 acceptance): visitor OTP → apply → review → decide → register → activate."""

from datetime import timedelta

import pytest
from django.core import mail
from django.db import connection
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.rbac import Role
from admissions import services as admissions_services
from admissions.models import AdmissionCycle, Application, ApplicationFormTemplate, ProgramIntake
from admissions.services import expire_closed
from conftest import PASSWORD, last_code, pdf_upload
from organization.models import SystemSettings
from students.models import StudentRecord

SCHEMA = {
    "steps": [
        {
            "title": "المؤهل",
            "sections": [
                {
                    "title": "الثانوية",
                    "fields": [
                        {"key": "school", "type": "text", "label": "المدرسة", "required": True},
                        {
                            "key": "percentage",
                            "type": "number",
                            "label": "النسبة",
                            "required": True,
                            "min": 0,
                            "max": 100,
                        },
                        {
                            "key": "track",
                            "type": "select",
                            "label": "المساق",
                            "options": ["علمي", "أدبي"],
                            "required": True,
                        },
                    ],
                }
            ],
        }
    ]
}


@pytest.fixture
def intake(db, term, it_program, make_user):
    head = make_user(Role.HEAD_REGISTRAR)
    ApplicationFormTemplate.objects.create(
        name="default", status="published", schema=SCHEMA, created_by=head
    )
    now = timezone.now()
    cycle = AdmissionCycle.objects.create(
        academic_year=term.academic_year,
        name="خريف 2026",
        opens_at=now - timedelta(days=1),
        closes_at=now + timedelta(days=14),
    )
    return ProgramIntake.objects.create(
        cycle=cycle,
        program=it_program,
        required_documents=[{"key": "certificate", "label": "الشهادة", "required": True}],
    )


def visitor(capture, email="applicant@example.test", name="مريم الطيب"):
    client = APIClient()
    with capture(execute=True):
        client.post("/api/public/visitor/otp", {"email": email})
    verified = client.post(
        "/api/public/visitor/verify", {"email": email, "code": last_code(), "name": name}
    )
    assert verified.status_code == 200, verified.data
    client.credentials(HTTP_AUTHORIZATION=f"Visitor {verified.data['token']}")
    return client


def _complete(client, application_id):
    client.patch(
        f"/api/visitor/applications/{application_id}",
        {"answers": {"school": "الخرطوم الثانوية", "percentage": 82, "track": "علمي"}},
        format="json",
    )
    upload = client.post(
        f"/api/visitor/applications/{application_id}/documents",
        {"doc_type": "certificate", "file": pdf_upload("cert.pdf")},
        format="multipart",
    )
    assert upload.status_code == 201, upload.data


def test_visitor_session(api, django_capture_on_commit_callbacks, db):
    assert APIClient().get("/api/visitor/me").status_code == 401
    client = APIClient()
    with django_capture_on_commit_callbacks(execute=True):
        client.post("/api/public/visitor/otp", {"email": "v@example.test"})
    wrong = "000000" if last_code() != "000000" else "111111"
    assert (
        client.post(
            "/api/public/visitor/verify", {"email": "v@example.test", "code": wrong}
        ).status_code
        == 400
    )
    me = visitor(django_capture_on_commit_callbacks, email="v@example.test").get("/api/visitor/me")
    assert me.status_code == 200 and me.data["applications"] == []
    from contacts.models import VisitorSession

    VisitorSession.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
    expired = APIClient()
    expired.credentials(HTTP_AUTHORIZATION="Visitor nope")
    assert expired.get("/api/visitor/me").status_code == 401


def test_full_journey(api, intake, make_user, it_dept, ba_dept, django_capture_on_commit_callbacks):
    """Phase 7 acceptance, end to end."""
    head = make_user(Role.HEAD_REGISTRAR)
    registrar = make_user(Role.REGISTRAR, department=it_dept)
    other = make_user(Role.REGISTRAR, department=ba_dept)
    manager = make_user(Role.DEPARTMENT_MANAGER, department=it_dept)
    client = visitor(django_capture_on_commit_callbacks)
    started = client.post("/api/visitor/applications", {"intake": intake.pk})
    assert started.status_code == 201, started.data
    app_id = started.data["public_id"]
    assert started.data["form"]["schema"] == SCHEMA

    incomplete = client.post(f"/api/visitor/applications/{app_id}/submit")
    assert incomplete.status_code == 400 and incomplete.data["code"] == "incomplete"
    assert {"school", "percentage", "certificate"} <= set(incomplete.data["errors"])
    _complete(client, app_id)
    with django_capture_on_commit_callbacks(execute=True):
        submitted = client.post(
            f"/api/visitor/applications/{app_id}/submit", HTTP_IDEMPOTENCY_KEY="k1"
        )
    assert submitted.data["status"] == "submitted"
    assert (
        client.post(f"/api/visitor/applications/{app_id}/submit", HTTP_IDEMPOTENCY_KEY="k1").data
        == submitted.data
    )
    assert (
        client.patch(
            f"/api/visitor/applications/{app_id}", {"full_name": "x"}, format="json"
        ).status_code
        == 409
    )
    assert (
        api(registrar)
        .get("/api/v1/notifications")
        .data["results"][0]["title"]
        .startswith("طلب تقديم جديد")
    )
    assert "استلمنا" in mail.outbox[-1].subject

    url = f"/api/v1/applications/{app_id}"
    assert api(other).get(url).status_code == 404
    summary_view = api(manager).get(url).data
    assert (
        summary_view["full_name"]
        and summary_view["answers"] is None
        and summary_view["documents"] is None
    )
    assert api(manager).post(f"{url}/transition", {"to": "under_review"}).status_code == 403

    review = api(registrar)
    moved = review.post(f"{url}/transition", {"to": "under_review"})
    assert (
        moved.data["status"] == "under_review"
        and moved.data["assigned_registrar_name"] == registrar.full_name_ar
    )
    assert set(moved.data["allowed_transitions"]) == {
        "missing_documents",
        "eligible",
    }  # not a decider
    assert (
        review.post(f"{url}/transition", {"to": "missing_documents"}).status_code == 400
    )  # note required
    with django_capture_on_commit_callbacks(execute=True):
        review.post(f"{url}/transition", {"to": "missing_documents", "note": "صورة الهوية"})
    assert "صورة الهوية" in mail.outbox[-1].body
    doc = moved.data["documents"][0]["public_id"]
    assert moved.data["labels"]["school"] == "المدرسة"
    assert moved.data["labels"]["certificate"] == "الشهادة"
    link = review.get(f"{url}/documents/{doc}/link")
    assert link.status_code == 200 and APIClient().get(link.data["url"]).status_code == 200
    assert api(manager).get(f"{url}/documents/{doc}/link").status_code == 403
    assert (
        review.post(f"{url}/documents/{doc}/review", {"status": "accepted"}).data["status"]
        == "accepted"
    )

    with django_capture_on_commit_callbacks(execute=True):
        assert (
            client.post(f"/api/visitor/applications/{app_id}/submit").data["status"]
            == "under_review"
        )
    assert review.post(f"{url}/transition", {"to": "eligible"}).data["status"] == "eligible"
    assert (
        review.post(f"{url}/transition", {"to": "accepted"}).status_code == 409
    )  # head registrar decides
    with django_capture_on_commit_callbacks(execute=True):
        assert (
            api(head)
            .post(f"{url}/transition", {"to": "accepted", "note": "مرحبًا بك"})
            .data["status"]
            == "accepted"
        )
    assert review.post(f"{url}/register").status_code == 403
    with django_capture_on_commit_callbacks(execute=True):
        registered = api(head).post(f"{url}/register", {"semester": 2}, format="json")
    number = registered.data["university_number"]
    # Admitted mid-year: the registrar starts the student in the level's second semester.
    assert StudentRecord.objects.get(university_number=number).semester == 2
    assert registered.data["status"] == "registered" and number.startswith(
        f"{timezone.now().year % 100:02d}-IT-"
    )
    assert number in mail.outbox[-1].body
    assert api(head).post(f"{url}/register").status_code == 409

    # The new student activates through the Phase 1 self-registration.
    public = APIClient()
    with django_capture_on_commit_callbacks(execute=True):
        start = public.post(
            "/api/public/registration/start",
            {
                "university_number": number,
                "program": "BIT",
                "full_name": "مريم الطيب",
                "email": "applicant@example.test",
            },
        )
    public.post(
        "/api/public/registration/verify",
        {"request_id": start.data["request_id"], "code": last_code()},
    )
    with django_capture_on_commit_callbacks(execute=True):
        done = public.post(
            "/api/public/registration/complete",
            {"request_id": start.data["request_id"], "password": PASSWORD},
        )
    assert done.data["status"] == "active"
    assert Application.objects.get(public_id=app_id).status == "activated"
    history = [
        h["to_status"] for h in client.get(f"/api/visitor/applications/{app_id}").data["history"]
    ]
    assert history == [
        "draft",
        "submitted",
        "under_review",
        "missing_documents",
        "under_review",
        "eligible",
        "accepted",
        "registered",
        "activated",
    ]
    assert StudentRecord.objects.get(university_number=number).application.public_id is not None


def test_limits_duplicates_and_windows(
    api, intake, it_dept, ba_program, django_capture_on_commit_callbacks
):
    client = visitor(django_capture_on_commit_callbacks)
    assert client.post("/api/visitor/applications", {"intake": intake.pk}).status_code == 201
    assert client.post("/api/visitor/applications", {"intake": intake.pk}).status_code == 409
    other = ProgramIntake.objects.create(cycle=intake.cycle, program=ba_program)
    config = SystemSettings.load()
    config.max_applications_per_cycle = 1
    config.save()
    assert client.post("/api/visitor/applications", {"intake": other.pk}).data["code"] == "limit"
    ProgramIntake.objects.filter(pk=other.pk).update(is_open=False)
    config.max_applications_per_cycle = 3
    config.save()
    assert client.post("/api/visitor/applications", {"intake": other.pk}).status_code == 400
    public = api().get("/api/public/intakes").data
    assert [i["program_code"] for i in public] == ["BIT"]
    # One that is closed is not opened by its number either, though the open one is.
    assert api().get(f"/api/public/intakes/{intake.pk}").status_code == 200
    assert api().get(f"/api/public/intakes/{other.pk}").status_code == 404


def test_withdraw_delegation_and_expiry(
    api, intake, make_user, it_dept, django_capture_on_commit_callbacks
):
    client = visitor(django_capture_on_commit_callbacks)
    app_id = client.post("/api/visitor/applications", {"intake": intake.pk}).data["public_id"]
    _complete(client, app_id)
    with django_capture_on_commit_callbacks(execute=True):
        client.post(f"/api/visitor/applications/{app_id}/submit")
    registrar = make_user(Role.REGISTRAR, department=it_dept)
    url = f"/api/v1/applications/{app_id}"
    api(registrar).post(f"{url}/transition", {"to": "under_review"})
    api(registrar).post(f"{url}/transition", {"to": "eligible"})
    config = SystemSettings.load()
    config.delegate_decisions_to_registrars = True
    config.save()
    with django_capture_on_commit_callbacks(execute=True):
        assert (
            api(registrar).post(f"{url}/transition", {"to": "waitlisted"}).data["status"]
            == "waitlisted"
        )
    assert client.post(f"/api/visitor/applications/{app_id}/withdraw").data["status"] == "withdrawn"
    assert client.post(f"/api/visitor/applications/{app_id}/withdraw").status_code == 409
    # Expiry: a submitted application of a long-closed cycle expires.
    second = visitor(django_capture_on_commit_callbacks, email="late@example.test")
    late = second.post("/api/visitor/applications", {"intake": intake.pk}).data["public_id"]
    _complete(second, late)
    with django_capture_on_commit_callbacks(execute=True):
        second.post(f"/api/visitor/applications/{late}/submit")
    AdmissionCycle.objects.update(
        closes_at=timezone.now() - timedelta(days=31), opens_at=timezone.now() - timedelta(days=60)
    )
    assert expire_closed() == 1
    assert (
        api()
        .get(f"/api/public/applications/{Application.objects.get(public_id=late).reference_no}")
        .data["status"]
        == "expired"
    )


def test_templates_freeze_on_publish(api, make_user, it_dept, db):
    head = make_user(Role.HEAD_REGISTRAR)
    registrar = make_user(Role.REGISTRAR, department=it_dept)
    bad = {
        "name": "hs",
        "schema": {"steps": [{"sections": [{"fields": [{"key": "Bad Key", "type": "nope"}]}]}]},
    }
    assert api(head).post("/api/v1/form-templates", bad, format="json").status_code == 400
    assert (
        api(registrar)
        .post("/api/v1/form-templates", {"name": "hs", "schema": SCHEMA}, format="json")
        .status_code
        == 403
    )
    assert api(registrar).get("/api/v1/form-templates").status_code == 200  # registrars read
    created = (
        api(head)
        .post("/api/v1/form-templates", {"name": "hs", "schema": SCHEMA}, format="json")
        .data
    )
    url = f"/api/v1/form-templates/{created['id']}"
    assert api(head).post(f"{url}/publish").data["status"] == "published"
    assert api(head).patch(url, {"schema": SCHEMA}, format="json").status_code == 409
    draft = api(head).post(f"{url}/new-version").data
    assert draft["version"] == 2 and draft["status"] == "draft"


def test_visitor_sees_inquiry_replies_and_answers(
    api, make_user, django_capture_on_commit_callbacks, db
):
    from inquiries import services as inquiry_services
    from inquiries.models import InquiryMessage

    with django_capture_on_commit_callbacks(execute=True):
        inquiry = inquiry_services.submit(
            name="مريم",
            email="applicant@example.test",
            phone="",
            type="general",
            department=None,
            subject="سؤال",
            message="متى؟",
        )
    InquiryMessage.objects.create(
        inquiry=inquiry, author=make_user(Role.SITE_MANAGER), channel="internal", body="سر"
    )
    client = visitor(django_capture_on_commit_callbacks)
    mine = client.get("/api/visitor/me").data["inquiries"]
    assert mine[0]["reference_no"] == inquiry.reference_no and mine[0]["messages"] == []
    assert (
        client.post(
            f"/api/visitor/inquiries/{inquiry.public_id}/messages", {"body": "شكرًا"}
        ).status_code
        == 201
    )


def test_claim_and_assign(
    api, intake, make_user, it_dept, ba_dept, django_capture_on_commit_callbacks
):
    client = visitor(django_capture_on_commit_callbacks)
    app_id = client.post("/api/visitor/applications", {"intake": intake.pk}).data["public_id"]
    _complete(client, app_id)
    with django_capture_on_commit_callbacks(execute=True):
        client.post(f"/api/visitor/applications/{app_id}/submit")
    head = make_user(Role.HEAD_REGISTRAR)
    registrar = make_user(Role.REGISTRAR, department=it_dept)
    ba_registrar = make_user(Role.REGISTRAR, department=ba_dept)
    url = f"/api/v1/applications/{app_id}"
    assert (
        api(registrar).post(f"{url}/assign", {"registrar": str(registrar.public_id)}).status_code
        == 403
    )
    assert (
        api(head).post(f"{url}/assign", {"registrar": str(ba_registrar.public_id)}).status_code
        == 400
    )
    assert (
        api(registrar).post(f"{url}/claim").data["assigned_registrar_name"]
        == registrar.full_name_ar
    )
    with django_capture_on_commit_callbacks(execute=True):
        api(registrar).post(f"{url}/messages", {"body": "أرسل صورة أوضح", "channel": "email"})
        api(registrar).post(f"{url}/messages", {"body": "ملاحظة", "channel": "internal"})
    seen = client.get(f"/api/visitor/applications/{app_id}").data["messages"]
    assert [m["body"] for m in seen] == ["أرسل صورة أوضح"]
    assert (
        client.post(f"/api/visitor/applications/{app_id}/messages", {"body": "حسنًا"}).status_code
        == 201
    )
    summary = api(head).get("/api/v1/applications/summary").data
    assert summary["by_status"] == {"submitted": 1}
    assert summary["by_registrar"] == {str(registrar.public_id): 1}
    # The «غير موزعة» filter and what the distribute control needs (review 2026-09-29).
    staff = api(head)
    assert (
        staff.get("/api/v1/applications", {"assigned_registrar__isnull": "true"}).data["count"] == 0
    )
    detail = staff.get(url).data
    assert detail["assigned_registrar_id"] == str(registrar.public_id)
    assert detail["department_id"] == intake.program.department_id
    # The users list filters by role on the server (review 2026-09-29, P3).
    listed = api(head).get("/api/v1/users", {"role": "registrar"}).data["results"]
    assert str(registrar.public_id) in {u["public_id"] for u in listed}
    assert all(any(r["role"] == "registrar" for r in u["roles"]) for u in listed)


def test_intake_changes_reach_the_departments_log(api, intake, make_user):
    """An intake belongs to its programme's department, so its log shows the change."""
    from audit.models import AuditLog

    head = make_user(Role.HEAD_REGISTRAR)
    saved = api(head).patch(f"/api/v1/intakes/{intake.pk}", {"capacity": 90}, format="json")
    assert saved.status_code == 200, saved.data
    entry = AuditLog.objects.get(action="admissions.intake_update")
    assert entry.department_id == intake.program.department_id


def test_a_stale_decision_cannot_overwrite_a_final_one(intake, make_user):
    """Review 2026-10-04 C3: two requests read "eligible"; the second must get 409, not turn the
    acceptance into a rejection."""
    from audit.services import RequestMeta
    from contacts.models import Contact
    from core.errors import Conflict

    head = make_user(Role.HEAD_REGISTRAR)
    application = Application.objects.create(
        reference_no="APP-RACE",
        contact=Contact.objects.create(name="متقدم", email="race@example.test"),
        intake=intake,
        full_name="متقدم",
        status="eligible",
    )
    stale = Application.objects.get(pk=application.pk)
    admissions_services.transition(RequestMeta(actor=head), application, to="accepted")
    with pytest.raises(Conflict):
        admissions_services.transition(RequestMeta(actor=head), stale, to="rejected", note="x")
    application.refresh_from_db()
    assert application.status == "accepted"


def test_a_late_autosave_cannot_reopen_a_submitted_application(
    api, intake, django_capture_on_commit_callbacks
):
    """Review 2026-10-08 R01: an autosave that read the draft before the submission committed
    gets 409 and leaves the submitted application as it is."""
    from core.errors import Conflict

    client = visitor(django_capture_on_commit_callbacks)
    created = client.post("/api/visitor/applications", {"intake": intake.pk})
    application_id = created.data["public_id"]
    _complete(client, application_id)
    stale = Application.objects.get(public_id=application_id)  # the autosave's copy
    with django_capture_on_commit_callbacks(execute=True):
        submitted = client.post(f"/api/visitor/applications/{application_id}/submit")
    assert submitted.status_code == 200, submitted.data
    with pytest.raises(Conflict):
        admissions_services.update(stale.contact, stale, full_name="حفظ متأخر")
    late = client.patch(
        f"/api/visitor/applications/{application_id}", {"full_name": "حفظ متأخر"}, format="json"
    )
    assert late.status_code == 409 and late.data["code"] == "locked"
    current = Application.objects.get(public_id=application_id)
    assert current.status == "submitted" and current.submitted_at is not None
    assert current.full_name != "حفظ متأخر"


def test_replacing_a_document_keeps_the_original_until_the_new_one_is_saved(
    api, intake, django_capture_on_commit_callbacks
):
    """Review 2026-10-08 R08: the old file was deleted before the new row was created, so a
    failure in between left the original row pointing at nothing."""
    from unittest.mock import patch

    from django.core.files.storage import default_storage
    from django.db import transaction

    from admissions.models import ApplicationDocument

    client = visitor(django_capture_on_commit_callbacks)
    application_id = client.post("/api/visitor/applications", {"intake": intake.pk}).data[
        "public_id"
    ]
    application = Application.objects.get(public_id=application_id)
    original = admissions_services.add_document(
        application.contact, application, "certificate", pdf_upload("original.pdf")
    )
    kept = original.file.name
    with (
        pytest.raises(RuntimeError),
        transaction.atomic(),
        patch.object(
            ApplicationDocument.objects, "create", side_effect=RuntimeError("storage down")
        ),
    ):
        admissions_services.add_document(
            application.contact, application, "certificate", pdf_upload("new.pdf")
        )
    assert ApplicationDocument.objects.filter(pk=original.pk).exists()
    assert default_storage.exists(kept)  # the original survived the failure

    # A replacement that succeeds removes the old file only after the commit.
    with django_capture_on_commit_callbacks(execute=False) as pending:
        replacement = admissions_services.add_document(
            application.contact, application, "certificate", pdf_upload("new.pdf")
        )
    assert default_storage.exists(kept) and default_storage.exists(replacement.file.name)
    for callback in pending:
        callback()
    assert not default_storage.exists(kept)
    assert list(application.documents.values_list("pk", flat=True)) == [replacement.pk]


@pytest.mark.parametrize("fallback", [True, False])
def test_a_department_without_registrars_falls_back_only_when_the_switch_is_on(
    fallback, intake, make_user, django_capture_on_commit_callbacks
):
    """docs/03 §2: applications_fallback_to_head_registrar decides whether the head registrar
    is told of an application for a department with no registrar (review 2026-10-25)."""
    from notifications.models import NotificationRecipient

    head = make_user(Role.HEAD_REGISTRAR)
    config = SystemSettings.load()
    config.applications_fallback_to_head_registrar = fallback
    config.save()
    client = visitor(django_capture_on_commit_callbacks)
    app_id = client.post("/api/visitor/applications", {"intake": intake.pk}).data["public_id"]
    _complete(client, app_id)
    with django_capture_on_commit_callbacks(execute=True):
        assert client.post(f"/api/visitor/applications/{app_id}/submit").status_code == 200
    told = NotificationRecipient.objects.filter(user=head).exists()
    assert told is fallback


def test_an_unverified_email_never_joins_a_phone_only_contact(
    django_capture_on_commit_callbacks, db
):
    """Review 2026-10-25 R12: someone who knows a visitor's phone sends an inquiry with their own
    email and that phone, verifies the email, and must not see the earlier inquiry."""
    from contacts.models import Contact
    from inquiries import services as inquiry_services

    def ask(email, subject):
        with django_capture_on_commit_callbacks(execute=True):
            return inquiry_services.submit(
                name="زائر",
                email=email,
                phone="0912345678",
                type="general",
                department=None,
                subject=subject,
                message="؟",
            )

    earlier = ask("", "سؤال خاص بالهاتف فقط")
    later = ask("other@example.test", "سؤال من بريد آخر")
    assert later.contact_id != earlier.contact_id
    assert Contact.objects.get(pk=earlier.contact_id).email is None
    seen = visitor(django_capture_on_commit_callbacks, email="other@example.test")
    refs = [i["reference_no"] for i in seen.get("/api/visitor/me").data["inquiries"]]
    assert refs == [later.reference_no]
    # The phone stays with its first contact; the same email later still finds its own.
    assert ask("", "مرة أخرى").contact_id == earlier.contact_id
    assert ask("OTHER@example.test", "ثالث").contact_id == later.contact_id


def test_a_withdrawal_loaded_before_the_acceptance_cannot_undo_it(intake, make_user):
    """Review 2026-10-25 R17: the applicant's page read "eligible", the head registrar accepted,
    then the withdrawal arrived with the old copy: 409, and the application stays accepted."""
    from audit.services import RequestMeta
    from contacts.models import Contact
    from core.errors import Conflict

    contact = Contact.objects.create(name="متقدم", email="withdraw@example.test")
    application = Application.objects.create(
        reference_no="APP-WD", contact=contact, intake=intake, full_name="متقدم", status="eligible"
    )
    stale = Application.objects.get(pk=application.pk)
    head = make_user(Role.HEAD_REGISTRAR)
    admissions_services.transition(RequestMeta(actor=head), application, to="accepted")
    with pytest.raises(Conflict):
        admissions_services.withdraw(contact, stale)
    assert Application.objects.get(pk=application.pk).status == "accepted"


def test_an_application_decided_after_the_expiry_job_picked_it_keeps_the_decision(intake):
    """Review 2026-10-25 R17: the job listed the application while it was under review; it was
    marked eligible before the job reached it; the job must leave it alone."""
    from audit.models import AuditLog
    from contacts.models import Contact

    AdmissionCycle.objects.update(
        closes_at=timezone.now() - timedelta(days=31), opens_at=timezone.now() - timedelta(days=60)
    )
    picked = Application.objects.create(
        reference_no="APP-EXP1",
        contact=Contact.objects.create(name="أ", email="exp1@example.test"),
        intake=intake,
        full_name="أ",
        status="under_review",
    )
    expiring = Application.objects.create(
        reference_no="APP-EXP2",
        contact=Contact.objects.create(name="ب", email="exp2@example.test"),
        intake=intake,
        full_name="ب",
        status="submitted",
    )
    cutoff = timezone.now() - timedelta(days=30)
    Application.objects.filter(pk=picked.pk).update(status="eligible")  # decided meanwhile
    assert admissions_services._expire_one(picked.pk, cutoff) is False
    assert admissions_services._expire_one(expiring.pk, cutoff) is True
    assert Application.objects.get(pk=picked.pk).status == "eligible"
    assert Application.objects.get(pk=expiring.pk).status == "expired"
    assert AuditLog.objects.filter(action="admissions.expire").count() == 1


def test_a_cycle_is_edited_and_deleted_until_someone_applies(intake, make_user):
    """Owner, 2026-11-05: «حذف وتعديل الدورة». Edit any time; delete (with its programmes) only
    while it has no applications — then stop it; the system supervisor never deletes."""
    from audit.models import AuditLog
    from contacts.models import Contact

    head = make_user(Role.HEAD_REGISTRAR)
    supervisor = make_user(Role.SYSTEM_SUPERVISOR)
    url = f"/api/v1/admission-cycles/{intake.cycle_id}"
    client = APIClient()
    client.force_authenticate(head)
    edited = client.patch(url, {"name": "قبول 2026/2027", "is_active": False}, format="json")
    assert edited.status_code == 200, edited.data
    assert (edited.data["name"], edited.data["is_active"]) == ("قبول 2026/2027", False)
    backwards = client.patch(url, {"closes_at": intake.cycle.opens_at.isoformat()}, format="json")
    assert backwards.status_code == 400 and "closes_at" in backwards.data["errors"]

    application = Application.objects.create(
        reference_no="APP-CYCLE",
        contact=Contact.objects.create(name="متقدم", email="cycle@example.test"),
        intake=intake,
        full_name="متقدم",
    )
    assert client.delete(url).status_code == 409
    application.delete()
    other = APIClient()
    other.force_authenticate(supervisor)
    assert other.delete(url).status_code == 403
    assert client.delete(url).status_code == 204
    assert not AdmissionCycle.objects.exists() and not ProgramIntake.objects.exists()
    entry = AuditLog.objects.get(action="admissions.cycle_delete")
    assert entry.old["programs"] == ["BIT"]


@pytest.mark.skipif(
    connection.vendor != "postgresql", reason="needs concurrent connections (PostgreSQL)"
)
@pytest.mark.django_db(transaction=True)
def test_two_requests_at_once_open_one_application(intake):
    """Review 2026-12-16 L1-007: a double click on «apply» opens one application, not two."""
    import threading
    from unittest.mock import patch

    from admissions import services
    from contacts.models import Contact

    contact = Contact.objects.create(name="متقدم", email="twice@example.test")
    real = services.template_for
    outcome = []

    def second():
        try:
            services.start(Contact.objects.get(pk=contact.pk), intake)
            outcome.append("opened")
        except Exception as error:
            outcome.append(getattr(error, "default_code", type(error).__name__))
        finally:
            connection.close()

    thread = threading.Thread(target=second)

    def template_for(found):
        # The second request arrives while the first is between its checks and its write.
        thread.start()
        thread.join(timeout=2)
        return real(found)

    with patch.object(services, "template_for", side_effect=template_for):
        services.start(contact, intake)
    thread.join()
    assert Application.objects.filter(contact=contact).count() == 1
    assert outcome != ["opened"]
