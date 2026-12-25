from django.contrib.auth import get_user_model
from django.utils.translation import gettext
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from academic.models import AcademicYear
from organization.models import Program

from . import services
from .models import (
    AdmissionCycle,
    Application,
    ApplicationDocument,
    ApplicationFormTemplate,
    ApplicationMessage,
    ApplicationStatusHistory,
    ProgramIntake,
)


class CycleSerializer(serializers.ModelSerializer):
    academic_year = serializers.PrimaryKeyRelatedField(queryset=AcademicYear.objects.all())

    class Meta:
        model = AdmissionCycle
        fields = ["id", "academic_year", "name", "opens_at", "closes_at", "is_active"]

    def validate(self, attrs):
        opens = attrs.get("opens_at", getattr(self.instance, "opens_at", None))
        closes = attrs.get("closes_at", getattr(self.instance, "closes_at", None))
        if opens and closes and closes <= opens:
            raise serializers.ValidationError(
                {"closes_at": [gettext("The cycle must close after it opens.")]}
            )
        return attrs


class TemplateSerializer(serializers.ModelSerializer):
    class Meta:
        model = ApplicationFormTemplate
        fields = ["id", "name", "version", "status", "schema", "updated_at"]
        read_only_fields = ["id", "version", "status", "updated_at"]

    def validate_schema(self, value):
        problems = services.check_schema(value)
        if problems:
            raise serializers.ValidationError(problems)
        return value


class IntakeSerializer(serializers.ModelSerializer):
    program = serializers.PrimaryKeyRelatedField(queryset=Program.objects.all())
    # A draft can still change under the same version: only a published (frozen) template is
    # offered to applicants (review 2026-10-25 R19).
    form_template = serializers.PrimaryKeyRelatedField(
        queryset=ApplicationFormTemplate.objects.filter(
            status=ApplicationFormTemplate.Status.PUBLISHED
        ),
        required=False,
        allow_null=True,
    )
    program_name = serializers.CharField(source="program.name_ar", read_only=True)
    department_name = serializers.CharField(source="program.department.name_ar", read_only=True)
    applications_count = serializers.IntegerField(read_only=True, default=None)

    def validate(self, attrs):
        intake = self.instance
        # Applications were made to this programme in this cycle: they do not move with a
        # change of either (review 2026-11-10, R74/R75). Open a new intake instead.
        if intake is not None and intake.applications.exists():
            for field in ("program", "cycle"):
                if field in attrs and attrs[field] != getattr(intake, field):
                    raise serializers.ValidationError(
                        {
                            field: [
                                gettext(
                                    "Applications were made to this intake: it keeps its "
                                    "programme and cycle. Open a new one instead."
                                )
                            ]
                        }
                    )
        # Its own window, when it has one, closes after it opens (R76; the cycle's is checked).
        opens = attrs.get("opens_at", getattr(intake, "opens_at", None))
        closes = attrs.get("closes_at", getattr(intake, "closes_at", None))
        if opens and closes and closes <= opens:
            raise serializers.ValidationError(
                {"closes_at": [gettext("The intake must close after it opens.")]}
            )
        # A stopped programme or department takes no applications (R26): it is not opened for
        # applying either, so the registrar never sees «open» where visitors see nothing (R77).
        program = attrs.get("program", getattr(intake, "program", None))
        is_open = attrs.get("is_open", getattr(intake, "is_open", True))
        if (
            program is not None
            and is_open
            and not (program.is_active and program.department.is_active)
        ):
            raise serializers.ValidationError(
                {
                    "program": [
                        gettext(
                            "This programme or its department is stopped. Reactivate it in the "
                            "academic structure first."
                        )
                    ]
                }
            )
        return attrs

    class Meta:
        model = ProgramIntake
        fields = [
            "id",
            "cycle",
            "program",
            "program_name",
            "department_name",
            "form_template",
            "is_open",
            "opens_at",
            "closes_at",
            "capacity",
            "requirements_ar",
            "requirements_en",
            "required_documents",
            "applications_count",
        ]


class PublicIntakeSerializer(serializers.ModelSerializer):
    program_name = serializers.CharField(source="program.name_ar")
    program_code = serializers.CharField(source="program.code")
    degree = serializers.CharField(source="program.get_degree_display")
    department_name = serializers.CharField(source="program.department.name_ar")
    cycle_name = serializers.CharField(source="cycle.name")
    closes_at = serializers.SerializerMethodField()
    form = serializers.SerializerMethodField()

    class Meta:
        model = ProgramIntake
        fields = [
            "id",
            "program_name",
            "program_code",
            "degree",
            "department_name",
            "cycle_name",
            "closes_at",
            "capacity",
            "requirements_ar",
            "required_documents",
            "form",
        ]

    def get_closes_at(self, obj) -> str:
        return (obj.closes_at or obj.cycle.closes_at).isoformat()

    def get_form(self, obj) -> dict | None:
        if not self.context.get("with_form"):
            return None
        template = services.template_for(obj)
        return (
            {
                "id": template.pk,
                "version": template.version,
                "schema": services.public_schema(template.schema),
            }
            if template
            else None
        )


class ApplicationHistorySerializer(serializers.ModelSerializer):
    changed_by = serializers.CharField(
        source="changed_by.full_name_ar", read_only=True, default=None
    )

    class Meta:
        model = ApplicationStatusHistory
        fields = ["from_status", "to_status", "changed_by", "note", "at"]


class ApplicationMessageSerializer(serializers.ModelSerializer):
    author = serializers.CharField(source="author.full_name_ar", read_only=True, default=None)

    class Meta:
        model = ApplicationMessage
        fields = ["id", "author", "channel", "body", "sent_at"]


class ApplicationDocumentSerializer(serializers.ModelSerializer):
    class Meta:
        model = ApplicationDocument
        fields = ["public_id", "doc_type", "name", "size", "mime", "status", "note", "created_at"]


class StaffApplicationSerializer(serializers.ModelSerializer):
    program_name = serializers.CharField(source="intake.program.name_ar", read_only=True)
    department_name = serializers.CharField(
        source="intake.program.department.name_ar", read_only=True
    )
    cycle_name = serializers.CharField(source="intake.cycle.name", read_only=True)
    assigned_registrar_name = serializers.CharField(
        source="assigned_registrar.full_name_ar", read_only=True, default=None
    )
    # For distributing: the department (to offer its registrars) and who holds it now.
    department_id = serializers.IntegerField(source="intake.program.department_id", read_only=True)
    assigned_registrar_id = serializers.UUIDField(
        source="assigned_registrar.public_id", read_only=True, default=None
    )
    university_number = serializers.CharField(
        source="student_record.university_number", read_only=True, default=None
    )
    # The programme's seats and those already accepted: a warning before accepting, never a bar.
    capacity = serializers.IntegerField(source="intake.capacity", read_only=True, default=None)
    seats_taken = serializers.IntegerField(read_only=True, default=0)
    allowed_transitions = serializers.SerializerMethodField()
    labels = serializers.SerializerMethodField()
    documents = serializers.SerializerMethodField()
    staff_fields = serializers.SerializerMethodField()
    form_schema = serializers.SerializerMethodField()
    history = ApplicationHistorySerializer(many=True, read_only=True)
    messages = ApplicationMessageSerializer(many=True, read_only=True)

    class Meta:
        model = Application
        fields = [
            "public_id",
            "reference_no",
            "full_name",
            "email",
            "phone_e164",
            "program_name",
            "department_name",
            "department_id",
            "cycle_name",
            "capacity",
            "seats_taken",
            "status",
            "answers",
            "assigned_registrar_name",
            "assigned_registrar_id",
            "submitted_at",
            "decided_at",
            "decision_note",
            "university_number",
            "allowed_transitions",
            "labels",
            "documents",
            "staff_fields",
            "form_schema",
            "staff_answers",
            "released_fields",
            "history",
            "messages",
            "created_at",
        ]
        read_only_fields = fields

    def _reviewer(self, obj) -> bool:
        user = self.context["request"].user
        return services.can_review(user, obj)

    def get_allowed_transitions(self, obj) -> list[str]:
        # The delegation switch read once per list, not per row (review 2026-11, an N+1).
        if not hasattr(self, "_delegated"):
            from organization.models import SystemSettings

            self._delegated = SystemSettings.load().delegate_decisions_to_registrars
        return services.allowed_transitions(self.context["request"].user, obj, self._delegated)

    def get_labels(self, obj) -> dict[str, str]:
        """Readable labels for answer keys and document types (the form the applicant filled)."""
        schema = obj.form_template.schema if obj.form_template_id else {}
        labels = {f["key"]: f.get("label", f["key"]) for f in services.schema_fields(schema)}
        for doc in obj.intake.required_documents:
            if doc.get("key"):
                labels.setdefault(doc["key"], doc.get("label", doc["key"]))
        return labels

    @extend_schema_field(serializers.ListField(child=serializers.DictField(), allow_null=True))
    def get_staff_fields(self, obj):
        """The form's college fields, for those who review it (owner, 2026-11-01)."""
        if not self._reviewer(obj):
            return None
        return services.staff_fields(obj)

    @extend_schema_field(serializers.DictField(allow_null=True))
    def get_form_schema(self, obj):
        """The whole form the applicant filled, for the review and the printed copy."""
        if not self._reviewer(obj) or not obj.form_template_id:
            return None
        return obj.form_template.schema

    @extend_schema_field(ApplicationDocumentSerializer(many=True, allow_null=True))
    def get_documents(self, obj):
        # Department manager/supervisor see counts and names, never the documents (docs/03 §3.6).
        if not self._reviewer(obj):
            return None
        return ApplicationDocumentSerializer(obj.documents.all(), many=True).data

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if not self._reviewer(instance):
            # Names and counts only (docs/03 §3.6): what the reviewers wrote stays with them.
            for key in (
                "answers",
                "email",
                "phone_e164",
                "messages",
                "staff_answers",
                "decision_note",
            ):
                data[key] = None
            data["history"] = [{**step, "note": ""} for step in data["history"]]
        return data


class ApplicantApplicationSerializer(serializers.ModelSerializer):
    """The applicant's view: no internal notes, no reviewer names on internal steps."""

    program_name = serializers.CharField(source="intake.program.name_ar", read_only=True)
    # From the admission cycle, never typed (spec: the year is a setting, not printed text).
    academic_year = serializers.CharField(source="intake.cycle.academic_year.name", read_only=True)
    intake = serializers.IntegerField(source="intake_id", read_only=True)
    form = serializers.SerializerMethodField()
    required_documents = serializers.JSONField(source="intake.required_documents", read_only=True)
    documents = ApplicationDocumentSerializer(many=True, read_only=True)
    history = serializers.SerializerMethodField()
    messages = serializers.SerializerMethodField()
    can_edit = serializers.SerializerMethodField()
    decision_note = serializers.SerializerMethodField()
    # The college's fields the registrar released, with their values (owner, 2026-11-01).
    released = serializers.SerializerMethodField()

    class Meta:
        model = Application
        fields = [
            "public_id",
            "reference_no",
            "intake",
            "program_name",
            "academic_year",
            "full_name",
            "email",
            "phone_e164",
            "answers",
            "status",
            "submitted_at",
            "decision_note",
            "form",
            "required_documents",
            "documents",
            "history",
            "messages",
            "can_edit",
            "released",
            "created_at",
        ]
        read_only_fields = fields

    def get_form(self, obj) -> dict | None:
        t = obj.form_template
        # Applicant fields only: staff fields stay with the college (owner, 2026-11-01).
        return (
            {"id": t.pk, "version": t.version, "schema": services.public_schema(t.schema)}
            if t
            else None
        )

    @extend_schema_field(serializers.ListField(child=serializers.DictField()))
    def get_released(self, obj):
        return services.released_answers(obj)

    def get_history(self, obj) -> list[dict]:
        return [
            {
                "to_status": h.to_status,
                "note": h.note if h.to_status == "missing_documents" else "",
                "at": h.at,
            }
            for h in obj.history.all()
        ]

    def get_messages(self, obj) -> list[dict]:
        return [
            {
                "id": m.id,
                "from_college": m.author_id is not None,
                "body": m.body,
                "sent_at": m.sent_at,
            }
            for m in obj.messages.exclude(channel=ApplicationMessage.Channel.INTERNAL)
        ]

    def get_can_edit(self, obj) -> bool:
        return obj.status in services.OPEN_FOR_APPLICANT

    def get_decision_note(self, obj) -> str:
        """The reason of a refusal, which the e-mail gives as well. A note on any other
        decision is the reviewers' own."""
        return obj.decision_note if obj.status == Application.Status.REJECTED else ""


class ApplicationUpdateSerializer(serializers.Serializer):
    full_name = serializers.CharField(max_length=200, required=False)
    phone_e164 = serializers.CharField(max_length=30, required=False, allow_blank=True)
    answers = serializers.DictField(required=False)


class ApplicationStartSerializer(serializers.Serializer):
    intake = serializers.PrimaryKeyRelatedField(
        queryset=ProgramIntake.objects.select_related("cycle", "program")
    )


class ApplicationDocumentUploadSerializer(serializers.Serializer):
    doc_type = serializers.SlugField(max_length=50)
    file = serializers.FileField()


class ApplicantBodySerializer(serializers.Serializer):
    body = serializers.CharField(max_length=4000)


class ApplicationStaffMessageSerializer(serializers.Serializer):
    body = serializers.CharField(max_length=4000)
    channel = serializers.ChoiceField(choices=["email", "internal"], default="email")


class ApplicationTransitionSerializer(serializers.Serializer):
    to = serializers.ChoiceField(choices=Application.Status.choices)
    note = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")


class ApplicationAssignSerializer(serializers.Serializer):
    registrar = serializers.SlugRelatedField(
        slug_field="public_id", queryset=get_user_model().objects.all(), allow_null=True
    )


class ApplicationDocumentReviewSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=ApplicationDocument.Status.choices)
    note = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")


class DocumentLinkSerializer(serializers.Serializer):
    url = serializers.CharField()
    expires_at = serializers.DateTimeField()


class OTPStartSerializer(serializers.Serializer):
    email = serializers.EmailField()


class OTPVerifySerializer(serializers.Serializer):
    email = serializers.EmailField()
    code = serializers.RegexField(r"^\d{6}$")
    name = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")


class VisitorTokenSerializer(serializers.Serializer):
    token = serializers.CharField()
    expires_at = serializers.DateTimeField()
    name = serializers.CharField()


class StatusOnlySerializer(serializers.Serializer):
    reference_no = serializers.CharField()
    status = serializers.CharField()
    status_label = serializers.CharField()


class RegisterApplicantSerializer(serializers.Serializer):
    """The semester of the level the new student starts in (owner, 2026-11-05)."""

    semester = serializers.ChoiceField(choices=[1, 2], default=1)


class ApplicationStaffAnswersSerializer(serializers.Serializer):
    answers = serializers.DictField()
    released = serializers.ListField(child=serializers.CharField(), required=False)
