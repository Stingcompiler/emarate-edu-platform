"""Every email the platform sends: the plain text as written, plus an HTML version in the
college's email design (owner, 2026-10-24: «still the old template»).

Senders keep writing plain Arabic text (subject + body); this module reads that text and lays
it out: a 6-digit code gets its own panel, the first link becomes the button, a reason
(«السبب: …») a marked note, and «إن لم تكن أنت…» a separate line of caution. The text part stays
exactly what the sender wrote, so a client that shows no HTML loses nothing.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string

BRAND = "كلية الإمارات"
COLLEGE = "كلية الإمارات للعلوم والتكنولوجيا"
CODE = re.compile(r"(?<!\d)(\d{6})(?!\d)")
# Only http(s) links become buttons; anything else stays as plain (escaped) text.
URL = re.compile(r"https?://[^\s<>\"«»]+")
SIGNATURE = re.compile(r"^—\s*بوابة كلية الإمارات$")
# The end of a subject that only names the sender: the header already does.
SENDER = {BRAND, "بوابة كلية الإمارات"}
REASON = re.compile(r"^السبب:\s*(\S.*)$")
VALIDITY = re.compile(r"^(صالح لمدة [^.]+)\.\s*(.*)$")
CAUTION = re.compile(r"^إن لم (?:تكن أنت|تطلب)\b")


@dataclass
class Block:
    lines: list[str]
    reason: bool = False


@dataclass
class Layout:
    headline: str
    reference: str = ""  # what follows the dash in the subject: a number, a name
    code: str = ""
    intro: str = ""
    validity: str = ""
    blocks: list[Block] = field(default_factory=list)
    caution: list[str] = field(default_factory=list)
    action_label: str = ""
    action_url: str = ""
    preheader: str = ""


def _action_label(url: str) -> str:
    if "/activate/" in url:
        return "اختيار كلمة المرور"
    if url.rstrip("/").endswith("/login"):
        return "الدخول إلى البوابة"
    if url.rstrip("/").endswith("/register"):
        return "صفحة إنشاء الحساب"
    if "/notifications" in url:
        return "فتح الإشعارات"
    if url.startswith(settings.PORTAL_BASE_URL.rstrip("/")):
        return "عرض في البوابة"
    return "فتح الرابط"


def layout(subject: str, body: str) -> Layout:
    """Read a plain-text email into the parts the HTML design shows."""
    head, _, tail = subject.partition(" — ")
    tail = tail.strip()
    view = Layout(headline=head.strip(), reference="" if tail in SENDER else tail)
    for chunk in re.split(r"\n\s*\n", body.strip()):
        lines: list[str] = []
        blocks: list[Block] = []
        for raw in chunk.splitlines():
            line = raw.strip()
            if not line or SIGNATURE.match(line):
                continue
            found = CODE.search(line)
            if not view.code and found and "رمز" in line:
                view.code = found.group(1)
                view.intro = CODE.sub("", line).strip().rstrip(":").strip()
                continue
            valid = VALIDITY.match(line) if view.code and not view.validity else None
            if valid:
                view.validity, line = valid.groups()
                if not line:
                    continue
            reason = REASON.match(line)
            if reason:
                if lines:
                    blocks.append(Block(lines))
                blocks.append(Block([reason.group(1)], reason=True))
                lines = []
                continue
            link = URL.search(line)
            if not view.action_url and link:
                view.action_url = link.group(0).rstrip(".,؛،)")
                view.action_label = _action_label(view.action_url)
                line = line.replace(link.group(0), "").strip().rstrip(":").strip()
                if not line:
                    # «… من الرابط:» then the link: the button follows, the colon goes.
                    if lines and lines[-1].endswith(":"):
                        lines[-1] = lines[-1].rstrip(":").strip()
                    continue
            lines.append(line)
        if lines:
            blocks.append(Block(lines))
        view.blocks += blocks
    first = view.intro or (" ".join(view.blocks[0].lines) if view.blocks else "")
    view.preheader = first[:120]
    if view.intro.startswith(view.headline):
        # «رمز التحقق» over «رمز التحقق لتسجيل حسابك» would say it twice.
        view.headline, view.intro = view.intro, ""
    last = view.blocks[-1] if view.blocks else None
    # A caution stands apart, unless it is all the email says or what the button is for.
    apart = view.code or (len(view.blocks) > 1 and not view.action_url)
    if last and apart and not last.reason and CAUTION.match(last.lines[0]):
        view.caution = view.blocks.pop().lines
    return view


def _site_url() -> str:
    origins = getattr(settings, "PUBLIC_SITE_ORIGINS", None) or []
    return origins[0].rstrip("/") if origins else ""


def render_html(subject: str, body: str) -> str:
    site = _site_url()
    return render_to_string(
        "emails/message.html",
        {
            "subject": subject,
            "view": layout(subject, body),
            "brand": BRAND,
            "college": COLLEGE,
            "site_url": site,
            # The logo from the site settings, on the portal's own address; the college's name
            # stands beside it, so a mail client that holds pictures back loses nothing.
            "logo_url": f"{settings.PORTAL_BASE_URL.rstrip('/')}/api/public/portal-icon/192.png",
            "contact_url": f"{site}/ar/contact" if site else "",
        },
    )


def send_mail(
    subject: str,
    body: str,
    from_email: str | None,
    recipient_list: list[str],
    fail_silently: bool = False,
) -> int:
    """Same call as django.core.mail.send_mail; adds the HTML version."""
    message = EmailMultiAlternatives(subject, body, from_email, recipient_list)
    message.attach_alternative(render_html(subject, body), "text/html")
    return message.send(fail_silently=fail_silently)
