from rest_framework import serializers
from .models import Notification, NotificationPreference

class NotificationSerializer(serializers.ModelSerializer):
    sender = serializers.StringRelatedField(read_only=True)
    story_id = serializers.SerializerMethodField()

    class Meta:
        model = Notification

        fields = [
            "id",
            "sender",
            "notification_type",
            "title",
            "message",
            "conversation",
            "story_id",
            "is_read",
            "created_at"
        ]

        read_only_fields = fields

    def get_story_id(self, obj):
        if obj.source_story_reaction_id:
            return obj.source_story_reaction.story_id

        return None

class NotificationPreferenceSerializer(serializers.ModelSerializer):
    class Meta:
        model = NotificationPreference

        fields = [
            "message_notifications",
            "mention_notifications",
            "story_reply_notifications",
            "story_reaction_notifications",
            "updated_at"
        ]

        read_only_fields = ["updated_at"]

    def to_internal_value(self, data):
        allowed_fields = {
            "message_notifications",
            "mention_notifications",
            "story_reply_notifications",
            "story_reaction_notifications"
        }

        unknown_fields = set(data.keys()) - allowed_fields

        if unknown_fields:
            raise serializers.ValidationError({
                field: "This field is not allowed."
                for field in unknown_fields
            })

        return super().to_internal_value(data)