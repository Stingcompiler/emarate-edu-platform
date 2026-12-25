"""CORS for the public site (docs/02 §6), without a third-party package.

Only anonymous ``/api/public/*`` endpoints answer cross-origin requests, and
only for origins listed in ``PUBLIC_SITE_ORIGINS`` (the Astro site). No
credentials are allowed: those endpoints use no cookies or sessions.
"""

import re

from django.conf import settings
from django.http import HttpResponse
from django.utils.cache import patch_vary_headers

PREFIX = "/api/public/"


class PublicCorsMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        origin = request.headers.get("Origin")
        allowed = (
            origin is not None
            and request.path.startswith(PREFIX)
            and origin in getattr(settings, "PUBLIC_SITE_ORIGINS", [])
        )
        preflight = (
            request.method == "OPTIONS" and "Access-Control-Request-Method" in request.headers
        )
        response = HttpResponse(status=204) if allowed and preflight else self.get_response(request)
        if request.path.startswith(PREFIX):
            patch_vary_headers(response, ["Origin"])
        if allowed:
            response["Access-Control-Allow-Origin"] = origin
            response["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
            response["Access-Control-Allow-Headers"] = "Content-Type"
            response["Access-Control-Max-Age"] = "86400"
        return response


class PermissionsPolicyMiddleware:
    """Deny browser features the platform never uses (docs/05 §9 "Headers")."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        policy = getattr(settings, "PERMISSIONS_POLICY", "")
        if policy:
            response.headers.setdefault("Permissions-Policy", policy)
        return response


class NulByteMiddleware:
    """Refuse a NUL byte in the path or query with a 400 (docs/05 §7 problem+json).

    PostgreSQL text cannot hold NUL, so a value carrying one reached a query as a 500 (found
    by the contract tests on /api/public/redirects); no real link ever contains it.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        query = request.META.get("QUERY_STRING", "")
        if "\x00" in request.path_info or "%00" in query.lower() or "\x00" in query:
            from django.http import JsonResponse
            from django.utils.translation import gettext

            from core.exceptions import PROBLEM_CONTENT_TYPE, problem

            return JsonResponse(
                problem(
                    400,
                    detail=gettext("The address contains an invalid character."),
                    code="invalid_character",
                ),
                status=400,
                content_type=PROBLEM_CONTENT_TYPE,
                json_dumps_params={"ensure_ascii": False},
            )
        return self.get_response(request)


class BodyLimitMiddleware:
    """Refuse a body larger than anything the platform takes, before it is read: the file rules
    look at a size only once the whole file has arrived on the disk. A lecture video alone may
    be long, and only its own address takes one."""

    MB = 1024 * 1024
    # The largest file of the signed-in pages is a lecture's (100 MB); visitors send 10 MB.
    SIGNED_IN = 110 * MB
    VISITORS = 12 * MB
    VISITOR_PATHS = ("/api/public/", "/api/visitor/", "/api/v1/auth/")
    VIDEO = re.compile(r"^/api/v1/videos/[0-9a-f-]+/upload$")

    def __init__(self, get_response):
        self.get_response = get_response

    def _limit(self, path: str) -> int:
        if path.startswith(self.VISITOR_PATHS):
            return self.VISITORS
        if self.VIDEO.match(path):
            return (settings.VIDEO_MAX_MB + 1) * self.MB
        return self.SIGNED_IN

    def __call__(self, request):
        try:
            size = int(request.META.get("CONTENT_LENGTH") or 0)
        except ValueError:
            size = 0
        if size > self._limit(request.path):
            from django.http import JsonResponse
            from django.utils.translation import gettext

            from core.exceptions import PROBLEM_CONTENT_TYPE, problem

            return JsonResponse(
                problem(413, detail=gettext("The file is too large."), code="too_large"),
                status=413,
                content_type=PROBLEM_CONTENT_TYPE,
                json_dumps_params={"ensure_ascii": False},
            )
        return self.get_response(request)


class AtomicWritesMiddleware:
    """A write request runs in one transaction (review 2026-10-04 C5): when anything raises
    after a business change, the change and its audit entry go away together instead of
    leaving a change nobody can trace.

    Only a server error (an unhandled exception, answered 5xx) rolls back. Answers DRF
    already turned into 4xx stay committed on purpose: a wrong one-time code must still
    count against its attempts.
    Tasks are queued with ``transaction.on_commit`` and so run after the commit.
    """

    SAFE = frozenset({"GET", "HEAD", "OPTIONS", "TRACE"})

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.method in self.SAFE:
            return self.get_response(request)
        from django.db import transaction

        with transaction.atomic():
            response = self.get_response(request)
            # Django has already turned an exception into a 500 by now.
            if response.status_code >= 500:
                transaction.set_rollback(True)
            return response


class MaintenanceMiddleware:
    """While a backup is being restored (core.maintenance) the API answers 503 «maintenance»
    to everyone: every table is being replaced under the requests' feet. The health check and
    the question «is it over?» stay open — the first so that monitoring does not take a
    planned pause for a failure, the second for the portal's waiting screen."""

    OPEN = frozenset({"/api/public/health", "/api/public/health/all", "/api/public/maintenance"})
    CLOSED = ("/api/", "/admin")
    SAFE = frozenset({"GET", "HEAD", "OPTIONS"})

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        from core import maintenance

        # A request that may write is counted while it runs: the restore waits for those
        # already inside before it copies the present (core.maintenance.drain).
        counted = request.method not in self.SAFE and request.path.startswith(self.CLOSED)
        if counted:
            maintenance.writing()
        try:
            closed = maintenance.check()
            if closed and request.path not in self.OPEN and request.path.startswith(self.CLOSED):
                return self._closed()
            return self.get_response(request)
        finally:
            if counted:
                maintenance.written()

    @staticmethod
    def _closed():
        from django.http import JsonResponse
        from django.utils.translation import gettext

        from core.exceptions import PROBLEM_CONTENT_TYPE, problem

        return JsonResponse(
            problem(
                503,
                detail=gettext(
                    "The platform is being restored from a backup. Try again in a few minutes."
                ),
                code="maintenance",
            ),
            status=503,
            content_type=PROBLEM_CONTENT_TYPE,
            headers={"Retry-After": "60", "Cache-Control": "no-store"},
        )
