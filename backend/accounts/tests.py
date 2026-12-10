
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from chat.models import Conversation
from.models import UserPresence
from redis.exceptions import RedisError

User = get_user_model()

class UserPresenceAPITests(TestCase):
    def setUp(self):
        self.client = APIClient()

        self.user = User.objects.create_user(
            username="presence_user",
            password="test-password",
        )

        self.participant = User.objects.create_user(
            username="presence_participants",
            password="test-participants"
        )

        self.stranger = User.objects.create_user(
            username="presence_stranger",
            password="test-password",
        )

        # Create a conversation shared by the first two users.

        self.conversation = Conversation.objects.create()

        self.conversation.participants.add(
            self.user,
            self.participant
        )

        self.url = reverse("user-presence")

        self.settings_url = reverse("user-presence-settings")

        self.client.force_authenticate(user=self.user)

    def create_presence(
            self,
            user,
            online_visibility=UserPresence.Visibility.CONVERSATIONS,

            last_seen_visibility = UserPresence.Visibility.CONVERSATIONS,
    ):
        return UserPresence.objects.create(
            user=user,
            last_seen=timezone.now(),
            online_visibility = online_visibility,
            last_seen_visibility=last_seen_visibility,
        )

    def get_result(self, response, user_id):
        return next(
            item
            for item in response.data["results"]
            if item["user_id"] == user_id
        )

    def test_unauthenticated_request_is_rejected(self):
        self.client.force_authenticate(user=None)

        response = self.client.get(
            self.url,
            {"user_ids": self.participant.id},
        )

        self.assertEqual(response.status_code, 401)

    def test_user_can_retrieve_own_presence(self):
        self.create_presence(self.user)

        with patch("accounts.views.redis_client.zcount", return_value=1):
            response = self.client.get(
                self.url,
                {"user_ids": self.user.id},
            )

        self.assertEqual(response.status_code, 200)
        result = self.get_result(response, self.user.id)

        self.assertIsNotNone(result["last_seen"])

    def test_user_can_retrieve_shared_participant_presence(self):
        self.create_presence(self.participant)

        with patch("accounts.views.redis_client.zcount", return_value=1):
            response = self.client.get(
                self.url,
                {"user_ids": self.participant.id}
            )

        self.assertEqual(response.status_code, 200)
        result = self.get_result(response, self.participant.id)
        self.assertTrue(result["online"])
        self.assertIsNotNone(result["last_seen"])

    def test_unrelated_user_with_private_visibility_is_rejected(self):
        self.create_presence(self.stranger)

        response = self.client.get(
            self.url,
            {
                "user_ids": self.stranger.id
            },
        )

        self.assertEqual(response.status_code, 403)

    def test_everyone_visibility_allows_unrelated_user_lookup(self):
        self.create_presence(
            self.stranger,
            online_visibility=UserPresence.Visibility.EVERYONE,
            last_seen_visibility = UserPresence.Visibility.EVERYONE,
        )

        with patch("accounts.views.redis_client.zcount", return_value=1):
            response = self.client.get(
                self.url,
                {"user_ids": self.stranger.id},
            )

        self.assertEqual(response.status_code, 200)

        result = self.get_result(response, self.stranger.id)

        self.assertTrue(result["online"])

        self.assertIsNotNone(result["last_seen"])

    def test_nobody_online_visibility_hides_online_slate(self):
        self.create_presence(
            self.participant,
            online_visibility=UserPresence.Visibility.NOBODY,
        )

        response = self.client.get(
            self.url,
            {"user_ids": self.participant.id}
        )

        self.assertEqual(response.status_code, 200)

        result =self.get_result(response, self.participant.id)

        self.assertIsNone(result["online"])

        self.assertIsNotNone(result["last_seen"])

    def test_nobody_last_seen_visibility_hides_timestamp(self):
        self.create_presence(
            self.participant,
            last_seen_visibility=UserPresence.Visibility.NOBODY
        )

        with patch("accounts.views.redis_client.zcount", return_value=1):
            response = self.client.get(
                self.url,
                {
                    "user_ids": self.participant.id
                }
            )

        self.assertEqual(response.status_code, 200)

        print("API RESPONSE:", response.data)
        print("PARTICIPANT ID:", self.participant.id)
        

        result = self.get_result(response, self.participant.id)
        

        self.assertTrue(result["online"])
        self.assertIsNone(result["last_seen"])

    def test_redis_failure_returns_service_unavailable(self):
        self.create_presence(self.participant)

        with patch(
            "accounts.views.redis_client.zcount",
            side_effect=RedisError("Redis connection failed"),

        ):
            response = self.client.get(
                self.url,
                {"user_ids": self.participant.id},
            )

        self.assertEqual(response.status_code, 503)

    def test_missing_user_ids_returns_bad_request(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 400)

    def test_invalid_user_ids_returns_bad_request(self):
        response = self.client.get(
            self.url,
            {"user_ids": "abc"},
        )

        self.assertEqual(response.status_code, 400)

    def test_everyone_online_private_last_seen(self):
        self.create_presence(
            self.stranger,
            online_visibility=UserPresence.Visibility.EVERYONE,
            last_seen_visibility=UserPresence.Visibility.CONVERSATIONS,
        )

        with patch(
            "accounts.views.redis_client.zcount",
            return_value=1
        ):
            response = self.client.get(
                self.url,
                {"user_ids": self.stranger.id},
            )

        self.assertEqual(response.status_code, 200)
        result = self.get_result(response, self.stranger.id)
        self.assertTrue(result["online"])
        self.assertIsNone(result["last_seen"])

    def test_private_online_everyone_last_seen(self):
        self.create_presence(
            self.stranger,
            online_visibility=UserPresence.Visibility.CONVERSATIONS,
            last_seen_visibility=UserPresence.Visibility.EVERYONE,
        )

        response = self.client.get(
            self.url,
            {"user_ids": self.stranger.id}
        )

        self.assertEqual(response.status_code, 200)
        result = self.get_result(response, self.stranger.id)

        self.assertIsNone(result["online"])

        self.assertIsNotNone(result["last_seen"])

    def test_user_can_retrieve_presence_settings(self):
        response = self.client.get(self.settings_url)

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response.data["online_visibility"],
            UserPresence.Visibility.CONVERSATIONS,
        )

        self.assertEqual(
            response.data["last_seen_visibility"],
            UserPresence.Visibility.CONVERSATIONS,
        )

    def test_user_can_update_online_visibity(self):
        response = self.client.patch(
            self.settings_url,
            {"online_visibility": UserPresence.Visibility.EVERYONE},
            format="json"
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response.data["online_visibility"],
            UserPresence.Visibility.EVERYONE
        )

        self.assertEqual(
            UserPresence.objects.get(user=self.user).online_visibility,
            UserPresence.Visibility.EVERYONE
        )

    def test_user_can_update_both_visibility_settings(self):
        response = self.client.patch(
            self.settings_url,
            {
                "online_visibility":
                UserPresence.Visibility.NOBODY,
                "last_seen_visibility": UserPresence.Visibility.EVERYONE
            },
            format="json"
        )

        self.assertEqual(response.status_code, 200)

        presence = UserPresence.objects.get(user=self.user)
        self.assertEqual(
            presence.online_visibility,
            UserPresence.Visibility.NOBODY,
        )

        self.assertEqual(
            presence.last_seen_visibility,
            UserPresence.Visibility.EVERYONE,
        )

    def test_invalid_visibility_value_is_rejected(self):
        response = self.client.patch(
            self.settings_url,
            {
                "online_visibility": "INVALID"
            },
            format="json"
        )

        self.assertEqual(response.status_code, 400)

    def test_unsupported_settings_field_is_rejected(self):
        response = self.client.patch(
            self.settings_url,
            {"last_seen": "2026-12-09"},
            format="json"
        )

        self.assertEqual(response.status_code, 400)

    def test_unauthenticated_user_cannot_access_presence_settings(self):
        self.client.force_authenticate(user=None)

        response = self.client.get(self.settings_url)

        self.assertEqual(response.status_code, 401)

    def test_empty_presence_settings_update_is_rejected(self):
        response = self.client.patch(
            self.settings_url,
            {},
            format="json"
        )

        self.assertEqual(response.status_code, 400)

    def test_updating_one_setting_preserves_the_other(self):
        self.create_presence(
            self.user,
            online_visibility=UserPresence.Visibility.NOBODY,
            last_seen_visibility=UserPresence.Visibility.EVERYONE,
        )

        response = self.client.patch(
            self.settings_url,
            {"online_visibility": UserPresence.Visibility.EVERYONE
            },
            format="json"
        )

        self.assertEqual(response.status_code, 200)

        presence = UserPresence.objects.get(user=self.user)

        self.assertEqual(
            presence.online_visibility,
            UserPresence.Visibility.EVERYONE,
        )

        self.assertEqual(
            presence.last_seen_visibility,
            UserPresence.Visibility.EVERYONE
        )