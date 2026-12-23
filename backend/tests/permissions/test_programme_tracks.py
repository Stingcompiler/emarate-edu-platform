"""A programme that branches (owner, 2026-12-23): administrative sciences studies semesters 1–4
together, then some take management and some accounting. The student stays in the programme and
takes its common courses and their track's."""

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from academic.models import Course, CourseOffering, Enrollment
from accounts.models import User
from accounts.rbac import Role
from audit.models import AuditLog
from audit.services import RequestMeta
from notifications.models import Notification
from organization.models import ProgramTrack
from results.models import AcademicResult, ResultImportBatch
from results.services import plan_progress
from students import placement
from students.models import StudentRecord

pytestmark = pytest.mark.django_db

CHOICES = "/api/v1/track-choices"
TRACKS = "/api/v1/program-tracks"


@pytest.fixture
def program(it_program):
    it_program.tracks_from_semester = 5
    it_program.save()
    return it_program


@pytest.fixture
def management(program):
    return ProgramTrack.objects.create(program=program, name_ar="إدارة")


@pytest.fixture
def accounting(program):
    return ProgramTrack.objects.create(program=program, name_ar="محاسبة")


@pytest.fixture
def courses(program, term, management, accounting):
    """Semester 5: one common course, one of each track. Each is open this term."""

    def open_(code, *tracks, level=3):
        course = Course.objects.create(
            department=program.department,
            program=program,
            code=code,
            name_ar=code,
            default_level=level,
            default_term_order=1,
        )
        course.tracks.set(tracks)
        CourseOffering.objects.create(course=course, term=term)
        return course

    return {
        "first": open_("FIRST", level=1),
        "common": open_("COMMON"),
        "mgmt": open_("MGMT", management),
        "acct": open_("ACCT", accounting),
        "both": open_("BOTH", management, accounting),
    }


@pytest.fixture
def student(make_user, make_student, program):
    def make(number, level=3, semester=1, **extra):
        user = make_user(Role.STUDENT)
        return make_student(program, number, user=user, level=level, semester=semester, **extra)

    return make


@pytest.fixture
def head(api, make_user, program):
    return api(make_user(Role.PROGRAM_MANAGER, program=program))


def codes(record):
    return set(
        Enrollment.objects.filter(student_record=record, status="active").values_list(
            "offering__course__code", flat=True
        )
    )


# ── the structure ─────────────────────────────────────────────────────────


def test_the_system_admin_defines_the_tracks(api, users, it_program, head):
    admin = api(users[Role.SYSTEM_ADMIN])
    it_program.tracks_from_semester = None
    it_program.save()
    body = {"program": it_program.pk, "name_ar": "محاسبة"}
    # First where they start, then the tracks.
    assert admin.post(TRACKS, body).status_code == 400
    url = f"/api/v1/programs/{it_program.pk}"
    for wrong in (1, 9):  # from the first semester; past the last (four levels)
        assert admin.patch(url, {"tracks_from_semester": wrong}).status_code == 400
    assert admin.patch(url, {"tracks_from_semester": 5}).status_code == 200
    made = admin.post(TRACKS, body)
    assert made.status_code == 201, made.data
    assert admin.post(TRACKS, body).status_code == 400  # the same name twice
    assert [t["name_ar"] for t in admin.get(url).data["tracks"]] == ["محاسبة"]
    # It cannot stop branching while it has tracks.
    assert admin.patch(url, {"tracks_from_semester": None}, format="json").status_code == 400
    # The programme's head reads the structure and does not edit it.
    assert head.get(TRACKS).data["count"] == 1
    assert head.post(TRACKS, {**body, "name_ar": "إدارة"}).status_code == 403
    assert admin.delete(f"{TRACKS}/{made.data['id']}").status_code == 204


def test_a_track_in_use_is_not_deleted(api, users, courses, management, accounting, student):
    admin = api(users[Role.SYSTEM_ADMIN])
    assert admin.delete(f"{TRACKS}/{management.pk}").status_code == 409
    for course in Course.objects.filter(tracks=accounting):
        course.tracks.clear()
    student("T-1", track=accounting)
    assert admin.delete(f"{TRACKS}/{accounting.pk}").status_code == 409
    # The tracks do not start after a course that is already in one.
    url = f"/api/v1/programs/{management.program_id}"
    assert admin.patch(url, {"tracks_from_semester": 6}).status_code == 400


def test_a_course_is_given_its_tracks(head, program, management, ba_program):
    program_body = {"program": program.pk, "name_ar": "محاسبة 1", "default_term_order": 1}
    body = {**program_body, "code": "ACC", "default_level": 3, "tracks": [management.pk]}
    made = head.post("/api/v1/courses", body, format="json")
    assert made.status_code == 201, made.data
    assert made.data["tracks"] == [management.pk]
    assert AuditLog.objects.get(action="course.create").new["tracks"] == ["إدارة"]
    # Before the fifth semester they study together.
    early = head.post(
        "/api/v1/courses", {**body, "code": "EARLY", "default_level": 2}, format="json"
    )
    assert early.status_code == 400 and "tracks" in early.data["errors"]
    url = f"/api/v1/courses/{made.data['id']}"
    assert head.patch(url, {"default_level": 1}, format="json").status_code == 400
    foreign = ProgramTrack.objects.create(program=ba_program, name_ar="تسويق")
    assert head.patch(url, {"tracks": [foreign.pk]}, format="json").status_code == 400
    assert head.patch(url, {"tracks": []}, format="json").data["tracks"] == []


# ── the courses follow ────────────────────────────────────────────────────


def test_each_track_is_enrolled_in_its_own_courses(
    head, program, term, courses, student, management, accounting
):
    m, a = student("T-1", track=management), student("T-2", track=accounting)
    undecided = student("T-3")
    done = head.post(
        "/api/v1/enrollments/bulk", {"term": term.pk, "program": program.pk, "level": 3}
    )
    assert done.status_code == 200, done.data
    assert codes(m) == {"COMMON", "MGMT", "BOTH"}
    assert codes(a) == {"COMMON", "ACCT", "BOTH"}
    assert codes(undecided) == {"COMMON"}


def test_choosing_a_semester_brings_the_tracks_courses(courses, student, accounting):
    record = student("T-1", level=1, track=accounting)
    placement.place(RequestMeta(), record, 5)
    assert codes(record) == {"COMMON", "ACCT", "BOTH"}
    placement.place(RequestMeta(), record, 1)
    assert codes(record) == {"FIRST"}


def test_deciding_moves_the_terms_courses(head, courses, student, management, accounting):
    record = student("T-1")
    placement.follow_courses(record)
    body = {"students": [str(record.public_id)], "track": management.pk}
    assert head.post(CHOICES, body, format="json").data == {"changed": 1}
    assert codes(record) == {"COMMON", "MGMT", "BOTH"}
    # Another track later: into its courses and out of the first's, but one enrolled by hand.
    Enrollment.objects.filter(offering__course__code="MGMT").update(source="manual")
    head.post(CHOICES, {**body, "track": accounting.pk}, format="json")
    assert codes(record) == {"COMMON", "MGMT", "ACCT", "BOTH"}
    # Back among those waiting.
    head.post(CHOICES, {**body, "track": None}, format="json")
    assert codes(record) == {"COMMON", "MGMT"}


def test_deciding_early_leaves_the_running_terms_courses(head, courses, student, management):
    """In the fourth semester, or promoted before the term is over: only tracks' courses move."""
    record = student("T-1", level=1)
    placement.follow_courses(record)
    StudentRecord.objects.filter(pk=record.pk).update(level=2, semester=2)
    body = {"students": [str(record.public_id)], "track": management.pk}
    assert head.post(CHOICES, body, format="json").status_code == 200
    assert codes(record) == {"FIRST"}


# ── who asks, who decides ─────────────────────────────────────────────────


def test_a_student_asks_for_a_track_when_it_is_time(
    api, users, courses, student, management, accounting, ba_program
):
    early, record = student("T-1", level=2, semester=1), student("T-2", level=2, semester=2)
    url, body = "/api/v1/me/track", {"track": accounting.pk}
    assert api(early.user).get("/api/v1/me").data["student"]["track_options"] == []
    assert api(early.user).put(url, body).status_code == 409

    def me():  # each request reads the account anew, as in production
        return api(User.objects.get(pk=record.user_id))

    options = me().get("/api/v1/me").data["student"]["track_options"]
    assert [t["name_ar"] for t in options] == ["إدارة", "محاسبة"]
    assert me().put(url, body).status_code == 204
    assert me().get("/api/v1/me").data["student"]["track_wish"] == accounting.pk
    record.refresh_from_db()
    assert record.track is None and codes(record) == set()  # a wish, not a track
    foreign = ProgramTrack.objects.create(program=ba_program, name_ar="تسويق")
    assert me().put(url, {"track": foreign.pk}).status_code == 400
    assert me().put(url, {"track": None}, format="json").status_code == 204

    StudentRecord.objects.filter(pk=record.pk).update(track=management)
    assert me().put(url, body).status_code == 409  # decided: the department changes it
    assert me().get("/api/v1/me").data["student"]["track"] == "إدارة"
    assert api(users[Role.TEACHER]).put(url, body).status_code == 409  # no student record


def test_who_waits_and_what_they_asked_for(head, courses, student, term, management, accounting):
    record = student("T-1", track_wish=accounting)
    student("T-2", level=2, semester=1)  # not time yet
    student("T-3", status="suspended")
    student("T-4", track=management)
    offering = CourseOffering.objects.get(course=courses["common"])
    batch = ResultImportBatch.objects.create(
        file=SimpleUploadedFile("r.csv", b"x"),
        file_name="r.csv",
        scope="college",
        term=term,
        status="published",
        uploaded_by=record.user,
    )
    AcademicResult.objects.create(
        import_batch=batch,
        student_record=record,
        offering=offering,
        term=term,
        score=80,
        letter="B",
        grade_points=3,
        status="pass",
        is_published=True,
    )
    rows = head.get(CHOICES).data["results"]
    assert [(r["university_number"], r["wish_name"], r["gpa"]) for r in rows] == [
        ("T-1", "محاسبة", "3.00")
    ]
    chosen = head.get(f"{CHOICES}?state=chosen").data["results"]
    assert [r["university_number"] for r in chosen] == ["T-4"]
    assert head.get(f"{CHOICES}?search=nobody").data["count"] == 0


def test_a_decision_is_for_ones_own_students_and_all_or_none(
    api, make_user, head, student, make_student, ba_program, management, accounting
):
    ready, early = student("T-1"), student("T-2", level=1)
    foreign = make_student(ba_program, "F-1", level=3)
    for ids in ([ready, foreign], [ready, early]):
        body = {"students": [str(s.public_id) for s in ids], "track": management.pk}
        assert head.post(CHOICES, body, format="json").status_code in (400, 403)
        ready.refresh_from_db()
        assert ready.track is None
    other = api(make_user(Role.PROGRAM_MANAGER, program=ba_program))
    body = {"students": [str(ready.public_id)], "track": management.pk}
    assert other.post(CHOICES, body, format="json").status_code == 403
    assert other.get(CHOICES).data["count"] == 0

    assert head.post(CHOICES, body, format="json").status_code == 200
    ready.refresh_from_db()
    assert ready.track == management
    entry = AuditLog.objects.get(action="students.track")
    assert entry.new["track"] == "إدارة" and entry.program_id == ready.program_id
    assert Notification.objects.filter(title="حُدِّد تخصصك").count() == 1


def test_a_move_to_another_programme_leaves_the_track(api, users, student, management, ba_program):
    record = student("T-1", track=management)
    moved = api(users[Role.HEAD_REGISTRAR]).patch(
        f"/api/v1/students/{record.public_id}", {"program": ba_program.pk}
    )
    assert moved.status_code == 200 and moved.data["track"] is None


# ── the plan and the public page ──────────────────────────────────────────


def test_the_plan_counts_the_common_courses_and_the_tracks(courses, student, accounting):
    plan = plan_progress(student("T-1", track=accounting))
    assert [(x["level"], x["required"]) for x in plan["levels"]] == [(1, 3), (3, 9)]
    undecided = plan_progress(student("T-2"))
    assert [(x["level"], x["required"]) for x in undecided["levels"]] == [(1, 3), (3, 3)]


def test_the_public_page_shows_the_branching(api, courses, program, management, accounting):
    data = api().get(f"/api/public/programs/{program.code}").data
    assert data["tracks_from_semester"] == 5
    assert [t["name_ar"] for t in data["tracks"]] == ["إدارة", "محاسبة"]
    taken = {c["code"]: c["tracks"] for level in data["plan"] for c in level["courses"]}
    assert taken == {
        "FIRST": [],
        "COMMON": [],
        "MGMT": [management.pk],
        "ACCT": [accounting.pk],
        "BOTH": [management.pk, accounting.pk],
    }


def test_the_public_plan_leaves_out_a_stopped_course(api, courses, program):
    program.courses.filter(code="COMMON").update(is_active=False)
    data = api().get(f"/api/public/programs/{program.code}").data
    listed = {c["code"] for level in data["plan"] for c in level["courses"]}
    assert listed == {"FIRST", "MGMT", "ACCT", "BOTH"}


def test_a_programme_goes_with_its_tracks(api, users, courses, student, management, program):
    from core import deletions

    student("T-1", track=management)
    counts, _ = deletions._remove("program", [program])
    assert counts["organization.ProgramTrack"] == 2 and counts["academic.Course"] == 5
    assert not StudentRecord.objects.filter(university_number="T-1").exists()


def test_the_transcript_names_the_track(api, users, student, management):
    record = student("T-1", track=management)
    officer = api(users[Role.RESULTS_OFFICER])
    data = officer.get(f"/api/v1/transcripts/{record.university_number}").data
    assert data["track"] == "إدارة"


def test_check_data_finds_a_track_of_another_programme(student, courses, ba_program):
    from core import integrity

    names = {name for name, n in integrity.run()[0] if n}
    assert not {n for n in names if "track" in n}
    foreign = ProgramTrack.objects.create(program=ba_program, name_ar="تسويق")
    student("T-1", track=foreign)
    courses["mgmt"].tracks.add(foreign)
    names = {name for name, n in integrity.run()[0] if n}
    assert len({n for n in names if "track" in n}) == 2


def test_every_programme_branches_on_its_own(
    api, users, term, make_student, it_program, ba_program
):
    """More than one programme branches, each from its own semester and into as many tracks as it
    has (owner, 2026-12-23); the tracks of one may be named like another's."""
    admin = api(users[Role.SYSTEM_ADMIN])
    plans = {it_program: (5, 3, ["إدارية", "محاسبية", "مصرفية"]), ba_program: (3, 2, ["محاسبية"])}
    tracks = {}
    for program, (start, _level, names) in plans.items():
        url = f"/api/v1/programs/{program.pk}"
        assert admin.patch(url, {"tracks_from_semester": start}).status_code == 200
        for name in names:
            made = admin.post(TRACKS, {"program": program.pk, "name_ar": name})
            assert made.status_code == 201, made.data
            tracks[program, name] = made.data["id"]
    for (program, name), track in tracks.items():
        level = plans[program][1]
        course = Course.objects.create(
            department=program.department,
            program=program,
            code=f"X-{track}",
            name_ar=name,
            default_level=level,
            default_term_order=1,
        )
        course.tracks.set([track])
        CourseOffering.objects.create(course=course, term=term)
        make_student(program, f"S-{track}", level=level, semester=1, track_id=track)
    for program, (_start, level, _names) in plans.items():
        done = admin.post(
            "/api/v1/enrollments/bulk", {"term": term.pk, "program": program.pk, "level": level}
        )
        assert done.status_code == 200, done.data
    for track in tracks.values():
        assert codes(StudentRecord.objects.get(university_number=f"S-{track}")) == {f"X-{track}"}


def test_a_notification_reaches_one_track(
    api, make_user, head, student, ba_program, management, accounting
):
    """Whoever addresses the programme may address one of its tracks (owner, 2026-12-23)."""
    from notifications import audience

    mine, other = student("T-1", track=management), student("T-2", track=accounting)
    student("T-3")
    to = {"type": "program", "ids": [management.program_id], "track": management.pk}
    options = head.get("/api/v1/notifications/sent/audiences").data
    found = [o for o in options if o["audience"].get("track")]
    assert [(o["audience"], o["count"]) for o in found] == [
        (to, 1),
        ({**to, "track": accounting.pk}, 1),
    ]
    assert found[0]["label"].endswith("— تخصص إدارة")
    assert list(audience.resolve(to)) == [mine.user]
    assert set(audience.resolve({**to, "level": 3})) == {mine.user}
    assert other.user not in audience.resolve(to)
    url = "/api/v1/notifications/sent/preview"
    assert head.post(url, {"audience": to}, format="json").data == {"count": 1}
    outsider = api(make_user(Role.PROGRAM_MANAGER, program=ba_program))
    assert outsider.post(url, {"audience": to}, format="json").status_code == 403
    # Another programme's track is not reached through one's own programme.
    for wrong in (
        {**to, "ids": [ba_program.pk]},
        {**to, "ids": [ba_program.pk, management.program_id]},
        {**to, "members": "all"},
        {**to, "track": "x"},
    ):
        assert outsider.post(url, {"audience": wrong}, format="json").status_code == 400


def test_an_announcement_reaches_one_track(
    api, make_user, head, student, ba_program, management, accounting
):
    mine, other, undecided = (
        student("A-1", track=management),
        student("A-2", track=accounting),
        student("A-3"),
    )
    url = "/api/v1/announcements"
    body = {
        "scope": "track",
        "scope_id": management.pk,
        "audience": "students",
        "title": "لقاء التخصص",
        "body": "<p>غدًا</p>",
    }
    outsider = api(make_user(Role.PROGRAM_MANAGER, program=ba_program))
    assert outsider.post(url, body, format="json").status_code == 403
    assert head.post(url, {**body, "audience": "all_internal"}, format="json").status_code == 400
    made = head.post(url, body, format="json")
    assert made.status_code == 201, made.data
    assert head.post(f"{url}/{made.data['public_id']}/publish").status_code == 200

    def seen(client):
        return [a["title"] for a in client.get(url).data["results"]]

    assert seen(api(mine.user)) == ["لقاء التخصص"]
    assert seen(api(other.user)) == seen(api(undecided.user)) == seen(outsider) == []
    # The programme's other people who keep its announcements find it, and may delete it.
    manager = api(make_user(Role.PROGRAM_MANAGER, program=management.program))
    row = manager.get(url).data["results"][0]
    assert (row["title"], row["can_delete"]) == ("لقاء التخصص", True)
