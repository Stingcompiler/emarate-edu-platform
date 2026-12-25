"""Tell the people who run the platform that something failed (review 2026-10-04 A9).

Called by systemd when the backup or the site build fails (OnFailure) and by the health
check (scripts/ops/healthcheck.sh). It sends an email straight away — not through the
worker, which may be the thing that is down — to every active system admin and to
OPS_ALERT_EMAIL when set, and leaves an in-app notification. One alert per unit per hour.
"""

from __future__ import annotations

import logging
import socket
import tempfile
import time
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError
from django.utils import timezone

from notifications.mail import send_mail

logger = logging.getLogger(__name__)

QUIET_SECONDS = 3600

# What each unit does, in words an administrator reads (the unit names stay in the e-mail).
UNIT_LABELS = {
    "ecst-backup": "النسخ الاحتياطي اليومي",
    "ecst-restore": "استعادة نسخة احتياطية",
    "ecst-site-build": "بناء الموقع العام",
    "ecst-autodeploy": "النشر التلقائي",
    "ecst-disk-watch": "مساحة القرص على الخادم (قاربت الامتلاء)",
    "ecst-docker-cache-prune": "تنظيف ذاكرة Docker الأسبوعي",
    "ecst-health": "فحص صحة المنصة",
}


def unit_label(unit: str) -> str:
    name = unit.removesuffix(".service")
    return UNIT_LABELS.get(name, f"«{unit}»")


def detail_ar(detail: str) -> str:
    """The one line the caller saw, in Arabic where it is a known phrase (systemd's own)."""
    if detail.startswith("systemd reported"):
        return "أبلغ النظام أن العملية فشلت."
    return detail


class Command(BaseCommand):
    help = "Email the system admins (and OPS_ALERT_EMAIL) that a service failed."

    def add_arguments(self, parser):
        parser.add_argument("--unit", required=True, help="The systemd unit or check that failed.")
        parser.add_argument("--detail", default="", help="One line on what was seen.")

    def handle(self, *args, unit: str, detail: str, **options):
        stamp = Path(tempfile.gettempdir()) / f"ecst-alert-{unit.replace('/', '_')}"
        if stamp.exists() and time.time() - stamp.stat().st_mtime < QUIET_SECONDS:
            self.stdout.write(f"alert for {unit} already sent within the hour")
            return
        from accounts.models import User
        from accounts.rbac import Role
        from notifications.models import Category
        from notifications.services import notify

        try:
            admins = list(
                User.objects.filter(
                    is_active=True,
                    role_assignments__role__in=[Role.SYSTEM_ADMIN, Role.SYSTEM_SUPERVISOR],
                ).distinct()
            )
        except DatabaseError:  # the database is what stopped: OPS_ALERT_EMAIL still hears
            logger.exception("could not read who the system admins are")
            admins = []
        # A set: the address kept in the settings may be an admin's own.
        recipients = sorted({*(u.email for u in admins), settings.OPS_ALERT_EMAIL} - {""})
        if not recipients:
            raise CommandError("nobody to tell: no system admin was read, OPS_ALERT_EMAIL is empty")
        when = timezone.localtime().strftime("%Y-%m-%d %H:%M")
        host = socket.gethostname()
        label = unit_label(unit)
        title = f"تنبيه تشغيل: تعثّر {label}"
        body = f"{label} لم يكتمل على الخادم في {when}. {detail_ar(detail)}".strip()
        if unit == "ecst-health" and detail:
            title = "تنبيه تشغيل: خلل في المنصة"
            body = f"{detail_ar(detail)} رُصد في {when}."
        # The unit's own name goes to the e-mail only, for whoever has to look at the server.
        email_body = (
            f"{body}\n\nالخادم: {host}\nالوحدة: {unit}\nالتفاصيل في دليل التشغيل (القسم 9)."
        )
        # In the portal first: a mail provider that refuses must not hide the alert.
        if admins:
            try:
                notify(admins, category=Category.OPS, title=title, body=body, channels=["inapp"])
                stamp.touch()
            except Exception:  # Redis is what stopped: the e-mail still goes
                logger.exception("the alert did not reach the portal")
        sent = send_mail(title, email_body, None, recipients, fail_silently=False)
        stamp.touch()
        self.stdout.write(f"alert for {unit}: {sent} email(s) to {len(recipients)} recipient(s)")
