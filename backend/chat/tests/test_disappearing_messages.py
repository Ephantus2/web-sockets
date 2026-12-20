from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from config.settings import MEDIA_ROOT
from chat.models import (
    Conversation,
    Message,
    MessageAttachment,
    calculate_message_expiry
)
import os

from chat.tasks import delete_expired_messages

from asgiref.sync import async_to_sync
from channels.layers import InMemoryChannelLayer

import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings

from chat.tasks import (
    delete_expired_messages,
    broadcast_expired_messages
)

User = get_user_model()

class DisappearingMessageTests(TestCase):
    def setUp(self):
        self.alice = User.objects.create_user(
            username="expiry_alice",
            password="testpassword123"
        )

        self.bob = User.objects.create_user(
            username="expiry_bob",
            password="testpassword123"
        )

        self.conversation = Conversation.objects.create(
            name="Expiry Test Conversation"
        )

        self.conversation.participants.add(
            self.alice,
            self.bob
        )

    def test_expiry_is_none_when_disappearing_messages_disabled(self):
        self.conversation.disappearing_messages = False

        expiry = calculate_message_expiry(
            self.conversation
        )

        self.assertIsNone(expiry)

    def test_24_hour_expiry_is_calculated_correctly(self):
        self.conversation.disappearing_messages = True

        self.conversation.message_expiry = "24_hours"

        before = timezone.now()

        expiry = calculate_message_expiry(
            self.conversation
        )

        after = timezone.now()

        self.assertGreaterEqual(
            expiry,
            before + timedelta(hours=24)
        )

        self.assertLessEqual(
            expiry,
            after + timedelta(hours=24)
        )

    def test_7_day_expiry_is_calculated_correctly(self):
        self.conversation.disappearing_messages = True

        self.conversation.message_expiry = "7_days"

        before = timezone.now()

        expiry = calculate_message_expiry(
            self.conversation
        )

        after = timezone.now()

        self.assertGreaterEqual(
            expiry,
            before + timedelta(days=7)
        )

        self.assertLessEqual(
            expiry,
            after + timedelta(days=7)
        )

    def test_90_day_expiry_is_calculated_correctly(self):
        self.conversation.disappearing_messages = True

        self.conversation.message_expiry = "90_days"

        before = timezone.now()

        expiry = calculate_message_expiry(
            self.conversation
        )

        after = timezone.now()

        self.assertGreaterEqual(
            expiry,
            before + timedelta(days=90)
        )

        self.assertLessEqual(
            expiry,
            after + timedelta(days=90)
        )

    def test_invalid_expiry_option_returns_none(self):
        self.conversation.disappearing_messages = True

        self.conversation.message_expiry = "invalid"

        expiry = calculate_message_expiry(
            self.conversation
        )

        self.assertIsNone(expiry)


class ExpiredMessageCleanupTests(TestCase):
    def setUp(self):
        self.alice = User.objects.create_user(
            username="cleanup_alice",
            password="testpassword"
        )

        self.bob = User.objects.create_user(
            username="cleanup_bob",
            password="testpassword123"
        )

        self.conversation = Conversation.objects.create(
            name="Cleanup Test Conversation"
        )

        self.conversation.participants.add(
            self.alice,
            self.bob
        )

    def test_expired_messages_are_deleted(self):
        expired_message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="This message should disappear.",
            expires_at=timezone.now() - timedelta(minutes=5)
        )

        with patch(
            "chat.tasks.broadcast_expired_messages"
        ) as mock_broadcast:
            with self.captureOnCommitCallbacks(execute=True):
                result = delete_expired_messages()

        self.assertEqual(result, 1)
        self.assertFalse(
            Message.objects.filter(
                id=expired_message.id
            ).exists()
        )

        mock_broadcast.assert_called_once_with([
            (
                self.conversation.id,
                expired_message.id
            )
        ])

    def test_active_messages_are_not_deleted(self):
        active_message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="This message should remain.",
            expires_at=timezone.now() + timedelta(hours=24)
        )

        result = delete_expired_messages()

        self.assertEqual(result, 0)

        self.assertTrue(
            Message.objects.filter(
                id=active_message.id
            ).exists()
        )

    def test_messages_without_expiry_are_not_deleted(self):
        permanent_message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="This message has no expiry."
        )

        result = delete_expired_messages()

        self.assertEqual(result, 0)

        self.assertTrue(
            Message.objects.filter(
                id=permanent_message.id
            ).exists()
        )

    def test_cleanup_respects_batch_size(self):
        messages = []

        for index in range(3):
            messages.append(
                Message.objects.create(
                    conversation=self.conversation,
                    sender=self.alice,
                    content=f"Expired message {index}",
                    expires_at = timezone.now() - timedelta(hours=1)
                )
            )

        result = delete_expired_messages(batch_size=2)

        self.assertEqual(result, 2)

        remaining_count = Message.objects.filter(
            id__in=[message.id for message in messages]
        ).count()

        self.assertEqual(remaining_count, 1)

    def test_cleanup_returns_zero_when_no_messages_are_expired(self):
        result = delete_expired_messages()

        self.assertEqual(result, 0)


    def test_expired_message_deletes_physical_attachment_file(self):
        with tempfile.TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                message = Message.objects.create(
                    conversation=self.conversation,
                    sender=self.alice,
                    content="Message with an expiry attachment.",
                    expires_at = timezone.now() - timedelta(minutes=5)
                )

                uploaded_file = SimpleUploadedFile(
                    "expiry_text.txt",
                    b"This file should be deleted.",
                    content_type="text/plain"
                )

                attachment = MessageAttachment.objects.create(
                    message=message,
                    file=uploaded_file,
                    original_filename="expiry_test.txt",
                    content_type="text/plain",
                    file_size=uploaded_file.size
                )

                # Capture the physical file path before deletion.

                file_path = attachment.file.path

                self.assertTrue(
                    os.path.exists(file_path)
                )

                with patch("chat.tasks.broadcast_expired_messages"):
                    with self.captureOnCommitCallbacks(execute=True):
                        result = delete_expired_messages()

        self.assertEqual(result, 1)

        # Database attachment record must be gone.

        self.assertFalse(
            MessageAttachment.objects.filter(
                id=attachment.id
            ).exists()
        )

        # Physical file must also be gone.

        self.assertFalse(
            os.path.exists(file_path)
        )

class ExpiredMessageBroadcastTests(TestCase):
    def test_expired_message_is_broadcast_to_conversation_group(self):
        channel_layer = InMemoryChannelLayer()

        # Create a channel representing a connected user.

        channel = async_to_sync(channel_layer.new_channel)()

        group_name = "chat_123"

        # Subscribe the channel to the conversation group.

        async_to_sync(channel_layer.group_add)(
            group_name,
            channel
        )

        expired_message_id = 456

        # Use the real breadcast function.

        with patch(
            "chat.tasks.get_channel_layer",
            return_value=channel_layer
        ):
            broadcast_expired_messages([
                (123, expired_message_id)
            ])

        #  Retrieve the event delivered to the channel.

        event = async_to_sync(channel_layer.receive)(channel)

        self.assertEqual(
            event["type"],
            "message_expired"
        )

        self.assertEqual(
            event["message_id"],
            expired_message_id
        )
