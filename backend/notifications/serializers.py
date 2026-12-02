from urllib.parse import urlsplit

from django.contrib.auth import get_user_model
from django.utils.translation import gettext
from rest_framework import serializers

from core.text import DELETED_ACCOUNT

from .models import Category, Channel, HRNotice, Notification, NotificationRecipient


class InboxItemSerializer(serializers.ModelSerializer):
    notification = serializers.UUIDField(source="notification.public_id", read_only=True)
    title = serializers.CharField(source="notification.title", read_only=True)
    body = serializers.CharField(source="notification.body", read_only=True)
    category = serializers.CharField(source="notification.category", read_only=True)
    priority = serializers.CharField(source="notification.priority", read_only=True)
    kind = serializers.CharField(source="notification.kind", read_only=True)
    action_url = serializers.CharField(source="notification.action_url", read_only=True)
    sender = serializers.CharField(
        source="notification.sender.full_name_ar", read_only=True, default=None
    )
    created_at = serializers.DateTimeField(source="notification.created_at", read_only=True)

    class Meta:
        model = NotificationRecipient
        fields = [
            "id",
            "notification",
            "title",
            "body",
            "category",
            "priority",
            "kind",
            "action_url",
            "sender",
            "created_at",
            "read_at",
        ]
        read_only_fields = fields


class UnreadCountSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    by_category = serializers.DictField(child=serializers.IntegerField())


class SendSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=160)
    body = serializers.CharField(max_length=2000, required=False, allow_blank=True, default="")
    category = serializers.ChoiceField(
        choices=[Category.COURSE, Category.COLLEGE, Category.RESULTS]
    )
    priority = serializers.ChoiceField(
        choices=Notification.Priority.choices, default=Notification.Priority.NORMAL
    )
    action_url = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")
    audience = serializers.JSONField()
    channels = serializers.ListField(
        child=serializers.ChoiceField(choices=Channel.choices), required=False
    )

    def validate_action_url(self, value):
        # Only links inside the portal or to https sites.
        if (
            value
            and not (value.startswith("/") and not value.startswith(("//", "/\\")))
            and not value.startswith("https://")
        ):
            raise serializers.ValidationError(
                gettext("Use a portal path (/...) or an https:// link.")
            )
        return value


class AudienceSerializer(serializers.Serializer):
    audience = serializers.JSONField()


class AudienceCountSerializer(serializers.Serializer):
    count = serializers.IntegerField()


class AudienceOptionSerializer(serializers.Serializer):
    group = serializers.ChoiceField(choices=["college", "department", "cohort", "course", "staff"])
    label = serializers.CharField()
    audience = serializers.JSONField()
    count = serializers.IntegerField()


class SentNotificationSerializer(serializers.ModelSerializer):
    read_count = serializers.IntegerField(read_only=True, default=0)
    deletion_pending = serializers.SerializerMethodField()

    def get_deletion_pending(self, obj) -> bool:
        """A deletion request waits for the system admin or supervisor (owner, 2026-11-05).
        Read once for a whole list."""
        from content import deletions

        root = self.parent if isinstance(self.parent, serializers.ListSerializer) else self
        if not hasattr(root, "_deletion_pending"):
            rows = root.instance if root is not self else [obj]
            ids = [o.pk for o in (rows if hasattr(rows, "__iter__") else [rows])]
            root._deletion_pending = deletions.pending(deletions.K.NOTIFICATION, ids)
        return obj.pk in root._deletion_pending

    class Meta:
        model = Notification
        fields = [
            "public_id",
            "title",
            "body",
            "category",
            "priority",
            "action_url",
            "audience",
            "channels",
            "recipients_count",
            "read_count",
            "created_at",
            "hidden_at",
            "deletion_pending",
        ]
        read_only_fields = fields


class PreferenceSerializer(serializers.Serializer):
    category = serializers.ChoiceField(choices=Category.choices)
    inapp = serializers.BooleanField()
    push = serializers.BooleanField()
    email = serializers.BooleanField()


class PushConfigSerializer(serializers.Serializer):
    enabled = serializers.BooleanField()
    public_key = serializers.CharField(allow_null=True)


# Web Push services of Chrome/Edge (FCM), Firefox, Safari and Windows.
PUSH_SERVICE_HOSTS = (
    "fcm.googleapis.com",
    "push.services.mozilla.com",
    "push.apple.com",
    "notify.windows.com",
)


class PushKeysSerializer(serializers.Serializer):
    p256dh = serializers.CharField(max_length=200)
    auth = serializers.CharField(max_length=100)


class PushSubscribeSerializer(serializers.Serializer):
    endpoint = serializers.URLField(max_length=500)
    keys = PushKeysSerializer()

    def validate_endpoint(self, value):
        if not value.startswith("https://"):
            raise serializers.ValidationError(gettext("Push endpoints are https URLs."))
        # Only the browsers' push services: the server POSTs to this address on every
        # notification, so an arbitrary host would let a user aim it at internal addresses.
        host = (urlsplit(value).hostname or "").lower()
        if not any(host == h or host.endswith("." + h) for h in PUSH_SERVICE_HOSTS):
            raise serializers.ValidationError(gettext("Not a browser push service."))
        return value


class PushUnsubscribeSerializer(serializers.Serializer):
    endpoint = serializers.URLField(max_length=500)


class HRNoticeSerializer(serializers.ModelSerializer):
    teacher = serializers.SlugRelatedField(
        slug_field="public_id", queryset=get_user_model().objects.all()
    )
    teacher_name = serializers.CharField(
        source="teacher.full_name_ar", read_only=True, default=DELETED_ACCOUNT
    )
    sent_by = serializers.CharField(
        source="sent_by.full_name_ar", read_only=True, default=DELETED_ACCOUNT
    )
    subject = serializers.CharField(max_length=160, required=False, allow_blank=True, default="")
    term_name = serializers.CharField(source="term.name_ar", read_only=True, default=None)

    class Meta:
        model = HRNotice
        fields = [
            "public_id",
            "teacher",
            "teacher_name",
            "sent_by",
            "topic",
            "subject",
            "body",
            "requires_ack",
            "cc_department_manager",
            "evidence",
            "term_name",
            "opened_at",
            "acknowledged_at",
            "created_at",
        ]
        read_only_fields = [
            "public_id",
            "teacher_name",
            "sent_by",
            "evidence",
            "term_name",
            "opened_at",
            "acknowledged_at",
            "created_at",
        ]
        extra_kwargs = {"requires_ack": {"default": True}}
