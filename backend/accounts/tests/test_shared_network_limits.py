"""A college, a lab or a phone network is one IP address: the limits the live platform uses must
let many students through it, and still stop guessing (2026-12-24)."""

import pytest
from django.core.cache import cache
from rest_framework.throttling import SimpleRateThrottle

from conftest import PASSWORD, last_code
from organization.models import SystemSettings

START = "/api/public/registration/start"
VERIFY = "/api/public/registration/verify"
COMPLETE = "/api/public/registration/complete"
REPORT = "/api/public/registration/report"
NAME = "أحمد محمد علي"


@pytest.fixture(autouse=True)
def live_limits(monkeypatch, db):
    from config.settings.base import REST_FRAMEWORK

    monkeypatch.setattr(
        SimpleRateThrottle, "THROTTLE_RATES", REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]
    )
    config = SystemSettings.load()
    config.registration_requires_semester = False
    config.save()


def _start(api, number, email, name=NAME):
    body = {"university_number": number, "full_name": name, "program": "BIT", "email": email}
    return api().post(START, body)


def test_a_class_creates_its_accounts_from_one_address(
    api, django_capture_on_commit_callbacks, make_student, it_program
):
    for i in range(30):
        make_student(it_program, f"26-IT-{i:04}", name=NAME)
    for i in range(30):
        # What the page itself asks for when it opens.
        for path in ("csrf", "registration/programs", "registration/options"):
            assert api().get(f"/api/public/{path}").status_code == 200, (i, path)
        with django_capture_on_commit_callbacks(execute=True):
            started = _start(api, f"26-IT-{i:04}", f"s{i}@x.test")
        assert started.status_code == 200, (i, started.data)
        request_id = started.data["request_id"]
        verified = api().post(VERIFY, {"request_id": request_id, "code": last_code()})
        assert verified.status_code == 200, (i, verified.data)
        done = api().post(COMPLETE, {"request_id": request_id, "password": PASSWORD})
        assert done.status_code == 201, (i, done.data)


def test_trying_numbers_that_name_no_student_is_stopped(api, make_student, it_program):
    make_student(it_program, "26-IT-0001", name=NAME)
    codes = [_start(api, f"99-XX-{i:04}", f"g{i}@x.test").status_code for i in range(121)]
    assert codes == [400] * 120 + [429]


def test_guessing_names_and_programmes_counts_as_well(api, make_student, it_program, ba_program):
    make_student(it_program, "26-IT-0001", name=NAME)
    make_student(ba_program, "26-BA-0001", name=NAME)
    for i in range(60):
        assert _start(api, "26-IT-0001", f"n{i}@x.test", name="اسم آخر تماما").status_code == 400
        assert _start(api, "26-BA-0001", f"p{i}@x.test").status_code == 400
    assert _start(api, "26-IT-0001", "late@x.test").status_code == 429


def test_one_inbox_still_gets_five_codes_an_hour(api, make_student, it_program):
    make_student(it_program, "26-IT-0001", name=NAME)
    codes = [_start(api, "26-IT-0001", "same@x.test").status_code for _ in range(6)]
    assert codes == [200] * 5 + [429]


def test_a_code_still_takes_few_guesses(
    api, django_capture_on_commit_callbacks, make_student, it_program
):
    make_student(it_program, "26-IT-0001", name=NAME)
    with django_capture_on_commit_callbacks(execute=True):
        request_id = _start(api, "26-IT-0001", "one@x.test").data["request_id"]
    right = last_code()
    wrong = "000000" if right != "000000" else "111111"
    for _ in range(SystemSettings.load().otp_max_attempts):
        api().post(VERIFY, {"request_id": request_id, "code": wrong})
    assert api().post(VERIFY, {"request_id": request_id, "code": right}).status_code != 200


def test_identity_reports_keep_their_own_limit(api):
    codes = [api().post(REPORT, {}).status_code for _ in range(21)]
    assert codes == [400] * 20 + [429]
    cache.clear()
