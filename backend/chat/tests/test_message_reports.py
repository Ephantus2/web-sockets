from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient
from chat.models import Conversation, Message, MessageReport

User = get_user_model()

class MessageReportTests(TestCase):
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
            password="testpassword123"
        )

        self.admin = User.objects.create_user(
            username="admin",
            password="testpassword123",
            is_staff=True
        )

        self.conversation = Conversation.objects.create(
            name="Test Conversation"
        )

        self.conversation.participants.add(
            self.alice,
            self.bob
        )

        self.message = Message.objects.create(
            conversation=self.conversation,
            sender=self.bob,
            content="This is a test message."
        )

        self.report_url = f"/api/messages/{self.message.id}/reports/"

        self.moderation_url = "/api/moderation/reports/"

        self.report_payload = {
            "reason": MessageReport.Reason.SPAM,
            "explanation": "This message appears to be spam."
        }

    def authenticate(self, user):
        self.client.force_authenticate(user=user)

    def test_participant_can_report_message(self):
        self.authenticate(self.alice)

        response = self.client.post(
            self.report_url,
            self.report_payload,
            format="json"
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["reason"], MessageReport.Reason.SPAM)

        self.assertTrue(
            MessageReport.objects.filter(
                message=self.message,
                reporter=self.alice
            ).exists()
        )

    def test_report_defaults_to_pending(self):
        self.authenticate(self.alice)

        response = self.client.post(
            self.report_url,
            self.report_payload,
            format="json"
        )

        self.assertEqual(response.status_code, 201)

        self.assertEqual(
            response.data["status"],
            MessageReport.Status.PENDING
        )

    def test_user_cannot_report_own_message(self):
        own_message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="My own message."
        )

        self.authenticate(self.alice)

        response = self.client.post(
            f"/api/messages/{own_message.id}/reports/",
            self.report_payload,
            format="json"
        )

        self.assertEqual(response.status_code, 400)

    def test_non_participants_cannot_report_message(self):
        self.authenticate(self.charlie)

        response = self.client.post(
            self.report_url,
            self.report_payload,
            format="json"
        )

        self.assertEqual(response.status_code, 404)

    def test_user_cannot_report_same_message_twice(self):
        self.authenticate(self.alice)

        first_response = self.client.post(
            self.report_url,
            self.report_payload,
            format="json"
        )

        second_response = self.client.post(
            self.report_url,
            self.report_payload,
            format="json"
        )

        self.assertEqual(first_response.status_code, 201)
        self.assertEqual(second_response.status_code, 409)

        self.assertEqual(MessageReport.objects.filter(
            message=self.message,
            reporter=self.alice
        ).count(), 1)

    def test_invalid_reason_is_rejected(self):
        self.authenticate(self.alice)

        response = self.client.post(
            self.report_url,
            {
                "reason": "INVALID_REASON",
                "explanation": "Invalid reason."
            },
            format="json"
        )

        self.assertEqual(response.status_code, 400)

    def test_deleted_message_cannot_be_reported(self):
        self.message.is_deleted = True
        self.message.save()
        self.authenticate(self.alice)

        response = self.client.post(
            self.report_url,
            self.report_payload,
            format="json"
        )

        self.assertEqual(response.status_code, 400)

    def test_hidden_message_cannot_be_reported(self):
        self.message.deleted_for.add(self.alice)

        self.authenticate(self.alice)

        response = self.client.post(
            self.report_url,
            self.report_payload,
            format="json"
        )

        self.assertEqual(response.status_code, 400)

    def test_regular_user_cannot_access_mederation_list(self):
        self.authenticate(self.alice)

        response = self.client.get(self.moderation_url)

        self.assertEqual(response.status_code, 403)

    def test_admin_can_list_reports(self):
        report = MessageReport.objects.create(
            message=self.message,
            reporter=self.alice,
            reason=MessageReport.Reason.SPAM,
            explanation="Spam message."
        )
    
        self.authenticate(self.admin)
    
        print("\nREPORT COUNT:", MessageReport.objects.count())
        print("CREATED REPORT ID:", report.id)
    
        response = self.client.get(self.moderation_url)
    
        print("RESPONSE STATUS:", response.status_code)
        print("RESPONSE DATA:", response.data)
    
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)

    def test_admin_can_filter_reports_by_status(self):
        MessageReport.objects.create(
            message=self.message,
            reporter = self.alice,
            reason=MessageReport.Reason.SPAM
        )

        self.authenticate(self.admin)

        response = self.client.get(
            self.moderation_url + "?status=PENDING"
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(len(response.data), 1)

    def test_admin_can_review_report(self):
        report = MessageReport.objects.create(
            message=self.message,
            reporter=self.alice,
            reason=MessageReport.Reason.HARRASMENT
        )

        self.authenticate(self.admin)

        response = self.client.patch(
            f"/api/moderation/reports/{report.id}/",
            {
                "status": MessageReport.Status.ACTION_TAKEN,
                "review_note": "Appropriate moderation action taken"
            },
            format="json"
        )

        self.assertEqual(response.status_code, 200)

        report.refresh_from_db()

        self.assertEqual(
            report.status,
            MessageReport.Status.ACTION_TAKEN
        )

        self.assertEqual(report.status, MessageReport.Status.ACTION_TAKEN)

        self.assertIsNotNone(report.reviewed_at)

    def test_regular_user_cannot_review_report(self):
        report = MessageReport.objects.create(
            message=self.message,
            reporter=self.alice,
            reason=MessageReport.Reason.SPAM
        )

        self.authenticate(self.alice)

        response = self.client.patch(
            f"/api/moderation/reports/{report.id}/",
            {
                "status": MessageReport.Status.DISMISSED
            },
            format="json"
        )

        self.assertEqual(response.status_code, 403)