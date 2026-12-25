import logging

from django.conf import settings
from django.core.cache import cache
from django.db import DatabaseError, connection
from django.http import HttpRequest, JsonResponse
from django.utils import timezone
from django.utils.translation import gettext
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response

from .exceptions import PROBLEM_CONTENT_TYPE, problem
from .throttles import AnonRateThrottle

logger = logging.getLogger(__name__)

_HealthSerializer = inline_serializer(
    name="Health",
    fields={
        "status": serializers.ChoiceField(choices=["ok", "degraded"]),
        "database": serializers.ChoiceField(choices=["ok", "error"]),
        "cache": serializers.ChoiceField(choices=["ok", "error"]),
        "version": serializers.CharField(),
        "server_time": serializers.DateTimeField(),
    },
)


_HealthAllSerializer = inline_serializer(
    name="HealthAll",
    fields={
        "status": serializers.ChoiceField(choices=["ok", "degraded"]),
        "database": serializers.ChoiceField(choices=["ok", "error"]),
        "cache": serializers.ChoiceField(choices=["ok", "error"]),
        "worker": serializers.ChoiceField(choices=["ok", "error"]),
    },
)


def _database_ok() -> bool:
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            return cursor.fetchone() == (1,)
    except DatabaseError:
        logger.exception("Health check: database unavailable")
        return False


def _cache_ok() -> bool:
    try:
        cache.set("health:ping", "pong", timeout=5)
        return cache.get("health:ping") == "pong"
    except Exception:  # any backend error means the cache is unusable
        logger.exception("Health check: cache unavailable")
        return False


@extend_schema(
    operation_id="health",
    summary="Service health",
    description="Checks the database and cache. Returns 503 when either is unavailable.",
    responses={200: _HealthSerializer, 503: _HealthSerializer},
    tags=["system"],
)
@api_view(["GET"])
@permission_classes([AllowAny])
@throttle_classes([AnonRateThrottle])
def health(request: Request) -> Response:
    database, cache_ = _database_ok(), _cache_ok()
    healthy = database and cache_
    return Response(
        {
            "status": "ok" if healthy else "degraded",
            "database": "ok" if database else "error",
            "cache": "ok" if cache_ else "error",
            "version": settings.APP_VERSION,
            "server_time": timezone.now(),
        },
        status=200 if healthy else 503,
        headers={"Cache-Control": "no-store"},
    )


@extend_schema(
    operation_id="health_all",
    summary="Service health, the background worker included",
    description="For monitoring. Apart from ``health``, which decides whether the API may take "
    "requests: a stopped worker must not take the API out too.",
    responses={200: _HealthAllSerializer, 503: _HealthAllSerializer},
    tags=["system"],
)
@api_view(["GET"])
@permission_classes([AllowAny])
@throttle_classes([AnonRateThrottle])
def health_all(request: Request) -> Response:
    from . import worker

    cache_ = _cache_ok()
    parts = {
        "database": _database_ok(),
        "cache": cache_,
        # Its mark is in the cache: with that down, nothing is known of the worker.
        "worker": worker.status()["ok"] if cache_ else True,
    }
    healthy = all(parts.values())
    return Response(
        {"status": "ok" if healthy else "degraded"}
        | {name: "ok" if fine else "error" for name, fine in parts.items()},
        status=200 if healthy else 503,
        headers={"Cache-Control": "no-store"},
    )


class _MaintenanceSerializer(serializers.Serializer):
    maintenance = serializers.BooleanField()


@extend_schema(
    operation_id="maintenance",
    summary="Is the platform closed for a restore?",
    responses=_MaintenanceSerializer,
    tags=["system"],
)
@api_view(["GET"])
@permission_classes([AllowAny])
@throttle_classes([AnonRateThrottle])
def maintenance(request: Request) -> Response:
    """The portal's waiting screen asks this while a backup is restored; it says nothing else."""
    from core import maintenance as switch

    return Response(
        {"maintenance": switch.state() is not None}, headers={"Cache-Control": "no-store"}
    )


def not_found(request: HttpRequest, exception: Exception | None = None) -> JsonResponse:
    return JsonResponse(
        problem(404, detail=gettext("No endpoint matches this path."), code="not_found"),
        status=404,
        content_type=PROBLEM_CONTENT_TYPE,
    )


def server_error(request: HttpRequest) -> JsonResponse:
    return JsonResponse(
        problem(500, detail=gettext("An unexpected error occurred."), code="server_error"),
        status=500,
        content_type=PROBLEM_CONTENT_TYPE,
    )
