from django.contrib.auth import get_user_model

from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from chat.models import Conversation

User = get_user_model()

class DisappearingMessageSettingsTests(TestCase):
    def setUp(self):
        self.alice = User.objects.create_user(
            username = "settings_alice",
            password="testpassword123"
        )

        self.bob = User.objects.create_user(
            username="settings_bob",
            password="testpassword123"
        )

        self.charlie = User.objects.create_user(
            username="settings_charlie",
            password="testpassword123"
        )

        self.conversation = Conversation.objects.create(
            name="Private Conversation"
        )

        self.conversation.participants.add(
            self.alice,
            self.bob
        )

        self.url = reverse(
            "disappearing-messages-settings",
            kwargs={"conversation_id": self.conversation.id}
        )

        self.client = APIClient()

    def test_participant_can_retrieve_settings(self):
        self.client.force_authenticate(user=self.alice)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)

        self.assertFalse(response.data["disappearing_messages"])

        self.assertEqual(response.data["message_expiry"], "24_hours")

    def test_non_participant_cannot_retrieve_settings(self):
        self.client.force_authenticate(user=self.charlie)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 404)

    def test_private_participant_can_enable_disappearing_messages(self):
        self.client.force_authenticate(user=self.alice)

        response = self.client.patch(
            self.url,
            {"disappearing_messages": True},
            format="json"
        )

        self.assertEqual(response.status_code, 200)

        self.conversation.refresh_from_db()

        self.assertTrue(self.conversation.disappearing_messages)

    def test_private_participant_can_change_expiry_duration(self):
        self.client.force_authenticate(user=self.bob)

        response = self.client.patch(
            self.url,
            {"message_expiry": "7_days"},
            format="json"
        )

        self.assertEqual(response.status_code, 200)

        self.conversation.refresh_from_db()

        self.assertEqual(
            self.conversation.message_expiry,
            "7_days"
        )

    def test_partial_update_preserves_other_setting(self):
        self.conversation.disappearing_messages = True

        self.conversation.message_expiry = "7_days"
        self.conversation.save()

        self.client.force_authenticate(user=self.alice)

        response = self.client.patch(
            self.url,
            {"disappearing_messages": False},
            format="json"
        )

        self.assertEqual(response.status_code, 200)

        self.conversation.refresh_from_db()

        self.assertFalse(self.conversation.disappearing_messages)
        self.assertEqual(self.conversation.message_expiry, "7_days")

    def test_invalid_expiry_is_rejected(self):
        self.client.force_authenticate(user=self.alice)

        response = self.client.patch(
            self.url,
            {"message_expiry": "30_days"},
            format="json"
        )

        self.assertEqual(response.status_code, 400)

    def test_non_boolean_enebled_value_is_rejected(self):
        self.client.force_authenticate(user=self.alice)

        response = self.client.patch(
            self.url,
            {"disappearing_messages": "yes"},
            format="json"
        )

        self.assertEqual(response.status_code, 400)

    def test_empty_patch_is_rejected(self):
        self.client.force_authenticate(user=self.alice)

        response = self.client.patch(
            self.url,
            {},
            format="json"
        )

        self.assertEqual(response.status_code, 400)

    def test_group_member_cannot_change_settings(self):
        group = Conversation.objects.create(
            name="Testing Group",
            is_group=True,
            owner=self.alice
        )

        group.participants.add(
            self.alice,
            self.bob,
            self.charlie
        )

        self.client.force_authenticate(user=self.bob)

        response = self.client.patch(
            reverse(
                "disappearing-messages-settings",
                kwargs={"conversation_id": group.id}
            ),
            {"disappearing_messages": True},
            format="json"
        )

        self.assertEqual(response.status_code, 403)

    def test_group_admin_can_change_settings(self):
        group = Conversation.objects.create(
            name="Admin Testing Group",
            is_group=True,
            owner=self.alice
        )

        group.participants.add(
            self.alice,
            self.bob
        )

        group.admins.add(self.bob)

        self.client.force_authenticate(user=self.bob)

        response = self.client.patch(
            reverse(
                "disappearing-messages-settings",
                kwargs={"conversation_id": group.id}
            ),
            {"disappearing_messages": True},
            format="json"
        )

        self.assertEqual(response.status_code, 200)

    def test_group_owner_can_change_settings(self):
        group = Conversation.objects.create(
            name="Owner Testing Group",
            is_group=True,
            owner=self.alice
        )

        group.participants.add(
            self.alice,
            self.bob
        )

        self.client.force_authenticate(
            user=self.alice
        )

        response = self.client.patch(
            reverse(
                "disappearing-messages-settings",
                kwargs={"conversation_id": group.id}
            ),
            {"message_expiry": "90_days"},
            format="json"
        )

        self.assertEqual(response.status_code, 200)