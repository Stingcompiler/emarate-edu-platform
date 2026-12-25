from django.utils.translation import gettext as _
from rest_framework import serializers

from .models import College, Department, Program, ProgramTrack, SystemSettings


class CollegeSerializer(serializers.ModelSerializer):
    class Meta:
        model = College
        fields = ["id", "code", "name_ar", "name_en", "name", "is_active"]
        read_only_fields = ["name"]


class DepartmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Department
        fields = ["id", "college", "code", "name_ar", "name_en", "name", "description", "is_active"]
        read_only_fields = ["name"]
        # Left out: the platform's one college (services.the_college).
        extra_kwargs = {"college": {"required": False}}


class TrackBriefSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProgramTrack
        fields = ["id", "name_ar", "name_en"]


class ProgramTrackSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProgramTrack
        fields = ["id", "program", "name_ar", "name_en"]
        # The generated validator of the unique name would not know the programme on an edit.
        validators = []

    def validate_name_ar(self, value):
        value = " ".join(value.split())
        if not value:
            raise serializers.ValidationError(_("Enter the name."))
        return value

    def validate(self, attrs):
        program = attrs.get("program", getattr(self.instance, "program", None))
        if self.instance is not None and program != self.instance.program:
            raise serializers.ValidationError({"program": [_("A track stays in its programme.")]})
        if program.tracks_from_semester is None:
            raise serializers.ValidationError(
                {"program": [_("Choose first the semester the tracks start from.")]}
            )
        name = attrs.get("name_ar", getattr(self.instance, "name_ar", ""))
        same = program.tracks.filter(name_ar=name).exclude(pk=getattr(self.instance, "pk", None))
        if same.exists():
            raise serializers.ValidationError(
                {"name_ar": [_("This programme already has a track with this name.")]}
            )
        return attrs


class ProgramSerializer(serializers.ModelSerializer):
    department_name = serializers.CharField(source="department.name_ar", read_only=True)
    tracks = TrackBriefSerializer(many=True, read_only=True)

    class Meta:
        model = Program
        fields = [
            "id",
            "department",
            "department_name",
            "code",
            "name_ar",
            "name_en",
            "name",
            "degree",
            "levels_count",
            "duration_terms",
            "total_credit_hours",
            "description_ar",
            "description_en",
            "annual_fee_sdg",
            "annual_fee_usd",
            "outcomes_ar",
            "outcomes_en",
            "careers_ar",
            "careers_en",
            "is_active",
            "tracks_from_semester",
            "tracks",
        ]
        read_only_fields = ["name"]
        extra_kwargs = {
            # The database checks these too; without the bounds here a bad value was a 500.
            # Levels 1–5, two semesters each (owner, 2026-11-07): engineering and medicine
            # have 5 levels and 10 semesters. duration_terms follows the levels (validate).
            "levels_count": {"min_value": 1, "max_value": 5},
            "duration_terms": {"required": False, "min_value": 1, "max_value": 10},
            "total_credit_hours": {"min_value": 1, "max_value": 300},
            "annual_fee_sdg": {"min_value": 1},
            "annual_fee_usd": {"min_value": 1},
            # From the second: a programme that splits from its first semester is two programmes.
            "tracks_from_semester": {"min_value": 2, "max_value": 10},
        }

    def _check_tracks(self, attrs, levels) -> None:
        """Where the tracks start agrees with the plan, and with the courses already in them."""
        program = self.instance
        start = attrs.get("tracks_from_semester", getattr(program, "tracks_from_semester", None))
        if start is None:
            if program is not None and program.tracks.exists():
                raise serializers.ValidationError(
                    {"tracks_from_semester": [_("The programme has tracks. Delete them first.")]}
                )
            return
        if levels is not None and start > 2 * levels:
            raise serializers.ValidationError(
                {"tracks_from_semester": [_("The programme has no such semester.")]}
            )
        if program is None or start == program.tracks_from_semester:
            return
        before = [
            c
            for c in program.courses.filter(tracks__isnull=False).distinct()
            if 2 * (c.default_level - 1) + c.default_term_order < start
        ]
        if before:
            raise serializers.ValidationError(
                {
                    "tracks_from_semester": [
                        _("%(courses)s courses of the tracks are in an earlier semester.")
                        % {"courses": len(before)}
                    ]
                }
            )

    def validate(self, attrs):
        # A level is a year of two semesters: the semesters are twice the levels, whatever
        # was sent (owner, 2026-11-07).
        levels = attrs.get("levels_count", getattr(self.instance, "levels_count", None))
        if levels is not None:
            attrs["duration_terms"] = 2 * levels
        program = self.instance
        if program is not None and levels is not None and levels < program.levels_count:
            # Nobody is left above the last level (review 2026-11-10, R72): move them first.
            students = program.students.filter(level__gt=levels).count()
            courses = program.courses.filter(default_level__gt=levels).count()
            if students or courses:
                raise serializers.ValidationError(
                    {
                        "levels_count": [
                            _(
                                "%(students)s students and %(courses)s courses are in a level "
                                "above %(levels)s. Move them first."
                            )
                            % {"students": students, "courses": courses, "levels": levels}
                        ]
                    }
                )
        self._check_tracks(attrs, levels)
        return attrs

    def validate_department(self, value):
        """A programme moves to another department only while nothing hangs on it: its
        students, courses and applications are scoped by department (owner 2026-11-02)."""
        program = self.instance
        if program is None or value == program.department:
            return value
        from admissions.models import Application

        if (
            program.students.exists()
            or program.courses.exists()
            or Application.objects.filter(intake__program=program).exists()
        ):
            raise serializers.ValidationError(
                _("A programme with students, courses or applications cannot move department.")
            )
        return value


class SystemSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = SystemSettings
        fields = [
            "student_registration_requires_approval",
            "registration_requires_semester",
            "students_change_semester",
            "applications_fallback_to_head_registrar",
            "delegate_decisions_to_registrars",
            "otp_ttl_minutes",
            "otp_max_attempts",
            "max_applications_per_cycle",
            "grading_days_limit",
            "upload_min_percent",
            "planned_lectures_per_week",
            "updated_at",
        ]
        read_only_fields = ["updated_at"]
        extra_kwargs = {
            "otp_ttl_minutes": {"min_value": 2, "max_value": 60},
            "otp_max_attempts": {"min_value": 3, "max_value": 10},
            "max_applications_per_cycle": {"min_value": 1, "max_value": 10},
            "grading_days_limit": {"min_value": 1, "max_value": 30},
            "upload_min_percent": {"min_value": 10, "max_value": 100},
            "planned_lectures_per_week": {"min_value": 1, "max_value": 10},
        }
