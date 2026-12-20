from unittest.mock import patch, AsyncMock

from asgiref.sync import async_to_sync
from channels.db import database_sync_to_async

from accounts.models import UserBlock
from channels.testing import WebsocketCommunicator

from django.contrib.auth import get_user_model
from django.test import TransactionTestCase, override_settings

from rest_framework_simplejwt.tokens import RefreshToken

from chat.models import Conversation, Message, MessageMention, MessageDelivery, MessageRead
from config.asgi import application
from chat.rate_limit import RateLimitBackendUnavailable
from notifications.models import NotificationOutbox
from django.utils import timezone

from chat.tasks import broadcast_expired_messages

User = get_user_model()

@override_settings(
    CHANNEL_LAYERS={
        "default": {
            "BACKEND": "channels.layers.InMemoryChannelLayer"
        }
    },
    ALLOWED_HOSTS=[
        "testserver",
        "localhost",
        "127.0.0.1"
    ]
)
class ChatConsumerTests(TransactionTestCase):

    def setUp(self):

        self.alice = User.objects.create_user(
            username="alice",
            password="testpassword123"
        )

        self.bob = User.objects.create_user(
            username="bob",
            password="testpassword123"
        )

        self.charlie = User.objects.create_user(
            username="charlie",
            password="testpassword123"
        )

        self.conversation = Conversation.objects.create(
            name="WebSocket Testing"
        )

        self.conversation.participants.add(
            self.alice,
            self.bob
        )

    def get_token(self, user):

        return str(
            RefreshToken.for_user(user).access_token
        )

    def test_authenticated_user_can_connect(self):
        token = self.get_token(self.alice)

        communicator = WebsocketCommunicator(
            application,
            f"/ws/chat/{self.conversation.id}/?token={token}",
            headers=[
                (b"origin", b"http://testserver")
            ]
        )

        async def run_test():
            connected, close_code = await communicator.connect()

            self.assertTrue(
                connected,
                f"Connection rejected. Close code: {close_code}"
            )

            response = await communicator.receive_json_from()

            self.assertEqual(
                response["type"],
                "connection_established"
            )

            self.assertEqual(
                int(response["conversation_id"]),
                self.conversation.id
            )

            await communicator.disconnect()

        async_to_sync(run_test)()

    def test_user_without_token_cannot_connect(self):
        communicator = WebsocketCommunicator(
            application,
            f"/ws/chat/{self.conversation.id}/",
            headers=[
                (b"origin", b"http://testserver")
            ]
        )

        async def run_test():
            connected, _ = await communicator.connect()

            self.assertFalse(connected)

        async_to_sync(run_test)()

    def test_non_participant_cannot_connect(self):
        token = self.get_token(self.charlie)

        communicator = WebsocketCommunicator(
            application,
            f"/ws/chat/{self.conversation.id}/?token={token}",
            headers=[
                (b"origin", b"http://testserver")
            ]
        )

        async def run_test():
            connected, _ = await communicator.connect()

            self.assertFalse(connected)

        async_to_sync(run_test)()

    @patch("chat.consumers.dispatch_pending_notification_outbox.delay")
    @patch("chat.consumers.check_message_rate_limit", new_callable=AsyncMock)
    def test_rate_limited_message_is_not_saved_and_connection_remains_open(
        self,
        mock_rate_limit,
        mock_notification_task,
    ):
        mock_rate_limit.return_value = (False, 7)
        token = self.get_token(self.alice)

        communicator = WebsocketCommunicator(
            application,
            f"/ws/chat/{self.conversation.id}/?token={token}",
            headers=[(b"origin", b"http://testserver")]
        )

        async def run_test():
            connected, close_code = await communicator.connect()

            self.assertTrue(
                connected,
                f"Connection rejected. Close code: {close_code}",
            )

            welcome = await communicator.receive_json_from()

            self.assertEqual(
                welcome["type"],
                "connection_established",
            )

            # First message should be rejected by the rate limiter.

            client_message_id = "rate-limited-message-123"

            await communicator.send_json_to({
                "message": "Rate limited message",
                "client_message_id": client_message_id
            })

            response = await communicator.receive_json_from()

            self.assertEqual(response["code"], "message_rate_limited",)

            self.assertEqual(
                response["client_message_id"],
                client_message_id
            )

            self.assertEqual(response["retry_after"], 7)

            # Rejected messages must not create a message or outbox event.

            self.assertEqual(
                await self.message_and_outbox_counts(
                    "Rate limited message"
                ),
                (0, 0)
            )

            mock_notification_task.assert_not_called()

            # Simulate the next message being allowed.

            mock_rate_limit.return_value = (True, 0)

            successful_message_id = "message-after-limit-456"

            await communicator.send_json_to({
                "message": "Message after rate limit",
                "client_message_id": successful_message_id,
            })

            response = await communicator.receive_json_from()

            self.assertEqual(response["type"], "chat_message")

            self.assertEqual(response["client_message_id"], successful_message_id,)
            self.assertEqual(
                response["message"]["content"],
                "Message after rate limit",
            )

            self.assertEqual(
                await self.message_and_outbox_counts(
                    "Message after rate limit"
                ),
                (1,1),
            )

            mock_notification_task.assert_called_once()

            await communicator.disconnect()

        async_to_sync(run_test)()

    @patch("chat.consumers.dispatch_pending_notification_outbox.delay")
    @patch("chat.consumers.check_message_rate_limit", new_callable=AsyncMock)
    def test_rate_limit_backend_failure_rejects_message_and_keeps_connection_open(
        self,
        mock_rate_limit,
        mock_notification_task,
    ):
        mock_rate_limit.side_effect = [
            RateLimitBackendUnavailable(),
            (True, 0),
        ]

        token = self.get_token(self.alice)
        communicator = WebsocketCommunicator(
            application,
            f"/ws/chat/{self.conversation.id}/?token={token}",
            headers=[(b"origin", b"http://testserver")]
        )

        async def run_test():
            connected, close_code = await communicator.connect()

            self.assertTrue(
                connected,
                f"Connection rejected. Close code: {close_code}",
            )

            welcome = await communicator.receive_json_from()

            self.assertEqual(
                welcome["type"],
                "connection_established",
            )

            # Redis failure must fail closed.

            redis_failure_message_id = "redis-failure-message-789"

            await communicator.send_json_to({
                "message": "Redis failure message",
                "client_message_id": redis_failure_message_id
            })

            response = await communicator.receive_json_from()

            self.assertEqual(
                response["code"],
                "rate_limit_unavailable",
            )

            self.assertEqual(
                response["client_message_id"],
                redis_failure_message_id,
            )

            self.assertEqual(
                await self.message_and_outbox_counts(
                    "Redis failure message"
                ),
                (0, 0),
            )

            mock_notification_task.assert_not_called()

            # The connection should still accept a message after recovery

            recovered_message_id = "message-after_redis-recovery-456"

            await communicator.send_json_to({
                "message": "Message after Redis recovery",
                "client_message_id": recovered_message_id,
            })

            response = await communicator.receive_json_from()

            self.assertEqual(response["type"], "chat_message")
            self.assertEqual(
                response["client_message_id"],
                recovered_message_id,
            )
            self.assertEqual(response["message"]["content"], "Message after Redis recovery",)
            self.assertEqual(await self.message_and_outbox_counts(
                "Message after Redis recovery"
            ), (1, 1))

            mock_notification_task.assert_called_once()
            await communicator.disconnect()

        async_to_sync(run_test)()

    @patch("chat.consumers.dispatch_pending_notification_outbox.delay")
    def test_user_can_send_message(self, mock_notification_task):
        token = self.get_token(self.alice)

        communicator = WebsocketCommunicator(
            application,
            f"/ws/chat/{self.conversation.id}/?token={token}",
            headers=[
                (b"origin", b"http://testserver")
            ]
        )

        async def run_test():
            connected, close_code = await communicator.connect()

            self.assertTrue(
                connected,
                f"Connection rejected. Close code: {close_code}"
            )

            welcome = await communicator.receive_json_from()

            self.assertEqual(
                welcome["type"],
                "connection_established"
            )

            client_message_id = "automated-message-123"

            await communicator.send_json_to({
                "message": "Automated WebSocket test",
                "client_message_id": client_message_id,
            })

            response = await communicator.receive_json_from()

            self.assertEqual(response["type"], "chat_message")

            self.assertEqual(
                response["client_message_id"],
                client_message_id
            )

            self.assertEqual(
                response["message"]["content"],
                "Automated WebSocket test"
            )

            self.assertTrue(
                await self.message_exists()
            )

            mock_notification_task.assert_called_once()

            await communicator.disconnect()

        async_to_sync(run_test)()

    @patch("chat.consumers.dispatch_pending_notification_outbox.delay")
    @patch("chat.consumers.check_message_rate_limit", new_callable=AsyncMock)
    def test_group_message_mentions_multiple_members(
        self,
        mock_rate_limit,
        mock_notification_task
    ):
        mock_rate_limit.return_value = (True, 0)

        # create a dedicated group.

        group = Conversation.objects.create(
            name="WebSocket Mention Group",
            is_group=True
        )

        group.participants.add(
            self.alice,
            self.bob,
            self.charlie
        )

        token = self.get_token(self.alice)

        communicator = WebsocketCommunicator(
            application,
            f"/ws/chat/{group.id}/?token={token}",
            headers=[
                (b"origin", b"http://testserver")
            ]
        )

        @database_sync_to_async
        def get_mentioned_usernames(message_id):
            return list(
                MessageMention.objects.filter(
                    message_id=message_id
                ).values_list(
                    "user__username",
                    flat=True
                )
            )

        async def run_test():
            connected, close_code = await communicator.connect()

            self.assertTrue(
                connected,
                f"Connection rejected, Close code: {close_code}"
            )

            welcome = await communicator.receive_json_from()

            self.assertEqual(
                welcome["type"],
                "connection_established"
            )

            client_message_id = "group-mention-test-123"

            await communicator.send_json_to({
                "message": "Hello @bob and @charlie!",
                "client_message_id": client_message_id
            })

            response = await communicator.receive_json_from()

            self.assertEqual(
                response["type"],
                "chat_message"
            )

            message_data = response["message"]

            self.assertEqual(
                message_data["content"],
                "Hello @bob and @charlie!"
            )

            self.assertEqual(
                response["client_message_id"],
                client_message_id
            )

            # Verify mentions in the websocket response.

            response_usernames = {
                mention["username"]
                for mention in message_data["mentions"]
            }

            self.assertSetEqual(
                response_usernames,
                {"bob", "charlie"}
            )

            # Verify mentions were persisted in the database.

            mentioned_usernames = await get_mentioned_usernames(
                message_data["id"]
            )

            self.assertSetEqual(
                set(mentioned_usernames),
                {"bob", "charlie"}
            )

            # The sender must not mention themselves

            self.assertNotIn(
                "alice",
                mentioned_usernames
            )

            mock_notification_task.assert_called_once()

            await communicator.disconnect()

        async_to_sync(run_test)()

    @patch("chat.consumers.dispatch_pending_notification_outbox.delay")
    @patch("chat.consumers.check_message_rate_limit", new_callable=AsyncMock)
    def test_duplicate_client_message_id_is_idempotent(
        self,
        mock_rate_limit,
        mock_notification_task
    ):
        # The first message is allowed.
        # A duplicate should be acknowledged before rate limitting.

        mock_rate_limit.side_effect = [
            (True, 0),
            (False, 7),
        ]

        token_alice = self.get_token(self.alice)
        token_bob = self.get_token(self.bob)
        alice_communicator = WebsocketCommunicator(
            application,
            f"/ws/chat/{self.conversation.id}/?token={token_alice}",
            headers=[
                (b"origin", b"http://testserver")
            ]
        )

        bob_communicator = WebsocketCommunicator(
            application,
            f"/ws/chat/{self.conversation.id}/?token={token_bob}",
            headers = [
                (b"origin", b"http://testserver")
            ]
        )

        async def run_test():
            alice_connected, alice_close_code = (
                await alice_communicator.connect()
            )

            self.assertTrue(
                alice_connected,
                f"Alice connection rejected: {alice_close_code}"
            )

            bob_connected, bob_close_code = (
                await bob_communicator.connect()
            )

            self.assertTrue(
                bob_connected,
                f"Bob connection rejected: {bob_close_code}"
            )

            # Consume connection-established events.

            alice_welcome = (
                await alice_communicator.receive_json_from()
            )

            bob_welcome = (
                await bob_communicator.receive_json_from()
            )

            self.assertEqual(
                alice_welcome["type"],
                "connection_established"
            )

            self.assertEqual(
                bob_welcome["type"],
                "connection_established"
            )

            client_message_id = "duplicate-message-id-123"

            message_payload = {
                "message": "This message must only be saved once",
                "client_message_id": client_message_id
            }

            # First request: create the message.

            await alice_communicator.send_json_to(
                message_payload
            )

            alice_first_response = (
                await alice_communicator.receive_json_from()
            )

            bob_first_response = (
                await bob_communicator.receive_json_from()
            )

            self.assertEqual(
                alice_first_response["type"],
                "chat_message"
            )

            self.assertEqual(
                bob_first_response["type"],
                "chat_message"
            )

            original_message_id = (
                alice_first_response["message"]["id"]
            )

            self.assertEqual(
                bob_first_response["client_message_id"],
                client_message_id
            )

            # Retry the exact same request.

            await alice_communicator.send_json_to(
                message_payload
            )

            duplicate_response = (
                await alice_communicator.receive_json_from()
            )

            self.assertEqual(
                duplicate_response["type"],
                "chat_message"
            )

            self.assertEqual(
                duplicate_response["client_message_id"],
                client_message_id
            )

            # the duplicate must acknowledge the original message.

            self.assertEqual(
                duplicate_response["message"]["id"],
                original_message_id
            )

            # Bob must not receive a second broadcast.

            await bob_communicator.receive_nothing(
                timeout=0.2
            )

            # Only one message and one outbox event should exist.
            self.assertEqual(
                await self.message_and_outbox_counts(
                    "This message must only be saved once"
                ),
                (1, 1)
            )

            # The duplicate bypassed the rate limiter.

            mock_rate_limit.assert_awaited_once()

            # Only the original message triggered notification dispatch.

            mock_notification_task.assert_called_once()

            await alice_communicator.disconnect()
            await bob_communicator.disconnect()

        async_to_sync(run_test)()

    def test_user_can_recover_missed_messages(self):
        first_message = Message.objects.create(
            conversation = self.conversation,
            sender = self.alice,
            content="First offline message"
        )

        second_message = Message.objects.create(
            conversation=self.conversation,
            sender=self.bob,
            content="Second offline message"
        )

        token = self.get_token(self.alice)

        communicator = WebsocketCommunicator(
            application,
            f"/ws/chat/{self.conversation.id}/?token={token}",
            headers=[
                (b"origin", b"http://testserver")
            ]
        )

        async def run_test():
            connected, close_code = await communicator.connect()

            self.assertTrue(
                connected,
                f"Connection rejected. Close code: {close_code}"
            )

            await communicator.receive_json_from()

            await communicator.send_json_to({
                "type": "sync",
                "last_message_id": 0
            })

            response = await communicator.receive_json_from()

            self.assertEqual(response["type"], "sync_batch")
            self.assertEqual(len(response["messages"]), 2)
            self.assertEqual(response["messages"][0]["id"], first_message.id)
            self.assertEqual(response["messages"][1]["id"], second_message.id)
            self.assertFalse(response["has_more"])
            self.assertEqual(
                response["next_cursor"],
                second_message.id
            )

            await communicator.disconnect()
            async_to_sync(run_test)()

    def test_message_recovery_supports_pagination(self):
        messages = [
            Message(
                conversation = self.conversation,
                sender=self.alice,
                content=f"Offline message {i}"
            )
            for i in range(105)
        ]

        Message.objects.bulk_create(messages)

        token = self.get_token(self.alice)

        communicator = WebsocketCommunicator(
            application,
            f"/ws/chat/{self.conversation.id}/?token={token}",
            headers = [
                (b"origin", b"http://testserver")
            ]
        )

        async def run_test():
            connected, close_code = await communicator.connect()

            self.assertTrue(
                connected,
                f"Connection rejected. Close code: {close_code}"
            )

            await communicator.receive_json_from()

            # Request the firs batch.

            await communicator.send_json_to(
                {
                    "type": "sync",
                    "last_message_id": 0
                }
            )

            first_batch = await communicator.receive_json_from()

            self.assertEqual(len(first_batch["messages"]), 100)
            self.assertTrue(first_batch["has_more"])

            # Request the next batch using the returned cursor.

            await communicator.send_json_to({
                "type": "sync",
                "last_message_id": first_batch["next_cursor"]
            })

            second_batch = await communicator.receive_json_from()

            self.assertEqual(len(second_batch["messages"]), 5)
            self.assertFalse(second_batch["has_more"])

            await communicator.disconnect()

            async_to_sync(run_test)()

    def test_sync_rejects_invalid_last_message_id(self):
        token = self.get_token(self.alice)

        communicator = WebsocketCommunicator(
            application,
            f"/ws/chat/{self.conversation.id}/?token={token}",
            headers = [
                (b"origin", b"http://testserver")
            ]
        )

        async def run_test():
            connected, close_code = await communicator.connect()

            self.assertTrue(connected)
            await communicator.receive_json_from()

            await communicator.send_json_to({
                "type": "sync",
                "last_message_id": -1
            })

            response = await communicator.receive_json_from()

            self.assertEqual(
                response["type"],
                "error"
            )
            self.assertIn(
                "Invalid",
                response["message"]
            )

            await communicator.disconnect()

            async_to_sync(run_test)()

    def test_sync_returns_empty_batch_when_no_message_are_missed(self):
        token = self.get_token(self.alice)

        communicator = WebsocketCommunicator(
            application,
            f"/ws/chat/{self.conversation.id}/?token={token}",
            headers = [
                (b"origin", b"http://testserver")
            ]
        )

        async def run_test():
            connected, _ = await communicator.connect()
            self.assertTrue(connected)

            self.assertTrue(connected)

            await communicator.receive_json_from()

            await communicator.send_json_to({
                "type": "sync",
                "last_message_id": 0
            })

            response = await communicator.receive_json_from()

            self.assertEqual(response["type"], "sync_batch")

            self.assertEqual(response["message"], [])

            self.assertFalse(response["has_more"])

            self.assertEqual(response["next_cursor"], 0)

            await communicator.disconnect()
            async_to_sync(run_test)()

    @database_sync_to_async
    def message_and_outbox_counts(self, content):
        message_count = Message.objects.filter(
            conversation = self.conversation,
            content=content,
            sender=self.alice
        ).count()

        outbox_count = NotificationOutbox.objects.filter(
            message__conversation=self.conversation,
            message__content=content,
            message__sender=self.alice,
        ).count()

        return message_count, outbox_count

    @database_sync_to_async
    def message_exists(self):
        return Message.objects.filter(
            conversation=self.conversation,
            content="Automated WebSocket test"
        ).exists()

    @database_sync_to_async
    def reply_exists(self, original_message_id):
        return Message.objects.filter(
            conversation=self.conversation,
            content="This is a reply",
            reply_to_id=original_message_id,
            sender=self.alice
        ).exists()


    @patch("chat.consumers.dispatch_pending_notification_outbox.delay")
    @patch("chat.consumers.check_message_rate_limit", new_callable=AsyncMock)

    def test_websocket_message_receives_disappearing_expiry(
        self,
        mock_rate_limit,
        mock_notification_task
    ):
        from datetime import timedelta

        mock_rate_limit.return_value = (True, 0)

        self.conversation.disappearing_messages = True

        self.conversation.message_expiry = "7_days"

        self.conversation.save(
            update_fields=[
                "disappearing_messages", "message_expiry"
            ]
        )

        token = self.get_token(self.alice)

        communicator = WebsocketCommunicator(
            application,
            f"/ws/chat/{self.conversation.id}/?token={token}",
            headers = [
                (b"origin", b"http://testserver")
            ]
        )

        before_creation = timezone.now()

        async def run_test():
            connected, close_code = await communicator.connect()

            self.assertTrue(
                connected,
                f"Connection rejected: {close_code}"
            )

            await communicator.receive_json_from()

            await communicator.send_json_to({
                "type": "message",
                "message": "This WebSocket message should expire.",
                "client_message_id": "disappearing-ws-message-123"
            })

            response = await communicator.receive_json_from()

            self.assertEqual(
                response["type"],
                "chat_message"
            )

            message_id = response["message"]["id"]

            await communicator.disconnect()

            return message_id

        message_id = async_to_sync(run_test)()

        message = Message.objects.get(id=message_id)

        self.assertIsNotNone(message.expires_at)

        self.assertGreater(
            message.expires_at,
            before_creation + timedelta(days=6)
        )

        self.assertLess(
            message.expires_at,
            before_creation + timedelta(days=8)
        )

        mock_notification_task.assert_called_once()


    def test_connected_user_receives_expired_message_event(self):
        from asgiref.sync import sync_to_async

        message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="This message is about to expire."
        )

        token = self.get_token(self.alice)

        communicator = WebsocketCommunicator(
            application,
            f"/ws/chat/{self.conversation.id}/?token={token}",
            headers = [
                (b"origin", b"http://testserver")
            ]
        )

        async def run_test():
            # STEP 1: Connect the user.

            connected, close_code = await communicator.connect()

            self.assertTrue(
                connected,
                f"Connection rejected: {close_code}"
            )

            # Consume connection_established.

            await communicator.receive_json_from()

            # STEP 2: Broadcast the expiry evnt
            # Run the synchronous function safely
            # outside the current asynchronous event loop.

            await sync_to_async(
                broadcast_expired_messages,
                thread_sensitive=True
            )([
                (self.conversation.id, message.id)
            ])

            # STEP 3: Receive the event through the consumer

            event = await communicator.receive_json_from()

            self.assertEqual(
                event["type"],
                "message_expired"
            )

            self.assertEqual(
                int(event["message_id"]),
                message.id
            )

            self.assertEqual(
                int(event["conversation_id"]),
                self.conversation.id
            )

            # STEP 4: disconnect.

            await communicator.disconnect()

        async_to_sync(run_test)()






    @patch("chat.consumers.dispatch_pending_notification_outbox.delay")
    def test_user_can_send_reply_through_websocket(self, mock_notification_task):
        original = Message.objects.create(
            conversation=self.conversation,
            sender=self.bob,
            content="Original message"
        )

        token = self.get_token(self.alice)

        communicator = WebsocketCommunicator(
            application,
            f"/ws/chat/{self.conversation.id}/?token={token}",
            headers=[
                (b"origin", b"http://testserver")
            ]
        )

        async def run_test():
            connected, close_code = await communicator.connect()
            self.assertTrue(connected)

            await communicator.receive_json_from()
            await communicator.send_json_to({
                "type": "message",
                "message": "This is a reply",
                "reply_to": original.id
            })

            response = await communicator.receive_json_from()

            self.assertEqual(response["type"], "chat_message")

            message = response["message"]

            self.assertEqual(message["content"], "This is a reply")
            self.assertEqual(message["reply_to"], original.id)

            self.assertEqual(message["reply_sender"], self.bob.username)

            self.assertEqual(message["reply_sender"], "Original message")

            self.assertTrue(
                await self.reply_exists(original.id)
            )

            mock_notification_task.assert_called_once()

            await communicator.disconnect()

            async_to_sync(run_test)()

    def test_user_cannot_reply_to_deleted_message_through_websocket(self):
        deleted_message = Message.objects.create(
            conversation=self.conversation,
            sender=self.bob,
            content="Deleted original message",
            is_deleted=True
        )

        token = self.get_token(self.alice)

        communicator = WebsocketCommunicator(
            application,
            f"/ws/chat/{self.conversation.id}/?token={token}",
            headers=[
                (b"origin", b"http://testserver")
            ]
        )

        async def run_test():
            connected, close_code = await communicator.connect()
            self.assertTrue(connected, f"Connection rejected: {close_code}")

            await communicator.receive_json_from()

            await communicator.send_json_to({
                "type": "message",
                "message": "Trying to reply to a deleted message",
                "reply_to": deleted_message.id
            })

            response = await communicator.receive_json_from()

            self.assertEqual(response["type"], "error")
            self.assertIn("deleted", response["message"].lower())

            self.assertFalse(
                await self.reply_exists(deleted_message.id)
            )

            await communicator.disconnect()

        async_to_sync(run_test)()

    def test_user_cannot_reply_to_message_in_another_conversation(self):
        other_conversation = Conversation.objects.create()
        other_conversation.participants.add(self.alice, self.bob)
    
        original = Message.objects.create(
            conversation=other_conversation,
            sender=self.bob,
            content="Message from another conversation"
        )
    
        token = self.get_token(self.alice)
    
        communicator = WebsocketCommunicator(
            application,
            f"/ws/chat/{self.conversation.id}/?token={token}",
            headers=[
                (b"origin", b"http://testserver")
            ]
        )
    
        async def run_test():
            connected, close_code = await communicator.connect()
            self.assertTrue(connected, f"Connection rejected: {close_code}")
    
            await communicator.receive_json_from()
    
            await communicator.send_json_to({
                "type": "message",
                "message": "Invalid cross-conversation reply",
                "reply_to": original.id
            })
    
            response = await communicator.receive_json_from()
    
            self.assertEqual(response["type"], "error")
            self.assertIn("does not exist", response["message"].lower())
    
            self.assertFalse(
                await self.reply_exists(original.id)
            )
    
            await communicator.disconnect()
    
        async_to_sync(run_test)()

    def test_blocked_user_cannot_connect_to_private_conversation(self):
        UserBlock.objects.create(
            blocker=self.alice,
            blocked=self.bob,
        )

        token = self.get_token(self.bob)

        communicator = WebsocketCommunicator(
            application,
            f"/ws/chat/{self.conversation.id}/?token={token}",
            headers=[
                (b"origin", b"http://testserver")
            ]
        )

        async def run_test():
            connected, _ = await communicator.connect()

            self.assertFalse(connected)

            await communicator.disconnect()

        async_to_sync(run_test)()

    def test_blocking_does_not_prevent_group_chat_connection(self):
        UserBlock.objects.create(
            blocker=self.alice,
            blocked=self.bob,
        )

        # Adding Charlie makes this a group conversation

        self.conversation.participants.add(self.charlie)

        token = self.get_token(self.bob)

        communicator = WebsocketCommunicator(
            application,
            f"/ws/chat/{self.conversation.id}/?token={token}",
            headers=[
                (b"origin", b"http://testserver")
            ]
        )

        async def run_test():
            connected, close_code = await communicator.connect()

            self.assertTrue(
                connected,
                f"Group connection rejected. Close code: {close_code}"
            )

            response = await communicator.receive_json_from()

            self.assertEqual(
                response["type"],
                "connection_established"
            )

            await communicator.disconnect()

        async_to_sync(run_test)()

    def test_valid_delivery_acknowledgement_creates_delivery_receipt(self):
        message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Hello Bob",
        )

        token = self.get_token(self.bob)

        communicator = WebsocketCommunicator(
            application,
            f"/ws/chat/{self.conversation.id}/?token={token}",
            headers=[
                b"origin",b"http://testserver"
            ]
        )

        async def run_test():
            connected, close_code = await communicator.connect()

            self.assertTrue(
                connected,
                f"Connection rejected: {close_code}"
            )

            await communicator.receive_json_from()

            await communicator.send_json_to({
                "type": "delivered",
                "message_ids": [message.id]
            })

            await communicator.disconnect()

            async_to_sync(run_test)()

            self.assertTrue(
                MessageDelivery.objects.filter(
                    message=message,
                    user=self.bob,
                ).exists()
            )

    def test_duplicate_delivery_acknowledgement_is_idempotent(self):
        message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="A message to acknowledge twice."
        )

        token = self.get_token(self.bob)

        communicator = WebsocketCommunicator(
            application,
            f"/ws/chat/{self.conversation.id}/?token={token}",
            headers=[
                (b"origin", b"http://testserver")
            ]
        )

        async def run_test():
            connected, close_code = await communicator.connect()

            self.assertTrue(
                connected,
                f"Connection rejected: {close_code}"
            )

            await communicator.receive_json_from()

            acknowledgement = {
                "type": "delivered",
                "message_ids": [message.id],
            }

            await communicator.send_json_to(acknowledgement)

            await communicator.send_json_to(acknowledgement)

            await communicator.disconnect()

        async_to_sync(run_test)()
        self.assertEqual(
            MessageDelivery.objects.filter(
                message=message,
                user=self.bob
            ).count(),
            1,
        )

    def test_invalid_delivery_acknowledgements_are_rejected(self):
        invalid_payloads = [
            [],
            [0],
            [-1],
            [True],
            ["invalid"],
            [None],
            list(range(1, 102))
        ] 

        token = self.get_token(self.bob)

        communicator = WebsocketCommunicator(
            application,
            f"/ws/chat/{self.conversation.id}/?token={token}",
            headers=[
                (b"origin", b"http://testserver")
            ]
        )

        async def run_test():
            connected, close_code = await communicator.connect()

            self.assertTrue(
                connected,
                f"Connection rejected: {close_code}"
            )

            await communicator.receive_json_from()

            for message_ids in invalid_payloads:
                await communicator.send_json_to({
                    "type": "delivered",
                    "message_ids": message_ids,
                })

                response = await communicator.receive_json_from()

                self.assertEqual(
                    response["type"],
                    "error"
                )

                self.assertEqual(
                    response["message"],
                    "Invalid delivery acknowledgement."
                )

            await communicator.disconnect()

        async_to_sync(run_test)()

        self.assertEqual(
            MessageDelivery.objects.filter(
                user=self.bob
            ).count(),
            0,
        )

    def test_own_messages_are_not_marked_as_delivered(self):
        message = Message.objects.create(
            conversation = self.conversation,
            sender=self.bob,
            content="My own message",
        )

        token = self.get_token(self.bob)

        communicator = WebsocketCommunicator(
            application,
            f"/ws/chat/{self.conversation.id}/?token={token}",
            headers = [
                (b"origin", b"http://testserver")
            ]
        )

        async def run_test():
            connected, close_code = await communicator.connect()

            self.assertTrue(
                connected,
                f"Connection rejected: {close_code}"
            )

            await communicator.receive_json_from()

            await communicator.send_json_to({
                "type": "delivered",
                "message_ids": [message.id]
            })

            await communicator.disconnect()

        async_to_sync(run_test)()

        self.assertFalse(
            MessageDelivery.objects.filter(
                message=message,
                user=self.bob,
            ).exists()
        )

    def test_delivery_receipt_is_forwarded_only_to_message_sender(self):
        message = Message.objects.create(
            conversation = self.conversation,
            sender = self.alice,
            content="Delivery receipt forwarding test",
        )

        alice_token = self.get_token(self.alice)

        bob_token = self.get_token(self.bob)

        alice_communicator = WebsocketCommunicator(
            application,
            f"/ws/chat/{self.conversation.id}/?token={alice_token}",
            headers=[
                (b"origin", b"http://testserver")
            ]
        )

        bob_communicator = WebsocketCommunicator(
            application,
            f"/ws/chat/{self.conversation.id}/?token={bob_token}",
            headers = [
                (b"origin", b"http://testserver")
            ]
        )

        async def run_test():
            alice_connected, alice_code = (
                await alice_communicator.connect()
            )

            self.assertTrue(
                alice_connected,
                f"Alice connection rejected: {alice_code}"

            )

            bob_connected, bob_code = (
                await bob_communicator.connect()
            )

            self.assertTrue(
                bob_connected,
                f"Bob connection rejected: {bob_code}"
            )

            await alice_communicator.receive_json_from()

            await bob_communicator.receive_json_from()

            await bob_communicator.send_json_to({
                "type": "delivered",
                "message_ids": [message.id],
            })

            receipt = await alice_communicator.receive_json_from()

            self.assertEqual(
                receipt["type"],
                "message_delivered"
            )

            self.assertEqual(
                receipt["message_ids"],
                [message.id]
            )

            self.assertEqual(
                receipt["user"],
                self.bob.username,
            )

            await bob_communicator.receive_nothing(
                timeout=0.2
            )

            await bob_communicator.disconnect()

        async_to_sync(run_test)()

    def test_read_acknowledgement_also_creates_delivery_receipt(self):
        message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Read acknowledgement test"
        )

        token = self.get_token(self.bob)

        communicator = WebsocketCommunicator(
            application,
            f"/ws/chat/{self.conversation.id}/?token={token}",
            headers=[
                (b"origin", b"http://testserver")
            ]
        )

        async def run_test():
            connected, close_code = await communicator.connect()

            self.assertTrue(
                connected,
                f"Connection rejected: {close_code}"
            )

            await communicator.receive_json_from()

            await communicator.send_json_to(
                {
                    "type": "read"
                }
            )

            await communicator.disconnect()

        async_to_sync(run_test)()
        self.assertTrue(
            MessageRead.objects.filter(
                message=message,
                user=self.bob
            ).exists()
        )

        self.assertTrue(
            MessageDelivery.objects.filter(
                message=message,
                user=self.bob
            ).exists()
        )

