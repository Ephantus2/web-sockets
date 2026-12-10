from types import SimpleNamespace
from unittest import mock
from unittest.mock import patch, AsyncMock

from django.contrib.auth import get_user_model
from django.test import TransactionTestCase

from accounts.models import UserPresence
from accounts.tasks import (
    cleanup_stale_presence_connections,
    broadcast_offline
)

class PresenceTaskTests(TransactionTestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="presence_task_test",
            password = "test-password",
        )

    @patch("accounts.tasks.broadcast_offline")
    @patch("accounts.tasks.mark_user_offline")
    @patch("accounts.tasks.cleanup_expired_connections")
    def test_expired_connections_mark_user_offline(
        self,
        mock_cleanup,
        mock_mark_offline,
        mock_broadcast,
        
    ):
        with (
            patch(
                "accounts.tasks.redis_client.scan_iter",
                return_value = [
                    f"presence:user:{self.user.id}:connections"
                ],
            ),

            patch(
                "accounts.tasks.cleanup_expired_connections",
                return_value=True,
            ),
        ):
            result = cleanup_stale_presence_connections()

        self.assertEqual(result, 1)
        mock_mark_offline.assert_called_once_with(self.user.id)
        mock_broadcast.assert_called_once_with(
            self.user.id,
            mock_mark_offline.return_value,
        )
        mock_broadcast.assert_called_once_with(self.user.id, mock_mark_offline.return_value)

    @patch("accounts.tasks.mark_user_offline")
    @patch("accounts.tasks.broadcast_offline")
    def test_remaining_connections_keep_user_online(
        self,
        mock_broadcast,
        mock_mark_offline,
    ):
        with(
            patch(
                "accounts.tasks.redis_client.scan_iter",
                return_value = [
                    f"presence:user:{self.user.id}:connections"
                ],
            ),
            patch(
                "accounts.tasks.cleanup_expired_connections",
                return_value=False
            ),
        ):
            result = cleanup_stale_presence_connections()

        self.assertEqual(result, 0)
        mock_mark_offline.assert_not_called()
        mock_broadcast.assert_not_called()

    def test_everyone_visibility_broadcasts_globally(self):
        UserPresence.objects.create(
            user=self.user,
            online_visibility=UserPresence.Visibility.EVERYONE,
        )

        mock_channel_layer = SimpleNamespace(
            group_send=AsyncMock(),
        )

        with patch(
            "accounts.tasks.get_channel_layer",
            return_value=mock_channel_layer,
        ):
            broadcast_offline(self.user.id, None)

        mock_channel_layer.group_send.assert_awaited_once_with(
            "presence_global",
            {
                "type": "presence_event",
                "data": {
                    "type": "presence_update",
                    "user_id": self.user.id,
                    "online": False,
                    "last_seen": None
                },
            },
        )

    def test_conversations_visibility_broadcasts_to_participants(self):
        UserPresence.objects.create(
            user=self.user,
            online_visibility = UserPresence.Visibility.CONVERSATIONS,
        )

        mock_channel_layer = SimpleNamespace(
            group_send=AsyncMock(),
        )

        with (
            patch(
                "accounts.tasks.get_channel_layer",
                return_value=mock_channel_layer,
            ),
            patch(
                "accounts.tasks.get_user_presence_audience",
                return_value=[self.user.id, 2, 3],
            ),
        ):
            broadcast_offline(self.user.id, None)

        self.assertEqual(
            mock_channel_layer.group_send.await_count,
            2,
        )
        sent_groups = {
            call.args[0]
            for call in mock_channel_layer.group_send.await_args_list
        }
        self.assertEqual(
            sent_groups,
            {"presence_user_2", "presence_user_3"},
        )

    def test_nobody_visibility_does_not_broadcast(self):
        UserPresence.objects.create(
            user=self.user,
            online_visibility=UserPresence.Visibility.NOBODY,
        )

        mock_channel_layer = SimpleNamespace(
            group_send=AsyncMock(),
        )

        with patch(
            "accounts.tasks.get_channel_layer",

            return_value=mock_channel_layer,
        ):
            broadcast_offline(self.user.id, None)

        mock_channel_layer.group_send.assert_not_awaited()

