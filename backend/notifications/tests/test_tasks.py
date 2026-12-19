from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone

from config.settings import SECURE_SSL_REDIRECT
from chat.models import (
    Conversation,
    ConversationMute,
    Message,
    MessageMention,
    Story
)

from notifications.models import (
    Notification,
    NotificationOutbox,
    NotificationPreference
)

from notifications.tasks import create_message_notifications

User = get_user_model()

@override_settings(
    SECURE_SSL_REDIRECT=False,
    PASSWORD_HASHERS = [
        "django.contrib.auth.hashers.MD5PasswordHasher"
    ],
    CHANNEL_LAYERS={
        "default": {
            "BACKEND": 
            "channels.layers.InMemoryChannelLayer"
        }
    }
)
class MessageNotificationTaskTests(TestCase):
    def setUp(self):
        self.sender = User.objects.create_user(
            username="mention_sender",
            password="testpassword"
        )

        self.mentioned_user = User.objects.create_user(
            username="mentioned_user",
            password="testpassword123"
        )

        self.normal_user = User.objects.create_user(
            username="normal_user",
            password="testpassword123"
        )

        self.muted_user = User.objects.create_user(
            username="muted_user",
            password="testpassword123"
        )

        self.conversation = Conversation.objects.create(
            name="Mention Notification Group",
            is_group=True,
            owner=self.sender
        )

        self.conversation.participants.add(
            self.sender,
            self.mentioned_user,
            self.normal_user,
            self.muted_user
        )

        self.message = Message.objects.create(
            conversation=self.conversation,
            sender=self.sender,
            content="Hello @mentioned_user"
        )

        MessageMention.objects.create(
            message=self.message,
            user=self.mentioned_user
        )

    def create_outbox(self, recipient_ids=None):
        if recipient_ids is None:
            recipient_ids = [
                self.mentioned_user.id,
                self.normal_user.id,
                self.normal_user.id
            ]

        return NotificationOutbox.objects.create(
            message=self.message,
            recipient_ids=recipient_ids
        )

    def test_mentioned_user_receives_mention_notifications(self):
        self.assertTrue(
            MessageMention.objects.filter(
                message=self.message,
                user=self.mentioned_user
            ).exists()
        )
        self.assertFalse(
            Notification.objects.filter(
                recipient=self.mentioned_user,
                source_message=self.message
            ).exists()
        )

        self.assertFalse(
            hasattr(self.mentioned_user,
                    "notification_preferences")
        )

        create_message_notifications.run(
            self.message.id,
            [
                self.mentioned_user.id,
                self.normal_user.id
            ]
        )

        notification = Notification.objects.get(
            recipient=self.mentioned_user,
            source_message=self.message
        )

        self.assertEqual(
            notification.notification_type, "MENTION"
        )

        self.assertEqual(
            notification.title,
            f"{self.sender} mentioned you."
        )

    def test_non_mentioned_participant_receives_message_notification(self):
        create_message_notifications.run(
            self.message.id,
            [
                self.mentioned_user.id,
                self.normal_user.id
            ]
        )

        notification = Notification.objects.get(
            recipient=self.normal_user,
            source_message=self.message
        )

        self.assertEqual(
            notification.notification_type,
            "MESSAGE"
        )

    def test_story_reply_takes_priority_over_mention(self):
        story = Story.objects.create(
            user=self.mentioned_user,
            media_type = Story.MediaType.IMAGE,

            media_url = "https://example.com/story.jpg",

            public_id = "test-story-001",
            file_size = 1024,
            expires_at = timezone.now() + timedelta(hours=24)
        )

        self.message.story_reply_to = story

        self.message.save(update_fields=["story_reply_to"])

        create_message_notifications.run(
            self.message.id,
            [self.mentioned_user.id]
        )

        notification = Notification.objects.get(
            recipient=self.mentioned_user,
            source_message = self.message
        )

        self.assertEqual(
            notification.notification_type,
            "STORY_REPLY"
        )

    def test_muted_participants_receives_no_notifications(self):
        ConversationMute.objects.create(
            user=self.muted_user,
            conversation=self.conversation
        )

        create_message_notifications.run(
            self.message.id,
            [
                self.mentioned_user.id,
                self.normal_user.id,
                self.muted_user.id
            ]
        )

        self.assertFalse(
            Notification.objects.filter(
                recipient=self.muted_user,
                source_message=self.message
            ).exists()
        )

    def test_preprocessing_does_not_create_duplicate_notifications(self):
        recipient_ids = [
            self.mentioned_user.id,
            self.normal_user.id
        ]

        create_message_notifications.run(
            self.message.id,
            recipient_ids
        )

        create_message_notifications.run(
            self.message.id,
            recipient_ids
        )

        self.assertEqual(
            Notification.objects.filter(
                source_message=self.message
            ).count(),
            2
        )

    def test_completed_outbox_event_cannot_be_processed_again(self):
        outbox = self.create_outbox()

        first_result = create_message_notifications.run(
            self.message.id,
            outbox.recipient_ids,
            outbox.id
        )

        second_result = create_message_notifications.run(
            self.message.id,
            outbox.recipient_ids,
            outbox.id
        )

        outbox.refresh_from_db()

        self.assertEqual(first_result, 2)

        self.assertEqual(second_result, 0)

        self.assertIsNotNone(outbox.completed_at)

        self.assertEqual(
            Notification.objects.filter(
                source_message=self.message
            ).count(),
            2
        )

    def test_disabled_message_notifications_create_no_notification(self):
        NotificationPreference.objects.create(
            user=self.normal_user,
            message_notifications=False
        )

        create_message_notifications.run(
            self.message.id,
            [self.normal_user.id]
        )

        self.assertFalse(
            Notification.objects.filter(
                recipient=self.normal_user,
                source_message=self.message
            ).exists()
        )

    def test_disabled_mentions_fall_back_to_message_notifications(self):
        NotificationPreference.objects.create(
            user=self.mentioned_user,
            mention_notifications=False,
            message_notifications=True
        )

        create_message_notifications.run(
            self.message.id,
            [self.mentioned_user.id]
        )

        notification = Notification.objects.get(
            recipient=self.mentioned_user,
            source_message=self.message
        )

        self.assertEqual(
            notification.notification_type,
            "MESSAGE"
        )

    def test_disabling_mentions_and_messages_creates_no_notifications(self):
        NotificationPreference.objects.create(
            user=self.mentioned_user,
            mention_notifications=False,
            message_notifications=False
        )

        create_message_notifications.run(
            self.message.id,
            [self.mentioned_user.id]
        )

        self.assertFalse(
            Notification.objects.filter(
                recipient=self.mentioned_user,
                source_message=self.message
            ).exists()
        )

    def test_disabled_story_reply_notifications_create_no_notification(self):
        story = Story.objects.create(
            user=self.sender,
            media_type="IMAGE",
            media_url="https://example.com/story.jpg",
            public_id="test-story-reply-nootification",
            file_size=1024,
            expires_at=timezone.now() + timedelta(hours=24)
        )

        story_reply = Message.objects.create(
            conversation=self.conversation,
            sender=self.sender,
            content="Nice story!",
            story_reply_to=story
        )

        NotificationPreference.objects.create(
            user=self.normal_user,
            story_reply_notifications=False
        )

        create_message_notifications.run(
            story_reply.id,
            [self.normal_user.id]
        )

        self.assertFalse(
            Notification.objects.filter(
                recipient=self.normal_user,
                source_message=story_reply
            ).exists()
        )