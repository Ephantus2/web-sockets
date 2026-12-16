from rest_framework import serializers
from .models import Notification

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