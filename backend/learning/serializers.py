from django.utils.translation import gettext
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from academic.models import CourseOffering
from files.models import StoredFile, VideoAsset
from files.serializers import StoredFileSerializer, VideoSerializer

from .models import (
    Assignment,
    AssignmentLinkField,
    Lecture,
    LectureResource,
    Submission,
    SubmissionGrade,
    SubmissionVersion,
)

SUBMISSION_TYPES = ["text", "file", "link"]
RULE_TYPES = ["submitted", "on_time", "min_files", "has_link", "min_words"]


class ResourceSerializer(serializers.ModelSerializer):
    file = StoredFileSerializer(read_only=True)
    video = VideoSerializer(read_only=True)

    class Meta:
        model = LectureResource
        fields = ["id", "kind", "title", "order", "url", "file", "video"]
        read_only_fields = fields


class ResourceCreateSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=LectureResource.Kind.choices)
    title = serializers.CharField(max_length=200)
    order = serializers.IntegerField(min_value=1, default=1)
    url = serializers.URLField(required=False, allow_blank=True, default="")
    file = serializers.SlugRelatedField(
        slug_field="public_id", queryset=StoredFile.objects.all(), required=False, allow_null=True
    )
    video = serializers.SlugRelatedField(
        slug_field="public_id", queryset=VideoAsset.objects.all(), required=False, allow_null=True
    )


class LecturePowersSerializer(serializers.Serializer):
    delete = serializers.BooleanField()
    assignments = serializers.IntegerField()
    submissions = serializers.IntegerField()
    files = serializers.IntegerField()
    videos = serializers.IntegerField()


class LectureSerializer(serializers.ModelSerializer):
    offering = serializers.PrimaryKeyRelatedField(queryset=CourseOffering.objects.all())
    resources = ResourceSerializer(many=True, read_only=True)
    views_count = serializers.SerializerMethodField(
        help_text="Students who opened the lecture; staff of the course only, else null."
    )
    can = serializers.SerializerMethodField()

    @extend_schema_field(LecturePowersSerializer(allow_null=True))
    def get_can(self, lecture):
        """On the lecture's own page only, for whoever may delete it: what deleting it takes
        with it (owner, 2026-11-16)."""
        if not self.context.get("powers"):
            return None
        from . import access, services

        user = self.context["request"].user
        found = access.for_offering(user, lecture.offering)
        if not found.can_delete(user, lecture):
            return None
        return {"delete": True, **services.lecture_holds(lecture)}

    def get_views_count(self, lecture) -> int | None:
        staff = self.context.get("staff_offerings")
        if staff is None or lecture.offering_id not in staff:
            return None
        return getattr(lecture, "views_total", None)

    class Meta:
        model = Lecture
        fields = [
            "public_id",
            "offering",
            "title_ar",
            "title_en",
            "description",
            "order",
            "type",
            "is_published",
            "published_at",
            "resources",
            "views_count",
            "can",
            "created_at",
        ]
        read_only_fields = ["public_id", "is_published", "published_at", "resources", "created_at"]


class LectureReorderSerializer(serializers.Serializer):
    offering = serializers.PrimaryKeyRelatedField(queryset=CourseOffering.objects.all())
    lectures = serializers.ListField(child=serializers.UUIDField(), allow_empty=False)


class LinkFieldSerializer(serializers.ModelSerializer):
    class Meta:
        model = AssignmentLinkField
        fields = ["label", "required", "url_pattern"]


class RubricRuleSerializer(serializers.Serializer):
    type = serializers.ChoiceField(choices=RULE_TYPES)
    points = serializers.DecimalField(max_digits=6, decimal_places=2, min_value=0)
    count = serializers.IntegerField(min_value=1, required=False)
    label = serializers.CharField(required=False)


class MySubmissionSummarySerializer(serializers.Serializer):
    public_id = serializers.UUIDField()
    submitted_at = serializers.DateTimeField()
    is_late = serializers.BooleanField()
    graded = serializers.BooleanField()
    score = serializers.DecimalField(max_digits=7, decimal_places=2, allow_null=True)


class AssignmentPowersSerializer(serializers.Serializer):
    delete = serializers.BooleanField()
    delete_submissions = serializers.BooleanField()
    submissions = serializers.IntegerField()


class AssignmentSerializer(serializers.ModelSerializer):
    offering = serializers.PrimaryKeyRelatedField(queryset=CourseOffering.objects.all())
    lecture = serializers.SlugRelatedField(
        slug_field="public_id", queryset=Lecture.objects.all(), required=False, allow_null=True
    )
    submission_types = serializers.ListField(
        child=serializers.ChoiceField(choices=SUBMISSION_TYPES), allow_empty=True, required=False
    )
    allowed_extensions = serializers.ListField(
        child=serializers.CharField(max_length=10), required=False
    )
    link_fields = LinkFieldSerializer(many=True, required=False)
    course_code = serializers.CharField(source="offering.course.code", read_only=True)
    course_name = serializers.CharField(source="offering.course.name_ar", read_only=True)
    studied = serializers.SerializerMethodField()
    mine = serializers.SerializerMethodField()
    can = serializers.SerializerMethodField()

    class Meta:
        model = Assignment
        fields = [
            "public_id",
            "offering",
            "course_code",
            "course_name",
            "studied",
            "mine",
            "can",
            "lecture",
            "title",
            "description",
            "type",
            "opens_at",
            "due_at",
            "late_until",
            "late_policy",
            "late_penalty_percent",
            "max_grade",
            "submission_types",
            "allowed_extensions",
            "max_file_size_mb",
            "max_files",
            "allow_resubmission",
            "grading_mode",
            "rubric",
            "link_fields",
            "status",
            "created_at",
        ]
        read_only_fields = ["public_id", "status", "created_at"]

    def get_studied(self, obj) -> bool:
        """Whether the caller studies the course, so the assignment is theirs to hand in."""
        return obj.offering_id in self.context.get("studied", ())

    @extend_schema_field(MySubmissionSummarySerializer(allow_null=True))
    def get_mine(self, obj):
        """The signed-in student's own submission (prefetched by the view); null for staff."""
        mine = getattr(obj, "my_submissions", None)
        if not mine:
            return None
        submission = mine[0]
        grade = getattr(submission, "grade", None)
        approved = grade is not None and grade.status == "approved"
        return {
            "public_id": submission.public_id,
            "submitted_at": submission.first_submitted_at,
            "is_late": submission.is_late,
            "graded": approved,
            "score": grade.final_score if approved else None,
        }

    @extend_schema_field(AssignmentPowersSerializer(allow_null=True))
    def get_can(self, obj):
        """On the assignment's own page only (the view says so): may the caller delete it, and
        delete a student's submission (owner, 2026-11-16)? And how many have submitted."""
        if not self.context.get("powers"):
            return None
        from . import access

        user = self.context["request"].user
        found = access.for_offering(user, obj.offering)
        return {
            "delete": found.can_delete(user, obj),
            "delete_submissions": found.delete_submissions,
            "submissions": obj.submissions.count(),
        }

    def validate_rubric(self, value):
        rules = value.get("rules", []) if isinstance(value, dict) else None
        if rules is None:
            raise serializers.ValidationError(gettext('Use {"rules": [...]}.'))
        checked = RubricRuleSerializer(data=rules, many=True)
        checked.is_valid(raise_exception=True)
        return {"rules": [{**r, "points": str(r["points"])} for r in checked.validated_data]}

    def validate(self, attrs):
        get = lambda name: attrs.get(name, getattr(self.instance, name, None))  # noqa: E731
        due, late_until = get("due_at"), get("late_until")
        policy = get("late_policy")
        if policy and policy != "none" and not late_until:
            # Late work needs an end: without one the server took it forever while the page
            # said «أُغلق التسليم» (review 2026-11).
            raise serializers.ValidationError(
                {"late_until": [gettext("Set the last date for late work.")]}
            )
        if late_until and due and late_until < due:
            raise serializers.ValidationError(
                {"late_until": [gettext("Must be after the due date.")]}
            )
        opens = get("opens_at")
        if opens and due and opens >= due:
            raise serializers.ValidationError(
                {"opens_at": [gettext("Must be before the due date.")]}
            )
        lecture = get("lecture")
        # An assignment does not change course, whatever the request names.
        offering = self.instance.offering if self.instance else attrs.get("offering")
        if lecture and offering and lecture.offering_id != offering.pk:
            raise serializers.ValidationError(
                {"lecture": [gettext("Pick a lecture of the same course.")]}
            )
        if "submission_types" in attrs:
            attrs["submission_types"] = sorted(set(attrs["submission_types"]))
        if "allowed_extensions" in attrs:
            attrs["allowed_extensions"] = sorted(
                {e.lower().lstrip(".") for e in attrs["allowed_extensions"]}
            )
        return attrs


class VersionSerializer(serializers.ModelSerializer):
    class Meta:
        model = SubmissionVersion
        fields = ["version_no", "content", "files", "links", "submitted_at", "is_late"]
        read_only_fields = fields


class GradeSerializer(serializers.ModelSerializer):
    final_score = serializers.DecimalField(max_digits=6, decimal_places=2, read_only=True)

    class Meta:
        model = SubmissionGrade
        fields = [
            "score",
            "final_score",
            "feedback",
            "rubric_scores",
            "source",
            "status",
            "graded_at",
        ]
        read_only_fields = fields


class SubmissionStudentSerializer(serializers.Serializer):
    public_id = serializers.UUIDField()
    university_number = serializers.CharField()
    full_name_ar = serializers.CharField()


class SubmissionSerializer(serializers.ModelSerializer):
    """Read-only. Grades are written only through the grade/approve actions."""

    assignment = serializers.SlugRelatedField(slug_field="public_id", read_only=True)
    student = SubmissionStudentSerializer(source="student_record", read_only=True)
    current_version = VersionSerializer(read_only=True)
    versions_count = serializers.SerializerMethodField()
    grade = serializers.SerializerMethodField()

    class Meta:
        model = Submission
        fields = [
            "public_id",
            "assignment",
            "student",
            "first_submitted_at",
            "is_late",
            "current_version",
            "versions_count",
            "grade",
        ]
        read_only_fields = fields

    def get_versions_count(self, obj) -> int:
        # Lists annotate it (review 2026-10-25 R23: one query per student before); a single
        # submission counts its own.
        counted = getattr(obj, "versions_total", None)
        return counted if counted is not None else obj.versions.count()

    @extend_schema_field(GradeSerializer(allow_null=True))
    def get_grade(self, obj) -> dict | None:
        found = getattr(obj, "grade", None)
        if found is None:
            return None
        # Students see only approved grades; staff also see suggestions.
        if not self.context.get("staff") and found.status != SubmissionGrade.Status.APPROVED:
            return None
        return GradeSerializer(found).data


class SubmitSerializer(serializers.Serializer):
    content = serializers.CharField(required=False, allow_blank=True, default="")
    files = serializers.ListField(child=serializers.UUIDField(), required=False, default=list)
    links = serializers.DictField(child=serializers.CharField(), required=False, default=dict)


class GradeInputSerializer(serializers.Serializer):
    score = serializers.DecimalField(max_digits=6, decimal_places=2, min_value=0)
    feedback = serializers.CharField(required=False, allow_blank=True, default="")
    rubric_scores = serializers.DictField(required=False, default=dict)
