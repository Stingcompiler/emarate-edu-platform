from datetime import datetime

from django.utils.translation import gettext
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from files.models import StoredFile
from organization.models import Department, Program
from organization.serializers import TrackBriefSerializer
from students import placement, tracks

from . import rbac
from .models import (
    IdentityReport,
    Qualification,
    RegistrationRequest,
    RoleAssignment,
    StaffLink,
    User,
)
from .rbac import Role


class LoginSerializer(serializers.Serializer):
    identifier = serializers.CharField(help_text="Email or university number.")
    password = serializers.CharField(trim_whitespace=False, style={"input_type": "password"})


class RoleAssignmentSerializer(serializers.ModelSerializer):
    department_name = serializers.CharField(
        source="department.name_ar", read_only=True, default=None
    )
    program_name = serializers.CharField(source="program.name_ar", read_only=True, default=None)
    role_label = serializers.CharField(source="get_role_display", read_only=True)

    class Meta:
        model = RoleAssignment
        fields = [
            "id",
            "role",
            "role_label",
            "department",
            "department_name",
            "program",
            "program_name",
            "created_at",
        ]


class ScopeSerializer(serializers.Serializer):
    everything = serializers.BooleanField()
    departments = serializers.ListField(child=serializers.IntegerField())
    # Programmes held one by one (programme head / supervisor — owner, 2026-11-13).
    programs = serializers.ListField(child=serializers.IntegerField())


class MeStudentSerializer(serializers.Serializer):
    public_id = serializers.UUIDField()
    university_number = serializers.CharField()
    program = serializers.CharField()
    department = serializers.CharField()
    level = serializers.IntegerField()
    semester = serializers.IntegerField()
    status = serializers.CharField()
    status_label = serializers.CharField()
    # The student's own place in the plan (owner, 2026-12-06).
    levels_count = serializers.IntegerField()
    semester_asked = serializers.BooleanField()
    semester_changeable = serializers.BooleanField()
    # The programme's track they study (owner, 2026-12-23); while they may ask for one, what
    # there is to choose from and what they asked for.
    track = serializers.CharField(allow_null=True)
    track_options = TrackBriefSerializer(many=True)
    track_wish = serializers.IntegerField(allow_null=True)


class MeSerializer(serializers.ModelSerializer):
    roles = serializers.SerializerMethodField()
    capabilities = serializers.SerializerMethodField()
    deletes = serializers.SerializerMethodField()
    creatable_roles = serializers.SerializerMethodField()
    grantable_roles = serializers.SerializerMethodField()
    student = serializers.SerializerMethodField()
    photo = serializers.SlugRelatedField(slug_field="public_id", read_only=True)

    class Meta:
        model = User
        fields = [
            "public_id",
            "email",
            "full_name_ar",
            "full_name_en",
            "phone_e164",
            "photo",
            "must_change_password",
            "roles",
            "capabilities",
            "deletes",
            "creatable_roles",
            "grantable_roles",
            "student",
        ]

    @extend_schema_field(RoleAssignmentSerializer(many=True))
    def get_roles(self, obj) -> list[dict]:
        rows = obj.role_assignments.select_related("department", "program")
        return RoleAssignmentSerializer(rows, many=True).data

    @extend_schema_field(serializers.DictField(child=ScopeSerializer()))
    def get_capabilities(self, obj) -> dict[str, dict]:
        return {
            name: {
                "everything": scope.everything,
                "departments": sorted(scope.departments),
                "programs": sorted(scope.programs),
            }
            for name, scope in rbac.capabilities_of(obj).items()
        }

    def get_deletes(self, obj) -> list[str]:
        """Capabilities whose DELETE this user may send. The system supervisor holds what the
        admin holds but deletes nothing: pages hide their delete buttons by this, instead of
        showing a button the server refuses (review 2026-11-10, R73)."""
        return sorted(
            name for name in rbac.CAPABILITIES if not rbac.scope_for(obj, name, deleting=True).none
        )

    def get_creatable_roles(self, obj) -> list[str]:
        """Staff roles this user may create accounts for (rbac.CREATABLE_ACCOUNTS)."""
        return sorted(role.value for role in rbac.creatable_accounts(obj))

    def get_grantable_roles(self, obj) -> list[str]:
        """Roles this user may grant or revoke (rbac.GRANTS)."""
        return sorted(role.value for role in rbac.grantable_roles(obj))

    @extend_schema_field(MeStudentSerializer(allow_null=True))
    def get_student(self, obj) -> dict | None:
        record_ = getattr(obj, "student_record", None)
        if record_ is None:
            return None
        return {
            "public_id": str(record_.public_id),
            "university_number": record_.university_number,
            # The portal is Arabic-first; the API's `name` follows Accept-Language.
            "program": record_.program.name_ar,
            "department": record_.department.name_ar,
            "level": record_.level,
            "semester": record_.semester,
            "status": record_.status,
            "status_label": record_.get_status_display(),
            # The student's own place in the plan (owner, 2026-12-06): asked once at sign-in
            # while nobody chose it, changed later only if the system admin allows it.
            "levels_count": record_.program.levels_count,
            "semester_asked": placement.asked(record_),
            "semester_changeable": placement.may_change(record_),
            "track": record_.track.name_ar if record_.track_id else None,
            "track_options": (
                TrackBriefSerializer(record_.program.tracks.all(), many=True).data
                if tracks.may_wish(record_)
                else []
            ),
            "track_wish": record_.track_wish_id,
        }


# ─── Registration (public) ────────────────────────────────────────────────


class RegistrationStartSerializer(serializers.Serializer):
    university_number = serializers.CharField(max_length=30)
    full_name = serializers.CharField(max_length=200)
    # The programme's code, picked from the public list (owner, 2026-11-07).
    program = serializers.CharField(max_length=20)
    email = serializers.EmailField()


class RegistrationStartWithSemesterSerializer(RegistrationStartSerializer):
    # The semester of the plan, 1–10 (owner, 2026-12-06); required while the system asks for
    # it, and the answer names the field then.
    semester = serializers.IntegerField(required=False, allow_null=True, min_value=1, max_value=10)


class RegistrationOptionsSerializer(serializers.Serializer):
    requires_semester = serializers.BooleanField()


class MySemesterSerializer(serializers.Serializer):
    semester = serializers.IntegerField(min_value=1, max_value=10)


class IdentityReportCreateSerializer(RegistrationStartSerializer):
    """Same details as registering; ``email`` is where the department replies."""

    note = serializers.CharField(required=False, allow_blank=True, max_length=1000)


class RegistrationStartResponseSerializer(serializers.Serializer):
    request_id = serializers.UUIDField()
    detail = serializers.CharField()


class RegistrationVerifySerializer(serializers.Serializer):
    request_id = serializers.UUIDField()
    code = serializers.RegexField(r"^\d{6}$")


class RegistrationCompleteSerializer(serializers.Serializer):
    request_id = serializers.UUIDField()
    password = serializers.CharField(trim_whitespace=False, min_length=8)


class RegistrationCompleteResponseSerializer(serializers.Serializer):
    # moved: the student's earlier account now holds this record (owner, 2026-11-08);
    # move_pending: that move waits for the department, the account works meanwhile.
    status = serializers.ChoiceField(
        choices=["active", "pending_approval", "moved", "move_pending"]
    )


class PasswordForgotSerializer(serializers.Serializer):
    email = serializers.EmailField()


class PasswordResetSerializer(serializers.Serializer):
    email = serializers.EmailField()
    code = serializers.RegexField(r"^\d{6}$")
    new_password = serializers.CharField(trim_whitespace=False, min_length=8)


class ActivateSerializer(serializers.Serializer):
    token = serializers.CharField()
    password = serializers.CharField(trim_whitespace=False, min_length=8)


class DetailSerializer(serializers.Serializer):
    detail = serializers.CharField()


# ─── Staff: users, roles, registration requests ───────────────────────────


class UserPowersSerializer(serializers.Serializer):
    set_active = serializers.BooleanField()
    reset_password = serializers.BooleanField()
    change_roles = serializers.BooleanField()
    edit_profile = serializers.BooleanField()


class UserSerializer(serializers.ModelSerializer):
    roles = RoleAssignmentSerializer(source="role_assignments", many=True, read_only=True)
    photo = serializers.SlugRelatedField(slug_field="public_id", read_only=True)

    class Meta:
        model = User
        fields = [
            "public_id",
            "email",
            "full_name_ar",
            "full_name_en",
            "phone_e164",
            "is_active",
            "last_login",
            "roles",
            "photo",
            "academic_title_ar",
            "academic_title_en",
            "research_interests",
            "is_student",
            "can",
        ]
        read_only_fields = fields

    is_student = serializers.SerializerMethodField()
    can = serializers.SerializerMethodField()

    @extend_schema_field(UserPowersSerializer)
    def get_can(self, user) -> dict:
        """What the reader may do to this account: a page shows no button the server refuses."""
        from . import services

        actor = self.context["request"].user
        return {
            "set_active": services.may_set_active(actor, user),
            "reset_password": services.may_reset_password(actor, user),
            "change_roles": services.may_change_roles(actor, user),
            "edit_profile": services.may_edit_profile(actor, user),
        }

    def get_is_student(self, user) -> bool:
        return hasattr(user, "student_record") and user.student_record is not None


class UserCreateSerializer(serializers.Serializer):
    email = serializers.EmailField()
    full_name_ar = serializers.CharField(max_length=200)
    full_name_en = serializers.CharField(max_length=200, required=False, allow_blank=True)
    phone_e164 = serializers.CharField(max_length=20, required=False, allow_blank=True)
    role = serializers.ChoiceField(choices=Role.choices)
    department = serializers.PrimaryKeyRelatedField(
        queryset=Department.objects.all(), required=False, allow_null=True
    )
    # For a programme head or supervisor: the programme they run.
    program = serializers.PrimaryKeyRelatedField(
        queryset=Program.objects.all(), required=False, allow_null=True
    )


class RoleGrantSerializer(serializers.Serializer):
    user = serializers.SlugRelatedField(slug_field="public_id", queryset=User.objects.all())
    role = serializers.ChoiceField(choices=Role.choices)
    department = serializers.PrimaryKeyRelatedField(
        queryset=Department.objects.all(), required=False, allow_null=True
    )
    # For a programme head or supervisor: the programme they run.
    program = serializers.PrimaryKeyRelatedField(
        queryset=Program.objects.all(), required=False, allow_null=True
    )


class RoleAssignmentDetailSerializer(RoleAssignmentSerializer):
    user = serializers.SlugRelatedField(slug_field="public_id", read_only=True)
    user_name = serializers.CharField(source="user.full_name_ar", read_only=True)

    class Meta(RoleAssignmentSerializer.Meta):
        fields = [*RoleAssignmentSerializer.Meta.fields, "user", "user_name"]


class RegistrationRequestSerializer(serializers.ModelSerializer):
    university_number = serializers.CharField(source="student_record.university_number")
    full_name_ar = serializers.CharField(source="student_record.full_name_ar")
    program = serializers.CharField(source="student_record.program.name_ar")
    level = serializers.IntegerField(source="student_record.level")
    official_email = serializers.CharField(source="student_record.email")
    email_matches_record = serializers.SerializerMethodField()

    class Meta:
        model = RegistrationRequest
        fields = [
            "public_id",
            "university_number",
            "full_name_ar",
            "program",
            "level",
            # The semester of the plan the student picked (1–10); null if none was asked.
            "plan_semester",
            "email",
            "official_email",
            "email_matches_record",
            "moves_account",
            "status",
            "created_at",
            "decided_at",
            "reason",
        ]
        read_only_fields = fields

    def get_email_matches_record(self, obj) -> bool:
        official = (obj.student_record.email or "").lower()
        return bool(official) and official == obj.email.lower()


class IdentityReportSerializer(serializers.ModelSerializer):
    university_number = serializers.CharField(source="student_record.university_number")
    full_name_ar = serializers.CharField(source="student_record.full_name_ar")
    program = serializers.CharField(source="student_record.program.name_ar")
    level = serializers.IntegerField(source="student_record.level")
    official_email = serializers.CharField(source="student_record.email")
    account_email = serializers.SerializerMethodField()
    account_created_at = serializers.SerializerMethodField()

    class Meta:
        model = IdentityReport
        fields = [
            "public_id",
            "university_number",
            "full_name_ar",
            "program",
            "level",
            "official_email",
            "account_email",
            "account_created_at",
            "contact_email",
            "note",
            "status",
            "created_at",
            "decided_at",
            "reason",
        ]
        read_only_fields = fields

    def get_account_email(self, obj) -> str | None:
        return obj.account.email if obj.account else None

    def get_account_created_at(self, obj) -> datetime | None:
        return obj.account.date_joined if obj.account else None


class IdentityDecisionSerializer(serializers.Serializer):
    uphold = serializers.BooleanField()
    reason = serializers.CharField(required=False, allow_blank=True, max_length=500)

    def validate(self, attrs):
        if not attrs["uphold"] and not attrs.get("reason"):
            raise serializers.ValidationError(
                {"reason": [gettext("Give a reason when dismissing.")]}
            )
        return attrs


class RegistrationDecisionSerializer(serializers.Serializer):
    approve = serializers.BooleanField()
    reason = serializers.CharField(required=False, allow_blank=True, max_length=500)

    def validate(self, attrs):
        if not attrs["approve"] and not attrs.get("reason"):
            raise serializers.ValidationError(
                {"reason": [gettext("Give a reason when rejecting.")]}
            )
        return attrs


class UserActiveSerializer(serializers.Serializer):
    is_active = serializers.BooleanField()


class UserProfileAdminSerializer(serializers.Serializer):
    """What the system admin may change on a user's profile; every field optional."""

    full_name_ar = serializers.CharField(max_length=200, required=False)
    full_name_en = serializers.CharField(max_length=200, required=False, allow_blank=True)
    email = serializers.EmailField(required=False)
    phone_e164 = serializers.CharField(max_length=32, required=False, allow_blank=True)
    academic_title_ar = serializers.CharField(max_length=100, required=False, allow_blank=True)
    academic_title_en = serializers.CharField(max_length=100, required=False, allow_blank=True)
    research_interests = serializers.CharField(max_length=300, required=False, allow_blank=True)
    photo = serializers.SlugRelatedField(
        slug_field="public_id",
        queryset=StoredFile.objects.all(),
        required=False,
        allow_null=True,
    )


class UserNameSerializer(serializers.Serializer):
    full_name_ar = serializers.CharField(max_length=200)
    full_name_en = serializers.CharField(max_length=200, required=False, allow_blank=True)

    def validate_full_name_ar(self, value):
        value = " ".join(value.split())
        if not value:
            raise serializers.ValidationError(gettext("The Arabic name cannot be empty."))
        return value

    def validate_full_name_en(self, value):
        return " ".join(value.split())


class TemporaryPasswordSerializer(serializers.Serializer):
    temporary_password = serializers.CharField(read_only=True)


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True, trim_whitespace=False)
    new_password = serializers.CharField(write_only=True, trim_whitespace=False, max_length=128)


class PublicProfileSerializer(serializers.ModelSerializer):
    """What a member shows on their department's public page — only with their own consent."""

    class Meta:
        model = User
        fields = [
            "public_profile",
            "full_name_ar",
            "full_name_en",
            "academic_title_ar",
            "academic_title_en",
            "public_photo",
            "research_interests",
        ]
        read_only_fields = ["full_name_ar"]


class QualificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Qualification
        fields = ["id", "degree", "field", "institution", "year", "hidden"]
        read_only_fields = ["id", "hidden"]


class StaffLinkSerializer(serializers.ModelSerializer):
    class Meta:
        model = StaffLink
        fields = ["id", "label", "url", "public"]
        read_only_fields = ["id"]

    def validate_url(self, value: str) -> str:
        # Only web addresses: no javascript:, mailto: or plain http on the public page.
        if not value.lower().startswith("https://"):
            raise serializers.ValidationError(gettext("Use a link that starts with https://"))
        return value


class StaffProfileSerializer(serializers.ModelSerializer):
    """A member who appears on the site, as academic affairs reviews them."""

    photo = serializers.SlugRelatedField(slug_field="public_id", read_only=True)
    qualifications = QualificationSerializer(many=True, read_only=True)

    class Meta:
        model = User
        fields = [
            "public_id",
            "full_name_ar",
            "academic_title_ar",
            "photo",
            "public_photo",
            "public_photo_hidden",
            "research_interests",
            "qualifications",
        ]
        read_only_fields = fields


class HiddenSerializer(serializers.Serializer):
    hidden = serializers.BooleanField()


class MyContactSerializer(serializers.Serializer):
    """What a student changes about themself directly: phone and photo (the email goes
    through a code)."""

    phone_e164 = serializers.CharField(required=False, allow_blank=True, max_length=30)
    photo = serializers.SlugRelatedField(
        slug_field="public_id",
        queryset=StoredFile.objects.all(),
        required=False,
        allow_null=True,
    )


class EmailChangeSerializer(serializers.Serializer):
    email = serializers.CharField(max_length=254)


class EmailConfirmSerializer(serializers.Serializer):
    email = serializers.CharField(max_length=254)
    code = serializers.CharField(max_length=10)
