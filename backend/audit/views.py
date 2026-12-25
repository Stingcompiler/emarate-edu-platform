from django.db.models import Q
from rest_framework import serializers, viewsets
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated

from accounts import rbac
from accounts.rbac import Role

from .models import AuditLog

# Columns of a student's record that no page of students shows; the log keeps the whole row, for
# the system admin.
STUDENT_HIDDEN = {"national_id_hash", "nationality", "notes"}
# What student affairs wrote for itself about a case or a report of cheating: it and the
# administration read it, not the student's department (owner, 2026-12-25).
CASE_HIDDEN = {"description", "attachments", "note"}


def _hidden_from(user, action: str) -> set[str]:
    """The columns of an entry's copies this reader is not shown."""
    if action.startswith("student") and not rbac.has_role(user, Role.SYSTEM_ADMIN):
        return STUDENT_HIDDEN
    if action.startswith(("case.", "misconduct.")) and not rbac.can(user, "cases.manage"):
        return CASE_HIDDEN
    return set()


class AuditLogSerializer(serializers.ModelSerializer):
    actor = serializers.CharField(source="actor.full_name_ar", default=None, read_only=True)
    # The address an action came from is the system admin's to read (owner, 2026-11-15).
    ip = serializers.SerializerMethodField()

    def get_ip(self, entry) -> str | None:
        request = self.context.get("request")
        user = getattr(request, "user", None)
        return entry.ip if user is not None and rbac.has_role(user, Role.SYSTEM_ADMIN) else None

    def to_representation(self, entry):
        data = super().to_representation(entry)
        hidden = _hidden_from(getattr(self.context.get("request"), "user", None), entry.action)
        for side in ("old", "new") if hidden else ():
            if isinstance(data[side], dict):
                data[side] = {k: v for k, v in data[side].items() if k not in hidden}
        return data

    class Meta:
        model = AuditLog
        fields = [
            "id",
            "at",
            "actor",
            "action",
            "target_type",
            "target_id",
            "target_repr",
            "old",
            "new",
            "department",
            "ip",
        ]
        read_only_fields = fields


def _starts(*prefixes: str) -> Q:
    q = Q(pk__in=[])
    for prefix in prefixes:
        q |= Q(action__startswith=prefix)
    return q


# What each role's own field of work writes to the log (docs/03 §3; §7 «سجل التدقيق» ◐).
# A role sees these actions; a department role (the registrar) only in its departments.
DOMAINS = {
    # Inquiries: only the admission ones they handle (review 2026-11; see visible_logs), and a
    # student's status change with its source (docs/03 §3.14).
    Role.HEAD_REGISTRAR: _starts("admissions.", "students.", "student.status", "registration."),
    Role.REGISTRAR: _starts("admissions.", "inquiry."),
    Role.RESULTS_OFFICER: _starts("results."),
    Role.ACADEMIC_AFFAIRS: _starts(
        "course.", "offering.", "membership.", "hr_notice.", "results.correction_"
    ),
    # The site: its own content, and the college-wide announcements and general inquiries.
    Role.SITE_MANAGER: _starts("page.", "news.", "event.", "media.", "menu.", "redirect.", "site.")
    | (_starts("announcement.", "inquiry.") & Q(department__isnull=True)),
}


# What the college's administration does — roles, accounts, the structure of departments and
# programmes, backups, settings, the site, the current term, the results' scales and display —
# is not a department's or a programme's business, even when it is filed under one: its roles
# read what happened to their own students, courses and staff (owner, 2026-11-15, option «ب»).
ADMINISTRATION = _starts(
    "role.",
    "account.",
    "department.",
    "program.",
    "backup.",
    "settings.",
    "site.",
    "term.",
    "results.settings",
    "results.scale_",
    "deletion.",
)


# The copy kept of a student, a course or a programme deleted with everything it held
# (core.deletions) is the administration's, whatever its action is filed under.
DELETED_WITH_EVERYTHING = Q(action__endswith=".delete_all")


def _admission_inquiries():
    from django.db.models import CharField
    from django.db.models.functions import Cast

    from inquiries.models import Inquiry
    from inquiries.services import ADMISSION_TYPES

    return (
        Inquiry.objects.filter(type__in=ADMISSION_TYPES)
        .annotate(key=Cast("pk", CharField()))
        .values("key")
    )


def visible_logs(user) -> Q:
    """Everything (system admin), one's departments (manager, supervisor), and the log of one's
    own field of work (the roles in DOMAINS), OR-ed."""
    full = rbac.scope_for(user, "audit.view")
    if full.everything:
        return Q()
    # A department's roles read their department's entries, a programme's theirs — not the
    # administration's (ADMINISTRATION), except what they did themselves.
    allowed = full.q("department", "program") & (~ADMINISTRATION | Q(actor=user))
    roles = rbac.roles_of(user)
    for role, actions in DOMAINS.items():
        if role not in roles:
            continue
        if role == Role.HEAD_REGISTRAR:
            actions = actions | (_starts("inquiry.") & Q(target_id__in=_admission_inquiries()))
        if role == Role.REGISTRAR:
            departments = user.role_assignments.filter(role=Role.REGISTRAR).values("department_id")
            actions = actions & Q(department__in=departments)
        allowed |= actions
    return allowed & (~DELETED_WITH_EVERYTHING | Q(actor=user))


class AuditLogViewSet(viewsets.ReadOnlyModelViewSet):
    """Read-only. System admin sees everything; department roles their department; the roles
    with a field of work its log (DOMAINS)."""

    serializer_class = AuditLogSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["action", "target_type", "department"]
    search_fields = ["target_repr", "action"]

    def get_queryset(self):
        user = self.request.user
        if getattr(self, "swagger_fake_view", False):
            return AuditLog.objects.none()
        if not (rbac.can(user, "audit.view") or rbac.can(user, "audit.domain")):
            raise PermissionDenied()
        return AuditLog.objects.select_related("actor").filter(visible_logs(user))
