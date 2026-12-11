from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from chat.models import Conversation, Message, ConversationMute
from notifications.models import Notification, NotificationOutbox
from notifications.tasks import create_message_notifications, dispatch_pending_notification_outbox

from unittest.mock import patch, Mock

from datetime import timedelta
from django.utils import timezone

User = get_user_model()

@override_settings(
    CHANNEL_LAYERS={
        "default": {
            "BACKEND": "channels.layers.InMemoryChannelLayer"
        }
    }
)
class NotificationOutboxTests(TestCase):
    def setUp(self):
        #create users
        self.alice = User.objects.create_user(
            username="alice",
            password="testpassword123"
        )
        self.bob = User.objects.create_user(
            username="bob",
            password="testpassword123"
        )

        # create conversation
        self.conversation = Conversation.objects.create(
            name="Notification Testing"
        )
        self.conversation.participants.add(
            self.alice,
            self.bob
        )
        #create message
        self.message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Hello Bob, testing notifications!"
        )

        # create outbox event
        self.outbox = NotificationOutbox.objects.create(
            message=self.message,
            recipient_ids=[self.bob.id]
        )

    def test_notification_is_created_successfully(self):
        result = create_message_notifications(
            self.message.id,
            [self.bob.id],
            self.outbox.id
        )
        self.assertEqual(result, 1)

        notification = Notification.objects.get(
            recipient=self.bob,
            source_message=self.message
        )

        self.assertEqual(notification.sender, self.alice)
        self.assertEqual(notification.notification_type, "MESSAGE")

        self.outbox.refresh_from_db()

        self.assertIsNotNone(self.outbox.completed_at)
        self.assertIsNone(self.outbox.failed_at)

    @patch("notifications.tasks.get_channel_layer")
    @patch("notifications.tasks.async_to_sync")
    def test_duplicate_task_does_not_create_duplicate_notifications(
        self,
        mock_async_to_sync,
        mock_get_channel_layer
        ):

        # Mock the websocket channel layer.

        mock_channel_layer = Mock()
        mock_group_send = Mock()

        mock_channel_layer.group_send = mock_group_send

        mock_get_channel_layer.return_value = mock_channel_layer

        # Return the mocked group_send function instead of
        # converting it into real asynchronous function

        mock_async_to_sync.side_effect = lambda function: function


        #first execution
        create_message_notifications(
            self.message.id,
            [self.bob.id],
            self.outbox.id
        )

        # second execution with the same message and outbox 

        create_message_notifications(
            self.message.id,
            [self.bob.id],
            self.outbox.id
        )

        # only one datbase notification  should exist

        notification_count = Notification.objects.filter(
            recipient=self.bob,
            source_message=self.message
        ).count()

        self.assertEqual(notification_count, 1)

        # The completed outbox event should only have been broadcast once.

        self.assertEqual(mock_group_send.call_count, 1)

        # The outbox must be completed.

        self.outbox.refresh_from_db()

        self.assertIsNotNone(self.outbox.completed_at)

    def test_worker_skips_recently_processing_event(self):
        # Simulate another worker currently processing this event.

        self.outbox.processing_at = timezone.now()

        self.outbox.save(
            update_fields=["processing_at"]
        )

        # Attempt to execute the same task from another worker.

        result = create_message_notifications(
            self.message.id,
            [self.bob.id],
            self.outbox.id
        )

        # The second worker must exit without processing.
        self.assertEqual(result, 0)

        # No notification should have been created

        self.assertFalse(
            Notification.objects.filter(
                recipient=self.bob,
                source_message=self.message
            ).exists()
        )

        self.assertIsNotNone(self.outbox.processing_at)

        self.assertIsNone(self.outbox.completed_at)

    @patch("notifications.tasks.get_channel_layer")
    @patch("notifications.tasks.async_to_sync")
    def test_worker_recovers_expired_procession_lease(
        self,
        mock_async_to_sync,
        mock_get_channel_layer
    ):
        # Simulate a worker that crashed seven minutes ago

        self.outbox.processing_at = (
            timezone.now() - timedelta(minutes=7)
        )

        self.outbox.save(
            update_fields=["processing_at"]
        )

        # Mock the websocket channel layer.

        mock_channel_layer = Mock()

        mock_get_channel_layer.return_value = mock_channel_layer

        mock_send = Mock()

        mock_async_to_sync.return_value = mock_send

        # Execute the task again

        result = create_message_notifications(
            self.message.id,
            [self.bob.id],
            self.outbox.id
        )

        self.assertEqual(result, 1)

        # Exactly one notification should exist.

        self.assertEqual(
            Notification.objects.filter(
                recipient=self.bob,
                source_message=self.message
            ).count(),
            1
        )

        # The recovered event must be completed.

        self.outbox.refresh_from_db()

        self.assertIsNotNone(self.outbox.completed_at)
        self.assertIsNone(self.outbox.processing_at)
        self.assertIsNone(self.outbox.failed_at)

        # One Websocket event should have been sent.

        self.assertEqual(mock_send.call_count, 1)

    @patch(
        "notifications.tasks.create_message_notifications.delay"
    )
    def test_pending_outbox_event_is_dispatched(self, mock_delay):
        result = dispatch_pending_notification_outbox()
        self.assertEqual(result, 1)

        mock_delay.assert_called_once_with(
            self.message.id,
            [self.bob.id],
            self.outbox.id
        )

        self.outbox.refresh_from_db()

        self.assertEqual(self.outbox.attempts, 1)
        self.assertIsNotNone(self.outbox.dispatched_at)
        self.assertIsNone(self.outbox.completed_at)
        self.assertEqual(self.outbox.last_error, "")

    @patch(
        "notifications.tasks.create_message_notifications.delay"
    )
    def test_dispatch_failure_is_recorded(self, mock_delay):
        # simulate broker failure
        mock_delay.side_effect = Exception(
            "Redis broker unavailable"
        )

        result = dispatch_pending_notification_outbox()

        self.assertEqual(result, 0)
        self.outbox.refresh_from_db()

        self.assertEqual(self.outbox.attempts, 1)
        self.assertIsNone(self.outbox.dispatched_at)
        self.assertIsNone(self.outbox.completed_at)
        self.assertIn(
            "Redis broker unavailable",
            self.outbox.last_error
        )
    @patch(
        "notifications.tasks.create_message_notifications.delay"
    )
    def test_exhausted_event_is_moved_to_dead_letter(self, mock_delay):
        #simulate an event that has exhausted all attempts.

        self.outbox.attempts = 10
        self.outbox.claimed_at = (
            timezone.now() - timedelta(minutes=7)
        )

        self.outbox.save(
            update_fields=["attempts", "claimed_at"]
        )

        result = dispatch_pending_notification_outbox()
        self.assertEqual(result, 0)
        self.outbox.refresh_from_db()

        self.assertIsNotNone(self.outbox.failed_at)

        self.assertIsNone(self.outbox.completed_at)
        self.assertEqual(self.outbox.attempts, 10)

        self.assertIn(
            "Maximum dispatch attempts (10) reached",
            self.outbox.last_error
        )

        mock_delay.assert_not_called()

    @patch(
        "notifications.tasks.create_message_notifications.delay"
    )
    def test_completed_event_is_not_dispatched(self, mock_delay):
        self.outbox.completed_at = timezone.now()

        self.outbox.save(
            update_fields=["completed_at"]
        )
        result = dispatch_pending_notification_outbox()

        self.assertEqual(result, 0)
        mock_delay.assert_not_called()
        self.outbox.refresh_from_db()

        self.assertIsNotNone(self.outbox.completed_at)
        self.assertEqual(self.outbox.attempts, 0)

    @patch(
        "notifications.tasks.create_message_notifications.delay"
    )
    def test_dispatcher_respects_batch_size(self, mock_delay):

        # Create two additional messages and outbox events.
        for i in range(2):
            message = Message.objects.create(
                conversation=self.conversation,
                sender=self.alice,
                content=f"Batch testing message {i}"
            )

            NotificationOutbox.objects.create(
                message=message,
                recipient_ids=[self.bob.id]
            )

        result = dispatch_pending_notification_outbox(
            batch_size=2
        )

        self.assertEqual(result, 2)

        self.assertEqual(mock_delay.call_count, 2)

    @patch(
        "notifications.tasks.create_message_notifications.delay"
    )
    def test_stale_dispatched_event_is_retried(self, mock_delay):
        # simulate a task dispatched three minutes age

        self.outbox.dispatched_at = (
            timezone.now() - timedelta(minutes=7)
        )
        self.outbox.claimed_at = timezone.now() - timedelta(minutes=7)

        self.outbox.attempts = 1

        self.outbox.save(
            update_fields=["dispatched_at", "claimed_at", "attempts"]
        )

        result = dispatch_pending_notification_outbox()

        self.assertEqual(result, 1)
        mock_delay.assert_called_once_with(
            self.message.id,
            [self.bob.id],
            self.outbox.id
        )

        self.outbox.refresh_from_db()

        self.assertEqual(self.outbox.attempts, 2)
        self.assertIsNotNone(self.outbox.dispatched_at)
        self.assertIsNone(self.outbox.completed_at)
        self.assertIsNone(self.outbox.failed_at)

    @patch(
        "notifications.tasks.get_channel_layer",
        return_value=None
    )
    def test_outbox_is_not_completed_when_channel_layer_fails(self, mock_channel_layer):
        with self.assertRaises(RuntimeError):
            create_message_notifications(
                self.message.id,
                [self.bob.id],
                self.outbox.id
            )
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.bob,
                source_message=self.message
            ).exists()
        )

        self.outbox.refresh_from_db()

        self.assertIsNone(self.outbox.completed_at)
        self.assertIsNone(self.outbox.failed_at)


    @patch("notifications.tasks.create_message_notifications.delay")
    def test_recently_claimed_event_is_not_dispatched_again(self, mock_delay):
        self.outbox.claimed_at = timezone.now()
        self.outbox.attempts = 1

        self.outbox.save(
            update_fields = ["claimed_at", "attempts"]
        )

        result = dispatch_pending_notification_outbox()

        self.assertEqual(result, 0)
        mock_delay.assert_not_called()

        self.outbox.refresh_from_db()
        self.assertEqual(self.outbox.attempts, 1)
        self.assertIsNotNone(self.outbox.claimed_at)


    @patch("notifications.tasks.create_message_notifications.delay")
    def test_expired_claim_is_recovered(self, mock_delay):
        self.outbox.claimed_at = (
            timezone.now() - timedelta(minutes=7)
        )

        self.outbox.attempts = 1

        self.outbox.save(
            update_fields=["claimed_at", "attempts"]
        )

        result = dispatch_pending_notification_outbox()
        self.assertEqual(result, 1)

        mock_delay.assert_called_once_with(
            self.message.id,
            [self.bob.id],
            self.outbox.id
        )

        self.outbox.refresh_from_db()

        self.assertEqual(self.outbox.attempts, 2)
        self.assertIsNotNone(self.outbox.claimed_at)
        self.assertIsNotNone(self.outbox.dispatched_at)
        self.assertIsNone(self.outbox.failed_at)

    @patch("notifications.tasks.get_channel_layer")
    @patch("notifications.tasks.async_to_sync")
    def test_failed_delivery_can_be_retried_successfully(
        self,
        mock_async_to_sync,
        mock_get_channel_layer
    ):
        # Simulate an available Channel layer.
        mock_channel_layer = Mock()

        mock_get_channel_layer.return_value = mock_channel_layer

        # First websocket delivery fails

        mock_send = Mock(
            side_effect=RuntimeError("Temporary WebSocket failure")
        )

        mock_async_to_sync.return_value = mock_send

        with self.assertRaises(RuntimeError):
            create_message_notifications(
                self.message.id,
                [self.bob.id],
                self.outbox.id
            )

        # The notification record was created despite delivery failure

        self.assertEqual(
            Notification.objects.filter(
                recipient=self.bob,
                source_message=self.message
            ).count(),
            1
        )

        self.outbox.refresh_from_db()

        # Failed delivery must not complete the outbox.

        self.assertIsNone(self.outbox.completed_at)

        self.assertIsNone(self.outbox.processing_at)
        self.assertIn(
            "Temporary WebSocket failure",
            self.outbox.last_error
        )

        # Allow the next delivery attempt to succeed

        mock_send.side_effect = None

        result = create_message_notifications(
            self.message.id,
            [self.bob.id],
            self.outbox.id
        )

        self.assertEqual(result, 1)

        # No duplicate notification records

        self.assertEqual(
            Notification.objects.filter(
                recipient=self.bob,
                source_message=self.message
            ).count(),
            1
        )

        # The successful retry completes the outbox.

        self.outbox.refresh_from_db()

        self.assertIsNotNone(self.outbox.completed_at)
        self.assertIsNone(self.outbox.failed_at)
        self.assertEqual(mock_send.call_count, 2)

    @patch("notifications.tasks.create_message_notifications.delay")
    def test_dispatcher_recovers_crashed_worker_event(self, mock_delay):
        stale_time = timezone.now() - timedelta(minutes=7)

        self.outbox.claimed_at = stale_time
        self.outbox.dispatches_at = stale_time
        self.outbox.processing_at = stale_time
        self.outbox.attempts = 1

        self.outbox.save(
            update_fields = [
                "claimed_at",
                "dispatched_at",
                "processing_at",
                "attempts"
            ]
        )

        dispatched_count = dispatch_pending_notification_outbox()

        self.outbox.refresh_from_db()
        self.assertEqual(dispatched_count, 1)
        self.assertEqual(mock_delay.call_count, 1)
        self.assertEqual(self.outbox.attempts, 2)
        self.assertIsNotNone(self.outbox.dispatched_at)

        self.assertEqual(self.outbox.processing_at, stale_time)

        self.assertIsNone(self.outbox.completed_at)
        self.assertIsNone(self.outbox.failed_at)

    @patch("notifications.tasks.get_channel_layer")
    @patch("notifications.tasks.async_to_sync")
    def test_partial_websocket_delivery_is_retried_without_duplicate_notifications(
        self,
        mock_async_to_sync,
        mock_get_channel_layer
    ):
        # create a third user so the event has two receipients

        Charlie = get_user_model().objects.create_user(
            username="charlie",
            password="password123"
        )

        self.outbox.recipient_ids = [
            self.bob.id,
            Charlie.id
        ]

        self.outbox.save(
            update_fields = ["recipient_ids"]
        )

        mock_get_channel_layer.return_value = Mock()

        mock_send = Mock()

        # First receipient receives the event.
        # Second recipient's first delivery fails
        # both receipients receives the retry.

        mock_send.side_effect = [
            None,
            RuntimeError("Simulated WebSocket failure"),
            None,
            None
        ]

        mock_async_to_sync.return_value = mock_send

        # First Attempt

        with self.assertRaises(RuntimeError):
            create_message_notifications(
                self.message.id,
                self.outbox.recipient_ids,
                self.outbox.id
            )

        self.outbox.refresh_from_db()

        self.assertIsNone(self.outbox.completed_at)

        self.assertIsNone(self.outbox.processing_at)

        self.assertEqual(
            Notification.objects.count(), 2
        )

        self.assertEqual(
            mock_send.call_count, 2
        )

        # SECOND ATTEMPT

        create_message_notifications(
            self.message.id,
            self.outbox.recipient_ids,
            self.outbox.id
        )

        self.outbox.refresh_from_db()

        # Both notifications records must remain unique

        self.assertEqual(Notification.objects.count(), 2)

        # Bothe recipients are attempted again

        self.assertEqual(
            mock_send.call_count,
            4
        )

        # the event should eventually complete

        self.assertIsNotNone(
            self.outbox.completed_at
        )

        self.assertIsNone(
            self.outbox.processing_at
        )

        self.assertEqual(
            self.outbox.last_error,
            ""
        )

    @patch("notifications.tasks.create_message_notifications.delay")
    def test_dispatcher_skips_event_with_active_processing_lease(
        self,
        mock_delay
    ):
        stale_time = timezone.now() - timedelta(minutes=7)
        active_processing_time = timezone.now()

        self.outbox.claimed_at = stale_time
        self.outbox.dispatched_at = stale_time
        self.outbox.processing_at = active_processing_time
        self.outbox.attempts = 1

        self.outbox.save(
            update_fields = [
                "claimed_at",
                "dispatched_at",
                "processing_at",
                "attempts"
            ]
        )

        dispatched_count = dispatch_pending_notification_outbox()
        self.outbox.refresh_from_db()

        # The dispatcher must not enqueue another task.

        self.assertEqual(dispatched_count, 0)
        mock_delay.assert_not_called()

        # Dispatch attempts must not increase

        self.assertEqual(self.outbox.attempts, 1)

        # The active worker's lease must remain untouched.

        self.assertEqual(
            self.outbox.processing_at,
            active_processing_time
        )

        self.assertIsNone(self.outbox.completed_at)
        self.assertIsNone(self.outbox.failed_at)

    @patch("notifications.tasks.create_message_notifications.delay")
    def test_active_processing_event_is_not_dead_lettered(
        self,
        mock_delay
    ):
        stale_time = timezone.now() - timedelta(minutes=7)
        active_processing_time = timezone.now()
        self.outbox.claimed_at = stale_time
        self.outbox.dispatched_at = stale_time
        self.outbox.processing_at = active_processing_time
        self.outbox.attempts = 10

        self.outbox.save(
            update_fields=[
                "claimed_at",
                "dispatched_at",
                "processing_at",
                "attempts"
            ]
        )

        dispatch_pending_notification_outbox()

        self.outbox.refresh_from_db()

        # The active worker's event must not be marked failed.

        self.assertIsNone(self.outbox.failed_at)

        # The active processing lease must remain intact

        self.assertEqual(
            self.outbox.processing_at,
            active_processing_time
        )

        # The dispatcher must not submit another task.

        mock_delay.assert_not_called()

        # No new attempt should be counted

        self.assertEqual(self.outbox.attempts, 10)
        self.assertIsNone(self.outbox.completed_at)

    @patch("notifications.tasks.get_channel_layer")
    def test_muted_recipient_receives_no_notification(
        self,
        mock_get_channel_layer
    ):
        ConversationMute.objects.create(
            user=self.bob,
            conversation=self.conversation
        )

        result = create_message_notifications(
            self.message.id,
            [self.bob.id],
            self.outbox.id
        )

        self.assertEqual(result, 0)

        self.assertFalse(
            Notification.objects.filter(
                recipient=self.bob,
                source_message=self.message
            ).exists()
        )

        # No Websocket broadcast should be attempted.

        mock_get_channel_layer.assert_not_called()

        self.outbox.refresh_from_db()

        # The event should still complete successfully

        self.assertIsNotNone(self.outbox.completed_at)
        self.assertIsNone(self.outbox.failed_at)
        self.assertIsNone(self.outbox.processing_at)

    @patch("notifications.tasks.get_channel_layer")
    @patch("notifications.tasks.async_to_sync")
    def test_muting_one_recipient_does_not_affect_other_recipients(
        self,
        mock_async_to_sync,
        mock_get_channel_layer
    ):
        charlie = User.objects.create_user(
            username="Charlie",
            password="testpassword123"
        )

        self.conversation.participants.add(charlie)

        ConversationMute.objects.create(
            user=self.bob,
            conversation=self.conversation
        )

        mock_channel_layer = Mock()

        mock_get_channel_layer.return_value = mock_channel_layer

        mock_send = Mock()
        mock_async_to_sync.side_effect = lambda function: mock_send

        result = create_message_notifications(
            self.message.id,
            [self.bob.id, charlie.id],
            self.outbox.id
        )

        self.assertEqual(result, 1)

        # Bob must not receive a notification.

        self.assertFalse(
            Notification.objects.filter(
                recipient=self.bob,
                source_message=self.message
            ).exists()
        )

        # Charlie must still receive one

        self.assertTrue(
            Notification.objects.filter(
                recipient=charlie,
                source_message=self.message
            ).exists()
        )

        # Only one WebSocket notification should be sent

        self.assertEqual(mock_send.call_count, 1)
        self.outbox.refresh_from_db()

        self.assertIsNotNone(self.outbox.completed_at)

    def test_mute_added_after_outbox_creation_suppresses_delivery(self):

        # The outbox event was already created in setUp()

        self.assertIsNotNone(self.outbox.id)

        # Bob mutes the conversation after the event exists

        ConversationMute.objects.create(
            user=self.bob,
            conversation=self.conversation
        )

        result = create_message_notifications(
            self.message.id,
            self.outbox.recipient_ids,
            self.outbox.id
        )

        self.assertEqual(result, 0)

        self.assertFalse(
            Notification.objects.filter(
                recipient=self.bob,
                source_message=self.message
            ).exists()
        )

        self.outbox.refresh_from_db()

        self.assertIsNotNone(self.outbox.completed_at)