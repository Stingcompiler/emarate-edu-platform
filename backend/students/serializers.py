import phonenumbers
from django.utils.translation import gettext
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from accounts import rbac
from core.text import DELETED_ACCOUNT, clean_number
from organization.models import Program, ProgramTrack

from .models import StudentImportBatch, StudentImportRow, StudentRecord


class StudentRecordSerializer(serializers.ModelSerializer):
    program_code = serializers.CharField(source="program.code", read_only=True)
    program_name = serializers.CharField(source="program.name_ar", read_only=True)
    department_name = serializers.CharField(source="department.name_ar", read_only=True)
    track_name = serializers.CharField(source="track.name_ar", read_only=True, default=None)
    has_account = serializers.SerializerMethodField()

    class Meta:
        model = StudentRecord
        fields = [
            "public_id",
            "university_number",
            "full_name_ar",
            "full_name_en",
            "program",
            "program_code",
            "program_name",
            "department",
            "department_name",
            "level",
            "semester",
            "track",
            "track_name",
            "status",
            "email",
            "phone_e164",
            "gender",
            "birth_date",
            "has_account",
        ]
        read_only_fields = fields

    def get_has_account(self, obj) -> bool:
        return obj.user_id is not None


class StudentFinishSerializer(serializers.Serializer):
    status = serializers.ChoiceField(
        choices=[
            StudentRecord.Status.GRADUATED,
            StudentRecord.Status.WITHDRAWN,
            StudentRecord.Status.ACTIVE,
        ]
    )
    reason = serializers.CharField(max_length=500)


class StudentRecordWriteSerializer(serializers.ModelSerializer):
    """Add or correct a record by hand (owner 2026-09-29). Blank number = issue the next one."""

    university_number = serializers.CharField(max_length=30, required=False, allow_blank=True)
    program = serializers.PrimaryKeyRelatedField(queryset=Program.objects.none())

    class Meta:
        model = StudentRecord
        fields = [
            "university_number",
            "full_name_ar",
            "full_name_en",
            "program",
            "level",
            "semester",
            "email",
            "phone_e164",
            "gender",
            "birth_date",
        ]
        extra_kwargs = {
            "semester": {"required": False},
            "full_name_en": {"required": False},
            "email": {"required": False},
            "phone_e164": {"required": False},
            "gender": {"required": False},
            "birth_date": {"required": False},
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        user = request.user if request else None
        # Only programs the caller may manage are choices; others read as "does not exist".
        self.fields["program"].queryset = rbac.scope_for(user, "students.manage").filter(
            Program.objects.all(), "department", "id"
        )

    def validate_university_number(self, value: str) -> str:
        return clean_number(value).upper()

    def validate_full_name_ar(self, value: str) -> str:
        value = " ".join(value.split())
        if not value:
            raise serializers.ValidationError(gettext("This field is required."))
        return value

    def validate_full_name_en(self, value: str) -> str:
        return " ".join(value.split())

    def validate_email(self, value: str) -> str:
        return value.strip().lower()

    def validate_phone_e164(self, value: str) -> str:
        value = value.strip()
        if not value:
            return ""
        try:
            parsed = phonenumbers.parse(value, "SD")
            if not phonenumbers.is_valid_number(parsed):
                raise phonenumbers.NumberParseException(0, "invalid")
        except phonenumbers.NumberParseException as error:
            raise serializers.ValidationError(gettext("phone: invalid")) from error
        return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)


class MyTrackSerializer(serializers.Serializer):
    track = serializers.PrimaryKeyRelatedField(queryset=ProgramTrack.objects.all(), allow_null=True)


class TrackDecisionSerializer(serializers.Serializer):
    students = serializers.ListField(child=serializers.UUIDField(), min_length=1, max_length=500)
    track = serializers.PrimaryKeyRelatedField(queryset=ProgramTrack.objects.all(), allow_null=True)


class TrackDecisionResultSerializer(serializers.Serializer):
    changed = serializers.IntegerField()


class TrackChoiceSerializer(serializers.ModelSerializer):
    """A student to put in a track: what they asked for, and their average so far."""

    program_name = serializers.CharField(source="program.name_ar", read_only=True)
    plan_semester = serializers.IntegerField(read_only=True)
    track_name = serializers.CharField(source="track.name_ar", read_only=True, default=None)
    wish_name = serializers.CharField(source="track_wish.name_ar", read_only=True, default=None)
    gpa = serializers.SerializerMethodField()

    class Meta:
        model = StudentRecord
        fields = [
            "public_id",
            "university_number",
            "full_name_ar",
            "program",
            "program_name",
            "plan_semester",
            "track",
            "track_name",
            "track_wish",
            "wish_name",
            "gpa",
        ]
        read_only_fields = fields

    @extend_schema_field(serializers.DecimalField(max_digits=4, decimal_places=2, allow_null=True))
    def get_gpa(self, obj):
        gpa = self.context.get("gpas", {}).get(obj.pk)
        return None if gpa is None else str(gpa)


class ImportUploadSerializer(serializers.Serializer):
    file = serializers.FileField()


class ImportBatchSerializer(serializers.ModelSerializer):
    uploaded_by = serializers.CharField(
        source="uploaded_by.full_name_ar", read_only=True, default=DELETED_ACCOUNT
    )

    class Meta:
        model = StudentImportBatch
        fields = [
            "public_id",
            "file_name",
            "status",
            "summary",
            "uploaded_by",
            "created_at",
            "committed_at",
        ]
        read_only_fields = fields


class ImportRowSerializer(serializers.ModelSerializer):
    class Meta:
        model = StudentImportRow
        fields = ["row_no", "action", "normalized", "changes", "errors"]
        read_only_fields = fields


class PromotionStudentSerializer(serializers.Serializer):
    public_id = serializers.UUIDField()
    university_number = serializers.CharField()
    full_name_ar = serializers.CharField()
    program_name = serializers.CharField()
    department_name = serializers.CharField()
    level = serializers.IntegerField()
    semester = serializers.IntegerField()
    to_level = serializers.IntegerField(allow_null=True)
    to_semester = serializers.IntegerField(allow_null=True)


class PromotionPreviewSerializer(serializers.Serializer):
    term = serializers.IntegerField()
    term_name = serializers.CharField()
    done_at = serializers.DateTimeField(allow_null=True)
    departments_done = serializers.IntegerField()
    students = PromotionStudentSerializer(many=True)


class PromotionRequestSerializer(serializers.Serializer):
    department = serializers.IntegerField(required=False, allow_null=True)
    exclude = serializers.ListField(child=serializers.UUIDField(), required=False, default=list)


class PromotionResultSerializer(serializers.Serializer):
    term_name = serializers.CharField()
    promoted = serializers.IntegerField()
    kept = serializers.IntegerField()
    last_semester = serializers.IntegerField()
