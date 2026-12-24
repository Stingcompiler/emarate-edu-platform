"""The project's request throttles.

Every throttle the API uses comes from here (settings ``DEFAULT_THROTTLE_CLASSES`` too), so
that one rule decides what happens when the cache that keeps their counts is unreachable
(Redis in production). Owner's decision L2-001 (review 2026-12-16): fail open for reads
only, keep authentication closed —

* a read (GET/HEAD/OPTIONS) is served without a limit, and the outage is logged once a
  minute rather than on every request (``/api/public/health`` reports ``cache: error``);
* sign-in, codes, the contact form and its look-ups (``CLOSED_SCOPES``), and every request
  that may write, answer 503 «busy» (``core.errors.ServiceBusy``) instead of a 500.

Only errors raised by the cache are caught this way: anything else the throttle meets
(a body that isn't JSON, say) is reported as before.
"""

import hmac
import logging
import time

from django.conf import settings
from rest_framework import throttling

from .errors import ServiceBusy

logger = logging.getLogger(__name__)

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
# Limits that keep guessing and flooding out: without their counts they let nothing through.
CLOSED_SCOPES = frozenset({"login", "password_check", "otp", "otp_ip", "contact", "contact_status"})
WARN_EVERY = 60  # seconds between two log lines about the same outage, per process

_last_warning: dict[str, float] = {}


class _CacheDown(Exception):
    pass


class _GuardedCache:
    """The throttle's cache, with any error it raises turned into ``_CacheDown``."""

    def __init__(self, cache):
        self._cache = cache

    def __getattr__(self, name):
        method = getattr(self._cache, name)

        def call(*args, **kwargs):
            try:
                return method(*args, **kwargs)
            except Exception as exc:  # any backend error means the cache is unusable
                raise _CacheDown from exc

        return call


def _time_to_warn(kind: str) -> bool:
    """One log line a minute per kind and process, not one per request of an outage."""
    now = time.monotonic()
    if now - _last_warning.get(kind, -WARN_EVERY) < WARN_EVERY:
        return False
    _last_warning[kind] = now
    return True


class CacheDownMixin:
    """For ``SimpleRateThrottle`` subclasses: what to do when the cache is unreachable."""

    def allow_request(self, request, view):
        self.cache = _GuardedCache(type(self).cache)  # per request: throttles are per request
        try:
            return super().allow_request(request, view)
        except _CacheDown as exc:
            reason = exc.__cause__
            if request.method in SAFE_METHODS and self.scope not in CLOSED_SCOPES:
                if _time_to_warn("open"):
                    logger.warning(
                        "Throttle cache unavailable (%r): reads are served without a limit.",
                        reason,
                    )
                return True
            if _time_to_warn("closed"):
                logger.warning(
                    "Throttle cache unavailable (%r): sign-in and writes answer 503.", reason
                )
            raise ServiceBusy from exc


class SimpleRateThrottle(CacheDownMixin, throttling.SimpleRateThrottle):
    pass


class AnonRateThrottle(CacheDownMixin, throttling.AnonRateThrottle):
    pass


class UserRateThrottle(CacheDownMixin, throttling.UserRateThrottle):
    pass


class PublicReadThrottle(AnonRateThrottle):
    """Per-IP limit for read-only public content, higher than the default anon rate.

    The static-site build (apps/landing) fetches every page in a burst; it sends
    ``X-Site-Build: <SITE_BUILD_TOKEN>`` and is not throttled. Lookups that could
    be used to enumerate (application or inquiry status) keep the default rate.
    """

    scope = "public_read"

    def allow_request(self, request, view):
        token = getattr(settings, "SITE_BUILD_TOKEN", "")
        sent = request.headers.get("X-Site-Build", "")
        if token and sent and hmac.compare_digest(token, sent):
            return True
        return super().allow_request(request, view)
