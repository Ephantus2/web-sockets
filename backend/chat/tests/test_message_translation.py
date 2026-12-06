from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from chat.models import Conversation, Message
from chat.translation import TranslationError


User = get_user_model()


@override_settings(SECURE_SSL_REDIRECT=False)
class MessageTranslationAPITests(TestCase):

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

        self.client = APIClient()
        self.client.force_authenticate(user=self.alice)

        self.conversation = Conversation.objects.create(
            name="Translation test conversation"
        )

        self.conversation.participants.add(
            self.alice,
            self.bob
        )

        self.message = Message.objects.create(
            conversation=self.conversation,
            sender=self.bob,
            content="Good morning, how are you?"
        )

        self.translate_url = (
            f"/api/conversations/{self.conversation.id}/"
            f"messages/{self.message.id}/translate/"
        )

        self.translation_data = {
            "source_language": "en",
            "target_language": "sw"
        }

    # Successful translation

    @patch("chat.views.translate_text")
    def test_user_can_translate_message(
        self,
        mock_translate
    ):
        mock_translate.return_value = (
            "Habari za asubuhi, habari yako?"
        )

        response = self.client.post(
            self.translate_url,
            self.translation_data,
            format="json"
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response.data["original_text"],
            "Good morning, how are you?"
        )

        self.assertEqual(
            response.data["translated_text"],
            "Habari za asubuhi, habari yako?"
        )

        self.assertEqual(
            response.data["source_language"],
            "en"
        )

        self.assertEqual(
            response.data["target_language"],
            "sw"
        )

        mock_translate.assert_called_once_with(
            text="Good morning, how are you?",
            source_language="en",
            target_language="sw"
        )

    @patch("chat.views.translate_text")
    def test_translation_does_not_modify_original_message(
        self,
        mock_translate
    ):
        mock_translate.return_value = "Habari za asubuhi"

        original_content = self.message.content

        response = self.client.post(
            self.translate_url,
            self.translation_data,
            format="json"
        )

        self.assertEqual(response.status_code, 200)

        self.message.refresh_from_db()

        self.assertEqual(
            self.message.content,
            original_content
        )

    # Authorization

    def test_non_participant_cannot_translate_message(self):
        self.client.force_authenticate(user=self.charlie)

        response = self.client.post(
            self.translate_url,
            self.translation_data,
            format="json"
        )

        self.assertEqual(response.status_code, 404)

    def test_message_must_belong_to_requested_conversation(self):
        another_conversation = Conversation.objects.create(
            name="Another conversation"
        )

        another_conversation.participants.add(self.alice)

        url = (
            f"/api/conversations/{another_conversation.id}/"
            f"messages/{self.message.id}/translate/"
        )

        response = self.client.post(
            url,
            self.translation_data,
            format="json"
        )

        self.assertEqual(response.status_code, 404)

    # Deleted messages

    def test_deleted_message_cannot_be_translated(self):
        self.message.is_deleted = True
        self.message.save()

        response = self.client.post(
            self.translate_url,
            self.translation_data,
            format="json"
        )

        self.assertEqual(response.status_code, 400)

    def test_message_hidden_from_user_cannot_be_translated(self):
        self.message.deleted_for.add(self.alice)

        response = self.client.post(
            self.translate_url,
            self.translation_data,
            format="json"
        )

        self.assertEqual(response.status_code, 404)

    # Validation

    def test_unsupported_language_is_rejected(self):
        data = {
            "source_language": "xx",
            "target_language": "sw"
        }

        response = self.client.post(
            self.translate_url,
            data,
            format="json"
        )

        self.assertEqual(response.status_code, 400)

    def test_same_source_and_target_language_is_rejected(self):
        data = {
            "source_language": "en",
            "target_language": "en"
        }

        response = self.client.post(
            self.translate_url,
            data,
            format="json"
        )

        self.assertEqual(response.status_code, 400)

    # Provider failures

    @patch("chat.views.translate_text")
    def test_provider_failure_returns_gateway_error(
        self,
        mock_translate
    ):
        mock_translate.side_effect = TranslationError(
            "The translation service is temporarily unavailable."
        )

        response = self.client.post(
            self.translate_url,
            self.translation_data,
            format="json"
        )

        self.assertEqual(response.status_code, 502)

        self.assertIn("error", response.data)

    def test_empty_message_cannot_be_translated(self):
        self.message.content = "   "
        self.message.save()

        response = self.client.post(
            self.translate_url,
            self.translation_data,
            format="json"
        )

        self.assertEqual(response.status_code, 400)