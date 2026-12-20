from re import S

from django.db import models
from django.conf import settings
from django.db.migrations import autodetector
from django.db.models import constraints
from django.utils import timezone

from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.db import transaction

from datetime import timedelta

import secrets

import uuid

class Conversation(models.Model):
    name = models.CharField(max_length=225, blank=True, null=True)
    is_group = models.BooleanField(default=False)
    participants = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        related_name="coversation"
    )
    created_at = models.DateTimeField(
        auto_now_add=True
    )
    updated_at = models.DateTimeField(
        auto_now=True
    )

    # Disappearing message settings

    disappearing_messages = models.BooleanField(
        default=False
    )

    message_expiry = models.CharField(
        max_length=20,
        choices=[
            ("24_hours", "24 Hours"),
            ("7_days", "7 Days"),
            ("90_days", "90 Days")
        ],
        default="24_hours"
    )



    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="owned_conversation"
    )

    admins = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        blank=True,
        related_name = "admin_conversations"
    )

    def __str__(self):
        return self.name or f"Conversation {self.id}"

def calculate_message_expiry(conversation):
    """
    Calculate the expiry timestamp for a new message.
    Returns None when disappearing messages are disabled
    """

    if not conversation.disappearing_messages:
        return None

    expiry_durations = {
        "24_hours": timedelta(hours=24),
        "7_days": timedelta(days=7),
        "90_days": timedelta(days=90)
    }

    duration = expiry_durations.get(
        conversation.message_expiry
    )

    if duration is None:
        return None

    return timezone.now() + duration

class ConversationMute(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="conversation_mutes"
    )

    conversation = models.ForeignKey(
        Conversation,
        on_delete=models.CASCADE,
        related_name="mutes"
    )

    muted_at = models.DateTimeField(
        auto_now_add=True
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "conversation"],
                name="unique_user_conversation_mute"
            )
        ]

        ordering = ["-muted_at"]

    def __str__(self):
        return (
            f"{self.user} muted "
            f"conversation {self.conversation_id}"
        )

class Message(models.Model):
    conversation = models.ForeignKey(
        Conversation,
        on_delete = models.CASCADE,
        related_name = "messages"
    )

    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="sent_messages"
    )

    content = models.TextField(
        max_length=5000
    )

    client_message_id = models.CharField(
        max_length = 64,
        null = True,
        blank = True
    )
    created_at = models.DateTimeField(
        auto_now_add=True
    )

    expires_at = models.DateTimeField(
        null=True,
        blank=True,
        db_index=True
    )

    is_edited = models.BooleanField(
        default=False
    )

    edited_at = models.DateTimeField(
        null=True,
        blank=True
    )

    is_deleted = models.BooleanField(
        default=False
    )

    deleted_at = models.DateTimeField(
        null=True,
        blank=True
    )

    deleted_for = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        blank=True,
        related_name="hidden_messages"
    )

    is_pinned = models.BooleanField(
        default=False
    )
    pinned_at = models.DateTimeField(
        null=True,
        blank=True
    )
    pinned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="pinned_messages"
    )

    forwarded_from = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="forwarded_messages"
    )

    forwarded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="forwarded_messages"
    )

    reply_to = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="replies"
    )

    story_reply_to = models.ForeignKey(
        "Story",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="replies"
    )

    class Meta:
        ordering = ["created_at"]

        indexes = [
            models.Index(
                fields=["conversation", "created_at"],
                name="chat_conv_created_idx"
            )
        ]

        constraints = [
            models.UniqueConstraint(
                fields=[
                    "conversation",
                    "sender",
                    "client_message_id"
                ],
                condition=models.Q(
                    client_message_id__isnull=False
                ),
                name="chat_msg_client_id_unique"
            )
        ]

    def __str__(self):
        return f"{self.sender} - {self.conversation_id}"

class MessageMention(models.Model):
    message = models.ForeignKey(
        Message,
        on_delete=models.CASCADE,
        related_name="mentions"
    )

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="message_mentions"
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["message", "user"],
                name="unique_message_mention"
            )
        ]

        indexes = [
            models.Index(
                fields=["user", "message"],
                name="chat_user_mention_idx"
            )
        ]

    def __str__(self):
        return f"{self.user} mentioned in message {self.message_id}"
    
class MessageRead(models.Model):
    message = models.ForeignKey(
        Message,
        on_delete=models.CASCADE,
        related_name="read_receipts"
    )

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="message_reads"
    )

    read_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["message", "user"],
                name="unique_message_user_read"
            )
        ]

        indexes = [
            models.Index(
                fields=["user", "message"],
                name="chat_user_message_read_idx"
            )
        ]

        def __str__(self):
            return f"{self.user} read message {self.message_id}"

class MessageReaction(models.Model):
    message = models.ForeignKey(
        Message,
        on_delete=models.CASCADE,
        related_name="reactions"
    )

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="message_reactions"
    )

    emoji = models.CharField(max_length=32)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["message", "user", "emoji"],
                name="unique_user_message_reaction"
            )
        ]

        indexes = [
            models.Index(
                fields = ["message", "emoji"],

                name="chat_message_emoji_idx"
            )
        ]

        def __str__(self):
            return f"{self.user} reacted {self.emoji} to message {self.message_id}"


class MessageEditHistory(models.Model):
    message = models.ForeignKey(
        Message,
        on_delete=models.CASCADE,
        related_name="edit_history"
    )

    previous_content = models.TextField(
        max_length=5000
    )

    edited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="message_edits"
    )

    edited_at = models.DateTimeField(
        auto_now_add=True
    )

    class Meta:
        ordering = ["-edited_at"]

        indexes = [
            models.Index(
                fields=["message", "edited_at"],
                name="chat_msg_edit_history_idx"
            )
        ]

    def __str__(self):
        return f"Edit: history for message {self.message_id}"

class MessageBookmark(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="message_bookmarks"
    )

    message = models.ForeignKey(
        Message,
        on_delete=models.CASCADE,
        related_name="bookmarks"
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "message"],
                name="unique_user_message_bookmark"
            )
        ]

        indexes = [
            models.Index(
                fields=["user", "-created_at"],
                name="bookmark_user_date_idx"
            )
        ]

        ordering = ["-created_at"]

        def __str__(self):
            return f"{self.user} bookmarked message {self.message_id}"

class MessageAttachment(models.Model):
    message =models.ForeignKey(
        Message,
        on_delete=models.CASCADE,
        related_name="attachments"
    )

    file = models.FileField(
        upload_to="chat/attachments"
    )

    original_filename = models.CharField(
        max_length=255
    )

    content_type = models.CharField(
        max_length=100
    )
    file_size = models.PositiveBigIntegerField()

    uploaded_at = models.DateTimeField(
        auto_now_add=True
    )

    class Meta:
        ordering = ["uploaded_at"]

    def __str__(self):
        return self.original_filename

@receiver(post_delete, sender=MessageAttachment)
def delete_attachment_file(sender, instance, **kwargs):
    if instance.file:
        file_name = instance.file.name
        storage = instance.file.storage

        transaction.on_commit(
            lambda: storage.delete(file_name)
        )

class Poll(models.Model):
    conversation = models.ForeignKey(
        Conversation,
        on_delete=models.CASCADE,
        related_name = "polls"
    )

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="created_polls"
    )

    question = models.CharField(
        max_length=300
    )

    is_closed = models.BooleanField(
        default=False
    )

    closes_at = models.DateTimeField(
        null=True,
        blank=True
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    class Meta:
        ordering = ["-created_at"]

        indexes = [
            models.Index(
                fields=["conversation", "-created_at"],
                name="poll_conv_created_idx"
            )
        ]

    def __str__(self):
        return f"Poll: {self.question}"


class PollOption(models.Model):
    poll = models.ForeignKey(
        Poll,
        on_delete=models.CASCADE,
        related_name="options"
    )

    text = models.CharField(
        max_length=100
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    class Meta:
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(
                fields=["poll", "text"],
                name="unique_poll_option_text"
            )
        ]

    def __str__(self):
        return self.text

class PollVote(models.Model):
    poll = models.ForeignKey(
        Poll,
        on_delete=models.CASCADE,
        related_name="votes"
    )

    option = models.ForeignKey(
        PollOption,
        on_delete=models.CASCADE,
        related_name="votes"
    )

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="poll_votes"
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["poll", "user"],
                name="unique_user_poll_vote"
            )
        ]

        indexes = [
            models.Index(
                fields=["poll", "option"],
                name="poll_option_vote_idx"
            )
        ]

    def __str__(self):
        return (
            f"{self.user} voted in poll {self.poll_id}"
        )

class ScheduledMessage(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        SENT = "SENT", "Sent"
        CANCELED = "CANCELED", "Canceled"

    conversation = models.ForeignKey(
        Conversation,
        on_delete=models.CASCADE,
        related_name="scheduled_messages"
    )

    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete = models.CASCADE,
        related_name="scheduled_messages"
    )

    content = models.TextField(
        max_length=5000
    )

    scheduled_for = models.DateTimeField()

    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.PENDING
    )

    # Stable identifier used when creating the actual message.
    # The process delivery against duplicate creation.

    client_message_id = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False
    )

    sent_message = models.OneToOneField(
        Message,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="scheduled_source"
    )

    sent_at = models.DateTimeField(
        null=True,
        blank=True
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )

    class Meta:
        ordering = ["scheduled_for"]
        indexes = [
            models.Index(
                fields = ["status", "scheduled_for"],
                name="chat_sched_due_idx"
            )
        ]

    def __str__(self):
        return (
            f"Scheduled message {self.id} "
            f"for conversation {self.conversation_id}"
        )

class MessageTemplate(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="message_templates",
    )

    title = models.CharField(
        max_length=100,
    )

    content = models.CharField(
        max_length=5000,
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )

    class Meta:
        ordering = ["-updated_at"]
        indexes = [
            models.Index(
                fields=["user", "-updated_at"],

                name="chat_template_user_idx",
            )
        ]

    def __str__(self):
        return f"{self.title} ({self.user})"

class MessageReport(models.Model):
    class Reason(models.TextChoices):
        SPAM = "SPAM", "Spam"
        HARRASMENT = "HARASSSMENT", "Harassment or bullying"
        HATE_SPEECH = "HATE_SPEECH", "Hate speech"
        INAPPROPRIATE = "INAPPROPRIATE", "Inapprepriate"
        THREATS = "THREATS", "Threats or violence"
        SCAM = "SCAM", "Scam or fraud"
        OTHER = "OTHER", "Other"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        REVIEWED = "REVIEWED", "Reviewed"
        DISMISSED = "DISMISSED", "Dismissed"
        ACTION_TAKEN = "ACTION_TAKEN", "Action taken"

    message = models.ForeignKey(
        Message,
        on_delete=models.CASCADE,
        related_name="reports"
    )

    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="submitted_message_reports"
    )

    reason = models.CharField(
        max_length=20,
        choices=Reason.choices
    )

    explanation = models.TextField(
        max_length=1000,
        blank=True
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING
    )

    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_message_reports"
    )

    review_note = models.TextField(
        max_length=1000,
        blank=True
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    reviewed_at = models.DateTimeField(
        null=True,
        blank=True
    )

    class Meta:
        ordering = ["-created_at"]

        constraints = [
            models.UniqueConstraint(
                fields=["message", "reporter"],
                name="unique_message_reporter"
            )
        ]

        indexes = [
            models.Index(
                fields=["status", "-created_at"],
                name="msg_report_status_idx"
            ),
            models.Index(
                fields=["reporter", "-created_at"],
                name="msg_reporter_user_idx"
            )
        ]

    def __str__(self):
        return (
            f"Report #{self.id}: "
            f"{self.reason} on message {self.message_id}"
        )

class ConversationArchive(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="conversation_archives"
    )

    conversation = models.ForeignKey(
        Conversation,
        on_delete=models.CASCADE,
        related_name="archives"
    )

    archived_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "conversation"],
                name="unique_user_conversation_archive"
            )
        ]

        ordering = ["-archived_at"]

    def __str__(self):
        return (
            f"{self.user} archived "
            f"conversation {self.conversation_id}"
        )

class Story(models.Model):
    class MediaType(models.TextChoices):
        IMAGE = "IMAGE", "Image"
        VIDEO = "VIDEO", "Video"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="stories"
    )

    media_type = models.CharField(
        max_length=10,
        choices=MediaType.choices
    )

    media_url = models.URLField(
        max_length=1000
    )

    public_id = models.CharField(
        max_length=255,
        unique=True
    )

    caption = models.CharField(
        max_length=500,
        blank=True
    )

    duration = models.PositiveSmallIntegerField(
        null=True,
        blank=True
    )

    file_size = models.PositiveBigIntegerField()

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    expires_at = models.DateTimeField()

    class Meta:
        ordering = ["-created_at"]

        indexes = [
            models.Index(
                fields=["expires_at"],
                name="story_expires_idx"
            )
        ]

    def __str__(self):
        return f"Story by {self.user} ({self.media_type})"

class StoryView(models.Model):
    story = models.ForeignKey(
        Story,
        on_delete=models.CASCADE,
        related_name="views"
    )

    viewer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="viewed_stories"
    )

    viewed_at = models.DateTimeField(
        auto_now_add=True
    )

    class Meta:
        ordering = ["-viewed_at"]

        constraints = [
            models.UniqueConstraint(
                fields=["story", "viewer"],
                name="unique_story_viewer"
            )
        ]

        indexes = [
            models.Index(
                fields=["viewer", "-viewed_at"],
                name="story_viewer_time_idx"
            )
        ]

    def __str__(self):
        return f"{self.viewer} Viewed story {self.story_id}"

class StoryReaction(models.Model):
    class ReactionType(models.TextChoices):
        HEART = "❤️", "Heart"
        LAUGH = "😂", "Laugh"
        SURPRISED = "😮", "Surprised"
        SAD = "😢", "Sad"
        FIRE = "🔥", "Fire"
        CLAP = "👏", "Clap"

    story = models.ForeignKey(
        Story,
        on_delete=models.CASCADE,
        related_name="reactions"
    )

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="story_reactions"
    )

    reaction = models.CharField(
        max_length=10,
        choices=ReactionType.choices
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )

    class Meta:
        ordering = ["-updated_at"]

        constraints = [
            models.UniqueConstraint(
            fields=["story", "user"],
            name="unique_story_reaction_per_user"
        )]

        indexes = [
            models.Index(
                fields=["story", "reaction"],
                name="story_reaction_type_idx"
            )
        ]

    def __str__(self):
        return f"{self.user} reacted {self.reaction} to story {self.story_id}"

def generate_invitation_token():
    return secrets.token_urlsafe(32)

class GroupInvitation(models.Model):
    conversation = models.ForeignKey(
        Conversation,
        on_delete=models.CASCADE,
        related_name="invitations"
    )

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name = "created_group_invitation"
    )

    token = models.CharField(
        max_length=64,
        unique=True,
        default=generate_invitation_token,
        editable=False,
        db_index=True
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    expires_at = models.DateTimeField(
        null=True,
        blank=True
    )

    max_uses = models.PositiveIntegerField(
        null=True,
        blank=True
    )

    uses = models.PositiveIntegerField(
        default=0
    )

    revoked_at = models.DateTimeField(
        null=True,
        blank=True
    )

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return (
            f"Invitation for {self.conversation} "
            f"(uses: {self.uses})"
        )

    @property
    def is_expired(self):
        if not self.expires_at:
            return False
        return timezone.now() >= self.expires_at

    @property
    def is_revoked(self):
        return self.revoked_at is not None

    @property
    def has_reached_limit(self):
        if self.max_uses is None:
            return False

        return self.uses >= self.max_uses

    @property
    def is_valid(self):
        return (
            not self.is_expired
            and not self.is_revoked
            and not self.has_reached_limit
        )

class MessageDelivery(models.Model):
    message = models.ForeignKey(
        Message,
        on_delete=models.CASCADE,
        related_name="delivery_receipts"
    )

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="message_deliveries"
    )

    delivered_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["message", "user"],
                name="unique_message_user_delivery"
            )
        ]

        indexes = [
            models.Index(
                fields=["user", "message"],
                name="chat_user_message_delivery_idx"
            )
        ]

    def __str__(self):
        return f"{self.user} received message {self.message_id}"