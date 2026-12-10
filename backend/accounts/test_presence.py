from unittest.mock import patch
from django.test import SimpleTestCase

from . import presence

class PresenceServiceTests(SimpleTestCase):

    @patch("accounts.presence.redis_client.eval")
    def test_register_first_connection_marks_user_online(self, mock_eval):
        mock_eval.return_value = 0

        connection_id, become_online = presence.register_connection(1)

        self.assertTrue(connection_id)
        self.assertTrue(become_online)
        mock_eval.assert_called_once()

    @patch("accounts.presence.redis_client.eval")
    def test_register_additional_connection_does_not_mark_user_online(
        self, mock_eval
    ):
        mock_eval.return_value = 1

        connection_id, become_online = presence.register_connection(1)

        self.assertTrue(connection_id)
        self.assertFalse(become_online)

    @patch("accounts.presence.redis_client.eval")
    def test_heartbeat_refreshes_connection(self, mock_eval):
        mock_eval.return_value = 1

        become_online = presence.refresh_connection(1, "connection-1")

        self.assertFalse(become_online)
        mock_eval.assert_called_once()

    @patch("accounts.presence.redis_client.eval")
    def test_heartbeat_restores_expired_connection(self, mock_eval):
        mock_eval.return_value = 0

        become_online = presence.refresh_connection(1, "connection-1")

        self.assertTrue(become_online)

    @patch("accounts.presence.redis_client.eval")
    def test_removing_one_of_multiple_connections_keeps_user_online(
        self, mock_eval
    ):
        mock_eval.return_value = [2, 1]

        become_offline = presence.remove_connection(1, "connection-1")

        self.assertFalse(become_offline)

    @patch("accounts.presence.redis_client.eval")
    def test_removing_final_connection_marks_user_offline(self, mock_eval):

        mock_eval.return_value = [1, 0]

        became_offline = presence.remove_connection(1, "connection-1")

        self.assertTrue(became_offline)

    @patch("accounts.presence.redis_client.eval")
    def test_duplicate_disconnect_does_not_mark_user_offline(self, mock_eval):
        mock_eval.return_value = [0, 0]

        became_offline = presence.remove_connection(
            1, "connection-1"
        )

        self.assertFalse(became_offline)