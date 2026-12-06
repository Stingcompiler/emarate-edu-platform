"""Identity: users, role assignments, one-time codes, registration, activation.

docs/05 §6 accounts. There is no ``role`` field on User; roles live in
RoleAssignment (see accounts/rbac.py).
"""

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.contrib.auth.models import UserManager as DjangoUserManager
from django.db import models

from core.models import PublicIdModel, TimestampedModel

from .rbac import DEPARTMENT_SCOPED_ROLES, PROGRAM_SCOPED_ROLES, Role

# Sorted so the constraint is identical on every run (sets have no stable order).
_SCOPED = sorted(r.value for r in DEPARTMENT_SCOPED_ROLES)
_PROGRAMME = sorted(r.value for r in PROGRAM_SCOPED_ROLES)


class UserManager(DjangoUserManager):
    """Email is the login; there is no username."""

    use_in_migrations = True

    def _create_user(self, email, password, **extra_fields):
        if not email:
            raise ValueError("Users must have an email address.")
        email = self.normalize_email(email).lower()
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email=None, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email=None, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        return self._create_user(email, password, **extra_fields)


class User(PublicIdModel, AbstractUser):
    """Platform user. Students sign in with email or university number."""

    username = None
    first_name = None
    last_name = None
    email = models.EmailField(unique=True)
    full_name_ar = models.CharField(max_length=200)
    full_name_en = models.CharField(max_length=200, blank=True)
    phone_e164 = models.CharField(max_length=20, blank=True)
    # The student's own photo (docs/03 §3.10; decisions item 13): read by them and by staff who
    # may see their record (accounts/profile.py registers the file policy).
    photo = models.ForeignKey(
        "files.StoredFile", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    must_change_password = models.BooleanField(default=False)
    # The member's own consent to appear on their department's public page (owner decision
    # 2026-09-30), with the academic title shown there. Off until the member turns it on.
    public_profile = models.BooleanField(default=False)
    academic_title_ar = models.CharField(max_length=100, blank=True)
    academic_title_en = models.CharField(max_length=100, blank=True)
    # «الكوادر» on the site (owner, 2026-10-30): the photo only with its own consent, and a
    # line of research interests. Academic affairs may hide the photo from the site.
    public_photo = models.BooleanField(default=False)
    public_photo_hidden = models.BooleanField(default=False)
    research_interests = models.CharField(max_length=300, blank=True)
    last_seen = models.DateTimeField(null=True, blank=True)
    # Carried in every token as «tv»; raising it (password reset, account disabled) ends the
    # sessions at once, open access tokens included (review 2026-10-08, R05).
    token_version = models.PositiveIntegerField(default=0)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["full_name_ar"]

    objects = UserManager()

    class Meta(AbstractUser.Meta):
        swappable = "AUTH_USER_MODEL"
        ordering = ["email"]
        db_table = "accounts_user"

    def __str__(self) -> str:
        return f"{self.full_name_ar} <{self.email}>"

    def get_full_name(self) -> str:
        return self.full_name_ar

    def get_short_name(self) -> str:
        return self.full_name_ar.split(" ")[0] if self.full_name_ar else self.email


class RoleAssignment(TimestampedModel):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="role_assignments"
    )
    role = models.CharField(max_length=30, choices=Role.choices)
    department = models.ForeignKey(
        "organization.Department",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="role_assignments",
    )
    # The programme a programme head or supervisor runs (owner, 2026-11-13).
    program = models.ForeignKey(
        "organization.Program",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="role_assignments",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )

    class Meta:
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "role", "department"],
                condition=models.Q(department__isnull=False),
                name="uniq_role_per_department",
            ),
            models.UniqueConstraint(
                fields=["user", "role"],
                condition=models.Q(department__isnull=True, program__isnull=True),
                name="uniq_college_role",
            ),
            models.UniqueConstraint(
                fields=["user", "role", "program"],
                condition=models.Q(program__isnull=False),
                name="uniq_role_per_program",
            ),
            # Registrar / manager / supervisor need a department; others must not have one.
            models.CheckConstraint(
                condition=(
                    models.Q(role__in=_SCOPED, department__isnull=False)
                    | (~models.Q(role__in=_SCOPED) & models.Q(department__isnull=True))
                ),
                name="role_department_scope",
            ),
            # Programme head / supervisor need a programme; others must not have one.
            models.CheckConstraint(
                condition=(
                    models.Q(role__in=_PROGRAMME, program__isnull=False)
                    | (~models.Q(role__in=_PROGRAMME) & models.Q(program__isnull=True))
                ),
                name="role_program_scope",
            ),
        ]

    def __str__(self) -> str:
        suffix = f" @ {self.department_id}" if self.department_id else ""
        if self.program_id:
            suffix = f" @ programme {self.program_id}"
        return f"{self.user_id}: {self.role}{suffix}"


class OneTimeCode(TimestampedModel):
    """Hashed 6-digit code sent by email (docs/05 §8.1: 10 minutes, 5 attempts)."""

    class Purpose(models.TextChoices):
        REGISTER = "register", "تسجيل طالب"
        PASSWORD_RESET = "password_reset", "استعادة كلمة المرور"
        CONTACT = "contact", "تحقق زائر"
        EMAIL_CHANGE = "email_change", "تغيير البريد"

    purpose = models.CharField(max_length=20, choices=Purpose.choices)
    target = models.CharField(max_length=254)  # normalized email
    code_hash = models.CharField(max_length=128)
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)
    used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["purpose", "target", "created_at"])]


class RegistrationRequest(PublicIdModel, TimestampedModel):
    class Status(models.TextChoices):
        OTP_PENDING = "otp_pending", "بانتظار رمز التحقق"
        VERIFIED = "verified", "تحقّق البريد"
        PENDING_APPROVAL = "pending_approval", "بانتظار الاعتماد"
        APPROVED = "approved", "معتمد"
        REJECTED = "rejected", "مرفوض"

    # Null when the submitted details matched no record: the flow still looks
    # identical to the caller so it cannot be used to probe who is enrolled.
    student_record = models.ForeignKey(
        "students.StudentRecord",
        on_delete=models.CASCADE,
        null=True,
        related_name="registration_requests",
    )
    email = models.EmailField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OTP_PENDING)
    # Pending: a graduate's own account waits to move to this record rather than a new account
    # (owner, 2026-11-08; review: the move needs the same approval as a new account).
    moves_account = models.BooleanField(default=False)
    # The semester of the plan (1–10) the student picked; it reaches the record when the
    # account does — at once, or with the department's approval (owner, 2026-12-06).
    plan_semester = models.PositiveSmallIntegerField(null=True, blank=True)
    otp = models.ForeignKey(OneTimeCode, on_delete=models.SET_NULL, null=True, related_name="+")
    verified_at = models.DateTimeField(null=True, blank=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    reason = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status", "created_at"])]


class IdentityReport(PublicIdModel, TimestampedModel):
    """A student says the account on their university number is not theirs (owner, 2026-11-07).

    Registration checks only public details (number, name, programme), so a classmate could
    claim someone else's record. The real student reports it from the registration page; the
    department's approvers decide. Upholding disables that account and frees the record.
    """

    class Status(models.TextChoices):
        OPEN = "open", "مفتوح"
        UPHELD = "upheld", "أُوقف الحساب"
        DISMISSED = "dismissed", "رُفض البلاغ"

    student_record = models.ForeignKey(
        "students.StudentRecord", on_delete=models.CASCADE, related_name="identity_reports"
    )
    # The account the report is about, as it was when reported.
    account = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    contact_email = models.EmailField()
    note = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    reason = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status", "created_at"])]


class ActivationToken(TimestampedModel):
    """Single-use link to set a password (new staff accounts; accepted applicants later)."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="activation_tokens"
    )
    token_hash = models.CharField(max_length=128, unique=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)


class Qualification(TimestampedModel):
    """A staff member's degree, entered by them, shown on the site's «الكوادر» when they appear
    there (owner, 2026-10-30). Published as entered; academic affairs may hide one."""

    class Degree(models.TextChoices):
        PHD = "phd", "دكتوراه"
        MASTER = "master", "ماجستير"
        HIGHER_DIPLOMA = "higher_diploma", "دبلوم عالٍ"
        BACHELOR = "bachelor", "بكالوريوس"
        DIPLOMA = "diploma", "دبلوم"
        OTHER = "other", "أخرى"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="qualifications"
    )
    degree = models.CharField(max_length=20, choices=Degree.choices)
    field = models.CharField(max_length=150)
    institution = models.CharField(max_length=150)
    year = models.PositiveSmallIntegerField(null=True, blank=True)
    hidden = models.BooleanField(default=False)

    # Highest degree first, then the most recent.
    RANK = {"phd": 0, "master": 1, "higher_diploma": 2, "bachelor": 3, "diploma": 4, "other": 5}

    class Meta:
        ordering = ["user", "-year", "id"]


class StaffLink(TimestampedModel):
    """A staff member's account elsewhere (LinkedIn, Google Scholar, …), entered by them; it
    appears on their site page only when they switch it on (owner, 2026-10-31)."""

    MAX = 10

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="staff_links"
    )
    label = models.CharField(max_length=60)
    url = models.URLField(max_length=300)
    public = models.BooleanField(default=False)

    class Meta:
        ordering = ["user", "id"]
