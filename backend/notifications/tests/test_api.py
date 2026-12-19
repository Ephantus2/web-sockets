from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase
from notifications.models import Notification, NotificationPreference

User = get_user_model()

class NotificationAPITests(APITestCase):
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

        self.client.force_authenticate(
            user=self.bob
        )

    def create_notification(
            self,
            recipient,
            is_read=False
    ):
        return Notification.objects.create(
            recipient=recipient,
            sender=self.alice,
            notification_type="MESSAGE",
            title="New Message",
            message="You received a message.",
            is_read=is_read
        )

    def test_unread_filter_returns_only_unread_notifications(self):
        read_notifications = self.create_notification(
            recipient=self.bob,
            is_read=True
        )

        unread_notification = self.create_notification(
            recipient=self.bob,
            is_read=False
        )

        response = self.client.get(
            "/api/notifications/?unread=true"
        )

        self.assertEqual(response.status_code, 200)

        returned_ids = [
            item["id"]
            for item in response.data
        ]

        self.assertIn(
            unread_notification.id,
            returned_ids
        )

        self.assertNotIn(
            read_notifications.id,
            returned_ids
        )

    def test_unread_count_is_scoped_to_authenticated_user(self):
        self.create_notification(
            recipient=self.bob,
            is_read=False
        )

        self.create_notification(
            recipient=self.bob,
            is_read=False
        )

        self.create_notification(
            recipient=self.alice,
            is_read=False
        )

        response = self.client.get(
            "/api/notifications/unread-count/"
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(response.data["unread_count"], 2)

    def test_marking_notification_read_updates_unread_count(self):
        notification = self.create_notification(
            recipient=self.bob,
            is_read=False
        )

        response = self.client.patch(
            f"/api/notifications/{notification.id}/read/"
        )

        self.assertEqual(response.status_code, 200)

        notification.refresh_from_db()

        self.assertTrue(notification.is_read)

        count_response = self.client.get(
            "/api/notifications/unread-count/"
        )

        self.assertEqual(
            count_response.data["unread_count"],
            0
        )

    def test_mark_all_read_only_updates_current_users_notifications(self):
        bob_notification_1 = self.create_notification(
            recipient = self.bob,
            is_read=False
        )

        bob_notification_2 = self.create_notification(
            recipient=self.bob,
            is_read=False
        )

        alice_notification = self.create_notification(
            recipient=self.alice,
            is_read=False
        )

        response = self.client.post(
            "/api/notifications/read-all/"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.data["updated_count"],
            2
        )

        bob_notification_1.refresh_from_db()
        bob_notification_2.refresh_from_db()
        alice_notification.refresh_from_db()

        self.assertTrue(bob_notification_1.is_read)
        self.assertTrue(bob_notification_2.is_read)
        self.assertFalse(alice_notification.is_read)

    def test_user_cannot_mark_another_users_notifications_read(self):
        notification = self.create_notification(
            recipient=self.alice,
            is_read=False
        )

        response = self.client.patch(
            f"/api/notifications/{notification.id}/read/"
        )

        self.assertEqual(response.status_code, 404)
        notification.refresh_from_db()

        self.assertFalse(notification.is_read)

class NotificationPreferenceAPITests(APITestCase):
    def setUp(self):
        self.alice = User.objects.create_user(
            username="alice",
            password="testpassword123"
        )

        self.bob = User.objects.create_user(
            username="bob",
            password="testpassword123"
        )

        self.client.force_authenticate(user=self.alice)

        self.url = "/api/notifications/preferences/"

    def test_get_creates_default_preferences(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)

        self.assertTrue(
            response.data["message_notifications"]
        )

        self.assertTrue(
            response.data["mention_notifications"]
        )

        self.assertTrue(
            response.data["story_reply_notifications"]
        )

        self.assertTrue(
            response.data["story_reaction_notifications"]
        )

        self.assertTrue(
            NotificationPreference.objects.filter(
                user=self.alice
            ).exists()
        )

    def test_patch_updates_only_selected_preferences(self):
        self.client.patch(self.url)

        response = self.client.patch(
            self.url,
            {
                "message_notifications": False,
                "mention_notifications": False
            },
            format="json"
        )

        self.assertEqual(response.status_code, 200)

        self.assertFalse(
            response.data["message_notifications"]
        )

        self.assertTrue(
            response.data["story_reply_notifications"]
        )

        self.assertTrue(
            response.data["story_reaction_notifications"]
        )

    def test_preferences_are_isolated_per_user(self):
        self.client.patch(
            self.url,
            {"message_notifications": False},
            format="json"
        )

        self.client.force_authenticate(user=self.bob)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)

        self.assertTrue(
            response.data["message_notifications"]
        )

    def test_unknown_preference_field_is_rejected(self):
        response = self.client.patch(
            self.url,
            {"some_other_setting": False},
            format="json"
        )

        self.assertEqual(response.status_code, 400)

    def test_invalid_boolean_value_is_rejected(self):
        response = self.client.patch(
            self.url,
            {"message_notifications": "not-a-boolean"},
            format="json"
        )

        self.assertEqual(response.status_code, 400)