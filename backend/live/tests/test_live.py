from datetime import timedelta

from django.utils import timezone

from accounts.rbac import Role
from core.crypto import decrypt
from live.models import LiveSession
from live.services import remind_upcoming

URL = "/api/v1/live-sessions"
LINK = "https://teams.microsoft.com/l/meetup-join/abc"


def _body(offering, minutes=60, **extra):
    now = timezone.now()
    return {
        "scope": "offering",
        "offering": offering.pk,
        "title": "مراجعة الفصل 3",
        "provider": "teams",
        "join_url": LINK,
        "starts_at": (now + timedelta(minutes=minutes)).isoformat(),
        "ends_at": (now + timedelta(minutes=minutes + 60)).isoformat(),
        **extra,
    }


def test_link_is_encrypted_hidden_and_timed(api, classroom, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        created = api(classroom.teacher).post(URL, _body(classroom.offering), format="json")
    assert created.status_code == 201, created.data
    assert "join_url" not in created.data
    session = LiveSession.objects.get()
    assert LINK not in session.join_url_encrypted and decrypt(session.join_url_encrypted) == LINK
    student = api(classroom.student)
    assert student.get(URL).data["count"] == 1
    join = f"{URL}/{session.public_id}/join"
    early = student.get(join)
    assert early.status_code == 400
    assert api(classroom.teacher).get(join).data["url"] == LINK  # hosts can test the link anytime
    LiveSession.objects.filter(pk=session.pk).update(
        starts_at=timezone.now() + timedelta(minutes=10)
    )
    assert student.get(join).data["url"] == LINK
    assert (
        api(classroom.student)
        .get("/api/v1/notifications")
        .data["results"][0]["title"]
        .startswith("جلسة بث")
    )


def test_scope_rules(api, classroom, make_user, it_program, ba_dept, make_student, ba_program):
    from academic.models import Enrollment

    assert (
        api(classroom.student).post(URL, _body(classroom.offering), format="json").status_code
        == 403
    )
    outsider = make_user(Role.STUDENT)
    make_student(ba_program, "26-BA-0900", user=outsider)
    session = api(classroom.teacher).post(URL, _body(classroom.offering), format="json").data
    assert api(outsider).get(f"{URL}/{session['public_id']}").status_code == 404
    assert api(outsider).get(f"{URL}/{session['public_id']}/join").status_code == 404
    cohort = {
        **_body(classroom.offering),
        "scope": "cohort",
        "offering": None,
        "program": it_program.pk,
        "level": 1,
    }
    assert api(classroom.teacher).post(URL, cohort, format="json").status_code == 403
    manager = make_user(Role.DEPARTMENT_MANAGER, department=it_program.department)
    assert api(manager).post(URL, cohort, format="json").status_code == 201
    assert api(classroom.student).get(URL).data["count"] == 2  # course + cohort
    assert (
        api(make_user(Role.DEPARTMENT_MANAGER, department=ba_dept))
        .post(URL, cohort, format="json")
        .status_code
        == 403
    )
    assert Enrollment.objects.count() == 1


def test_bad_links_cancel_and_reminder(api, classroom, django_capture_on_commit_callbacks):
    bad = _body(classroom.offering, join_url="http://insecure.test/x")
    assert api(classroom.teacher).post(URL, bad, format="json").status_code == 400
    session = (
        api(classroom.teacher).post(URL, _body(classroom.offering, minutes=20), format="json").data
    )
    with django_capture_on_commit_callbacks(execute=True):
        assert remind_upcoming() == 1
        assert remind_upcoming() == 0
    assert api(classroom.ta).post(f"{URL}/{session['public_id']}/cancel").status_code == 200
    assert api(classroom.student).get(f"{URL}/{session['public_id']}/join").status_code == 400


def test_academic_affairs_sees_sessions_but_does_not_join_them(api, classroom, make_user):
    """docs/03 §7 «جلسات بث»: academic affairs follows the courses (👁) without joining a class
    (review 2026-10-25 decisions, item 4)."""
    created = api(classroom.teacher).post(URL, _body(classroom.offering, minutes=5), format="json")
    affairs = make_user(Role.ACADEMIC_AFFAIRS)
    listed = api(affairs).get(URL).data
    assert listed["count"] == 1 and listed["results"][0]["can_join"] is False
    assert api(classroom.student).get(URL).data["results"][0]["can_join"] is True
    join = f"{URL}/{created.data['public_id']}/join"
    assert api(affairs).get(join).status_code == 403
    assert api(classroom.student).get(join).data["url"] == LINK


def test_a_session_carries_its_meeting_to_whom_may_open_it_now(api, classroom, make_user):
    """«انضمام» led to a second page with a second button (owner, 2026-12-28): the session holds
    the meeting's own link, for exactly those /join would give it, and only then."""
    created = api(classroom.teacher).post(URL, _body(classroom.offering), format="json")
    session = LiveSession.objects.get()
    affairs = make_user(Role.ACADEMIC_AFFAIRS)

    def shown(user):
        client = api(user)
        [row] = client.get(URL).data["results"]
        join = client.get(f"{URL}/{session.public_id}/join")
        assert row["open_url"] == (join.data["url"] if join.status_code == 200 else "")
        return row["open_url"]

    assert created.data["open_url"] == LINK
    # An hour before: the teacher tries the link, the student sees when it opens.
    assert (shown(classroom.teacher), shown(classroom.student), shown(affairs)) == (LINK, "", "")
    row = api(classroom.student).get(URL).data["results"][0]
    assert row["can_join"] and session.starts_at - row["opens_at"] == timedelta(minutes=15)

    now = timezone.now()
    sessions = LiveSession.objects.filter(pk=session.pk)
    sessions.update(starts_at=now + timedelta(minutes=10))
    assert (shown(classroom.student), shown(affairs)) == (LINK, "")
    sessions.update(starts_at=now - timedelta(hours=2), ends_at=now - timedelta(hours=1))
    assert shown(classroom.student) == ""
    sessions.update(starts_at=now, ends_at=now + timedelta(hours=1), status="cancelled")
    assert (shown(classroom.teacher), shown(classroom.student)) == ("", "")


def test_the_link_says_the_provider_and_opens_a_meeting(api, classroom):
    teacher = api(classroom.teacher)

    def make(url):
        body = _body(classroom.offering, provider="teams", join_url=url)
        return teacher.post(URL, body, format="json")

    for url, provider in [
        ("https://us05web.zoom.us/j/123?pwd=a.1", "zoom"),
        ("https://meet.google.com/abc-defg-hij", "meet"),
        ("https://teams.live.com/meet/93", "teams"),
        ("https://teams.microsoft.com/v2/?meetingjoin=true#/l/meetup-join/x", "teams"),
        ("https://notzoom.us/", "teams"),  # not a provider we know: as the form says
    ]:
        made = make(url)
        assert (made.status_code, made.data["provider"]) == (201, provider), url
        assert made.data["open_url"] == url
    for url in ("https://zoom.us", "https://meet.google.com/", "https://meet.google.com/new"):
        assert make(url).status_code == 400, url


def test_a_session_is_corrected_or_cancelled_from_the_portal(
    api, classroom, make_user, django_capture_on_commit_callbacks
):
    """A wrong link or time could not be put right (owner, 2026-12-28)."""
    teacher, student = api(classroom.teacher), api(classroom.student)
    created = teacher.post(URL, _body(classroom.offering), format="json")
    path = f"{URL}/{created.data['public_id']}"

    def titles():
        rows = student.get("/api/v1/notifications").data["results"]
        return [r["title"].split(":")[0] for r in rows]

    def patch(client, **body):
        with django_capture_on_commit_callbacks(execute=True):
            return client.patch(path, body, format="json")

    affairs = api(make_user(Role.ACADEMIC_AFFAIRS))
    for client, may in ((teacher, True), (api(classroom.ta), True), (affairs, False)):
        assert client.get(path).data["can_edit"] is may
        assert patch(client, title="مراجعة").status_code == (200 if may else 403)
    assert student.get(path).data["can_edit"] is False
    assert patch(student, title="x").status_code == 403

    # Before the link opens nobody has seen the wrong one: nothing to tell.
    before = titles()
    fixed = patch(teacher, join_url="https://meet.google.com/abc-defg-hij")
    assert (fixed.data["provider"], fixed.data["open_url"][-12:]) == ("meet", "abc-defg-hij")
    assert titles() == before
    # While it is open some may have tried it.
    now = timezone.now()
    LiveSession.objects.update(starts_at=now, ends_at=now + timedelta(hours=1))
    assert patch(teacher, join_url="https://meet.google.com/xyz-defg-hij").status_code == 200
    assert titles()[0] == "تغيّر رابط جلسة"

    for _ in range(2):  # tapped twice: told once
        with django_capture_on_commit_callbacks(execute=True):
            assert teacher.post(f"{path}/cancel").data["status"] == "cancelled"
    assert titles().count("أُلغيت جلسة") == 1
    assert teacher.get(path).data["can_edit"] is False
    assert patch(teacher, title="y").status_code == 400

    # One that is over is not cancelled.
    LiveSession.objects.update(
        status="scheduled", starts_at=now - timedelta(hours=2), ends_at=now - timedelta(hours=1)
    )
    assert teacher.post(f"{path}/cancel").status_code == 400
