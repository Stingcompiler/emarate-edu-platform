from celery import shared_task


@shared_task(bind=True, max_retries=5)
def trigger_site_rebuild(self) -> bool:
    """A hook that does not answer is asked again after 1, 2, 4, 8 and 16 minutes: what was
    published stayed off the site until the next save or the six-hourly build."""
    from django.conf import settings

    from .services import call_rebuild_hook

    if call_rebuild_hook():
        return True
    if not settings.SITE_REBUILD_HOOK_URL.startswith("https://"):
        return False  # not set up: nothing to try again
    if self.request.retries >= self.max_retries or settings.CELERY_TASK_ALWAYS_EAGER:
        return False
    raise self.retry(countdown=60 * 2**self.request.retries)


@shared_task
def rebuild_when_due() -> bool:
    """Items scheduled for later (publish_at) or expiring (announcements' expires_at), and
    admission on the day it opens or closes, change
    what the site shows when their time comes, not when they are saved: rebuild then (review
    2026-11-01; they waited for the six-hourly build). Runs every ten minutes."""
    from datetime import timedelta

    from django.core.cache import cache
    from django.db.models import Q
    from django.utils import timezone

    from admissions.models import AdmissionCycle, ProgramIntake

    from .models import Announcement, News, Page, Status
    from .services import request_site_rebuild

    now = timezone.now()
    since = cache.get("site-due-checked") or now - timedelta(minutes=10)
    cache.set("site-due-checked", now, timeout=None)
    window = Q(publish_at__gt=since, publish_at__lte=now)
    turns = Q(opens_at__gt=since, opens_at__lte=now) | Q(closes_at__gt=since, closes_at__lte=now)
    due = (
        Page.objects.filter(window, status=Status.PUBLISHED).exists()
        or News.objects.filter(window, status=Status.PUBLISHED).exists()
        or Announcement.objects.filter(
            (window | Q(expires_at__gt=since, expires_at__lte=now)),
            status=Status.PUBLISHED,
            audience=Announcement.Audience.PUBLIC,
        ).exists()
        or AdmissionCycle.objects.filter(turns, is_active=True).exists()
        or ProgramIntake.objects.filter(turns, is_open=True, cycle__is_active=True).exists()
    )
    if due:
        request_site_rebuild()
    return due
