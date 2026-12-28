from datetime import datetime

from django.utils.translation import gettext
from rest_framework import serializers

from academic.models import CourseOffering
from accounts import rbac
from core.text import DELETED_ACCOUNT
from organization.models import Program

from .models import LiveSession


class LiveSessionSerializer(serializers.ModelSerializer):
    offering = serializers.PrimaryKeyRelatedField(
        queryset=CourseOffering.objects.all(), required=False, allow_null=True
    )
    program = serializers.PrimaryKeyRelatedField(
        queryset=Program.objects.all(), required=False, allow_null=True
    )
    join_url = serializers.URLField(write_only=True, required=False)
    host_name = serializers.CharField(
        source="host.full_name_ar", read_only=True, default=DELETED_ACCOUNT
    )
    course_code = serializers.CharField(source="offering.course.code", read_only=True, default=None)
    course_name = serializers.CharField(
        source="offering.course.name_ar", read_only=True, default=None
    )
    program_name = serializers.CharField(source="program.name_ar", read_only=True, default=None)
    can_join = serializers.SerializerMethodField()
    can_edit = serializers.SerializerMethodField()
    opens_at = serializers.SerializerMethodField()
    open_url = serializers.SerializerMethodField()

    class Meta:
        model = LiveSession
        fields = [
            "public_id",
            "scope",
            "offering",
            "course_code",
            "course_name",
            "program",
            "program_name",
            "level",
            "title",
            "provider",
            "join_url",
            "starts_at",
            "ends_at",
            "host_name",
            "status",
            "recording_url",
            "can_join",
            "can_edit",
            "opens_at",
            "open_url",
        ]
        read_only_fields = ["public_id", "status", "host_name"]

    def get_can_join(self, obj) -> bool:
        """Whether the link is theirs to open (an observer sees the session without it)."""
        return self._standing(obj) is not None

    def get_can_edit(self, obj) -> bool:
        """Whether they may change or cancel it: who schedules sessions there, until it is
        cancelled."""
        return obj.status != obj.Status.CANCELLED and self._standing(obj) == "host"

    def get_opens_at(self, obj) -> datetime:
        """From when a student may open the link."""
        from .services import JOIN_EARLY

        return obj.starts_at - JOIN_EARLY

    def get_open_url(self, obj) -> str:
        """The meeting itself, for whom /join would give it now; else empty. «انضمام» is then a
        plain link: a phone opens Zoom, Meet or Teams from a link that is tapped, not from a page
        sent there by a script after a request (owner, 2026-12-28)."""
        from .models import LiveSession
        from .services import link_is_open

        standing = self._standing(obj)
        if standing is None or obj.status == LiveSession.Status.CANCELLED:
            return ""
        return obj.join_url if standing == "host" or link_is_open(obj) else ""

    def _standing(self, obj) -> str | None:
        """«host» (manages or teaches it), «attending» (a student it is for), or neither.

        services.may_join per row cost about five queries a session on the student's «اليوم»
        (review 2026-11): a list works out the same answer from what the user attends and
        teaches, read once, and asks can_manage once per course or programme."""

        from .models import LiveSession
        from .services import _attending_q, can_manage

        request = self.context.get("request")
        if request is None:
            return None
        user = request.user
        memo = self.__dict__.setdefault("_join_memo", {})
        if not memo:
            memo["attending"] = set(
                LiveSession.objects.filter(_attending_q(user)).values_list("pk", flat=True)
            )
            memo["teaching"] = set(rbac.teaching(user).values_list("offering_id", flat=True))
            memo["manage"] = {}
            memo["manages"] = not rbac.scope_for(user, "learning.manage").none
        if obj.offering_id and obj.offering_id in memo["teaching"]:
            return "host"
        if obj.pk in memo["attending"] and not memo["manages"]:
            return "attending"
        key = ("offering", obj.offering_id) if obj.offering_id else ("program", obj.program_id)
        if key not in memo["manage"]:
            memo["manage"][key] = can_manage(user, obj)
        if memo["manage"][key]:
            return "host"
        return "attending" if obj.pk in memo["attending"] else None

    def validate(self, attrs):
        scope = attrs.get("scope", getattr(self.instance, "scope", None))
        if self.instance is None:
            if scope == "offering" and not attrs.get("offering"):
                raise serializers.ValidationError({"offering": [gettext("Choose the course.")]})
            if scope == "cohort" and not (attrs.get("program") and attrs.get("level")):
                raise serializers.ValidationError(
                    {"program": [gettext("Choose the program and level.")]}
                )
        starts = attrs.get("starts_at", getattr(self.instance, "starts_at", None))
        ends = attrs.get("ends_at", getattr(self.instance, "ends_at", None))
        if starts and ends and ends <= starts:
            raise serializers.ValidationError({"ends_at": [gettext("Must be after the start.")]})
        return attrs


class JoinSerializer(serializers.Serializer):
    url = serializers.URLField()
