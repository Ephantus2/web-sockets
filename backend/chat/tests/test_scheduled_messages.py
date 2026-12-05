from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone

from chat.tasks import deliver_due_scheduled_messages
from config.settings import SECURE_SSL_REDIRECT
from rest_framework.test import APIClient

from chat.models import (
    Conversation,
    Message,
    ScheduledMessage
)

from notifications.models import NotificationOutbox

User = get_user_model()

@override_settings(SECURE_SSL_REDIRECT = False)
class ScheduledMessageAPITests(TestCase):
    def setUp(self):
        self.alice = User.objects.create_user(
            username="alice",
            password="testpassword123",
        )

        self.bob = User.objects.create_user(
            username="bob",
            password="testpassword123",
        )

        self.charlie = User.objects.create_user(
            username="charlie",
            password="testpassword123"
        )

        self.conversation = Conversation.objects.create(
            name="Scheduled Message Testing",
        )

        self.conversation.participants.add(
            self.alice,
            self.bob,
        )

        self.client = APIClient()

        self.client.force_authenticate(user=self.alice)

        self.list_url = (
            f"/api/conversations/{self.conversation.id}/"
            "scheduled-messages/"
        )

    def create_scheduled_message(self, **overrides):
        data = {
            "conversation": self.conversation,
            "sender": self.alice,
            "content": "This is a scheduled message.",
            "scheduled_for": timezone.now() + timedelta(days=1),
        }

        data.update(overrides)

        return ScheduledMessage.objects.create(**data)

    # Creation

    def test_user_can_schedule_message(self):
        scheduled_for = timezone.now() + timedelta(days=1)

        response = self.client.post(
            self.list_url,
            {
                "content": "Hello Bob, this is scheduled.",
                "scheduled_for": scheduled_for.isoformat(),
            },
            format="json"
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(ScheduledMessage.objects.count(), 1)

        scheduled = ScheduledMessage.objects.get()

        self.assertEqual(scheduled.sender, self.alice)

        self.assertEqual(scheduled.conversation, self.conversation)

        self.assertEqual(
            scheduled.content,
            "Hello Bob, this is scheduled.",
        )

        self.assertEqual(
            scheduled.status,
            ScheduledMessage.Status.PENDING
        )

    def test_scheduled_message_rejects_past_time(self):
        response = self.client.post(
            self.list_url,
            {
                "content": "This message is too late.",
                "scheduled_for": (
                    timezone.now() - timedelta(minutes=5)
                ).isoformat()
            
            },
            format="json"
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(ScheduledMessage.objects.count(), 0)

    def test_scheduled_message_rejects_empty_content(self):
        response = self.client.post(
            self.list_url,
            {
                "content": "  ",
                "scheduled_for": (
                    timezone.now() + timedelta(days=1)
                )
            },

            format="json"
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(ScheduledMessage.objects.count(), 0)

    def test_non_participant_cannot_scheduled_message(self):
        self.client.force_authenticate(user=self.charlie)

        response = self.client.post(
            self.list_url,
            {
                "content": "Unauthorised message.",
                "scheduled_for": (
                    timezone.now() + timedelta(days=1)
                ).isoformat(),
            },
            format="json"
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(ScheduledMessage.objects.count(), 0)

    # Listing

    def test_user_can_list_own_messages(self):
        self.create_scheduled_message()

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)

    def test_user_cannot_see_other_users_scheduled_messages(self):
        self.create_scheduled_message(sender=self.bob)

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 0)


    # editing

    def test_user_can_edit_pending_scheduled_message(self):
        scheduled = self.create_scheduled_message()
        new_time = timezone.now() + timedelta(days=2)

        response = self.client.patch(
            f"{self.list_url}{scheduled.id}/",
            {
                "content": "Updated scheduled content.",
                "scheduled_for": new_time.isoformat(),
            },
            format="json"
        )

        self.assertEqual(response.status_code, 200)

        scheduled.refresh_from_db()
        self.assertEqual(
            scheduled.content,
            "Updated scheduled content.",
        )

        self.assertEqual(
            scheduled.status,
            ScheduledMessage.Status.PENDING
        )

    def test_user_cannot_edit_non_pending_message(self):
        scheduled = self.create_scheduled_message(
            status=ScheduledMessage.Status.SENT,
        )

        response = self.client.patch(
            f"{self.list_url}{scheduled.id}/",
            {"content": "Trying to edit a sent message."},
            format="json"
        )

        self.assertEqual(response.status_code, 400)

    # Cancelation

    def test_user_can_cancel_pending_scheduled_message(self):
        scheduled = self.create_scheduled_message()

        response = self.client.delete(
            f"{self.list_url}{scheduled.id}/",
        )

        self.assertEqual(response.status_code, 200)

        scheduled.refresh_from_db()

        self.assertEqual(
            scheduled.status,
            ScheduledMessage.Status.CANCELED
        )

        # Cancellation should preserve the database record

        self.assertTrue(
            ScheduledMessage.objects.filter(id=scheduled.id).exists()
        )


    def test_user_cannot_cancel_another_users_scheduled_message(self):
        scheduled = self.create_scheduled_message(
            sender=self.bob
        )

        response = self.client.delete(
            f"{self.list_url}{scheduled.id}/",
        )

        self.assertEqual(response.status_code, 404)

    def test_user_cannot_cancel_non_pending_message(self):
        scheduled = self.create_scheduled_message(
            status=ScheduledMessage.Status.SENT,
        )

        response = self.client.delete(
            f"{self.list_url}{scheduled.id}/",
        )

        self.assertEqual(response.status_code, 400)


@override_settings(SECURE_SSL_REDIRECT = False)
class ScheduledMessageDeliveryTests(TestCase):
    def setUp(self):
        self.alice = User.objects.create_user(
            username="alice",
            password="testpassword123",
        )

        self.bob = User.objects.create_user(
            username="bob",
            password="testpassword123"
        )

        self.conversation = Conversation.objects.create(
            name="Scheduled Delivery Testing",
        )

        self.conversation.participants.add(
            self.alice,
            self.bob,
        )

    def create_scheduled_message(self, scheduled_for=None):
        if scheduled_for is None:
            scheduled_for = timezone.now() - timedelta(minutes=1)

        return ScheduledMessage.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="This message should be delivered.",
            scheduled_for=scheduled_for
        )

    def test_due_message_is_delivered(self):
        from chat.tasks import deliver_due_scheduled_messages

        scheduled = self.create_scheduled_message()

        with patch("chat.tasks.broadcast_scheduled_message"):
            with self.captureOnCommitCallbacks(execute=True):
                delivered_count = deliver_due_scheduled_messages.run()

        self.assertEqual(delivered_count, 1)
        scheduled.refresh_from_db()
        self.assertEqual(
            scheduled.status,
            ScheduledMessage.Status.SENT
        )
        self.assertIsNotNone(scheduled.sent_message)
        self.assertIsNotNone(scheduled.sent_at)
        message = scheduled.sent_message
        self.assertEqual(message.sender, self.alice)
        self.assertEqual(message.conversation, self.conversation)
        self.assertEqual(
            message.content,
            scheduled.content
        )

    def test_delivery_creates_notification_outbox(self):
        from chat.tasks import deliver_due_scheduled_messages

        scheduled = self.create_scheduled_message()

        with patch("chat.tasks.broadcast_scheduled_message"):
            with self.captureOnCommitCallbacks(execute=True):
                deliver_due_scheduled_messages.run()

        # Reload the scheduled message to get its updated sent_message.
        scheduled.refresh_from_db()

        self.assertIsNotNone(scheduled.sent_message)

        outbox = NotificationOutbox.objects.get(
            message=scheduled.sent_message,
        )

        self.assertIn(self.bob.id, outbox.recipient_ids)

    def test_future_message_is_not_delivered(self):
        from chat.tasks import deliver_due_scheduled_messages

        scheduled = self.create_scheduled_message(
            scheduled_for=timezone.now() + timedelta(days=1),
        )

        delivered_count = deliver_due_scheduled_messages.run()

        self.assertEqual(delivered_count, 0)

        scheduled.refresh_from_db()

        self.assertEqual(
            scheduled.status,
            ScheduledMessage.Status.PENDING
        )

        self.assertIsNone(scheduled.sent_message)

        self.assertEqual(Message.objects.count(), 0)

    def test_already_delivered_message_is_not_duplicated(self):
        from chat.tasks import deliver_due_scheduled_messages

        scheduled = self.create_scheduled_message()

        with patch("chat.tasks.broadcast_scheduled_message"):
            with self.captureOnCommitCallbacks(execute=True):

                first_count = deliver_due_scheduled_messages.run()

            second_count = deliver_due_scheduled_messages.run()

        self.assertEqual(first_count, 1)
        self.assertEqual(second_count, 0)

        self.assertEqual(Message.objects.count(), 1)

        scheduled.refresh_from_db()

        self.assertEqual(
            scheduled.status,
            ScheduledMessage.Status.SENT
        )
