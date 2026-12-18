from datetime import timedelta
from urllib import response

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone
from config.settings import SECURE_SSL_REDIRECT
from rest_framework import status

from rest_framework.test import APIClient

from chat.models import Conversation, GroupInvitation

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from django.db import close_old_connections
from django.test import TransactionTestCase 

User = get_user_model()

@override_settings(
    SECURE_SSL_REDIRECT=False,
    PASSWORD_HASHERS=[
        "django.contrib.auth.hashers.MD5PasswordHasher"
    ]
)
class GroupInvitationTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username="invitation_owner",
            password="testpassword123"
        )

        self.admin = User.objects.create_user(
            username="invitation_admin",
            password="testpassword123"
        )

        self.member = User.objects.create_user(
            username = "invitation_member",
            password="testpassword123"
        )

        self.new_member = User.objects.create_user(
            username="invitation_new_member",
            password="testpassword123"
        )

        self.group = Conversation.objects.create(
            name="Invitation Test Group",
            owner=self.owner,
            is_group=True
        )

        self.group.admins.add(self.admin)

        self.group.participants.add(
            self.owner,
            self.admin,
            self.member
        )

        self.client = APIClient()

        self.invitations_url = (
            f"/api/conversations/{self.group.id}/invitations/"
        )

    def authenticate(self, user):
        self.client.force_authenticate(user=user)

    def create_invitations(self, **kwargs):
        return GroupInvitation.objects.create(
            conversation=self.group,
            created_by=self.owner,
            **kwargs
        )

    # Invitation creation

    def test_owner_can_create_invitation(self):
        self.authenticate(self.owner)

        response = self.client.post(
            self.invitations_url,
            {},
            format="json"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED
        )

        invitation = GroupInvitation.objects.get(
            id=response.data["id"]
        )

        self.assertEqual(invitation.conversation, self.group)

        self.assertEqual(invitation.created_by, self.owner)

        self.assertTrue(invitation.token)

        self.assertIsNone(invitation.max_uses)
        self.assertIsNone(invitation.expires_at)

        self.assertEqual(invitation.uses, 0)

    def test_admin_can_create_invitation(self):
        self.authenticate(self.admin)

        response = self.client.post(
            self.invitations_url,
            {
                "max_uses": 5,
                "expires_in_hours": 24
            },
            format="json"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED
        )

        invitation = GroupInvitation.objects.get(
            id=response.data["id"]
        )

        self.assertEqual(invitation.created_by, self.admin)
        self.assertEqual(invitation.max_uses, 5)

        self.assertIsNotNone(invitation.expires_at)

        self.assertGreater(
            invitation.expires_at,
            timezone.now()
        )

        self.assertLessEqual(
            invitation.expires_at,
            timezone.now() + timedelta(hours=24)
        )

        self.assertGreater(
            invitation.expires_at,
            timezone.now()
        )

    def test_regular_member_cannot_create_invitation(self):
        self.authenticate(self.member)

        response = self.client.post(
            self.invitations_url,
            {},
            format="json"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN
        )

        self.assertEqual(
            GroupInvitation.objects.filter(
                conversation=self.group
            ).count(),
            0
        )

    def test_invalid_max_uses_is_rejected(self):
        self.authenticate(self.owner)

        for invalid_value in [0, -1, "invalid"]:
            response = self.client.post(
                self.invitations_url,
                {"max_uses": invalid_value},
                format="json"
            )

            self.assertEqual(
                response.status_code,
                status.HTTP_400_BAD_REQUEST
            )

        self.assertEqual(
            GroupInvitation.objects.filter(
                conversation=self.group
            ).count(),
            0
        )

    def test_invalid_expiry_is_rejected(self):
        self.authenticate(self.owner)

        for invalid_value in [0, -1, "invalid"]:
            response = self.client.post(
                self.invitations_url,
                {"expires_in_hours": invalid_value},
                format="json"
            )

            self.assertEqual(
                response.status_code,
                status.HTTP_400_BAD_REQUEST
            )

        self.assertEqual(
            GroupInvitation.objects.filter(
                conversation=self.group
            ).count(),
            0
        )

    # invitation listing

    def test_owner_can_list_invitations(self):
        invitation = self.create_invitations(max_uses=10)

        self.authenticate(self.owner)

        response = self.client.get(self.invitations_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK
        )

        self.assertEqual(len(response.data), 1)

        self.assertEqual(response.data[0]["id"], invitation.id)

        self.assertEqual(response.data[0]["uses"], 0)

    def test_admin_can_list_invitation(self):
        self.create_invitations()

        self.authenticate(self.admin)

        response = self.client.get(self.invitations_url)

        self.assertEqual(len(response.data), 1)

    def test_regular_member_cannot_list_invitations(self):
        self.authenticate(self.member)

        response = self.client.get(self.invitations_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN
        )

    # Invitation revocation

    def test_owner_can_revoke_invitation(self):
        invitation = self.create_invitations()

        self.authenticate(self.owner)

        response = self.client.delete(
            f"{self.invitations_url}{invitation.id}/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK
        )

        invitation.refresh_from_db()

        self.assertIsNotNone(invitation.revoked_at)

        self.assertFalse(invitation.is_valid)

    def test_regular_member_cannot_revoke_invitation(self):
        invitation = self.create_invitations()

        self.authenticate(self.member)

        response = self.client.delete(
            f"{self.invitations_url}{invitation.id}/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN
        )

        invitation.refresh_from_db()

        self.assertIsNone(invitation.revoked_at)

    def test_revoked_invitation_cannot_be_revoked_again(self):
        invitation = self.create_invitations(
            revoked_at = timezone.now()
        )

        self.authenticate(self.owner)

        response = self.client.delete(
            f"{self.invitations_url}{invitation.id}/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )


    # invitation acceptance

    def test_authenticated_user_can_accept_valid_invitation(self):
        invitation = self.create_invitations()

        self.authenticate(self.new_member)

        response = self.client.post(
            f"/api/invitations/{invitation.token}/accept/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK
        )

        self.assertTrue(
            self.group.participants.filter(
                id=self.new_member.id
            ).exists()
        )

        invitation.refresh_from_db()

        self.assertEqual(invitation.uses, 1)

    def test_acceptance_increments_usage_counter(self):
        invitation = self.create_invitations(max_uses=3)

        self.authenticate(self.new_member)

        response = self.client.post(
            f"/api/invitations/{invitation.token}/accept/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK
        )

        invitation.refresh_from_db()

        self.assertEqual(invitation.uses, 1)

    def test_exhausted_invitation_cannot_be_accepted(self):
        invitation = self.create_invitations(
            max_uses=1,
            uses=1
        )

        self.authenticate(self.new_member)

        response = self.client.post(
            f"/api/invitations/{invitation.token}/accept/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )

        self.assertFalse(
            self.group.participants.filter(
                id=self.new_member.id
            ).exists()
        )

    def test_expired_invitation_cannot_be_accepted(self):
        invitation = self.create_invitations(
            expires_at = timezone.now() - timedelta(hours=1)
        )

        self.authenticate(self.new_member)
        response = self.client.post(
            f"/api/invitations/{invitation.token}/accept/"
        )
        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )

    def test_revoked_invitation_cannot_be_accepted(self):
        invitation = self.create_invitations(
            revoked_at = timezone.now()
        )

        self.authenticate(self.new_member)

        response = self.client.post(
            f"/api/invitations/{invitation.token}/accept/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )

    def test_existing_member_cannot_accept_invitation_again(self):
        invitation = self.create_invitations()

        self.authenticate(self.member)

        response = self.client.post(
            f"/api/invitations/{invitation.token}/accept/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )

        invitation.refresh_from_db()

        self.assertEqual(invitation.uses, 0)

    def test_invalid_token_returns_404(self):
        self.authenticate(self.new_member)

        response = self.client.post(
            "/api/invitations/invalid-token/accept/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND
        )

    def test_blocked_users_can_still_join_group_using_invitation(self):
        from accounts.models import UserBlock

        invitation = self.create_invitations()

        UserBlock.objects.create(
            blocker=self.owner,
            blocked=self.new_member
        )

        self.authenticate(self.new_member)

        response = self.client.post(
            f"/api/invitations/{invitation.token}/accept/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK
        )

        self.assertTrue(
            self.group.participants.filter(
                id=self.new_member.id
            ).exists()
        )

@override_settings(
    SECURE_SSL_REDIRECT=False,
    PASSWORD_HASHERS=[
        "django.contrib.auth.hashers.MD5PasswordHasher"
    ]
)
class GroupInvitationConcurrencyTests(TransactionTestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username="concurrent_invitation_owner",
            password="testpassword123"
        )

        self.user_one = User.objects.create_user(
            username="concurrent_invitation_user_one",
            password="testpassword123"
        )

        self.user_two = User.objects.create_user(
            username="concurrent_invitation_user_two",
            password="testpassword123"
        )

        self.group = Conversation.objects.create(
            name="Concurrent Invitation Group",
            owner = self.owner,
            is_group=True
        )

        self.group.participants.add(self.owner)

        self.invitation =GroupInvitation.objects.create(
            conversation=self.group,
            created_by=self.owner,
            max_uses=1
        )

        self.barrier = Barrier(2)

    def accept_invitation(self, user):
        close_old_connections()

        try:
            client = APIClient()

            client.force_authenticate(user=user)

            self.barrier.wait(timeout=10)

            response = client.post(
                f"/api/invitations/{self.invitation.token}/accept/",
                {},
                format="json"
            )

            return response.status_code

        finally:
            close_old_connections()

    def test_simultaneous_acceptance_does_not_exceed_usage_limit(self):
        with ThreadPoolExecutor(max_workers=2) as executor:
            future_one = executor.submit(
                self.accept_invitation,
                self.user_one
            )

            future_two = executor.submit(
                self.accept_invitation,
                self.user_two
            )

            status_one = future_one.result(timeout=30)

            status_two = future_two.result(timeout=30)

            self.assertCountEqual(
                [status_one, status_two],
                [200, 400]
            )

            self.invitation.refresh_from_db()

            self.assertEqual(self.invitation.uses, 1)

            joined_users = self.group.participants.filter(
                id__in=[self.user_one.id, self.user_two.id]
            ).count()

            self.assertEqual(joined_users, 1)