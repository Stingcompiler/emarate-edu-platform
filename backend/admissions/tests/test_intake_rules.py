"""A programme intake's rules (review 2026-11-10, axis 1.3; probes R74–R77 turned into tests)."""

# ruff: noqa: F811  (the intake fixture is imported by name)
from datetime import timedelta

import pytest
from django.utils import timezone

from accounts.rbac import Role
from admissions.models import AdmissionCycle, Application, ProgramIntake
from admissions.tests.test_admissions import intake  # noqa: F401
from contacts.models import Contact

INTAKES = "/api/v1/intakes"


@pytest.fixture
def head(api, make_user):
    return api(make_user(Role.HEAD_REGISTRAR))


@pytest.fixture
def applied(intake):
    Application.objects.create(
        reference_no="APP-1",
        contact=Contact.objects.create(email="applicant@x.test", name="مريم"),
        intake=intake,
        full_name="مريم الطيب",
        status="submitted",
        submitted_at=timezone.now(),
    )
    return intake


def test_an_intake_with_applications_keeps_its_programme_and_cycle(head, applied, ba_program):
    """R74/R75: the applications were made to this programme in this cycle."""
    other = AdmissionCycle.objects.create(
        academic_year=applied.cycle.academic_year,
        name="دورة أخرى",
        opens_at=timezone.now(),
        closes_at=timezone.now() + timedelta(days=30),
    )
    url = f"{INTAKES}/{applied.pk}"
    for body in ({"program": ba_program.pk}, {"cycle": other.pk}):
        refused = head.patch(url, body, format="json")
        assert refused.status_code == 400, refused.data
    applied.refresh_from_db()
    assert applied.program.code == "BIT" and applied.cycle.name == "خريف 2026"
    # Everything else is still edited: dates, capacity, closing it.
    assert head.patch(url, {"capacity": 40, "is_open": False}, format="json").status_code == 200


def test_an_intake_without_applications_still_moves(head, intake, ba_program):
    moved = head.patch(f"{INTAKES}/{intake.pk}", {"program": ba_program.pk}, format="json")
    assert moved.status_code == 200, moved.data


def test_an_intake_closes_after_it_opens(head, intake):
    """R76: the cycle's window was checked, the intake's own was not."""
    now = timezone.now()
    refused = head.patch(
        f"{INTAKES}/{intake.pk}",
        {"opens_at": (now + timedelta(days=5)).isoformat(), "closes_at": now.isoformat()},
        format="json",
    )
    assert refused.status_code == 400 and "closes_at" in refused.data["errors"]


def test_a_stopped_programme_is_not_opened_for_applying(head, intake, ba_program):
    """R77: open for the registrar, invisible to visitors, and nothing said why."""
    ba_program.is_active = False
    ba_program.save(update_fields=["is_active"])
    body = {"cycle": intake.cycle_id, "program": ba_program.pk, "is_open": True}
    refused = head.post(INTAKES, body, format="json")
    assert refused.status_code == 400 and "program" in refused.data["errors"]
    # Closed, it may be kept on the cycle (a stopped programme's past intake).
    made = head.post(INTAKES, {**body, "is_open": False}, format="json")
    assert made.status_code == 201, made.data
    assert not ProgramIntake.objects.get(pk=made.data["id"]).is_open


def test_who_decides_reads_the_seats_and_who_holds_them(api, make_user, intake):
    """The seats warn before accepting and never bar it (2026-12-25)."""
    from accounts.rbac import Role
    from admissions.models import Application
    from contacts.models import Contact

    intake.capacity = 2
    intake.save(update_fields=["capacity"])
    for n, state in enumerate(["accepted", "registered", "rejected", "eligible"]):
        contact = Contact.objects.create(name=f"متقدم {n}", email=f"seat{n}@example.test")
        last = Application.objects.create(
            reference_no=f"APP-S{n}",
            contact=contact,
            intake=intake,
            full_name=contact.name,
            status=state,
        )
    client = api(make_user(Role.HEAD_REGISTRAR))
    seen = client.get(f"/api/v1/applications/{last.public_id}").data
    assert (seen["capacity"], seen["seats_taken"]) == (2, 2)
    url = f"/api/v1/applications/{last.public_id}/transition"
    moved = client.post(url, {"to": "accepted"}, format="json")
    assert moved.status_code == 200 and moved.data["seats_taken"] == 3


def test_the_public_site_follows_a_cycle_and_its_programmes(
    head, applied, ba_program, monkeypatch, django_capture_on_commit_callbacks
):
    """Admission opened or closed showed on the site up to six hours later (owner, 2026-12-31)."""
    calls = []
    monkeypatch.setattr("admissions.views.request_site_rebuild", lambda: calls.append(1))

    def rebuilds(send, status):
        calls.clear()
        with django_capture_on_commit_callbacks(execute=True):
            answer = send()
        assert answer.status_code == status, answer.data
        return len(calls), answer.data

    cycles = "/api/v1/admission-cycles"
    now = timezone.now()
    body = {
        "academic_year": applied.cycle.academic_year_id,
        "name": "ربيع",
        "opens_at": now.isoformat(),
        "closes_at": (now + timedelta(days=9)).isoformat(),
    }
    built, cycle = rebuilds(lambda: head.post(cycles, body, format="json"), 201)
    assert built == 1
    cycle = f"{cycles}/{cycle['id']}"
    assert rebuilds(lambda: head.patch(cycle, {"is_active": False}, format="json"), 200)[0] == 1
    new = {"cycle": int(cycle.split("/")[-1]), "program": ba_program.pk}
    built, added = rebuilds(lambda: head.post(INTAKES, new, format="json"), 201)
    assert built == 1
    own = f"{INTAKES}/{added['id']}"
    assert rebuilds(lambda: head.patch(own, {"is_open": False}, format="json"), 200)[0] == 1
    assert rebuilds(lambda: head.delete(own), 204)[0] == 1
    assert rebuilds(lambda: head.delete(cycle), 204)[0] == 1
    # Refused: nothing changed on the site.
    assert rebuilds(lambda: head.delete(f"{INTAKES}/{applied.pk}"), 409)[0] == 0


def test_the_public_site_follows_the_day_admission_opens_and_closes(applied, monkeypatch):
    from django.core.cache import cache

    from content import services, tasks

    calls = []
    monkeypatch.setattr(services, "request_site_rebuild", lambda: calls.append(1))
    cycle, now = applied.cycle, timezone.now()

    def due(row, **fields):
        type(row).objects.filter(pk=row.pk).update(**fields)
        cache.delete("site-due-checked")
        return tasks.rebuild_when_due()

    minute, month = timedelta(minutes=1), timedelta(days=30)
    assert due(cycle, opens_at=now - month, closes_at=now + month) is False
    assert due(cycle, opens_at=now - minute) is True
    assert due(cycle, opens_at=now - month, closes_at=now - minute) is True
    assert due(cycle, is_active=False) is False  # stopped: its dates change nothing
    assert due(cycle, is_active=True, closes_at=now + month) is False
    assert due(applied, closes_at=now - minute) is True  # the programme's own date
    assert due(applied, is_open=False) is False
    assert len(calls) == 3
