"""L2-001 (review 2026-12-16): the request throttles when the cache (Redis) is unreachable.

Owner's decision: fail open for reads only, keep authentication closed. A GET is served
without a limit; sign-in, codes, the contact form and every request that writes answer a
clean 503 «busy», never a 500.
"""

import logging

import pytest
from django.urls import URLPattern, URLResolver, get_resolver
from rest_framework.settings import api_settings
from rest_framework.test import APIClient
from rest_framework.throttling import BaseThrottle, SimpleRateThrottle

from accounts.rbac import Role
from conftest import PASSWORD
from core import throttles

pytestmark = pytest.mark.django_db


class _DownCache:
    """What the Redis backend does when the server is gone: every call raises."""

    def _down(self, *args, **kwargs):
        raise ConnectionError("Error 111 connecting to redis:6379. Connection refused.")

    get = set = add = incr = delete = get_many = _down


@pytest.fixture
def cache_down(monkeypatch):
    monkeypatch.setattr(SimpleRateThrottle, "cache", _DownCache())
    monkeypatch.setattr(throttles, "_last_warning", {}, raising=False)


def _busy(response):
    assert response.status_code == 503, response.content
    assert response["Content-Type"] == "application/problem+json"
    body = response.json()
    assert body["code"] == "service_busy"
    assert body["status"] == 503
    assert response["Retry-After"]
    return body


def test_public_reads_are_served_when_the_cache_is_down(cache_down):
    client = APIClient()
    assert client.get("/api/public/stats").status_code == 200  # PublicReadThrottle
    assert client.head("/api/public/stats").status_code == 200
    assert client.options("/api/public/stats").status_code == 200


def test_signed_in_reads_are_served_when_the_cache_is_down(cache_down, make_user):
    client = APIClient()
    client.force_authenticate(make_user(Role.STUDENT, email="s@ecst.test"))
    assert client.get("/api/v1/me").status_code == 200  # UserRateThrottle


def test_health_reports_the_cache_instead_of_failing(cache_down, monkeypatch):
    """Monitoring sees «cache: error» (503 degraded), not a crash of the health check."""
    import core.views

    monkeypatch.setattr(core.views, "cache", _DownCache())
    response = APIClient().get("/api/public/health")
    assert response.status_code == 503
    assert response.json()["cache"] == "error"


def test_sign_in_is_closed_when_the_cache_is_down(cache_down, make_user):
    make_user(Role.STUDENT, email="s@ecst.test")
    response = APIClient().post(
        "/api/v1/auth/login", {"identifier": "s@ecst.test", "password": PASSWORD}
    )
    body = _busy(response)
    assert body["detail"] == "الخدمة مشغولة؛ حاول مرة أخرى بعد قليل."
    english = APIClient().post(
        "/api/v1/auth/login",
        {"identifier": "s@ecst.test", "password": PASSWORD},
        HTTP_ACCEPT_LANGUAGE="en",
    )
    assert _busy(english)["detail"] == "The service is busy; try again in a moment."


def test_codes_and_the_contact_form_are_closed_when_the_cache_is_down(cache_down):
    client = APIClient()
    _busy(client.post("/api/public/password/forgot", {"email": "a@ecst.test"}))
    _busy(client.post("/api/public/visitor/otp", {"email": "a@ecst.test"}))
    body = {"name": "زائر", "phone": "+249912345678", "type": "general", "message": "سؤال"}
    _busy(client.post("/api/public/inquiries", body))
    # Looking up an inquiry by its reference is a read, but one that could enumerate
    # references: it keeps its limit, so it is closed too.
    _busy(client.get("/api/public/inquiries/INQ-26-000000"))


def test_a_signed_in_write_is_closed_when_the_cache_is_down(cache_down, make_user):
    client = APIClient()
    client.force_authenticate(make_user(Role.STUDENT, email="s@ecst.test"))
    _busy(client.post("/api/v1/auth/logout"))


def test_the_outage_is_logged_once_not_per_request(cache_down, caplog):
    client = APIClient()
    with caplog.at_level(logging.WARNING, logger="core.throttles"):
        for _ in range(5):
            assert client.get("/api/public/stats").status_code == 200
    warnings = [r for r in caplog.records if r.name == "core.throttles"]
    assert len(warnings) == 1
    assert "cache" in warnings[0].getMessage().lower()


def test_normal_throttling_still_works_when_the_cache_is_fine(monkeypatch, make_user):
    from django.core.cache import cache

    monkeypatch.setattr(throttles.UserRateThrottle, "rate", "2/minute", raising=False)
    cache.clear()
    try:
        client = APIClient()
        client.force_authenticate(make_user(Role.STUDENT, email="t@ecst.test"))
        codes = [client.get("/api/v1/me").status_code for _ in range(3)]
        assert codes == [200, 200, 429]
    finally:
        cache.clear()


def _views(resolver=None):
    for entry in (resolver or get_resolver()).url_patterns:
        if isinstance(entry, URLResolver):
            yield from _views(entry)
        elif isinstance(entry, URLPattern):
            view = getattr(entry.callback, "cls", None) or getattr(
                entry.callback, "view_class", None
            )
            if view is not None:
                yield entry, view


def test_every_throttle_in_use_knows_what_to_do_when_the_cache_is_down():
    """A throttle written later without the mixin would bring back the 500s."""
    assert api_settings.DEFAULT_THROTTLE_CLASSES
    used = set(api_settings.DEFAULT_THROTTLE_CLASSES)
    for _, view in _views():
        used.update(getattr(view, "throttle_classes", ()))
    for cls in used:
        assert issubclass(cls, BaseThrottle)
        if issubclass(cls, SimpleRateThrottle):
            assert issubclass(cls, throttles.CacheDownMixin), cls
