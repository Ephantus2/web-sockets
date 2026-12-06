from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from chat.models import MessageTemplate

User = get_user_model()

@override_settings(SECURE_SSL_REDIRECT=False)
class MessageTemplateAPITests(TestCase):
    def setUp(self):
        self.alice = User.objects.create_user(
            username="alice",
            password="testpassword123"
        )

        self.bob = User.objects.create_user(
            username="bob",
            password="testpassword123",
        )

        self.client = APIClient()

        self.client.force_authenticate(user=self.alice)

        self.list_url = "/api/message-templates/"

    def create_template(self, user=None, **overrides):
        data = {
            "title": "Greeting",
            "content": "Hello, how are you?",
        }

        data.update(overrides)

        return MessageTemplate.objects.create(
            user=user or self.alice,
            **data,
        )

    # Creation

    def test_user_can_create_template(self):
        response = self.client.post(
            self.list_url,
            {
                "title": "welcome",
                "content": "Welcome to our plartform!",
            },
            format = "json"
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(MessageTemplate.objects.count(), 1)

        template = MessageTemplate.objects.get()

        self.assertEqual(template.user, self.alice)

        self.assertEqual(template.content, "Welcome to our plartform!")

    def test_user_rejects_empty_title(self):
        response = self.client.post(
            self.list_url,
            {
                "title": "  ",
                "content": "Some message content",
            },
            format = "json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(MessageTemplate.objects.count(), 0)

    def test_template_rejects_empty_content(self):
        response = self.client.post(
            self.list_url,
            {
                "title": "Welcome",
                "content": "  ",

            },
            format = "json"
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(MessageTemplate.objects.count(), 0)

        # Listing and searching

    def test_user_only_sees_own_templates(self):
        self.create_template(title="Alice template")
        self.create_template(
            user=self.bob,
            title="Bob template",
        )

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["title"], "Alice template")

    def test_user_can_search_templates_by_title(self):
        self.create_template(
            title="Meeting reminder",
            content="See you soon.",
        )

        self.create_template(
            title="Birthday greeting",
            content="Happy birthday!",
        )

        response = self.client.get(
            self.list_url,
            {"search": "meeting"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(
            response.data[0]["title"],
            "Meeting reminder",
        )

    def test_user_can_search_templates_by_content(self):
        self.create_template(
            title="First template",
            content="Your verification code is 12345.",
        )
        self.create_template(
            title="Second template",
            content="Welcome to the plartform.",
        )

        response = self.client.get(
            self.list_url,
            {"search": "verification"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)

        self.assertEqual(
            response.data[0]["title"],
            "First template",
        )

    # Retrival and modification

    def test_user_can_retrieve_own_template(self):
        template = self.create_template()

        response = self.client.get(
            f"{self.list_url}{template.id}/"
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(response.data["id"], template.id)

    def test_user_can_update_own_template(self):
        template = self.create_template()

        response = self.client.patch(
            f"{self.list_url}{template.id}/",
            {
                "title": "Updated greeting",
                "content": "This is the updated message.",
            },
            format = "json",
        )

        self.assertEqual(response.status_code, 200)
        template.refresh_from_db()

        self.assertEqual(template.title, "Updated greeting")
        self.assertEqual(template.content, "This is the updated message.")

    # Ownership  protection

    def test_user_cannot_retrieve_another_users_template(self):
        template = self.create_template(user=self.bob)

        response = self.client.get(
            f"{self.list_url}{template.id}/"
        )

        self.assertEqual(response.status_code, 404)

    def test_user_cannot_update_another_users_template(self):
        template = self.create_template(user=self.bob)

        response = self.client.patch(
            f"{self.list_url}{template.id}/",
            {"title": "Hijacked template"},
            format="json"
        )

        self.assertEqual(response.status_code, 404)
        template.refresh_from_db()

        self.assertEqual(template.title, "Greeting")

    def test_user_cannot_delete_another_users_template(self):
        template = self.create_template(user=self.bob)

        response = self.client.delete(
            f"{self.list_url}{template.id}/"
        )

        self.assertEqual(response.status_code, 404)

        self.assertTrue(MessageTemplate.objects.filter(id=template.id).exists())

    # Deletion

    def test_user_can_delete_own_template(self):
        template = self.create_template()

        response = self.client.delete(
            f"{self.list_url}{template.id}/"
        )

        self.assertEqual(response.status_code, 204)

        self.assertFalse(
            MessageTemplate.objects.filter(id=template.id).exists()
        )