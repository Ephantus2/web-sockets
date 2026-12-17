from urllib import response

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from config.settings import SECURE_SSL_REDIRECT
from rest_framework.test import APIClient
from chat.models import Conversation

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
class GroupAdministrationTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username="group_user",
            password="testpassword123"
        )

        self.admin = User.objects.create_user(
            username="group_admin",
            password="testpassword123"
        )

        self.member = User.objects.create_user(
            username="group_member",
            password="testpassword123"
        )

        self.new_member = User.objects.create_user(
            username="new_member",
            password="testpassword123"
        )

        self.outsider = User.objects.create_user(
            username="outsider",
            password="testpassword123"
        )

        self.group = Conversation.objects.create(
            name="Test Group",
            owner=self.owner,
            is_group=True
        )

        self.group.participants.add(
            self.owner,
            self.admin,
            self.member
        )

        self.group.admins.add(self.admin)

        self.client = APIClient()

        self.admins_url = (
            f"/api/conversations/{self.group.id}/admins/"
        )

        self.members_url = (
            f"/api/conversations/{self.group.id}/members/"
        )

        self.settings_url = (
            f"/api/conversations/{self.group.id}/settings/"
        )

        self.leave_url = (
            f"/api/conversations/{self.group.id}/leave/"
        )

        self.transfer_url = (
            f"/api/conversations/{self.group.id}/transfer-ownership/"
        )

    def authenticate(self, user):
        self.client.force_authenticate(user=user)

    def test_group_metadata_is_returned_in_api_response(self):
        self.authenticate(self.owner)

        response = self.client.get(
            "/api/conversation/"
        )

        self.assertEqual(response.status_code, 200)

        group_data = next(
            item for item in response.data
            if item["id"] == self.group.id
        )

        self.assertTrue(group_data["is_group"])

        self.assertEqual(group_data["owner"], self.owner.id)
        self.assertIn(self.admin.id, group_data["admin_ids"])

    def test_client_cannot_override_group_owner(self):
        self.authenticate(self.owner)

        response = self.client.post(
            "/api/conversation/",
            {
                "name": "Another Group",
                "participants": [
                    self.admin.id,
                    self.member.id
                ],
                "owner": self.outsider.id
            },
            format="json"
        )

        self.assertEqual(response.status_code, 201)

        self.assertEqual(response.data["owner"], self.owner.id)

        self.assertTrue(response.data["is_group"])

    # Admin promotion and demotion

    def test_owner_can_promote_member(self):
        self.authenticate(self.owner)

        response = self.client.post(
            self.admins_url,
            {"user_id": self.member.id},
            format="json"
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(
            self.group.admins.filter(id=self.member.id).exists()
        )

    def test_non_owner_cannot_promote_admin(self):
        self.authenticate(self.admin)

        response = self.client.post(
            self.admins_url,
            {
                "user_id": self.member.id
            },
            format="json"
        )
            
        self.assertEqual(response.status_code, 403)

        self.assertFalse(
            self.group.admins.filter(
                id=self.member.id
            ).exists()
        )
        

    def test_owner_can_demote_admin(self):
        self.authenticate(self.owner)

        response = self.client.delete(
            self.admins_url,
            {"user_id": self.admin.id},
            format="json"
        )

        self.assertEqual(response.status_code, 200)

        self.assertFalse(self.group.admins.filter(id=self.admin.id).exists())

    def test_non_owner_cannot_demote_admin(self):
        self.authenticate(self.admin)

        response = self.client.delete(
            self.admins_url,
            {"user_id": self.member.id},
            format="json"
        )

        self.assertEqual(response.status_code, 403)


    def test_cannot_promote_non_member(self):
        self.authenticate(self.owner)

        response = self.client.post(
            self.admins_url,
            {"user_id": self.outsider.id},
            format="json"
        )

        self.assertEqual(response.status_code, 400)

    # add and remove members

    def test_admin_can_add_member(self):
        self.authenticate(self.admin)

        response = self.client.post(
            self.members_url,
            {"user_id": self.new_member.id},
            format="json"
        )

        self.assertEqual(response.status_code, 200)

        self.assertTrue(
            self.group.participants.filter(
                id=self.new_member.id
            ).exists()
        )

    def test_member_cannot_add_another_member(self):
        self.authenticate(self.member)

        response = self.client.post(
            self.members_url,
            {"user_id": self.admin.id},
            format="json"
        )

        self.assertEqual(response.status_code, 403)

    def test_admin_can_remove_regular_member(self):
        self.authenticate(self.admin)

        response = self.client.delete(
            self.members_url,
            {"user_id": self.member.id},
            format="json"
        )

        self.assertEqual(response.status_code, 200)

        self.assertFalse(
            self.group.participants.filter(
                id=self.member.id
            ).exists()
        )

    def test_admin_cannot_remove_another_admin(self):
        self.authenticate(self.admin)

        response = self.client.delete(
            self.members_url,
            {"user_id": self.admin.id},
            format="json"
        )

        self.assertEqual(response.status_code, 403)

    def test_owner_cannot_be_removed(self):
        self.authenticate(self.admin)

        response = self.client.delete(
            self.members_url,
            {"user_id": self.owner.id},
            format="json"
        )

        self.assertEqual(response.status_code, 400)


    # Group settings

    def test_admin_can_rename_group(self):
        self.authenticate(self.admin)
        response = self.client.patch(
            self.settings_url,
            {"name": "Updated Group"},
            format="json"
        )

        self.assertEqual(response.status_code, 200)

        self.group.refresh_from_db()

        self.assertEqual(
            self.group.name,
            "Updated Group"
        )

    def test_member_cannot_rename_group(self):
        self.authenticate(self.member)

        response = self.client.patch(
            self.settings_url,
            {"name": "Unauthorized Rename"},
            format="json"
        )

        self.assertEqual(response.status_code, 403)

    def test_empty_group_name_is_rejected(self):
        self.authenticate(self.owner)

        response = self.client.patch(
            self.settings_url,
            {"name": "  "},
            format="json"
        )

        self.assertEqual(response.status_code, 400)


    # Laevibg groups

    def test_member_can_leave_group(self):
        self.authenticate(self.member)

        response = self.client.post(self.leave_url)

        self.assertEqual(response.status_code, 200)

        self.assertFalse(
            self.group.participants.filter(
                id=self.member.id
            ).exists()

        )

    def test_admin_can_leave_group(self):
        self.authenticate(self.admin)

        response = self.client.post(self.leave_url)

        self.assertEqual(response.status_code, 200)

        self.assertFalse(self.group.participants.filter(
            id=self.admin.id
        ).exists())

    def test_owner_cannot_leave_group_without_transfering_ownership(self):
        self.authenticate(self.owner)

        response = self.client.post(self.leave_url)

        self.assertEqual(response.status_code, 400)

        self.assertTrue(
            self.group.participants.filter(
                id=self.owner.id
            ).exists()
        )

    # owner Transfer

    def test_owner_can_transfer_ownership(self):
        self.authenticate(self.owner)

        original_updated_at = self.group.updated_at

        

        response = self.client.post(
            self.transfer_url,
            {"user_id": self.member.id},
            format="json"
        )

        self.assertEqual(response.status_code, 200)

        self.group.refresh_from_db()

        self.assertGreater(
            self.group.updated_at,
            original_updated_at,
            "Conversation updated_at should advance after ownership transfer."
        )

        self.assertEqual(
            self.group.owner_id,
            self.member.id
        )

        self.assertTrue(
            self.group.admins.filter(
                id=self.owner.id
            ).exists()
        )

    def test_admin_cannot_transfer_ownership(self):
        self.authenticate(self.admin)

        response = self.client.post(
            self.transfer_url,
            {"user_id": self.member.id},
            format="json"
        )

        self.assertEqual(response.status_code, 403)

    def test_cannot_transfer_ownership_to_non_member(self):
        self.authenticate(self.owner)

        response = self.client.post(
            self.transfer_url,
            {"user_id": self.outsider.id},
            format="json"
        )

        self.assertEqual(response.status_code, 400)

    # Access control

    def test_private_conversation_rejects_group_administration(self):
        private_conversation = Conversation.objects.create(
            name="Private Chat",
            owner=self.owner
        )

        private_conversation.participants.add(
            self.owner,
            self.admin
        )

        self.authenticate(self.owner)

        response = self.client.post(
            f"/api/conversations/{private_conversation.id}/members/",
            {"user_id": self.new_member.id},
            format="json"
        )

        self.assertEqual(response.status_code, 400)

    def test_demoted_admin_loses_permissions(self):
        # Owner demotes the admin.

        self.authenticate(self.owner)

        response = self.client.delete(
            self.admins_url,
            {"user_id": self.admin.id},
            format="json"
        )

        self.assertEqual(response.status_code, 200)

        # Former admin attempts to rename the group

        self.authenticate(self.admin)

        response = self.client.patch(
            self.settings_url,
            {"name": "Unauthorized Rename"},
            format="json"
        )

        self.assertEqual(response.status_code, 403)

    def test_removed_admin_loses_group_access(self):
        # owner removes the admin from the group.

        self.authenticate(self.owner)

        response = self.client.delete(
            self.members_url,
            {"user_id": self.admin.id},
            format="json"
        )

        self.assertEqual(response.status_code, 200)

        self.assertFalse(
            self.group.admins.filter(
                id=self.admin.id
            ).exists()

        )

        # Former admin attempts to rename the group

        self.authenticate(self.admin)

        response = self.client.patch(
            self.settings_url,
            {"name": "Unaythorized Rename"},
            format="json"
        )

        self.assertEqual(response.status_code, 404)

    def test_readded_member_does_not_regain_old_admin_role(self):
        #Owner removes the admin

        self.authenticate(self.owner)

        response = self.client.delete(
            self.members_url,
            {"user_id": self.admin.id},
            format="json"
        )

        self.assertEqual(response.status_code, 200)

        # Owner adds the same user back.

        response = self.client.post(
            self.members_url,
            {"user_id": self.admin.id},
            format="json"
        )

        self.assertEqual(response.status_code, 200)

        self.assertTrue(
            self.group.participants.filter(
                id=self.admin.id
            ).exists()
        )

        self.assertFalse(
            self.group.admins.filter(
                id=self.admin.id
            ).exists()
        )

    def test_former_owner_retains_admin_permissions_after_transfer(self):
        self.authenticate(self.owner)

        response = self.client.post(
            self.transfer_url,
            {"user_id": self.member.id},
            format="json"
        )

        self.assertEqual(response.status_code, 200)

        # Previous owner should now be an admin.

        self.assertTrue(
            self.group.admins.filter(
                id=self.owner.id 
            ).exists()
        )

        # previous  owner should still be able to be an admin

        self.authenticate(
            self.owner
        )

        response = self.client.patch(
            self.settings_url,
            {"name": "Renamed By Former Owner"},
            format="json"
        )

        self.assertEqual(response.status_code, 200)

    def test_admin_cannot_remove_another_admin(self):

        # Give the regular member admin previledges.

        self.group.admins.add(self.member)

        # Existing admin attempts to remove the other admin.

        self.authenticate(self.admin)

        response = self.client.delete(
            self.members_url,
            {"user_id": self.member.id},
            format="json"
        )

        self.assertEqual(response.status_code, 403)

        self.assertTrue(
            self.group.participants.filter(
                id=self.member.id
            ).exists()
        )

        self.assertTrue(
            self.group.admins.filter(
                id=self.member.id
            ).exists()
        )

    def test_owner_cannot_transfer_ownership_to_themselves(self):
        self.authenticate(self.owner)

        response = self.client.post(
            self.transfer_url,
            {"user_id": self.owner.id},
            format="json"
        )

        self.assertEqual(response.status_code, 400)

        self.assertEqual(
            response.data["error"],
            "You are already the group owner."
        )

        self.group.refresh_from_db()

        self.assertEqual(self.group.owner_id, self.owner.id)

    def test_unauthenticated_user_cannot_manage_group(self):
        self.client.force_authenticate(user=None)

        response = self.client.patch(
            self.settings_url,
            {"name": "Unauthorized Rename"},
            format="json"
        )

        self.assertEqual(response.status_code, 401)

        self.group.refresh_from_db()

        self.assertEqual(self.group.name, "Test Group")

    def test_outsider_cannot_manage_group(self):
        self.authenticate(self.outsider)

        # Outsider attempts to rename the group.

        response = self.client.patch(
            self.settings_url,
            {"name": "Unauthorized Rename"},
            format="json"
        )

        self.assertEqual(response.status_code, 404)

        # outsider attempts to add another member.

        response = self.client.post(
            self.members_url,
            {"user_id": self.new_member.id},
            format="json"
        )

        self.assertEqual(response.status_code, 404)
        self.group.refresh_from_db()

        self.assertEqual(self.group.name, "Test Group")

        self.assertFalse(
            self.group.participants.filter(
                id=self.new_member.id
            ).exists()
        )

    def test_new_owner_is_removed_from_admin_list_after_transfer(self):
        self.authenticate(self.owner)

        response = self.client.post(
            self.transfer_url,
            {"user_id": self.member.id},
            format="json"
        )

        self.assertEqual(response.status_code, 200)

        self.group.refresh_from_db()

        self.assertEqual(self.group.owner_id, self.member.id)

        self.assertFalse(
            self.group.admins.filter(
                id=self.member.id
            ).exists()
        )

        self.assertTrue(
            self.group.admins.filter(
                id=self.owner.id
            ).exists()
        )

    def test_former_owner_cannot_transfer_ownership_again(self):
        # Original owner transfers ownership to the member.

        self.authenticate(self.owner)

        response = self.client.post(
            self.transfer_url,
            {"user_id": self.member.id},
            format="json"
        )

        self.assertEqual(response.status_code, 200)

        response = self.client.post(
            self.transfer_url,
            {"user_id": self.admin.id},
            format="json"
        )

        self.assertEqual(response.status_code, 403)

        self.group.refresh_from_db()

        self.assertEqual(
            self.group.owner_id,
            self.member.id
        )

@override_settings(
    SECURE_SSL_REDIRECT=False,
    PASSWORD_HASHERS=[
        "django.contrib.auth.hashers.MD5PasswordHasher"
    ]
)
class GroupAdministrationConcurrencyTests(TransactionTestCase):

    reset_sequences = True
    def setUp(self):
        self.owner = User.objects.create_user(
            username="concurrent_owner",
            password="testpassword123"
        )
        self.admin = User.objects.create_user(
            username="concurrent_admin",
            password="testpassword123"
        )
        self.member = User.objects.create_user(
            username="concurrent_user",
            password="testpassword123"
        )
        self.group = Conversation.objects.create(
            name = "Concurrency Test Group",
            owner = self.owner,
            is_group=True
        )
        

        self.members_url = (
            f"/api/conversations/{self.group.id}/members/"
        )

        self.barrier = Barrier(2)

        self.group.participants.add(
            self.owner,
            self.admin,
            self.member
        )

        self.group.admins.add(self.admin)

        self.transfer_url = (
            f"/api/conversations/{self.group.id}/transfer-ownership/"
        )

        self.admins_url = (
            f"/api/conversations/{self.group.id}/admins/"
        )

    def remove_member_concurrently(self, user_id):
        close_old_connections()

        try:
            client = APIClient()

            user = User.objects.get(id=user_id)

            client.force_authenticate(user=user)

            # Make both requests and start together.

            self.barrier.wait(timeout=15)

            response = client.delete(
                self.members_url,
                {"user_id": self.member.id},
                format="json"
            )

            return response.status_code, response.data

        finally:
            close_old_connections()

    def transfer_ownership_concurrently(self, new_owner_id):
        close_old_connections()

        try:
            client = APIClient()

            owner = User.objects.get(id=self.owner.id)

            client.force_authenticate(user=owner)

            # Synchronize both requests before sending them.

            self.barrier.wait(timeout=15)

            response = client.post(
                self.transfer_url,
                {"user_id": new_owner_id},
                format="json"
            )

            return response.status_code, response.data

        finally:
            close_old_connections()

    def promote_admin_concurrently(self, user_id):
        close_old_connections()

        try:
            client = APIClient()
            owner = User.objects.get(id=self.owner.id)

            client.force_authenticate(user=owner)

            self.barrier.wait(timeout=15)

            response = client.post(
                self.admins_url,
                {"user_id": user_id},
                format="json"
            )

            return response.status_code, response.data

        finally:
            close_old_connections()

    def demote_admin_concurrently(self, user_id):
        close_old_connections()

        try:
            client = APIClient()

            owner = User.objects.get(id=self.owner.id)

            client.force_authenticate(user=owner)

            self.barrier.wait(timeout=15)

            response = client.delete(
                self.admins_url,
                {"user_id": user_id},
                format="json"
            )

            return response.status_code, response.data

        finally:
            close_old_connections()

    def test_simulteneous_member_removal_is_serializerd(self):
        with ThreadPoolExecutor(max_workers=2) as executor:
            owner_request = executor.submit(
                self.remove_member_concurrently,
                self.owner.id
            )

            admin_request = executor.submit(
                self.remove_member_concurrently,
                self.admin.id
            )

            results = [
                owner_request.result(timeout=30),
                admin_request.result(timeout=30)
            ]

        print("\nCONCURRENT REQUEST RESULTS:", results)

        statuses = [result[0] for result in results]

        # The second request should find the member already removed.

        self.assertEqual(statuses.count(404), 1)

        self.group.refresh_from_db()

        self.assertFalse(
             self.group.participants.filter(
                 id=self.member.id
             ).exists()
        )

        self.assertFalse(
            self.group.admins.filter(
                id=self.member.id
            ).exists()
        )

    def test_simultaneous_ownership_transfers_are_serialized(self):
        with ThreadPoolExecutor(max_workers=2) as executor:
            admin_request = executor.submit(
                self.transfer_ownership_concurrently,
                self.admin.id
            )

            member_request = executor.submit(
                self.transfer_ownership_concurrently,
                self.member.id
            )

            results = [
                admin_request.result(timeout=30),
                member_request.result(timeout=30)
            ]

        print("\nCONCURRENT TRANSFER RESULTS:", results)

        statuses = [result[0] for result in results]

        self.assertEqual(statuses.count(200), 1)

        self.assertEqual(statuses.count(403), 1)

        self.group.refresh_from_db()

        # Exactly one of the competing users becomes the owner.

        self.assertIn(
            self.group.owner_id,
            [self.admin.id, self.member.id]
        )

        # The original owner ratains administartor priviledges

        self.assertTrue(
            self.group.admins.filter(
                id=self.owner.id
            ).exists()
        )

        # The owner must not remain in the admins list

        self.assertFalse(
            self.group.admins.filter(
                id=self.group.owner_id
            ).exists()
        )

    def test_ownership_transfer_and_member_removal_are_serialized(self):
        with ThreadPoolExecutor(max_workers=2) as executor:
            transfer_request = executor.submit(
                self.transfer_ownership_concurrently,
                self.member.id
            )
    
            removal_request = executor.submit(
                self.remove_member_concurrently,
                self.admin.id
            )
    
            transfer_result = transfer_request.result(timeout=30)
            removal_result = removal_request.result(timeout=30)
    
        print("\nTRANSFER RESULT:", transfer_result)
        print("\nREMOVAL RESULT:", removal_result)
    
        self.group.refresh_from_db()
    
        member_is_participant = self.group.participants.filter(
            id=self.member.id
        ).exists()
    
        if transfer_result[0] == 200:
            # Ownership transfer happened first.
            self.assertEqual(removal_result[0], 400)
    
            self.assertEqual(
                self.group.owner_id,
                self.member.id
            )
    
            self.assertTrue(member_is_participant)
    
        else:
            # Member removal happened first.
            self.assertEqual(transfer_result[0], 400)
            self.assertEqual(removal_result[0], 200)
    
            self.assertEqual(
                self.group.owner_id,
                self.owner.id
            )
    
            self.assertFalse(member_is_participant)
    
    def test_simulteneous_admin_promotion_and_demotion_are_serialized(self):

        with ThreadPoolExecutor(max_workers=2) as executor:
            promotion_request = executor.submit(
                self.promote_admin_concurrently,
                self.member.id
            )

            demotion_request = executor.submit(
                self.demote_admin_concurrently,
                self.member.id
            )

            promotion_result = promotion_request.result(timeout=30)
            demotion_result = demotion_request.result(timeout=30)

            print("\nPROMOTION RESULT:", promotion_result)
            print("\nDEMOTION RESULT:", demotion_result)

            self.group.refresh_from_db()

            is_admin = self.group.admins.filter(
                id=self.member.id
            ).exists()

            # Promotion must succeed because the owner remains authorized

            self.assertEqual(promotion_result[0], 200)

            # Depending on which request gets lock first,
            # Demotion may succed or find the user is not yet an admin

            if demotion_result[0] == 400:
                # Demotion happened afterwards.

                self.assertTrue(is_admin)