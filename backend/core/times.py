"""Moments in the texts people receive (an email is read anywhere)."""

from django.utils import timezone

ZONE_LABEL = "بتوقيت الخرطوم"


def moment(at) -> str:
    """«2026-10-05 23:59 بتوقيت الخرطوم»: the college's clock (TIME_ZONE), named, so a student
    abroad does not read it as their own hour (review 2026-12-24, P3)."""
    return f"{timezone.localtime(at):%Y-%m-%d %H:%M} {ZONE_LABEL}"
