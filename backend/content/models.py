"""Website and portal content: pages, announcements, news, events, media (docs/02 §4.13)."""

from django.conf import settings
from django.core.files.storage import storages
from django.core.validators import RegexValidator
from django.db import models
from django.utils.translation import gettext_lazy as _

from core.models import PublicIdModel, SingletonModel, TimestampedModel


def _public_storage():
    return storages["public"]


class Status(models.TextChoices):
    DRAFT = "draft", "مسودة"
    PUBLISHED = "published", "منشور"
    ARCHIVED = "archived", "مؤرشف"


class SiteSettings(SingletonModel):
    name_ar = models.CharField(max_length=200, default="كلية الإمارات للعلوم والتكنولوجيا")
    name_en = models.CharField(max_length=200, default="Emirates College of Science and Technology")
    tagline = models.CharField(max_length=300, blank=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=30, blank=True)
    whatsapp_e164 = models.CharField(max_length=20, blank=True)
    address = models.CharField(max_length=300, blank=True)
    social = models.JSONField(default=dict, blank=True)  # {"facebook": url, ...}
    seo = models.JSONField(default=dict, blank=True)  # {"description": "...", "keywords": [...]}
    # Trust signals (docs/qa/landing-institution-review-2026-10.md §6, PR 6a). The college fills
    # them in; the site shows nothing until they are set — never a zero or a portal count.
    founded_year = models.PositiveSmallIntegerField(null=True, blank=True)
    licence_ar = models.CharField(
        max_length=300, blank=True, help_text="e.g. the ministry licence and decision number."
    )
    licence_en = models.CharField(max_length=300, blank=True)
    licence_url = models.CharField(max_length=300, blank=True)  # a site path or https link
    # [{"value": "1,200+", "label_ar": "خريج", "label_en": "graduates"}, …] — at most six.
    figures = models.JSONField(default=list, blank=True)
    office_hours_ar = models.CharField(max_length=200, blank=True)
    office_hours_en = models.CharField(max_length=200, blank=True)
    map_url = models.URLField(max_length=500, blank=True)
    # A short line under «الكوادر» on the home page and the staff page (owner, 2026-10-31);
    # blank shows the built-in sentence.
    staff_intro_ar = models.CharField(max_length=300, blank=True)
    staff_intro_en = models.CharField(max_length=300, blank=True)
    # The home page's headline (owner, 2026-11-30: «جميع المحتوى من لوحة التحكم»); one line per
    # line. Blank shows the built-in promise.
    hero_title_ar = models.CharField(max_length=160, blank=True)
    hero_title_en = models.CharField(max_length=160, blank=True)
    hero_image = models.ForeignKey(
        "MediaAsset", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    # The college's logo in the site header and footer, the portal and search results; the
    # built-in mark (/favicon.svg) while unset. A square image reads best.
    logo = models.ForeignKey(
        "MediaAsset", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    # The picture shown when a page is shared (WhatsApp, Facebook…); the logo if unset.
    share_image = models.ForeignKey(
        "MediaAsset", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    def __str__(self) -> str:
        return "site settings"


class MediaAsset(PublicIdModel, TimestampedModel):
    """A public image for the website (covers, page images)."""

    file = models.ImageField(
        storage=_public_storage,
        upload_to="media/%Y/%m/",
        width_field="width",
        height_field="height",
    )
    alt_ar = models.CharField(max_length=200, blank=True)
    alt_en = models.CharField(max_length=200, blank=True)
    width = models.PositiveIntegerField(null=True, blank=True)
    height = models.PositiveIntegerField(null=True, blank=True)
    size = models.PositiveIntegerField(default=0)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.alt_ar or self.file.name


# A slug, or a one-level path for the official pages ("about/history", content/official.py).
page_slug = RegexValidator(r"^[-\w]+(/[-\w]+)?\Z", _("Letters, digits, - or a single /."))


class Page(PublicIdModel, TimestampedModel):
    slug = models.CharField(max_length=100, unique=True, validators=[page_slug])
    title_ar = models.CharField(max_length=200)
    title_en = models.CharField(max_length=200, blank=True)
    blocks = models.JSONField(default=list, blank=True)
    seo = models.JSONField(default=dict, blank=True)

    class ImageLayout(models.TextChoices):
        SINGLE = "single", "صورة في كل سطر"
        GRID = "grid", "شبكة"

    # How consecutive image blocks show on the site, chosen by whoever edits the page (the
    # site manager or the system admin): one per row, or side by side in a grid.
    image_layout = models.CharField(
        max_length=10, choices=ImageLayout.choices, default=ImageLayout.SINGLE
    )
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    publish_at = models.DateTimeField(null=True, blank=True)
    # Blank for the official drafts the system creates (content/official.py).
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="+", null=True, blank=True
    )

    class Meta:
        ordering = ["slug"]

    def __str__(self) -> str:
        return self.slug


class Announcement(PublicIdModel, TimestampedModel):
    class Scope(models.TextChoices):
        COLLEGE = "college", "الكلية"
        DEPARTMENT = "department", "قسم"
        PROGRAM = "program", "برنامج"
        OFFERING = "offering", "مادة"
        TRACK = "track", "تخصص داخل برنامج"

    class Audience(models.TextChoices):
        PUBLIC = "public", "الجميع (الموقع العام)"
        ALL_INTERNAL = "all_internal", "كل مستخدمي البوابة"
        STUDENTS = "students", "الطلاب"
        STAFF = "staff", "الأساتذة والموظفون"

    scope = models.CharField(max_length=10, choices=Scope.choices, default=Scope.COLLEGE)
    scope_id = models.PositiveIntegerField(null=True, blank=True)
    audience = models.CharField(max_length=12, choices=Audience.choices)
    title = models.CharField(max_length=200)
    body = models.TextField(help_text="Sanitized HTML.")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    publish_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    is_featured = models.BooleanField(default=False)
    is_pinned = models.BooleanField(default=False)
    cover = models.ForeignKey(
        MediaAsset, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    event = models.ForeignKey(
        "Event", on_delete=models.SET_NULL, null=True, blank=True, related_name="announcements"
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    class Meta:
        ordering = ["-is_pinned", "-publish_at", "-id"]
        indexes = [models.Index(fields=["status", "audience", "scope"])]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(scope="college", scope_id__isnull=True)
                | (~models.Q(scope="college") & models.Q(scope_id__isnull=False)),
                name="announcement_scope_id",
            )
        ]

    def __str__(self) -> str:
        return self.title


class News(PublicIdModel, TimestampedModel):
    slug = models.SlugField(max_length=120, unique=True, allow_unicode=True)
    title = models.CharField(max_length=200)
    summary = models.CharField(max_length=300, blank=True)
    body = models.TextField(help_text="Sanitized HTML.")
    cover = models.ForeignKey(
        MediaAsset, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    publish_at = models.DateTimeField(null=True, blank=True)
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    # News about an event: the events manager writes these (docs/03 §3.13 «خبر مرتبط»).
    event = models.ForeignKey(
        "content.Event", on_delete=models.SET_NULL, null=True, blank=True, related_name="news"
    )

    class Meta:
        ordering = ["-publish_at", "-id"]
        verbose_name_plural = "news"

    def __str__(self) -> str:
        return self.title


class Event(PublicIdModel, TimestampedModel):
    class EventStatus(models.TextChoices):
        DRAFT = "draft", "مسودة"
        PUBLISHED = "published", "منشورة"
        CANCELLED = "cancelled", "ملغاة"

    slug = models.SlugField(max_length=120, unique=True, allow_unicode=True)
    title = models.CharField(max_length=200)
    description = models.TextField(help_text="Sanitized HTML.")
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    location = models.CharField(max_length=200, blank=True)
    cover = models.ForeignKey(
        MediaAsset, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    registration_url = models.URLField(blank=True)
    status = models.CharField(max_length=10, choices=EventStatus.choices, default=EventStatus.DRAFT)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    class Meta:
        ordering = ["starts_at", "id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(ends_at__gt=models.F("starts_at")), name="event_time_order"
            )
        ]

    def __str__(self) -> str:
        return self.title


class Menu(models.Model):
    key = models.SlugField(max_length=40, unique=True)  # header, footer

    class Meta:
        ordering = ["key"]

    def __str__(self) -> str:
        return self.key


class MenuItem(models.Model):
    menu = models.ForeignKey(Menu, on_delete=models.CASCADE, related_name="items")
    parent = models.ForeignKey(
        "self", on_delete=models.CASCADE, null=True, blank=True, related_name="children"
    )
    label_ar = models.CharField(max_length=100)
    label_en = models.CharField(max_length=100, blank=True)
    url = models.CharField(max_length=300, blank=True)  # blank for a group of links
    order = models.PositiveSmallIntegerField(default=1)

    class Meta:
        ordering = ["menu", "order", "id"]

    def __str__(self) -> str:
        return self.label_ar


class Redirect(TimestampedModel):
    from_path = models.CharField(max_length=300, unique=True)
    to_path = models.CharField(max_length=300)
    permanent = models.BooleanField(default=True)
    hits = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["from_path"]

    def __str__(self) -> str:
        return f"{self.from_path} → {self.to_path}"


class DeletionRequest(models.Model):
    """A request to delete an announcement or a sent notification (owner, 2026-11-05): the
    author keeps their history and asks; the system admin or the system supervisor approves.
    The system admin and the site manager delete their own way, at once."""

    class Kind(models.TextChoices):
        ANNOUNCEMENT = "announcement", "إعلان"
        NOTIFICATION = "notification", "إشعار"
        # A department's or a programme's head asks; the system admin alone decides, and the
        # approval deletes them with everything they hold (owner, 2026-11-15; core.deletions).
        STUDENT = "student", "طالب"
        COURSE = "course", "مادة"
        # A department's head asks to delete a programme with everything in it (owner,
        # 2026-11-16); the system admin alone decides, after a backup.
        PROGRAM = "program", "برنامج"

    class State(models.TextChoices):
        PENDING = "pending", "بانتظار الموافقة"
        APPROVED = "approved", "حُذف"
        REJECTED = "rejected", "رُفض"

    kind = models.CharField(max_length=20, choices=Kind.choices)
    object_id = models.PositiveBigIntegerField()
    title = models.CharField(max_length=200)  # what it was, kept after the deletion
    reason = models.TextField(blank=True)
    state = models.CharField(max_length=10, choices=State.choices, default=State.PENDING)
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    # Students and courses: what is asked for (public ids of students, the course's number), the
    # department and programme it is filed under, and what would go with it when asked.
    targets = models.JSONField(default=list, blank=True)
    department = models.ForeignKey(
        "organization.Department",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    program = models.ForeignKey(
        "organization.Program", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    preview = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["kind", "object_id"],
                condition=models.Q(state="pending", kind__in=["announcement", "notification"]),
                name="one_pending_deletion_per_item",
            )
        ]

    def __str__(self) -> str:
        return f"{self.get_kind_display()}: {self.title}"


class StaffGroup(TimestampedModel):
    """A heading on the site's «الكوادر» (owner, 2026-11-09): «هيئة الإدارة», «هيئة التدريس» and
    any the site team adds, in their order. One group holds the teaching staff: those who chose
    to appear and whom nobody placed by hand show there by themselves."""

    name_ar = models.CharField(max_length=120)
    name_en = models.CharField(max_length=120, blank=True)
    order = models.PositiveSmallIntegerField(default=0)
    is_visible = models.BooleanField(default=True)
    holds_faculty = models.BooleanField(default=False)

    class Meta:
        ordering = ["order", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["holds_faculty"],
                condition=models.Q(holds_faculty=True),
                name="one_staff_group_holds_faculty",
            )
        ]

    def __str__(self) -> str:
        return self.name_ar


class StaffEntry(PublicIdModel, TimestampedModel):
    """Someone the site team put on «الكوادر»: a staff account (name, title and photo come from
    it, and it shows only with its own consent) or a person with no account. Never an account."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="site_staff",
    )
    name_ar = models.CharField(max_length=200, blank=True)
    name_en = models.CharField(max_length=200, blank=True)
    title_ar = models.CharField(max_length=100, blank=True)
    title_en = models.CharField(max_length=100, blank=True)
    photo = models.ForeignKey(
        MediaAsset, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(user__isnull=False) | ~models.Q(name_ar=""),
                name="staff_entry_has_a_name",
            )
        ]

    def __str__(self) -> str:
        return self.user.full_name_ar if self.user_id else self.name_ar


class StaffPlacement(models.Model):
    """A tick on the matrix: this person in this group, with an optional position
    («عميد الكلية») and order (smaller first)."""

    entry = models.ForeignKey(StaffEntry, on_delete=models.CASCADE, related_name="placements")
    group = models.ForeignKey(StaffGroup, on_delete=models.CASCADE, related_name="placements")
    position_ar = models.CharField(max_length=120, blank=True)
    position_en = models.CharField(max_length=120, blank=True)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order", "id"]
        constraints = [
            models.UniqueConstraint(fields=["entry", "group"], name="one_placement_per_group")
        ]

    def __str__(self) -> str:
        return f"{self.entry} · {self.group}"
