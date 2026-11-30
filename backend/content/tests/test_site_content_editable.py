"""Every word of the public site from the control panel (owner, 2026-11-30: «تأكد من محتوى
الصفحة الأمامية يتم تغيير قيمها من لوحة تحكم النظام، جميع المحتوى، بما فيها الرسوم ودليل ولي
الأمر»): the home page's headline, the search description, the social links, and the parents'
guide and admissions questions as official pages."""

import pytest

from accounts.rbac import Role
from content.models import Page, SiteSettings
from content.official import BY_SLUG, ensure_drafts

pytestmark = pytest.mark.django_db
URL = "/api/v1/content/site-settings"


@pytest.fixture
def site(make_user):
    return make_user(Role.SITE_MANAGER)


def test_the_headline_search_description_and_social_links_are_saved_and_public(api, site):
    body = {
        "hero_title_ar": "مستقبلك يبدأ هنا،\nقدّم اليوم.",
        "hero_title_en": "Your future starts here.",
        "seo": {"description": "  كلية   الإمارات — برامج معتمدة  ", "keywords": ["x"]},
        "social": {"facebook": "https://facebook.com/ecst", "x": "", "other": "https://a.test"},
    }
    saved = api(site).patch(URL, body, format="json")
    assert saved.status_code == 200, saved.data
    shown = api().get("/api/public/site").data
    assert shown["hero_title_ar"] == "مستقبلك يبدأ هنا،\nقدّم اليوم."
    assert shown["seo"] == {"description": "كلية الإمارات — برامج معتمدة"}
    assert shown["social"] == {"facebook": "https://facebook.com/ecst"}  # known networks only


@pytest.mark.parametrize(
    "social",
    [{"facebook": "javascript:alert(1)"}, {"instagram": "http://insta.test"}, ["https://x.test"]],
)
def test_a_social_link_is_https_or_refused(api, site, social):
    assert api(site).patch(URL, {"social": social}, format="json").status_code == 400
    assert SiteSettings.load().social == {}


def test_a_long_search_description_is_refused(api, site):
    reply = api(site).patch(URL, {"seo": {"description": "س" * 301}}, format="json")
    assert reply.status_code == 400


def test_the_parents_guide_and_the_admissions_questions_are_official_pages():
    assert {"parents", "admissions/faq"} <= set(BY_SLUG)
    ensure_drafts()
    drafts = Page.objects.filter(slug__in=["parents", "admissions/faq"])
    assert sorted(p.slug for p in drafts) == ["admissions/faq", "parents"]
    assert all(p.status == "draft" for p in drafts)  # the site shows them once published
