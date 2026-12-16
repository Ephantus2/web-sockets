from datetime import timedelta
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from chat.models import Story, StoryView
from chat.tasks import delete_expired_stories

User = get_user_model()

class StoryDeletionTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="storyowner",
            password="testpassword123"
        )

        self.other_user = User.objects.create_user(
            username="otheruser",
            password="testpassword123"
        )

        self.story = Story.objects.create(
            user=self.user,
            media_type=Story.MediaType.IMAGE,
            media_url="https://example.com/story.jpg",
            public_id="tealtime/stories/test_image",
            file_size=1024,
            expires_at=timezone.now() + timedelta(hours=24)
        )

        self.client.force_authenticate(user=self.user)

        self.url = reverse(
            "story-delete",
            kwargs={"story_id": self.story.id}
        )

    @patch("chat.views.cloudinary.uploader.destroy")
    def test_owner_can_delete_story(self, mock_destroy):
        mock_destroy.return_value = {"result": "ok"}

        response = self.client.delete(self.url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK
        )

        self.assertFalse(
            Story.objects.filter(id=self.story.id).exists()
        )

        mock_destroy.assert_called_once_with(
            self.story.public_id,
            resource_type="image"
        )

    @patch("chat.views.cloudinary.uploader.destroy")
    def test_non_owner_cannot_delete_story(self, mock_destroy):
        self.client.force_authenticate(user=self.other_user)

        response = self.client.delete(self.url)

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND
        )

        self.assertTrue(
            Story.objects.filter(id=self.story.id).exists()
        )

        mock_destroy.assert_not_called()

    @patch("chat.views.cloudinary.uploader.destroy")
    def test_cloudinary_failure_preserves_story(self, mock_destroy):
        mock_destroy.return_value = {"result": "error"}

        response = self.client.delete(self.url)

        self.assertEqual(
            response.status_code,
            status.HTTP_502_BAD_GATEWAY
        )

        self.assertTrue(
            Story.objects.filter(id=self.story.id).exists()
        )

    @patch("chat.views.cloudinary.uploader.destroy")
    def test_cloudinary_exception_preserves_story(self, mock_destroy):
        mock_destroy.side_effect = Exception("Cloudinary unavailable")

        response = self.client.delete(self.url)

        self.assertEqual(
            response.status_code,
            status.HTTP_502_BAD_GATEWAY
        )

        self.assertTrue(
            Story.objects.filter(id=self.story.id).exists()
        )


class ExpiredStoryCleanupTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="cleanupuser",
            password="testpassword123"
        )


    @patch("chat.tasks.cloudinary.uploader.destroy")
    def test_expired_story_is_deleted(self, mock_destroy):
        expired_story = Story.objects.create(
            user=self.user,
            media_type=Story.MediaType.IMAGE,
            media_url="https://example.com/expired.jpg",
            public_id="tealtime/stories/expired",
            file_size=1024,
            expires_at=timezone.now() - timedelta(hours=1)

        )

        mock_destroy.return_value = {"result": "ok"}

        result = delete_expired_stories()

        self.assertEqual(result["deleted"], 1)
        self.assertEqual(result["failed"], 0)

        self.assertFalse(
            Story.objects.filter(id=expired_story.id).exists()
        )

        mock_destroy.assert_called_once_with(
            expired_story.public_id,
            resource_type="image"
        )

    @patch("chat.tasks.cloudinary.uploader.destroy")
    def test_active_story_is_not_deleted(self, mock_destroy):
        active_story = Story.objects.create(
            user=self.user,
            media_type=Story.MediaType.VIDEO,
            media_url="https://example.com/active.mp4",
            public_id="tealtime/stories/active",
            file_size=2048,
            duration=20,
            expires_at=timezone.now() + timedelta(hours=12)
        )

        result = delete_expired_stories()

        self.assertEqual(result["deleted"], 0)
        self.assertEqual(result["failed"], 0)
        self.assertTrue(
            Story.objects.filter(id=active_story.id).exists()
        )

        mock_destroy.assert_not_called()

    @patch("chat.tasks.cloudinary.uploader.destroy")
    def test_cloudinary_failure_preserves_expired_story(self, mock_destroy):
        expired_story = Story.objects.create(
            user=self.user,
            media_type=Story.MediaType.VIDEO,
            media_url="https://example.com/expired.mp4",
            public_id="tealtime/stories/failed_video",
            file_size=2048,
            duration=25,
            expires_at=timezone.now() - timedelta(hours=2)
        )

        mock_destroy.return_value = {"result": "error"}

        result = delete_expired_stories()

        self.assertEqual(result["deleted"], 0)

        self.assertEqual(result["failed"], 1)

        self.assertTrue(
            Story.objects.filter(id=expired_story.id).exists()
        )

        mock_destroy.assert_called_once_with(
            expired_story.public_id,
            resource_type="video"
        )