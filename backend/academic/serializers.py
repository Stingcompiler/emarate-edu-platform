from django.contrib.auth import get_user_model
from django.utils.translation import gettext
from rest_framework import serializers

from accounts import rbac
from accounts.rbac import Role
from organization.models import Program
from organization.serializers import TrackBriefSerializer
from students.models import StudentRecord

from .models import (
    AcademicYear,
    Course,
    CourseOffering,
    DepartmentMembership,
    Enrollment,
    OfferingInstructor,
    Term,
)

User = get_user_model()


def _dates_in_order(serializer, attrs):
    """The database refuses an end on or before the start; say so instead of a 500 (R29)."""
    instance = serializer.instance
    starts = attrs.get("starts_on", getattr(instance, "starts_on", None))
    ends = attrs.get("ends_on", getattr(instance, "ends_on", None))
    if starts and ends and ends <= starts:
        raise serializers.ValidationError({"ends_on": gettext("The end must be after the start.")})
    return attrs


class AcademicYearSerializer(serializers.ModelSerializer):
    class Meta:
        model = AcademicYear
        fields = ["id", "name", "starts_on", "ends_on", "is_current"]
        # The current year and term change together through «تعيين كحالي» (set-current).
        read_only_fields = ["is_current"]

    def validate(self, attrs):
        return _dates_in_order(self, attrs)


class TermSerializer(serializers.ModelSerializer):
    class Meta:
        model = Term
        fields = [
            "id",
            "academic_year",
            "name_ar",
            "name_en",
            "name",
            "order",
            "starts_on",
            "ends_on",
            "is_current",
            "status",
        ]
        read_only_fields = ["is_current", "name"]

    def validate_order(self, value):
        # Two semesters a year, no summer term (owner, 2026-11-05).
        if value not in (1, 2):
            raise serializers.ValidationError(gettext("The semester is 1 or 2."))
        return value

    def validate(self, attrs):
        return _dates_in_order(self, attrs)


def _in_scope(serializer, department_id: int, program_id: int | None) -> None:
    """403 before anything is compared with what the place already holds: «this code is taken»
    told a department which codes another one uses (review 2026-12-23)."""
    view = serializer.context.get("view")
    if hasattr(view, "require_scope"):
        view.require_scope(department_id, program_id)


class CourseSerializer(serializers.ModelSerializer):
    class Meta:
        model = Course
        fields = [
            "id",
            "department",
            "program",
            "code",
            "name_ar",
            "name_en",
            "name",
            "credit_hours",
            "default_level",
            "default_term_order",
            "is_active",
            "tracks",
        ]
        read_only_fields = ["name"]
        # The department is the programme's: sent or not, it is taken from the programme.
        extra_kwargs = {
            "department": {"required": False},
            "tracks": {"required": False, "allow_empty": True},
            # The database's own limits, answered as a message.
            "credit_hours": {"min_value": 1, "max_value": 12},
            "default_level": {"min_value": 1},
        }
        # The generated validators of the two code constraints would require the department:
        # the code is checked in validate() instead.
        validators = []

    def validate_program(self, value):
        if value is not None:
            _in_scope(self, value.department_id, value.pk)
        return value

    def validate_default_term_order(self, value):
        if value not in (1, 2):
            raise serializers.ValidationError(gettext("The semester is 1 or 2."))
        return value

    def validate(self, attrs):
        program = attrs.get("program", getattr(self.instance, "program", None))
        level = attrs.get("default_level", getattr(self.instance, "default_level", 1))
        # A course belongs to one programme (owner, 2026-11-13). One entered before that with
        # none keeps working until it is given one; it is never taken away again.
        if program is None and (self.instance is None or "program" in attrs):
            raise serializers.ValidationError(
                {"program": [gettext("Choose the programme this course belongs to.")]}
            )
        if program is not None:
            department = attrs.get("department")
            if department is not None and program.department_id != department.pk:
                raise serializers.ValidationError(
                    {"program": [gettext("The program belongs to another department.")]}
                )
            attrs["department"] = program.department
        code = attrs.get("code", getattr(self.instance, "code", None))
        if program is not None:
            same = Course.objects.filter(program=program, code=code)
            taken = gettext("This programme already has a course with this code.")
        else:
            # A course from before programmes, possibly moved to another department: the code
            # must be free where it goes, not where it was (review 2026-11-15, R94).
            department = attrs.get("department", self.instance.department)
            _in_scope(self, department.pk, None)
            same = Course.objects.filter(program__isnull=True, department=department, code=code)
            taken = gettext("This department already has a course with this code.")
        if same.exclude(pk=getattr(self.instance, "pk", None)).exists():
            raise serializers.ValidationError({"code": [taken]})
        # Within the programme's levels (review 2026-11-15, R93: this check had ended up under
        # the «raise» above since #296, and never ran).
        if program is not None and level > program.levels_count:
            raise serializers.ValidationError(
                {
                    "default_level": [
                        gettext("This program has %(levels_count)s levels.")
                        % {"levels_count": program.levels_count}
                    ]
                }
            )
        self._check_tracks(attrs, program, level)
        return attrs

    def _check_tracks(self, attrs, program, level) -> None:
        """A course's tracks are its programme's, and it is taught once they have started."""
        now = self.instance
        if "tracks" not in attrs and now is not None and program != now.program:
            attrs["tracks"] = []  # the programme it left had them
        tracks = attrs.get("tracks", list(now.tracks.all()) if now is not None else [])
        if not tracks:
            return
        if any(t.program_id != getattr(program, "pk", None) for t in tracks):
            raise serializers.ValidationError(
                {"tracks": [gettext("This track belongs to another programme.")]}
            )
        order = attrs.get("default_term_order", getattr(now, "default_term_order", 1))
        if 2 * (level - 1) + order < program.tracks_from_semester:
            raise serializers.ValidationError(
                {
                    "tracks": [
                        gettext(
                            "The tracks start in semester %(start)s. A course before it is for "
                            "every student."
                        )
                        % {"start": program.tracks_from_semester}
                    ]
                }
            )


class CourseImportSerializer(serializers.Serializer):
    """The file, and the digest of the preview to apply it."""

    program = serializers.PrimaryKeyRelatedField(queryset=Program.objects.all())
    file = serializers.FileField()
    digest = serializers.CharField(required=False, allow_blank=True, max_length=64)


class CourseImportChangeSerializer(serializers.Serializer):
    field = serializers.CharField()
    old = serializers.CharField()
    new = serializers.CharField()


class CourseImportRowSerializer(serializers.Serializer):
    row_no = serializers.IntegerField()
    code = serializers.CharField()
    name_ar = serializers.CharField()
    action = serializers.ChoiceField(choices=["create", "update", "skip", "error"])
    credit_hours = serializers.IntegerField(allow_null=True)
    level = serializers.IntegerField(allow_null=True)
    semester = serializers.IntegerField(allow_null=True)
    tracks = serializers.ListField(child=serializers.CharField())
    stopped = serializers.BooleanField()
    changes = CourseImportChangeSerializer(many=True)
    errors = serializers.ListField(child=serializers.CharField())


class CourseImportResultSerializer(serializers.Serializer):
    applied = serializers.BooleanField()
    digest = serializers.CharField()
    create = serializers.IntegerField()
    update = serializers.IntegerField()
    skip = serializers.IntegerField()
    error = serializers.IntegerField()
    rows = CourseImportRowSerializer(many=True)


class PersonSerializer(serializers.ModelSerializer):
    # The profile photo's id, for /api/v1/photos/<id> (owner, 2026-10-30).
    photo = serializers.SlugRelatedField(slug_field="public_id", read_only=True)

    class Meta:
        model = User
        fields = ["public_id", "full_name_ar", "full_name_en", "email", "photo"]


class DirectoryPersonSerializer(PersonSerializer):
    """A person a department may add: ``kinds`` are the memberships their roles allow now
    («teacher», «ta»); empty for academic affairs who does not teach yet (review 2026-11-12)."""

    kinds = serializers.SerializerMethodField()

    class Meta(PersonSerializer.Meta):
        fields = [*PersonSerializer.Meta.fields, "kinds"]

    def get_kinds(self, user) -> list[str]:
        held = {r.role for r in user.role_assignments.all()}
        return [kind for kind, role in (("teacher", "teacher"), ("ta", "ta")) if role in held]


class InstructorSerializer(serializers.ModelSerializer):
    user = PersonSerializer(read_only=True)

    class Meta:
        model = OfferingInstructor
        fields = ["id", "user", "role"]


class CoursePersonSerializer(serializers.ModelSerializer):
    """Who teaches a course, as its students see them: the name and the picture, not the address
    they sign in with nor the account's id."""

    photo = serializers.SlugRelatedField(slug_field="public_id", read_only=True)

    class Meta:
        model = User
        fields = ["full_name_ar", "full_name_en", "photo"]


class CourseInstructorSerializer(serializers.ModelSerializer):
    user = CoursePersonSerializer(read_only=True)

    class Meta:
        model = OfferingInstructor
        fields = ["id", "user", "role"]


class InstructorAddSerializer(serializers.Serializer):
    user = serializers.SlugRelatedField(slug_field="public_id", queryset=User.objects.all())
    role = serializers.ChoiceField(choices=OfferingInstructor.Kind.choices)
    # Someone from outside the course's programme joins it in the same step.
    join = serializers.BooleanField(default=False)


class InstructorCandidateSerializer(PersonSerializer):
    """Someone who may teach a course; ``member``: already on its programme's staff."""

    member = serializers.BooleanField()

    class Meta(PersonSerializer.Meta):
        fields = [*PersonSerializer.Meta.fields, "member"]


class CourseSummarySerializer(serializers.ModelSerializer):
    program_name = serializers.CharField(source="program.name_ar", read_only=True, default=None)
    tracks = TrackBriefSerializer(many=True, read_only=True)

    class Meta:
        model = Course
        fields = [
            "id",
            "program",
            "program_name",
            "code",
            "name_ar",
            "name_en",
            "name",
            "credit_hours",
            "default_level",
            "default_term_order",
            "tracks",
        ]


class OfferingSerializer(serializers.ModelSerializer):
    course_detail = CourseSummarySerializer(source="course", read_only=True)
    instructors = InstructorSerializer(many=True, read_only=True)
    enrolled_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = CourseOffering
        fields = [
            "id",
            "public_id",
            "course",
            "course_detail",
            "term",
            "section",
            "capacity",
            "ta_can_grade",
            "ta_can_notify",
            "status",
            "instructors",
            "enrolled_count",
        ]

    def validate_course(self, value):
        _in_scope(self, value.department_id, value.program_id)
        return value

    def validate(self, attrs):
        # In a closed term no section opens: not a new one, not one moved into it, not one that
        # was closed or a draft (owner, 2026-12-25). The rest of a section stays editable, and
        # the system admin corrects anything.
        now = self.instance
        term = attrs.get("term", getattr(now, "term", None))
        opens = now is None or term.pk != now.term_id
        if attrs.get("status") == CourseOffering.Status.ACTIVE:
            opens = opens or now.status != CourseOffering.Status.ACTIVE
        user = getattr(self.context.get("request"), "user", None)
        if opens and term.is_closed and not rbac.has_role(user, Role.SYSTEM_ADMIN):
            raise serializers.ValidationError(
                {"term": [gettext("This term is closed: no course opens in it.")]}
            )
        return attrs


class TaGradingSerializer(serializers.Serializer):
    ta_can_grade = serializers.BooleanField()


class TaAnnouncingSerializer(serializers.Serializer):
    ta_can_notify = serializers.BooleanField()


class MembershipSerializer(serializers.ModelSerializer):
    user = PersonSerializer(read_only=True)
    program_name = serializers.CharField(source="program.name_ar", read_only=True, default=None)

    class Meta:
        model = DepartmentMembership
        fields = ["id", "department", "program", "program_name", "user", "kind", "created_at"]
        read_only_fields = ["department", "program", "created_at"]


class LeaderSerializer(serializers.Serializer):
    """A department's head or supervisor: the role assignment (revoked by its id) and the
    person (review 2026-11-12, the department's own page)."""

    id = serializers.IntegerField()
    role = serializers.CharField()
    role_label = serializers.CharField(source="get_role_display")
    user = PersonSerializer()


class MembershipAddSerializer(serializers.Serializer):
    user = serializers.SlugRelatedField(slug_field="public_id", queryset=User.objects.all())
    kind = serializers.ChoiceField(choices=DepartmentMembership.Kind.choices)
    # The programme of this department the person joins (owner, 2026-11-13: staff are linked
    # to programmes). Left out, a department with one programme means that one.
    program = serializers.PrimaryKeyRelatedField(
        queryset=Program.objects.all(), required=False, allow_null=True
    )


class StudentSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = StudentRecord
        fields = ["public_id", "university_number", "full_name_ar", "full_name_en", "level"]


class EnrollmentSerializer(serializers.ModelSerializer):
    student = StudentSummarySerializer(source="student_record", read_only=True)
    offering_detail = OfferingSerializer(source="offering", read_only=True)

    class Meta:
        model = Enrollment
        fields = ["id", "offering", "offering_detail", "student", "status", "source", "created_at"]
        read_only_fields = ["status", "source", "created_at"]


class EnrollmentCreateSerializer(serializers.Serializer):
    offering = serializers.PrimaryKeyRelatedField(queryset=CourseOffering.objects.all())
    student_record = serializers.SlugRelatedField(
        slug_field="public_id", queryset=StudentRecord.objects.all()
    )


class BulkEnrollSerializer(serializers.Serializer):
    term = serializers.PrimaryKeyRelatedField(queryset=Term.objects.all())
    program = serializers.PrimaryKeyRelatedField(queryset=Program.objects.all())
    level = serializers.IntegerField(min_value=1, max_value=10)


class BulkEnrollResultSerializer(serializers.Serializer):
    offerings = serializers.IntegerField()
    students = serializers.IntegerField()
    created = serializers.IntegerField()
    already_enrolled = serializers.IntegerField()


class CourseTrackSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name_ar = serializers.CharField()


class MyCourseSerializer(serializers.Serializer):
    """One course on the student's or teacher's list for the current term."""

    offering_id = serializers.IntegerField(source="pk")
    public_id = serializers.UUIDField()
    code = serializers.CharField(source="course.code")
    name_ar = serializers.CharField(source="course.name_ar")
    name_en = serializers.CharField(source="course.name_en")
    credit_hours = serializers.IntegerField(source="course.credit_hours")
    section = serializers.CharField()
    term = serializers.CharField(source="term.name_ar")
    # Whose course it is: its programme, its place in the plan, and the tracks that take it (none:
    # all do). A teacher tells two courses apart by them (owner, 2026-12-28).
    program_id = serializers.IntegerField(source="course.program_id", allow_null=True)
    program_name = serializers.CharField(
        source="course.program.name_ar", allow_null=True, default=None
    )
    level = serializers.IntegerField(source="course.default_level")
    semester = serializers.IntegerField(source="course.default_term_order")
    tracks = CourseTrackSerializer(source="course.tracks", many=True)
    my_role = serializers.CharField()
    # What a TA may do in this offering (docs/03 §3.9); ignored for other roles.
    ta_can_grade = serializers.BooleanField()
    ta_can_notify = serializers.BooleanField()
    instructors = CourseInstructorSerializer(many=True)
    # Active enrolments, for the course card (owner, 2026-10-30: more detail on «موادي»).
    students_count = serializers.IntegerField(default=0)
