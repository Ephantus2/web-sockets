from rest_framework import serializers
from django.contrib.auth import get_user_model
from .models import (Conversation, Message, MessageEditHistory, MessageMention, MessageReaction, 
                     MessageBookmark, MessageAttachment, ScheduledMessage,
                     MessageTemplate, MessageReport, Story)

User = get_user_model()

class ConversationSerializer(serializers.ModelSerializer):
    participant_details = serializers.SerializerMethodField()
    participants = serializers.PrimaryKeyRelatedField(
        many=True,
        queryset=User.objects.all()
    )
    owner = serializers.PrimaryKeyRelatedField(read_only=True)
    admin_ids = serializers.SerializerMethodField()
    is_group = serializers.BooleanField(read_only=True)

    def get_admin_ids(self, obj):
        return list(
            obj.admins.values_list("id", flat=True)
        )

    def get_participant_details(self, obj):
        return [
            {
                "id": participant.id,
                "username": participant.username,
                "display_name": (
                    participant.get_full_name()
                    or participant.get_username()
                ),
            }
            for participant in obj.participants.all()
        ]
    class Meta:
        model = Conversation

        fields = [
            "id",
            "name",
            "is_group",
            "participants",
            "participant_details",
            "owner",
            "admin_ids",
            "created_at",
            "updated_at"
        ]

        read_only_fields = [
            "id",
            "created_at",
            "uploaded_at"
        ]

class MessageAttachmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = MessageAttachment

        fields = [
            "id",
            "file",
            "original_filename",
            "content_type",
            "file_size",
            "uploaded_at"
        ]

        read_only_fields = [
            "id",
            "original_filename",
            "content_type",
            "file_size",
            "uploaded_at"
        ]

class MessageReactionSerializer(serializers.ModelSerializer):
    user = serializers.StringRelatedField(read_only=True)

    class Meta:
        model = MessageReaction
        fields = [
            "id",
            "message",
            "user",
            "emoji",
            "created_at"
        ]

        read_only_fields = [
            "id",
            "message",
            "user",
            "created_at"
        ]

class MessageMentionSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(source="user.id", read_only=True)

    username = serializers.CharField(
        source="user.username",
        read_only=True
    )

    display_name = serializers.SerializerMethodField()

    class Meta:
        model = MessageMention

        fields = ["id", "username", "display_name"]

    def get_display_name(self, obj):
        return obj.user.get_full_name().strip() or obj.user.username

class MessageSerializer(serializers.ModelSerializer):
    content = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=5000
    )
    sender = serializers.StringRelatedField(read_only=True)
    read_by=serializers.SerializerMethodField()
    delivered_to = serializers.SerializerMethodField()
    reactions = MessageReactionSerializer(
        many=True,
        read_only=True
    )
    attachments = MessageAttachmentSerializer(
        many=True,
        read_only=True
    )
    is_pinned = serializers.BooleanField(read_only=True)
    pinned_at = serializers.DateTimeField(read_only=True)
    pinned_by = serializers.StringRelatedField(read_only=True)

    forwarded_from = serializers.PrimaryKeyRelatedField(
        read_only=True
    )

    forwarded_by = serializers.StringRelatedField(
        read_only=True
    )

    forwarded_sender = serializers.CharField(
        source="forwarded_from.sender.username",
        read_only=True,
        allow_null=True
    )

    reply_to = serializers.PrimaryKeyRelatedField(
        read_only=True
    )
    reply_sender = serializers.CharField(
        source="reply_to.sender.username",
        read_only=True,
        allow_null=True
    )
    reply_content = serializers.CharField(
        source="reply_to.content",
        read_only=True,
        allow_null=True
    )

    story_reply_to = serializers.PrimaryKeyRelatedField(
        queryset=Story.objects.all(),
        required=False,
        allow_null=True,
        write_only=True
    )

    story_reply_id = serializers.IntegerField(
        source="story_reply_to.id",
        read_only=True,
        allow_null=True
    )

    story_reply_url = serializers.CharField(
        source="story_reply_to.media_url",
        read_only=True,
        allow_null=True
    )

    story_reply_type = serializers.CharField(
        source="story_reply_to.media_type",
        read_only=True,
        allow_null=True
    )

    story_reply_caption = serializers.CharField(
        source="story_reply_to.caption",
        read_only=True,
        allow_null=True
    )

    story_reply_owner = serializers.CharField(
        source="story_reply_to.user.username",
        read_only=True,
        allow_null=True
    )

    mentions = MessageMentionSerializer(
        many=True,
        read_only=True
    )


    class Meta:
        model = Message
        fields = [
            "id",
            "conversation",
            "sender",
            "content",
            "created_at",
            "read_by",
            "delivered_to",
            "is_edited",
            "edited_at",
            "is_deleted",
            "deleted_at",
            "reactions",
            "attachments",
            "is_pinned",
            "pinned_at",
            "pinned_by",
            "forwarded_from",
            "forwarded_by",
            "forwarded_sender",
            "reply_to",
            "reply_sender",
            "reply_content",
            "story_reply_to",
            "story_reply_id",
            "story_reply_url",
            "story_reply_type",
            "story_reply_caption",
            "story_reply_owner",
            "mentions",
        ]

        read_only_fields = [
            "id",
            "conversation",
            "sender",
            "created_at",
            "read_by",
            "is_edited",
            "edited_at",
            "is_deleted",
            "deleted_at",
            "forwarded_from",
            "forwarded_by",
            "forwarded_sender",
            "reply_to",
            "reply_sender",
            "reply_content",
            "story_reply_id",
            "story_reply_url",
            "story_reply_type",
            "story_reply_caption",
            "story_reply_owner",
        ]

    def validate(self, attrs):
        content = attrs.get("content", "")

        attachments = self.initial_data.get("attachments", [])

        request = self.context.get("request")

        uploaded_files = (
            request.FILES.getlist("files")
            if request else []
        )

        if not content.strip() and not attachments and not uploaded_files:
            raise serializers.ValidationError({
                "content": "A message must contain text or an attachment."
            })

        story = attrs.get("story_reply_to")

        if story:
            from django.utils import timezone

            if story.expires_at <= timezone.now():
                raise serializers.ValidationError({
                    "story_reply_to": "This story has expired."
                })

            request = self.context.get("request")

            if request and story.user_id == request.user.id:
                raise serializers.ValidationError({
                    "story_reply_to": "You cannot reply to your own story."
                })

        return attrs

    def get_read_by(self, obj):
        return [
            receipt.user.username for receipt in obj.read_receipts.all()
        ]

    def get_delivered_to(self, obj):
        return [
            receipt.user.username
            for receipt in obj.delivery_receipts.all()
        ]
    

class MessageEditHistorySerializer(serializers.ModelSerializer):
    edited_by = serializers.CharField(
        source="edited_by.username",
        read_only=True,
        allow_null = True
    )

    class Meta:
        model = MessageEditHistory
        fields = [
            "id",
            "previous_content",
            "edited_by",
            "edited_at"
        ]

        read_only_fields = fields

class MessageBookmarkSerializer(serializers.ModelSerializer):
    message = MessageSerializer(read_only=True)

    class Meta:
        model = MessageBookmark
        fields = [
            "id",
            "message",
            "created_at",
        ]

        read_only_fields = ["id", "created_at"]



from django.utils import timezone
from .models import Poll, PollOption, PollVote

class PollOptionSerializer(serializers.ModelSerializer):
    vote_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = PollOption
        fields = ["id", "text", "vote_count"]

class PollSerializer(serializers.ModelSerializer):
    options = PollOptionSerializer(many=True, read_only=True)
    created_by = serializers.IntegerField(
        source="created_by_id",
        read_only=True
    )

    total_votes = serializers.IntegerField(read_only=True)
    current_user_vote = serializers.SerializerMethodField()
    is_closed = serializers.SerializerMethodField()

    class Meta:
        model = Poll
        fields = [
            "id",
            "conversation",
            "created_by",
            "question",
            "options",
            "total_votes",
            "current_user_vote",
            "is_closed",
            "closes_at",
            "created_at",
        ]

        read_only_fields = fields

    def get_is_closed(self, poll):
        if poll.is_closed:
            return True

        if poll.closes_at and poll.closes_at <= timezone.now():
            return True

        return False

    def get_current_user_vote(self, poll):
        request = self.context.get("request")

        if request is None or not request.user.is_authenticated:
            return None

        # The queryset can prefetch the current user's vote

        current_votes = getattr(
            poll,
            "current_user_votes",
            None,
        )

        if current_votes is not None:
            if not current_votes:
                return None

            return current_votes[0].option_id

        vote = poll.votes.filter(
            user=request.user,
        ).only("option_id").first()

        if vote is None:
            return None

        return vote.option_id

class PollCreateSerializer(serializers.Serializer):
    question = serializers.CharField(
        max_length=300,
        trim_whitespace=True
    )

    options = serializers.ListField(
        child=serializers.CharField(
            max_length=100,
            trim_whitespace=True,
        ),
        min_length=2,
        max_length=10,
    )

    closes_at = serializers.DateTimeField(
        required=False,
        allow_null=True
    )

    def validate_question(self, value):
        if not value.strip():
            raise serializers.ValidationError(
                "The poll question cannot be empty."
            )
        return value.strip()

    def validate_options(self, options):
        cleaned_options = [
            option.strip()
            for option in options
        ]

        if any(not option for option in cleaned_options):
            raise serializers.ValidationError(
                "Poll options cannot be empty."
            )

        normalized_options = [
            option.casefold()
            for option in cleaned_options
        ]

        if len(normalized_options) != len(set(normalized_options)):
            raise serializers.ValidationError(
                "Poll options must be unique."
            )

        return cleaned_options

    def validate_closes_at(self, value):
        if value is not None and value <= timezone.now():
            raise serializers.ValidationError(
                "The closing time must be in the future"
            )

        return value


class PollVoteSerializer(serializers.Serializer):
    option_id = serializers.IntegerField(min_value=1)

class ScheduledMessageSerializer(serializers.ModelSerializer):
    sender = serializers.StringRelatedField(read_only=True)

    class Meta:
        model = ScheduledMessage

        fields = [
            "id",
            "conversation",
            "sender",
            "content",
            "scheduled_for",
            "status",
            "sent_message",
            "sent_at",
            "created_at",
            "updated_at"
        ]

        read_only_fields = fields

class ScheduledMessageWriteSerializer(serializers.Serializer):
    content = serializers.CharField(
        max_length=5000,
        trim_whitespace=True
    )

    scheduled_for = serializers.DateTimeField()

    def validate_content(self, value):
        if not value.strip():
            raise serializers.ValidationError(
                "Scheduled message content cannot e empty.")

        return value.strip()

    def validate_scheduled_for(self, value):
        if value <= timezone.now():
            raise serializers.ValidationError("The scheduled time must be in the future.")
        return value


class MessageTemplateSerializer(serializers.ModelSerializer):
    class Meta:
        model = MessageTemplate

        fields = [
            "id",
            "user",
            "title",
            "content",
            "created_at",
            "updated_at",
        ]

        read_only_fields = [
            "id",
            "user",
            "created_at",
            "updated_at"
        ]

    def validate_title(self, value):
        value = value.strip()

        if not value:
            raise serializers.ValidationError(
                "Template content cannot be empty."
            )

        return value

class MessageTranslationSerializer(serializers.Serializer):
    source_language = serializers.ChoiceField(
        choices=[
            ("en", "English"),
            ("sw", "Kiswahili"),
            ("fr", "French"),
            ("es", "Spanish"),
            ("de", "German"),
            ("ar", "Arabic"),
            ("pt", "Portuguese"),
            ("it", "Italian"),
            ("hi", "Hindi"),
            ("zh", "Chinese"),
            ("ja", "japanese"),
        ]
    )

    target_language = serializers.ChoiceField(
        choices=[
            ("en", "English"),
            ("sw", "Kiswahili"),
            ("fr", "French"),
            ("es", "Spanish"),
            ("de", "German"),
            ("ar", "Arabic"),
            ("it", "Italian"),
            ("hi", "Hindi"),
            ("zh", "Chinese"),
            ("ja", "Japanese"),
        ]
    )

    def validate(self, attrs):
        if attrs["source_language"] == attrs["target_language"]:
            raise serializers.ValidationError(
                "Source and target languages must be different."
            )

        return attrs


class MessageReportCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = MessageReport

        fields = [
            "reason",
            "explanation",
        ]

    def validate_explanation(self, value):
        return value.strip()

class MessageReportSerializer(serializers.ModelSerializer):
    reporter = serializers.StringRelatedField(read_only=True)
    reviewed_by = serializers.StringRelatedField(read_only=True)

    message_content = serializers.CharField(
        source="message.content",
        read_only=True
    )

    message_sender = serializers.CharField(
        source="message.sender.username",
        read_only=True
    )

    conversation_id = serializers.IntegerField(
        source="message.conversation_id",
        read_only=True
    )

    class Meta:
        model = MessageReport
        fields = [
            "id",
            "message",
            "message_content",
            "message_sender",
            "conversation_id",
            "reporter",
            "reason",
            "explanation",
            "status",
            "reviewed_by",
            "review_note",
            "created_at",
            "reviewed_at",
        ]

        read_only_fields = fields

class MessageReportReviewSerializer(serializers.ModelSerializer):
    class Meta:
        model = MessageReport

        fields = [
            "status",
            "review_note",
        ]

    def validate_status(self, value):
        if value == MessageReport.Status.PENDING:
            raise serializers.ValidationError(
                "A reviewed report cannot be returned to pending status."
            )

        return value

    