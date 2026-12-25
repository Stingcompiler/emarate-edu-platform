"""Is the worker alive? It sends the mail and the reminders and makes the daily copy, and the
site looks healthy without it (review 2026-12-24, P8). Beat has it leave a mark every minute;
no mark for ten minutes means it, or its scheduler, is stopped."""

from __future__ import annotations

from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.utils import timezone

STOPPED_AFTER = timedelta(minutes=10)
MARK = "worker-last-seen"
# When the mark was first missed: Redis keeps nothing over a restart, so its absence alone says
# nothing, and its absence for ten minutes says the same as an old one.
MISSED = "worker-missed-since"


def mark() -> None:
    cache.set(MARK, timezone.now(), timeout=None)
    cache.delete(MISSED)


def status() -> dict:
    """``ok``, and ``last_seen`` when it is known."""
    if settings.CELERY_TASK_ALWAYS_EAGER:  # development: tasks run inline, there is no worker
        return {"ok": True, "last_seen": None}
    now = timezone.now()
    seen = cache.get(MARK)
    since = seen or cache.get_or_set(MISSED, now, timeout=None)
    return {"ok": now - since < STOPPED_AFTER, "last_seen": seen}
