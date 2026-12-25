"""A college, a lab or a phone network is one IP address: the limits the live platform uses must
let many students through it, and still stop guessing (2026-12-24)."""

import pytest
from rest_framework.throttling import SimpleRateThrottle

from accounts.rbac import Role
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


LOGIN = "/api/v1/auth/login"


def test_a_lab_signs_in_within_a_minute_and_keeps_its_sessions(api, make_user):
    users = [make_user(Role.STUDENT, email=f"lab{i}@x.test") for i in range(40)]
    browsers = []
    for user in users:
        browser = api()
        assert browser.get("/api/public/csrf").status_code == 200
        body = {"identifier": user.email, "password": PASSWORD}
        assert browser.post(LOGIN, body).status_code == 200, user.email
        browsers.append(browser)
    # A quarter of an hour later they all renew at once.
    assert {b.post("/api/v1/auth/refresh").status_code for b in browsers} == {200}


def test_one_address_still_has_a_limit_and_says_which(api, make_user):
    make_user(Role.STUDENT, email="one@x.test")
    guesses = [
        api().post(LOGIN, {"identifier": f"nobody{i}@x.test", "password": "guess"})
        for i in range(61)
    ]
    assert [g.status_code for g in guesses] == [400] * 60 + [429]
    assert guesses[-1].json()["code"] == "throttled"


def test_an_account_is_locked_after_ten_wrong_passwords(api, make_user):
    make_user(Role.STUDENT, email="one@x.test")
    wrong = [
        api().post(LOGIN, {"identifier": "one@x.test", "password": "guess"}) for _ in range(11)
    ]
    assert [w.status_code for w in wrong] == [400] * 10 + [429]
    assert wrong[-1].json()["code"] != "throttled"


def test_retyping_a_password_is_limited_per_user_not_per_address(api, make_user):
    body = {"current_password": "guess", "new_password": "An0ther-pass-2026"}
    one, two = api(make_user(Role.TEACHER, email="t1@x.test")), None
    codes = [one.post("/api/v1/auth/change-password", body).status_code for _ in range(11)]
    assert codes == [400] * 10 + [429]
    two = api(make_user(Role.TEACHER, email="t2@x.test"))
    assert two.post("/api/v1/auth/change-password", body).status_code == 400


def test_two_applicants_on_one_network_fill_their_forms(api):
    """The form saves itself after every pause: the default visitor rate (30 a minute for the
    whole address) refused the second applicant's draft."""
    from django.utils import timezone

    from contacts.models import Contact, VisitorSession
    from contacts.visitor import _hash

    clients = []
    for name in ("one", "two"):
        contact = Contact.objects.create(email=f"{name}@x.test", name=name)
        VisitorSession.objects.create(
            contact=contact,
            token_hash=_hash(name),
            expires_at=timezone.now() + timezone.timedelta(minutes=30),
        )
        client = api()
        client.credentials(HTTP_AUTHORIZATION=f"Visitor {name}")
        clients.append(client)
    for i in range(40):
        for client in clients:
            assert client.get("/api/visitor/me").status_code == 200, i


def test_a_lab_of_applicants_asks_for_codes_from_one_address(api):
    codes = [
        api().post("/api/public/visitor/otp", {"email": f"v{i}@x.test"}).status_code
        for i in range(30)
    ]
    assert codes == [200] * 30
