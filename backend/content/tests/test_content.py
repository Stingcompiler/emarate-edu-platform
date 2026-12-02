from datetime import timedelta

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from accounts.rbac import Role
from audit.models import AuditLog
from content.models import Announcement

A = "/api/v1/announcements"


@pytest.fixture
def site(make_user):
    return make_user(Role.SITE_MANAGER)


def _png():
    import io

    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGB", (8, 4), "navy").save(buffer, "PNG")
    return SimpleUploadedFile("cover.png", buffer.getvalue(), "image/png")


def test_pages_are_sanitized_and_public_when_published(api, site, make_user):
    body = {
        "slug": "open-day",
        "title_ar": "عن الكلية",
        "status": "draft",
        "blocks": [
            {
                "type": "html",
                "html": (
                    '<p onclick="x()">مرحبًا<script>alert(1)</script></p>'
                    '<a href="javascript:x">x</a>'
                ),
            },
            {"type": "evil", "html": "<b>no</b>"},
        ],
    }
    assert (
        api(make_user(Role.EVENTS_MANAGER))
        .post("/api/v1/content/pages", body, format="json")
        .status_code
        == 403
    )
    page = api(site).post("/api/v1/content/pages", body, format="json")
    assert page.status_code == 201, page.data
    html = page.data["blocks"][0]["html"]
    assert "script" not in html and "onclick" not in html and "javascript" not in html
    assert len(page.data["blocks"]) == 1
    assert api().get("/api/public/pages/open-day").status_code == 404
    api(site).patch(
        f"/api/v1/content/pages/{page.data['public_id']}", {"status": "published"}, format="json"
    )
    public = api().get("/api/public/pages/open-day")
    assert public.status_code == 200 and "max-age=60" in public["Cache-Control"]


def test_announcement_scopes_and_feed(api, classroom, make_user, it_dept, ba_dept, site):
    body = {
        "scope": "offering",
        "scope_id": classroom.offering.pk,
        "audience": "students",
        "title": "تأجيل المحاضرة",
        "body": "<p>غدًا</p>",
    }
    assert api(classroom.student).post(A, body, format="json").status_code == 403
    created = api(classroom.teacher).post(A, body, format="json")
    assert created.status_code == 201, created.data
    assert api(classroom.ta).post(A, body, format="json").status_code == 403  # TA needs permission
    assert api(classroom.student).get(A).data["count"] == 0  # still a draft
    api(classroom.teacher).post(f"{A}/{created.data['public_id']}/publish")
    assert api(classroom.student).get(A).data["count"] == 1
    # One course's announcements, filtered by the server (review 2026-09-29, P3).
    one = {"scope": "offering", "scope_id": classroom.offering.pk}
    assert api(classroom.student).get(A, one).data["count"] == 1
    assert (
        api(classroom.student)
        .get(A, {**one, "scope_id": classroom.offering.pk + 1000})
        .data["count"]
        == 0
    )
    other = make_user(Role.STUDENT)
    assert api(other).get(A).data["count"] == 0

    dept = {
        "scope": "department",
        "scope_id": it_dept.pk,
        "audience": "all_internal",
        "title": "اجتماع القسم",
        "body": "x",
    }
    assert (
        api(make_user(Role.DEPARTMENT_MANAGER, department=ba_dept))
        .post(A, dept, format="json")
        .status_code
        == 403
    )
    assert (
        api(make_user(Role.DEPARTMENT_SUPERVISOR, department=it_dept))
        .post(A, dept, format="json")
        .status_code
        == 201
    )
    public = {
        "scope": "college",
        "audience": "public",
        "title": "بدء التسجيل",
        "body": "<p>مرحبًا</p>",
    }
    assert api(classroom.teacher).post(A, public, format="json").status_code == 403
    news = api(site).post(A, public, format="json").data
    api(site).post(f"{A}/{news['public_id']}/publish")
    assert [a["title"] for a in api().get("/api/public/announcements").data] == ["بدء التسجيل"]
    Announcement.objects.filter(public_id=news["public_id"]).update(
        expires_at=timezone.now() - timedelta(minutes=1)
    )
    assert api().get("/api/public/announcements").data == []
    # A department's public news is its manager's to publish (owner 2026-09-30), not the
    # site team's; a programme or course can't be public at all.
    public_dept = {**dept, "audience": "public"}
    assert api(site).post(A, public_dept, format="json").status_code == 403


def test_events_media_menus_redirects_settings(api, site, make_user, settings):
    events = make_user(Role.EVENTS_MANAGER)
    cover = api(events).post(
        "/api/v1/content/media", {"file": _png(), "alt_ar": "غلاف"}, format="multipart"
    )
    assert cover.status_code == 201, cover.data
    assert cover.data["width"] == 8 and cover.data["url"]
    # Its description can be corrected later (U04): only the alt text, and it is audited.
    fixed = api(events).patch(
        f"/api/v1/content/media/{cover.data['public_id']}",
        {"alt_ar": "طلاب في المعمل", "alt_en": "Students in the lab", "size": 1},
        format="json",
    )
    assert fixed.status_code == 200, fixed.data
    assert fixed.data["alt_ar"] == "طلاب في المعمل" and fixed.data["url"]
    assert fixed.data["size"] == cover.data["size"]  # the other fields are not editable
    assert AuditLog.objects.filter(action="media.update").exists()
    assert (
        api(events)
        .put(f"/api/v1/content/media/{cover.data['public_id']}", {}, format="json")
        .status_code
        == 405
    )
    bad = api(events).post(
        "/api/v1/content/media", {"file": SimpleUploadedFile("x.exe", b"MZ")}, format="multipart"
    )
    assert bad.status_code == 400
    now = timezone.now()
    event = {
        "slug": "open-day",
        "title": "اليوم المفتوح",
        "description": "<p>أهلًا</p>",
        "starts_at": (now + timedelta(days=3)).isoformat(),
        "ends_at": (now + timedelta(days=3, hours=4)).isoformat(),
        "cover": cover.data["public_id"],
        "status": "published",
    }
    assert api(events).post("/api/v1/content/events", event, format="json").status_code == 201
    # News only about an event (docs/03 §3.13; test_events_manager_writes_linked_news_only).
    assert (
        api(events)
        .post("/api/v1/content/news", {"slug": "n", "title": "t", "body": "b"}, format="json")
        .status_code
        == 400
    )
    listed = api().get("/api/public/events").data
    assert listed[0]["slug"] == "open-day" and listed[0]["cover_url"]
    menu = [
        {"label_ar": "الرئيسية", "url": "/", "order": 1},
        {"label_ar": "القبول", "url": "/admissions", "order": 2},
    ]
    assert api(site).put("/api/v1/content/menus/header", menu, format="json").status_code == 200
    assert (
        api(site)
        .put(
            "/api/v1/content/menus/header",
            [{"label_ar": "x", "url": "javascript:1"}],
            format="json",
        )
        .status_code
        == 400
    )
    assert [i["label_ar"] for i in api().get("/api/public/menus/header").data["items"]] == [
        "الرئيسية",
        "القبول",
    ]
    groups = [
        {
            "label_ar": "القبول",
            "label_en": "Admissions",
            "url": "",
            "children": [
                {"label_ar": "التقديم", "url": "/admissions"},
                {"label_ar": "الرسوم", "url": "/admissions/fees"},
            ],
        },
        {"label_ar": "تواصل", "url": "/contact"},
    ]
    assert api(site).put("/api/v1/content/menus/header", groups, format="json").status_code == 200
    items = api().get("/api/public/menus/header").data["items"]
    assert [(i["label_ar"], [c["url"] for c in i["children"]]) for i in items] == [
        ("القبول", ["/admissions", "/admissions/fees"]),
        ("تواصل", []),
    ]
    for bad in (
        [{"label_ar": "x", "url": "//evil.example"}],  # protocol-relative: off-site
        [{"label_ar": "مجموعة فارغة", "url": "", "children": []}],
        [{"label_ar": "g", "url": "", "children": [{"label_ar": "x", "url": ""}]}],
    ):
        assert api(site).put("/api/v1/content/menus/header", bad, format="json").status_code == 400
    assert (
        api(site)
        .post("/api/v1/content/redirects", {"from_path": "/old", "to_path": "/new"})
        .status_code
        == 201
    )
    assert api().get("/api/public/redirects", {"path": "/old"}).data["to_path"] == "/new"
    assert (
        api(site)
        .patch("/api/v1/content/site-settings", {"phone": "+249 91 234 5678"}, format="json")
        .status_code
        == 200
    )
    assert api().get("/api/public/site").data["phone"] == "+249 91 234 5678"


def test_publishing_asks_for_one_debounced_rebuild(api, site, settings, monkeypatch):
    from content import tasks

    settings.SITE_REBUILD_HOOK_URL = "https://api.example.test/deploy-hook"
    calls = []
    monkeypatch.setattr(tasks.trigger_site_rebuild, "apply_async", lambda **kw: calls.append(kw))
    for slug in ("a", "b", "c"):
        api(site).post(
            "/api/v1/content/news",
            {"slug": slug, "title": slug, "body": "x", "status": "published"},
            format="json",
        )
    assert calls == [{"countdown": 30}]


def test_archive_announcement(api, site):
    body = {"scope": "college", "audience": "all_internal", "title": "t", "body": "b"}
    created = api(site).post(A, body, format="json").data
    api(site).post(f"{A}/{created['public_id']}/publish")
    assert api(site).post(f"{A}/{created['public_id']}/archive").data["status"] == "archived"


def test_public_events_keep_past_ones_reachable(api, make_user):
    """Upcoming by default; ?past=1 lists ended events so their pages survive (docs/07 §1)."""
    from datetime import timedelta

    from django.utils import timezone

    from content.models import Event

    host = make_user(Role.EVENTS_MANAGER)
    now = timezone.now()
    for slug, days in (("soon", 5), ("done", -5)):
        Event.objects.create(
            slug=slug,
            title=slug,
            description="<p>x</p>",
            starts_at=now + timedelta(days=days),
            ends_at=now + timedelta(days=days, hours=2),
            status=Event.EventStatus.PUBLISHED,
            created_by=host,
        )
    assert [e["slug"] for e in api().get("/api/public/events").data] == ["soon"]
    assert [e["slug"] for e in api().get("/api/public/events?past=1").data] == ["done"]


@pytest.mark.django_db
def test_the_site_starts_with_default_menus(api):
    """A fresh install has the official structure (docs/07 §1); the site hides unbuilt pages."""
    header = api().get("/api/public/menus/header").data["items"]
    assert [i["label_ar"] for i in header][:3] == ["عن الكلية", "الأكاديمية", "القبول"]
    assert {c["url"] for i in header for c in i["children"]} >= {"/programs", "/about/dean"}
    footer = api().get("/api/public/menus/footer").data["items"]
    assert all(i["children"] for i in footer)


@pytest.mark.django_db
def test_official_pages_start_as_drafts_and_go_live_at_their_path(api, site):
    """docs/07 §1: every official page exists from the first deploy, but only as a draft
    with writing guidance — the college publishes its own text (content/official.py)."""
    from content.official import OFFICIAL_PAGES

    listed = {
        p["slug"]: p for p in api(site).get("/api/v1/content/pages?page_size=100").data["results"]
    }
    assert {o.slug for o in OFFICIAL_PAGES} <= set(listed)
    dean = listed["about/dean"]
    assert dean["status"] == "draft" and dean["official"] and dean["path"] == "about/dean"
    assert api().get("/api/public/pages").data == []  # nothing public before publishing
    assert api().get("/api/public/pages/about/dean").status_code == 404

    url = f"/api/v1/content/pages/{dean['public_id']}"
    assert api(site).patch(url, {"slug": "dean"}, format="json").status_code == 400  # fixed
    # The writing guidance is never published as the college's text (review 2026-11-01).
    guided = api(site).patch(url, {"status": "published"}, format="json")
    assert guided.status_code == 400 and "كلمة ترحيب" not in str(guided.data)
    words = [{"type": "paragraph", "text": "أهلًا بكم في الكلية."}]
    published = api(site).patch(url, {"status": "published", "blocks": words}, format="json")
    assert published.status_code == 200 and published.data["has_content"] is True
    assert api().get("/api/public/pages/about/dean").data["title_ar"] == "كلمة العميد"
    free = api(site).post(
        "/api/v1/content/pages",
        {"slug": "open-day-2026", "title_ar": "يوم مفتوح", "status": "published"},
        format="json",
    )
    assert free.status_code == 201 and free.data["path"] == "p/open-day-2026"
    assert {p["slug"]: p["path"] for p in api().get("/api/public/pages").data} == {
        "about/dean": "about/dean",
        "open-day-2026": "p/open-day-2026",
    }
    bad = {"title_ar": "x"}
    for slug in ("a/b/c", "/lead", "a b"):
        response = api(site).post("/api/v1/content/pages", {**bad, "slug": slug}, format="json")
        assert response.status_code == 400, slug


@pytest.mark.django_db
def test_publishing_from_the_editor_dates_the_news(api, site):
    """The site shows and sorts news by publish_at; saving as published must set it."""
    created = api(site).post(
        "/api/v1/content/news",
        {"slug": "lab", "title": "افتتاح المعمل", "body": "<p>نص</p>", "status": "published"},
        format="json",
    )
    assert created.status_code == 201 and created.data["publish_at"]
    draft = api(site).post(
        "/api/v1/content/news",
        {"slug": "later", "title": "لاحقًا", "body": "<p>x</p>"},
        format="json",
    )
    assert draft.data["publish_at"] is None  # drafts stay undated
    url = f"/api/v1/content/news/{draft.data['public_id']}"
    assert api(site).patch(url, {"status": "published"}, format="json").data["publish_at"]
    assert [n["slug"] for n in api().get("/api/public/news").data] == ["later", "lab"]


def test_trust_signals_in_site_settings(api, site):
    """Review 2026-09-30 (PR 6a): the college sets its own figures, licence, hours and images."""
    image = api(site).post(
        "/api/v1/content/media", {"file": _png(), "alt_ar": "الحرم"}, format="multipart"
    )
    body = {
        "founded_year": 2005,
        "licence_ar": "مرخّصة من وزارة التعليم العالي — القرار 12 لسنة 2005",
        "licence_url": "/ar/about/accreditation/",
        "figures": [
            {"value": "1,200+", "label_ar": "خريج", "label_en": "graduates"},
            {"value": "", "label_ar": "فارغ"},  # dropped
        ],
        "office_hours_ar": "الأحد–الخميس 8:00–15:00",
        "staff_intro_ar": "نخبة من الأساتذة والمحاضرين في كل الأقسام.",
        "hero_image": image.data["public_id"],
        "share_image": image.data["public_id"],
        "logo": image.data["public_id"],
    }
    assert api().get("/api/public/site").data["logo_url"] is None  # the built-in mark until set
    saved = api(site).patch("/api/v1/content/site-settings", body, format="json")
    assert saved.status_code == 200, saved.data
    public = api().get("/api/public/site").data
    assert public["founded_year"] == 2005
    assert public["staff_intro_ar"] == "نخبة من الأساتذة والمحاضرين في كل الأقسام."
    assert public["figures"] == [{"value": "1,200+", "label_ar": "خريج", "label_en": "graduates"}]
    assert public["hero_image_url"].startswith("http") and public["hero_image_alt_ar"] == "الحرم"
    assert public["share_image_url"]
    # The logo is the owner's to change (2026-10-09): the site and the portal read logo_url.
    assert public["logo_url"].startswith("http") and public["logo_url"] == public["hero_image_url"]
    cleared = api(site).patch("/api/v1/content/site-settings", {"logo": None}, format="json")
    assert cleared.status_code == 200 and cleared.data["logo_url"] is None
    for bad in (
        {"founded_year": 1500},
        {"licence_url": "//evil.example"},
        {"figures": [{"value": str(i), "label_ar": "x"} for i in range(7)]},
    ):
        assert (
            api(site).patch("/api/v1/content/site-settings", bad, format="json").status_code == 400
        )


def test_portal_icons_follow_the_logo(api, site, make_user, settings, tmp_path):
    """The installed portal app's icons are cut from the current logo (owner, 2026-10-17)."""
    import io

    from django.core.cache import cache
    from PIL import Image

    cache.clear()
    kinds = {
        "192": (192, "RGBA"),
        "512": (512, "RGBA"),
        "maskable-512": (512, "RGB"),
        "apple-touch": (180, "RGB"),
    }
    # No logo yet: the built-in icon, by redirect.
    for kind in kinds:
        response = api().get(f"/api/public/portal-icon/{kind}.png")
        assert response.status_code == 302 and response["Location"].startswith("/icons/")
    assert api().get("/api/public/portal-icon/64.png").status_code == 404

    owner = make_user(Role.SITE_MANAGER)

    def logo(colour):
        buffer = io.BytesIO()
        Image.new("RGB", (40, 20), colour).save(buffer, "PNG")  # a wide logo
        uploaded = api(owner).post(
            "/api/v1/content/media",
            {"file": SimpleUploadedFile("logo.png", buffer.getvalue(), "image/png")},
            format="multipart",
        )
        assert uploaded.status_code == 201, uploaded.data
        saved = api(owner).patch(
            "/api/v1/content/site-settings", {"logo": uploaded.data["public_id"]}, format="json"
        )
        assert saved.status_code == 200, saved.data

    def icon(kind):
        response = api().get(f"/api/public/portal-icon/{kind}.png")
        assert response.status_code == 200 and response["Content-Type"] == "image/png"
        assert "max-age=3600" in response["Cache-Control"]
        return Image.open(io.BytesIO(response.content))

    logo("red")
    for kind, (size, mode) in kinds.items():
        image = icon(kind)
        assert image.size == (size, size) and image.mode == mode
    centre = icon("512").convert("RGBA").getpixel((256, 256))
    assert centre[0] > 200 and centre[1] < 60 and centre[3] == 255  # the red logo
    assert icon("192").convert("RGBA").getpixel((0, 0))[3] == 0  # transparent around a wide logo
    assert icon("apple-touch").convert("RGB").getpixel((0, 0)) == (255, 255, 255)
    # The maskable icon keeps the logo inside its safe zone, on white.
    assert icon("maskable-512").convert("RGB").getpixel((10, 256)) == (255, 255, 255)

    # A new logo is a new icon at once: nothing to invalidate.
    logo("blue")
    centre = icon("512").convert("RGBA").getpixel((256, 256))
    assert centre[2] > 200 and centre[0] < 60


def test_image_blocks_accept_our_public_media_only(settings):
    """The image picker links the public media storage; other http hosts are dropped."""
    from content.sanitize import clean_blocks

    settings.STORAGES = {
        **settings.STORAGES,
        "public": {
            **settings.STORAGES["public"],
            "OPTIONS": {"base_url": "http://localhost:8000/media/public/"},
        },
    }
    ours = "http://localhost:8000/media/public/media/2026/10/a.jpg"
    blocks = clean_blocks(
        [
            {"type": "image", "url": ours, "alt": "x"},
            {"type": "image", "url": "http://evil.test/a.jpg", "alt": "x"},
            {"type": "image", "url": "http://localhost:8000/media/public/../private/a", "alt": "x"},
        ]
    )
    assert [b.get("url") for b in blocks] == [ours, None, None]


def test_image_layout_is_chosen_by_the_page_editors(api, site, make_user):
    """«عرض الصور»: one per row or a grid, set by the site manager or the system admin."""
    from audit.models import AuditLog
    from content.models import Page

    body = {"slug": "labs", "title_ar": "المعامل", "status": "published", "blocks": []}
    created = api(site).post("/api/v1/content/pages", body, format="json").data
    assert created["image_layout"] == "single"
    url = f"/api/v1/content/pages/{created['public_id']}"
    assert api(site).patch(url, {"image_layout": "grid"}, format="json").status_code == 200
    assert api().get("/api/public/pages/labs").data["image_layout"] == "grid"
    log = AuditLog.objects.filter(action="page.update").latest("id")
    assert log.old["image_layout"] == "single" and log.new["image_layout"] == "grid"
    assert api(site).patch(url, {"image_layout": "mosaic"}, format="json").status_code == 400
    admin = make_user(Role.SYSTEM_ADMIN)
    assert api(admin).patch(url, {"image_layout": "single"}, format="json").status_code == 200
    events = make_user(Role.EVENTS_MANAGER)
    assert api(events).patch(url, {"image_layout": "grid"}, format="json").status_code == 403
    # The gallery's system draft starts as a grid.
    assert Page.objects.get(slug="gallery").image_layout == "grid"


def test_deleting_announcements_is_narrower_than_writing_them(api, classroom, make_user, it_dept):
    """Owner, 2026-11-05: an author keeps their announcements and asks to delete them; the
    system admin or supervisor decides (202, a request). A department manager asks too for the
    department's. Nobody else may ask. Publishing re-checks the author's authority today."""
    from academic.models import OfferingInstructor

    dept = {"scope": "department", "scope_id": it_dept.pk, "audience": "all_internal"}
    supervisor = make_user(Role.DEPARTMENT_SUPERVISOR, department=it_dept)
    manager = make_user(Role.DEPARTMENT_MANAGER, department=it_dept)
    made = api(supervisor).post(A, {**dept, "title": "t", "body": "b"}, format="json").data
    assert api(supervisor).delete(f"{A}/{made['public_id']}").status_code == 202  # own: asks
    api(supervisor).post(f"{A}/{made['public_id']}/publish")  # the manager sees it once published
    pending = api(manager).delete(f"{A}/{made['public_id']}")
    assert pending.status_code == 409 and pending.data["code"] == "pending"  # one at a time

    classroom.offering.ta_can_notify = True
    classroom.offering.save(update_fields=["ta_can_notify"])
    course = {"scope": "offering", "scope_id": classroom.offering.pk, "audience": "students"}
    by_ta = api(classroom.ta).post(A, {**course, "title": "t", "body": "b"}, format="json").data
    assert api(classroom.ta).delete(f"{A}/{by_ta['public_id']}").status_code == 202
    by_teacher = api(classroom.teacher).post(
        A, {**course, "title": "t", "body": "b"}, format="json"
    )
    assert api(classroom.teacher).delete(f"{A}/{by_teacher.data['public_id']}").status_code == 202

    draft = (
        api(classroom.teacher).post(A, {**course, "title": "t", "body": "b"}, format="json").data
    )
    OfferingInstructor.objects.filter(offering=classroom.offering, user=classroom.teacher).delete()
    assert api(classroom.teacher).post(f"{A}/{draft['public_id']}/publish").status_code == 403
    assert Announcement.objects.get(public_id=draft["public_id"]).status == "draft"


def test_department_announcements_reach_the_departments_log(api, make_user, it_dept):
    from audit.models import AuditLog

    manager = make_user(Role.DEPARTMENT_MANAGER, department=it_dept)
    body = {"scope": "department", "scope_id": it_dept.pk, "audience": "students"}
    made = api(manager).post(A, {**body, "title": "t", "body": "b"}, format="json").data
    api(manager).post(f"{A}/{made['public_id']}/publish")
    rows = AuditLog.objects.filter(action__startswith="announcement.")
    assert {r.department_id for r in rows} == {it_dept.pk} and rows.count() == 2


def test_two_roles_do_not_add_up_to_a_delete_neither_has(api, make_user, it_dept):
    """Review 2026-10-25 R15: supervisor + site manager. The supervisor addresses the department
    but never deletes; the site manager deletes college announcements only. Together: still no
    delete of a department announcement, still a delete of a college one."""
    dept = {"scope": "department", "scope_id": it_dept.pk, "audience": "all_internal"}
    college = {"scope": "college", "audience": "all_internal"}
    both = make_user(Role.DEPARTMENT_SUPERVISOR, Role.SITE_MANAGER, department=it_dept)
    supervisor = make_user(Role.DEPARTMENT_SUPERVISOR, department=it_dept)
    site = make_user(Role.SITE_MANAGER)
    for user in (supervisor, both):
        made = api(user).post(A, {**dept, "title": "t", "body": "b"}, format="json")
        assert made.status_code == 201, made.data
        # Its author asks (owner, 2026-11-05); neither role deletes it at once.
        assert api(user).delete(f"{A}/{made.data['public_id']}").status_code == 202
    for user in (site, both):
        made = api(user).post(A, {**college, "title": "t", "body": "b"}, format="json")
        assert api(user).delete(f"{A}/{made.data['public_id']}").status_code == 204


def test_events_manager_writes_linked_news_only(api, make_user, site):
    """docs/03 §3.13: the events manager writes news about its events («خبر مرتبط»), not the
    college's other news (review 2026-10-25 decisions, item 5)."""
    events = make_user(Role.EVENTS_MANAGER)
    now = timezone.now()
    made = (
        api(events)
        .post(
            "/api/v1/content/events",
            {
                "slug": "graduation",
                "title": "حفل التخرج",
                "description": "<p>حفل</p>",
                "starts_at": (now + timedelta(days=5)).isoformat(),
                "ends_at": (now + timedelta(days=5, hours=3)).isoformat(),
            },
            format="json",
        )
        .data
    )
    news = "/api/v1/content/news"
    body = {"slug": "about-graduation", "title": "عن الحفل", "body": "<p>تفاصيل</p>"}
    assert api(events).post(news, body, format="json").status_code == 400
    linked = api(events).post(news, {**body, "event": made["public_id"]}, format="json")
    assert linked.status_code == 201, linked.data
    assert linked.data["event_title"] == "حفل التخرج"
    unlinked = api(site).post(news, {**body, "slug": "college-news"}, format="json").data
    assert [n["slug"] for n in api(events).get(news).data["results"]] == ["about-graduation"]
    assert api(events).get(f"{news}/{unlinked['public_id']}").status_code == 404
    own = f"{news}/{linked.data['public_id']}"
    assert api(events).patch(own, {"event": None}, format="json").status_code == 400
    assert api(events).patch(own, {"title": "تحديث"}, format="json").status_code == 200
    assert api(site).get(news).data["count"] == 2


@pytest.mark.django_db
def test_the_site_shows_what_the_editor_says_and_rebuilds_on_take_down(api, site, monkeypatch):
    """Owner review 2026-11-01: a page of sample text only is «published» but not built — the
    API says so; unpublishing rebuilds the site; scheduled items rebuild when they fall due."""
    from datetime import timedelta

    from django.core.cache import cache
    from django.utils import timezone

    from content import services, tasks
    from content.models import Page, Status

    calls = []
    monkeypatch.setattr(services, "request_site_rebuild", lambda: calls.append(1))
    monkeypatch.setattr(
        "content.tasks.request_site_rebuild", lambda: calls.append(1), raising=False
    )
    sample = api(site).post(
        "/api/v1/content/pages",
        {
            "slug": "sample",
            "title_ar": "صفحة",
            "status": "published",
            "blocks": [
                {"type": "heading", "text": "عنوان"},
                {"type": "paragraph", "text": "(نص تجريبي) فقرة"},
            ],
        },
        format="json",
    )
    assert sample.status_code == 201 and sample.data["has_content"] is False
    refs = {p["slug"]: p for p in api().get("/api/public/pages").data}
    assert refs["sample"]["has_content"] is False
    url = f"/api/v1/content/pages/{sample.data['public_id']}"
    calls.clear()
    assert api(site).patch(url, {"status": "draft"}, format="json").status_code == 200
    assert calls, "taking a page down rebuilds the site"
    calls.clear()
    assert api(site).patch(url, {"title_ar": "مسودة"}, format="json").status_code == 200
    assert not calls  # a draft's edit changes nothing on the site

    cache.delete("site-due-checked")
    Page.objects.create(
        slug="later",
        title_ar="لاحقًا",
        status=Status.PUBLISHED,
        publish_at=timezone.now() - timedelta(minutes=1),
    )
    calls.clear()
    assert tasks.rebuild_when_due() is True and calls
    assert tasks.rebuild_when_due() is False  # already handled


def test_the_notification_badge_is_the_logos_drawing_in_white(api, site, make_user):
    """Android draws a notification badge from its alpha only, in one colour: the full-colour
    icon came out as a white square (owner, 2026-11-05). The badge keeps the logo's lines."""
    import io

    from django.core.cache import cache
    from PIL import Image, ImageDraw

    cache.clear()
    response = api().get("/api/public/portal-icon/badge.png")
    assert response.status_code == 302 and response["Location"] == "/icons/badge-96.png"
    owner = make_user(Role.SITE_MANAGER)
    buffer = io.BytesIO()
    drawn = Image.new("RGB", (200, 200), "white")  # a light logo with a dark cross
    ImageDraw.Draw(drawn).line((0, 100, 200, 100), fill=(20, 40, 120), width=30)
    drawn.save(buffer, "PNG")
    uploaded = api(owner).post(
        "/api/v1/content/media",
        {"file": SimpleUploadedFile("logo.png", buffer.getvalue(), "image/png")},
        format="multipart",
    )
    api(owner).patch(
        "/api/v1/content/site-settings", {"logo": uploaded.data["public_id"]}, format="json"
    )
    badge = Image.open(io.BytesIO(api().get("/api/public/portal-icon/badge.png").content))
    assert badge.size == (96, 96) and badge.mode == "RGBA"
    assert badge.getpixel((48, 48)) == (255, 255, 255, 255)  # the line: white ink
    assert badge.getpixel((48, 15))[3] == 0  # the logo's white ground: transparent


def test_a_staff_photo_is_not_deleted_from_the_library(api, make_user):
    """Review 2026-11-10, R82: a picture that is a person's photo on «الكوادر» is in use, like
    the site's logo; the card used to lose it silently."""
    import io

    from django.core.files.uploadedfile import SimpleUploadedFile
    from PIL import Image

    from content.models import MediaAsset, StaffEntry

    manager = make_user(Role.SITE_MANAGER)
    out = io.BytesIO()
    Image.new("RGB", (300, 300), (10, 20, 30)).save(out, "PNG")
    asset = MediaAsset.objects.create(
        file=SimpleUploadedFile("dean.png", out.getvalue(), "image/png"),
        alt_ar="العميد",
        uploaded_by=manager,
    )
    entry = StaffEntry.objects.create(name_ar="أ.د. عمر", photo=asset)
    refused = api(manager).delete(f"/api/v1/content/media/{asset.public_id}")
    assert refused.status_code == 409 and refused.data["code"] == "in_use"
    entry.photo = None
    entry.save(update_fields=["photo"])
    assert api(manager).delete(f"/api/v1/content/media/{asset.public_id}").status_code == 204


def test_the_portal_shows_a_small_copy_of_the_logo(api, site, make_user):
    """Review 2026-11-10, R92: the portal's pages show the logo at 64 px at most; the original
    upload weighed 41 KB on the sign-in page. `mark.webp` is it at 128 px, transparent."""
    import io

    from django.core.cache import cache
    from PIL import Image

    cache.clear()
    response = api().get("/api/public/portal-icon/mark.webp")
    assert response.status_code == 302 and response["Location"] == "/favicon.svg"
    assert api().get("/api/public/portal-icon/mark.png").status_code == 404
    assert api().get("/api/public/portal-icon/192.webp").status_code == 404
    owner = make_user(Role.SITE_MANAGER)
    buffer = io.BytesIO()
    Image.effect_noise((1600, 800), 90).convert("RGB").save(buffer, "JPEG", quality=95)
    uploaded = api(owner).post(
        "/api/v1/content/media",
        {"file": SimpleUploadedFile("logo.jpg", buffer.getvalue(), "image/jpeg")},
        format="multipart",
    )
    assert uploaded.status_code == 201, uploaded.data
    api(owner).patch(
        "/api/v1/content/site-settings", {"logo": uploaded.data["public_id"]}, format="json"
    )
    response = api().get("/api/public/portal-icon/mark.webp")
    assert response.status_code == 200 and response["Content-Type"] == "image/webp"
    image = Image.open(io.BytesIO(response.content))
    assert image.format == "WEBP" and image.size == (128, 128) and image.mode == "RGBA"
    assert len(response.content) < len(buffer.getvalue()) // 10


def test_a_deleted_teachers_announcement_stays(api, classroom, users):
    """Owner, 2026-12-02: an account is deleted whatever it did; what it made stays, its author
    shown as «حساب محذوف»."""
    body = {
        "scope": "offering",
        "scope_id": classroom.offering.pk,
        "audience": "students",
        "title": "تأجيل المحاضرة",
        "body": "<p>غدًا</p>",
    }
    created = api(classroom.teacher).post(A, body, format="json")
    api(classroom.teacher).post(f"{A}/{created.data['public_id']}/publish")
    admin = users[Role.SYSTEM_ADMIN]
    gone = api(admin).delete(f"/api/v1/users/{classroom.teacher.public_id}")
    assert gone.status_code == 204, gone.data
    listed = api(classroom.student).get(A).data["results"]
    assert [a["title"] for a in listed] == ["تأجيل المحاضرة"]
    assert listed[0]["author"] == "حساب محذوف"


def test_the_logo_is_cut_out_of_its_paper():
    """Owner, 2026-12-02 («أصلح تصميم اللوقو»): a round emblem on a white rectangle, with a faint
    watermark under it, becomes the emblem alone — no white box on the warm or dark modes."""
    from PIL import Image, ImageDraw

    from content.portal_icons import cut_out

    paper = Image.new("RGB", (400, 460), "white")
    draw = ImageDraw.Draw(paper)
    draw.ellipse((50, 40, 350, 340), outline=(31, 58, 120), width=12)  # the emblem's ring
    draw.rectangle((150, 150, 250, 250), fill=(31, 58, 120))
    draw.rectangle((160, 400, 240, 420), fill=(230, 230, 230))  # a faint watermark below
    logo = cut_out(paper)
    assert abs(logo.width - 300) <= 12 and abs(logo.height - 300) <= 12  # trimmed to the ring
    alpha = logo.getchannel("A")
    assert alpha.getpixel((0, 0)) == 0 and alpha.getpixel((logo.width - 1, logo.height - 1)) == 0
    assert alpha.getpixel((logo.width // 2, logo.height // 2)) == 255  # the paper inside stays

    square = Image.new("RGB", (300, 200), "white")
    ImageDraw.Draw(square).rectangle((20, 20, 280, 180), fill=(31, 58, 120))
    tile = cut_out(square)  # not round: a rounded rectangle, its corners filled
    assert tile.getchannel("A").getpixel((tile.width // 2, 2)) == 255

    transparent = Image.new("RGBA", (200, 200), (0, 0, 0, 0))
    ImageDraw.Draw(transparent).rectangle((50, 60, 150, 140), fill=(31, 58, 120, 255))
    assert cut_out(transparent).size == (101, 81)  # its own transparency: only trimmed
