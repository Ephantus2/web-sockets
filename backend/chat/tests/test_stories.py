from datetime import timedelta
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase
from rest_framework import status
from django.core.files.uploadedfile import SimpleUploadedFile

from chat.models import Story,StoryView
from accounts.models import UserBlock

User = get_user_model()

class StoryUploadTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="storyuser",
            password="testpassword123"
        )

        self.client.force_authenticate(user=self.user)

        self.url = reverse("story-upload")

    @patch("chat.views.cloudinary.uploader.upload")
    def test_user_can_upload_image_story(self, mock_upload):
        mock_upload.return_value = {
            "public_id": "tealtime/stories/test-image",
            "secure_url": "https://res.cloudinary.com/demo/image/upload/test.jpg",
            "resource_type": "image",
            "format": "jpg",
            "bytes": 1024, 
        }

        image = SimpleUploadedFile(
            "test.jpg",
            b"\xff\xd8\xff" + b"\x00" * 20,
            content_type="image/jpeg"
        )

        response = self.client.post(
            self.url,
            {
                "media": image,
                "caption": "My first story"
                
            },
            format="multipart"
        )

        print("IMAGE UPLOAD RESPONSE:", response.data)

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED
        )

        story = Story.objects.get(user=self.user)

        self.assertEqual(story.media_type, Story.MediaType.IMAGE)
        self.assertEqual(story.caption, "My first story")
        self.assertEqual(story.public_id, "tealtime/stories/test-image")

        self.assertGreater(
            story.expires_at,
            timezone.now() + timedelta(hours=23)
        )

        mock_upload.assert_called_once()

    @patch("chat.views.cloudinary.uploader.upload")
    def test_user_cab_upload_video_within_duration_limit(self, mock_upload):
        mock_upload.return_value = {
            "public_id": "tealtime/stories/text-video",
            "secure_url": "https://res.cloudinary.com/demo/video/upload/test.mp4",
            "resource_type": "video",
            "duration": 30.0,
            "format": "mp4",
            "bytes": 2048
        }

        video = SimpleUploadedFile(
            "test.mp4",
            b"\x00\x00\x00\x18ftyp" + b"\x00" * 20,
            content_type="video/mp4"
        )

        response = self.client.post(
            self.url,
            {"media": video},
            format="multipart"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED
        )

        story = Story.objects.get(user=self.user)

        self.assertEqual(story.media_type, Story.MediaType.VIDEO)
        self.assertEqual(story.duration, 30)

    @patch("chat.views.cloudinary.uploader.destroy")
    @patch("chat.views.cloudinary.uploader.upload")
    def test_video_longer_than_30_seconds_is_rejected(
        self,
        mock_upload,
        mock_destroy
    ):
        mock_upload.return_value = {
            "public_id": "tealtime/stories/long-video",
            "secure_url": "https://res.cloudinary.com/demo/video/upload/long.mp4",
            "duration": 31.5,
        }

        video = SimpleUploadedFile(
            "long.mp4",
            b"\x00\x00\x00\x18ftyp" + b"\x00" * 20,
            content_type = "video/mp4"
        )

        response = self.client.post(
            self.url,
            {"media": video},
            format="multipart"
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        self.assertEqual(Story.objects.count(), 0)

        mock_destroy.assert_called_once_with(
            "tealtime/stories/long-video",
            resource_type = "video"
        )

    @patch("chat.views.cloudinary.uploader.upload")
    def test_invalid_image_content_is_rejected(self, mock_upload):
        image = SimpleUploadedFile(
            "fake.jpg",
            b"This is not a real JPEG file",
            content_type="image/jpeg"
        )

        response = self.client.post(
            self.url,
            {"media": image},
            format="multipart"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )

        self.assertEqual(Story.objects.count(), 0)
        mock_upload.assert_not_called()

    @patch("chat.views.cloudinary.uploader.upload")
    def test_cloudinary_failuer_does_not_create_story(self, mock_upload):
        mock_upload.side_effect = Exception("Cloudinary unavailable")

        image = SimpleUploadedFile(
            "test.jpg",
            b"\xff\xd8\xff" + b"\x00" * 20,
            content_type="image/jpeg"
        )

        response = self.client.post(
            self.url,
            {"media": image},
            format="multipart"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_502_BAD_GATEWAY
        )

        self.assertEqual(Story.objects.count(), 0)

class StoryFeedTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="feeduser",
            password="testpassword123"
        )

        self.other_user = User.objects.create_user(
            username="otheruser",
            password="testpassword123"
        )

        self.third_user = User.objects.create_user(
            username="thirduser",
            password="testpassword123"
        )

        self.client.force_authenticate(user=self.user)

        self.url = reverse("story-feed")

    def create_story(self, user, public_id, hours=24):
        return Story.objects.create(
            user=user,
            media_type=Story.MediaType.IMAGE,
            media_url=(
                "https://res.cloudinary.com/demo/image/upload/test.jpg"
            ),
            public_id=public_id,
            caption="Test story",
            file_size = 1024,
            expires_at=timezone.now() + timedelta(hours=hours)
        )

    def test_feed_groups_by_owner(self):
        self.create_story(
            self.user,
            "feed/own-1"
        )

        self.create_story(
            self.other_user,
            "feed/other-1"
        )

        self.create_story(
            self.other_user,
            "feed/other-2"
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        results = response.data["results"]

        self.assertEqual(len(results), 2)

        other_user_group = next(
            group for group in results
            if group["user_id"] == self.other_user.id
        )

        self.assertEqual(len(other_user_group["stories"]), 2)


    def test_expired_stories_are_excluded(self):
        self.create_story(
            self.other_user,
            "feed/active"
        )

        self.create_story(
            self.third_user,
            "feed/expired",
            hours=-1
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        returned_user_ids = [
            group["user_id"]
            for group in response.data["results"]
        ]

        self.assertIn(self.other_user.id, returned_user_ids)
        self.assertNotIn(self.third_user.id, returned_user_ids)

    def test_viewed_and_unseen_status_is_returned(self):
        viewed_story = self.create_story(
            self.other_user,
            "feed/viewed"
        )

        self.create_story(
            self.other_user,
            "feed/unseen"
        )

        StoryView.objects.create(
            story=viewed_story,
            viewer=self.user
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        other_user_group = next(
            group for group in response.data["results"]
            if group["user_id"] == self.other_user.id
        )

        stories = {
            story["id"] : story
            for story in other_user_group["stories"]
        }

        self.assertTrue(stories[viewed_story.id]["is_viewed"])
        self.assertFalse(other_user_group["has_unseen"] is False)
        self.assertTrue(other_user_group["has_unseen"])

    def test_users_blocked_in_either_direction_are_excluded(self):
        self.create_story(
            self.other_user,
            "feed/blocked-by-me"
        )

        self.create_story(
            self.third_user,
            "feed/blocked-me"
        )

        # Current user blocks other user.

        UserBlock.objects.create(
            blocker=self.user,
            blocked=self.other_user
        )

        # third user blocks current user.

        UserBlock.objects.create(
            blocker=self.third_user,
            blocked=self.user
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        returned_user_ids = [
            group["user_id"]
            for group in
            response.data["results"]
        ]

        self.assertNotIn(self.other_user.id, returned_user_ids)
        self.assertNotIn(self.third_user.id, returned_user_ids)

    def test_user_can_see_own_stories(self):
        self.create_story(
            self.user,
            "feed/my-own-story"
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        own_group = next(
            group for group in response.data["results"]
            if group["user_id"] == self.user.id
        )

        self.assertEqual(len(own_group["stories"]), 1)
        self.assertTrue(own_group["has_unseen"])