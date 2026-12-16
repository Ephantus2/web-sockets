from datetime import timedelta
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase
from chat.models import Story, StoryView
from accounts.models import UserBlock

User = get_user_model()

class StoryViewTest(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username="storyowner",
            password="testpassword123"
        )

        self.viewer = User.objects.create_user(
            username="storyviewer",
            password="testpassword123"
        )

        self.client.force_authenticate(user=self.viewer)

        self.story = Story.objects.create(
            user=self.owner,
            media_type=Story.MediaType.IMAGE,
            media_url="https://res.cloudinary.com/demo/image/upload/test.jpg",
            caption="Testing views",
            file_size=1024,
            expires_at=timezone.now() + timedelta(hours=24)
        )

    def test_user_can_view_story(self):
        url = reverse("story-view", kwargs={"story_id": self.story.id})

        response = self.client.post(url)

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED
        )

        self.assertTrue(
            StoryView.objects.filter(
                story=self.story,
                viewer=self.viewer
            ).exists()
        )

    def test_duplicate_views_are_not_created(self):
        url = reverse(
            "story-view",
            kwargs={"story_id": self.story.id}
        )

        self.client.post(url)

        response = self.client.post(url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK
        )

        self.assertEqual(
            StoryView.objects.filter(
                story=self.story,
                viewer=self.viewer
            ).count(),
            1
        )

    def test_owner_cannot_register_view_on_own_story(self):
        self.client.force_authenticate(user=self.owner)

        url = reverse(
            "story-view",
            kwargs={
                "story_id": self.story.id
            }
        )

        response = self.client.post(url)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        self.assertEqual(StoryView.objects.count(), 0)

    def test_expired_story_cannot_be_viewed(self):
        self.story.expires_at = timezone.now() - timedelta(hours=1)

        self.story.save()

        url = reverse(
            "story-view",
            kwargs={"story_id": self.story.id}
        )

        response = self.client.post(url)

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND
        )

    def test_blocked_user_cannot_view_story(self):
        UserBlock.objects.create(
            blocker=self.owner,
            blocked=self.viewer
        )

        url = reverse(
            "story-view",
            kwargs={"story_id": self.story.id}
        )

        response = self.client.post(url)

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        self.assertEqual(StoryView.objects.count(), 0)

    def test_only_owner_can_view_story_viewers(self):
        url = reverse(
            "story-viewers",
            kwargs={"story_id": self.story.id}
        )

        response = self.client.get(url)

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND
        )

        self.client.force_authenticate(user=self.owner)

        StoryView.objects.create(
            story=self.story,
            viewer=self.viewer
        )

        response=self.client.get(url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK
        )

        self.assertEqual(response.data["total_views"], 1)

        self.assertEqual(response.data["viewers"][0]["username"], self.viewer.username)