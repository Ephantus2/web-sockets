from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from rest_framework.test import APIClient
from .models import UserBlock, UserPresence

from chat.models import Conversation

User = get_user_model()

class UserBlockingAPITests(TestCase):
    def setUp(self):
        self.client = APIClient()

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
            password="testpassword123",
        )

        self.block_url = reverse("user-blocks")

        self.client.force_authenticate(user=self.alice)

    def test_user_can_block_another_user(self):
        response = self.client.post(
            self.block_url,
            {"user_id": self.bob.id},
        )

        self.assertEqual(response.status_code, 201)

        self.assertEqual(response.status_code, 201)

        self.assertTrue(
            UserBlock.objects.filter(
                blocker=self.alice,
                blocked=self.bob
            ).exists()
        )

    def test_duplicate_block_does_not_create_another_record(self):
        UserBlock.objects.create(
            blocker=self.alice,
            blocked=self.bob
        )

        response = self.client.post(
            self.block_url,
            {"user_id": self.bob.id}
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(UserBlock.objects.count(), 1)

    def test_user_cannot_block_themselves(self):
        response=self.client.post(
            self.block_url,
            {"user_id": self.alice.id},
        )

        self.assertEqual(response.status_code, 400)

    def test_blocking_nonexisting_user_returns_404(self):
        response = self.client.post(
            self.block_url,
            {"user_id": 999999},
        )

        self.assertEqual(response.status_code, 404)

    def test_user_can_list_blocked_users(self):
        UserBlock.objects.create(
            blocker=self.alice,
            blocked=self.bob
        )

        response = self.client.get(self.block_url)

        self.assertEqual(response.status_code, 200)

        self.assertEqual(len(response.data["results"]), 1)

        self.assertEqual(response.data["results"][0]["user_id"], self.bob.id)

    def test_user_can_block_another_user(self):
        UserBlock.objects.create(
            blocker=self.alice,
            blocked=self.bob
        )

        response = self.client.delete(
            reverse(
                "user-unblock",
                kwargs={"user_id": self.bob.id}
            )
        )

        self.assertEqual(response.status_code, 200)

        self.assertFalse(
            UserBlock.objects.filter(
                blocker=self.alice,
                blocked=self.bob
            ).exists()
        )

    def test_repeated_unblock_is_safe(self):
        response = self.client.delete(
            reverse(
                "user-unblock",
                kwargs={"user_id": self.bob.id}
            )
        )

        self.assertEqual(response.status_code, 200)

class BlockingPresenceTests(TestCase):
    def setUp(self):
        self.client = APIClient()

        self.alice = User.objects.create_user(
            username="presence_alice",
            password="testpassword123"
        )

        self.bob = User.objects.create_user(
            username="presence_bob",
            password="testpassword123"
        )

        self.conversation = Conversation.objects.create()

        self.conversation.participants.add(
            self.alice,
            self.bob
        )

        self.url = reverse("user-presence")

        self.client.force_authenticate(user=self.alice)

    def test_blocking_hides_online_and_last_seen_both_ways(self):

        UserPresence.objects.create(
            user=self.bob,
            last_seen=timezone.now(),
            online_visibility=UserPresence.Visibility.EVERYONE,
            last_seen_visibility=UserPresence.Visibility.EVERYONE,
        )

        # Bob blocks alice

        UserBlock.objects.create(
            blocker=self.bob,
            blocked=self.alice
        )

        response = self.client.get(
            self.url, {"user_ids": self.bob.id},
        )

        self.assertEqual(response.status_code, 200)
        print("\nPRESENCE DEBUG:", response.data)

        result = response.data["results"][0]

        self.assertIsNone(result["online"])

        self.assertIsNone(result["last_seen"])