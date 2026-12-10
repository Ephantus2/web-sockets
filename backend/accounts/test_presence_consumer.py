import json
from types import SimpleNamespace
from unittest.mock import patch, AsyncMock

from asgiref.sync import async_to_sync
from channels.testing import WebsocketCommunicator
from django.contrib.auth import get_user_model
from django.test import TransactionTestCase, override_settings

from .consumers import PresenceConsumer



@override_settings(
    CHANNEL_LAYERS={
        "default": {
            "BACKEND": "channels.layers.InMemoryChannelLayer",
        }
    }
)
class PresenceConsumerTests(TransactionTestCase):

    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="presence_test",
            password="test-password",
        )

    def create_communicator(self, user):
        communicator = WebsocketCommunicator(
            PresenceConsumer.as_asgi(),
            "/ws/presence/",
        )

        communicator.scope["user"] = user

        return communicator

    def test_authenticated_user_can_connect(self):

        async def run_test():
            communicator = self.create_communicator(self.user)

            connected, _ = await communicator.connect()

            self.assertTrue(connected)

            response = await communicator.receive_json_from()

            self.assertEqual(
                response["type"],
                "presence_connected",
            )

            self.assertEqual(
                response["heartbeat_interval"],
                15,
            )

            await communicator.disconnect()

        with (
            patch(
                "accounts.consumers.register_connection",
                return_value=("connection-1", False),
            ),
            patch(
                "accounts.consumers.get_presence_audience",
                new_callable=AsyncMock,
                return_value=[],
            ),
            patch(
                "accounts.consumers.remove_connection",
                return_value=False,
            ),
        ):
            async_to_sync(run_test)()

    def test_unauthenticated_user_is_rejected(self):

        user = SimpleNamespace(
            id=None,
            is_authenticated=False,
        )

        async def run_test():
            communicator = self.create_communicator(user)

            connected, _ = await communicator.connect()

            self.assertFalse(connected)

        async_to_sync(run_test)()

    def test_heartbeat_receives_acknowledgement(self):

        async def run_test():
            communicator = self.create_communicator(self.user)

            connected, _ = await communicator.connect()

            self.assertTrue(connected)

            initial_response = await communicator.receive_json_from()

            self.assertEqual(
                initial_response["type"],
                "presence_connected",
            )

            await communicator.send_json_to({
                "type": "heartbeat",
            })

            response = await communicator.receive_json_from()

            self.assertEqual(
                response["type"],
                "heartbeat_ack",
            )

            await communicator.disconnect()

        with (
            patch(
                "accounts.consumers.register_connection",
                return_value=("connection-1", False),
            ),
            patch(
                "accounts.consumers.get_presence_audience",
                new_callable=AsyncMock,
                return_value=[],
            ),
            patch(
                "accounts.consumers.remove_connection",
                return_value=False,
            ),
            patch(
                "accounts.consumers.refresh_connection",
                return_value=False,
            ),
        ):
            async_to_sync(run_test)()

    def create_test_consumer(self):
        consumer = PresenceConsumer({
            "type": "websocket",
        })

        consumer.user_id = self.user.id

        consumer.global_group = "presence_global"

        consumer.channel_layer = SimpleNamespace(
            group_send=AsyncMock(),
        )

        return consumer

    def test_everyone_visibility_broadcasts_globally(self):
        async def run_test():
            consumer = self.create_test_consumer()

            await consumer.broadcast_presence(online=True)

            consumer.channel_layer.group_send.assert_awaited_once_with(
                "presence_global",
                {
                    "type": "presence_event",
                    "data": {
                        "type": "presence_update",
                        "user_id": self.user.id,
                        "online": True,
                        "last_seen": None,
                    },
                },
            )

        with patch(
            "accounts.consumers.get_online_visibility",
            new_callable=AsyncMock,
            return_value="EVERYONE"
        ):
            async_to_sync(run_test)()

    def test_conversations_visibility_broadcasts_to_participants(self):
        async def run_test():
            consumer = self.create_test_consumer()

            with patch(
                "accounts.consumers.get_presence_audience",

                new_callable=AsyncMock,

                return_value=[self.user.id, 2, 3],
            ):
                await consumer.broadcast_presence(online=True)

                self.assertEqual(
                    consumer.channel_layer.group_send.await_count,
                    2
                )

                sent_groups = [
                    call.args[0]
                    for call in consumer.channel_layer.group_send.await_args_list
                ]

                self.assertEqual(
                    set(sent_groups),
                    {"presence_user_2", "presence_user_3"},
                )

            with patch(
                "accounts.consumers.get_online_visibility",
                new_callable=AsyncMock,
                return_value="CONVERSATIONS"
            ):
                async_to_sync(run_test)()

    def test_nobody_visibility_does_not_broadcast(self):
        async def run_test():
            consumer = self.create_test_consumer()

            await consumer.broadcast_presence(online=True)

            consumer.channel_layer.group_send.assert_not_awaited()

            with patch(
                "accounts.consumers.get_online_visibility",
                new_callable=AsyncMock,
                return_value="NOBODY",
            ):
                async_to_sync(run_test)()