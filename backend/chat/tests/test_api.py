
from turtle import forward

from accounts.models import UserBlock

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from rest_framework.test import APIClient

from chat.models import (Conversation, Message, MessageEditHistory,
                          MessageReaction, MessageBookmark, MessageAttachment,
                            ConversationMute, ConversationArchive, MessageMention)
from notifications.models import Notification, NotificationOutbox

from unittest.mock import mock_open, patch
from channels.layers import InMemoryChannelLayer
from django.utils import timezone


from asgiref.sync import async_to_sync
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from datetime import timedelta


User = get_user_model()


@override_settings(SECURE_SSL_REDIRECT=False)
class ChatAPITests(TestCase):

    def setUp(self):
        # Create test users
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

        # Create a conversation
        self.conversation = Conversation.objects.create(
            name="Testing Conversation"
        )

        self.conversation.participants.add(
            self.alice,
            self.bob
        )

        # Initialize REST Framework API client
        self.client = APIClient()

    def test_authenticated_user_can_list_conversations(self):
        self.client.force_authenticate(user=self.alice)

        response = self.client.get("/api/conversation/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)

    def test_non_participant_cannot_access_conversation(self):
        self.client.force_authenticate(user=self.charlie)

        response = self.client.get(
            f"/api/conversations/{self.conversation.id}/"
        )

        self.assertEqual(response.status_code, 404)

    def test_user_can_retrieve_messages(self):
        Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Hello Bob"
        )

        self.client.force_authenticate(user=self.bob)

        response = self.client.get(
            f"/api/conversations/{self.conversation.id}/messages/"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["results"]), 1)

    def test_non_participant_cannot_retrieve_messages(self):
        self.client.force_authenticate(user=self.charlie)

        response = self.client.get(
            f"/api/conversations/{self.conversation.id}/messages/"
        )

        self.assertEqual(response.status_code, 404)

    def test_message_history_is_paginated(self):
        for i in range(25):
            Message.objects.create(
                conversation=self.conversation,
                sender=self.alice,
                content=f"Test message {i}"
            )

        self.client.force_authenticate(user=self.alice)

        response = self.client.get(
            f"/api/conversations/{self.conversation.id}/messages/"
        )

        self.assertEqual(len(response.data["results"]), 20)
        self.assertIsNotNone(response.data["next"])

    def test_unread_count_is_calculated_correctly(self):
        for i in range(3):
            Message.objects.create(
                conversation=self.conversation,
                sender=self.bob,
                content=f"Message {i}"
            )

        self.client.force_authenticate(user=self.alice)

        response = self.client.get(
            "/api/conversations/unread-counts/"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data[0]["unread_count"], 3)

    def test_user_only_sees_their_own_notifications(self):
        Notification.objects.create(
            recipient=self.bob,
            sender=self.alice,
            notification_type="MESSAGE",
            title="Hello Bob",
            message="Testing notification privacy",
            conversation=self.conversation
        )

        self.client.force_authenticate(user=self.alice)

        response = self.client.get("/api/notifications/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 0)

    def test_user_can_mark_own_notification_as_read(self):
        notification = Notification.objects.create(
            recipient=self.bob,
            sender=self.alice,
            notification_type="MESSAGE",
            title="Hello Bob",
            message="Testing read status",
            conversation=self.conversation
        )

        self.client.force_authenticate(user=self.bob)

        response = self.client.patch(
            f"/api/notifications/{notification.id}/read/",
            {},
            format="json"
        )

        self.assertEqual(response.status_code, 200)

        notification.refresh_from_db()
        self.assertTrue(notification.is_read)

    def test_sending_message_creates_outbox_event(self):

        self.client.force_authenticate(user=self.alice)

        response = self.client.post(
            f"/api/conversations/{self.conversation.id}/messages/",
            {
                "content": "Testing transactional outbox"
            },
            format="json"
        )

        self.assertEqual(response.status_code, 201)

        # verify message was created.

        message = Message.objects.get(
            content="Testing transactional outbox"
        )

        self.assertEqual(message.sender, self.alice)
        self.assertEqual(message.conversation, self.conversation)

        # verify corresponding outbox event was created.
        outbox = NotificationOutbox.objects.get(
            message=message
        )

        self.assertIsNone(outbox.dispatched_at)

        self.assertIsNone(outbox.completed_at)
        self.assertIsNone(outbox.failed_at)

    def test_non_participant_cannot_create_message(self):
        self.client.force_authenticate(user=self.charlie)

        response = self.client.post(
            f"/api/conversations/{self.conversation.id}/messages/",
            {
                "content": "Unauthorized"
            },
            format = "json"
        )

        self.assertEqual(response.status_code, 404)

        self.assertFalse(
            Message.objects.filter(
                content="Unautorized message"
            ).exists()
        )

        self.assertEqual(
            NotificationOutbox.objects.count(),
            0
        )

    def test_outbox_includes_all_recipients_except_sender(self):
        # Add charlie to the conversation

        self.conversation.participants.add(self.charlie)

        self.client.force_authenticate(user=self.alice)

        response = self.client.post(
            f"/api/conversations/{self.conversation.id}/messages/",
            {
                "content": "Hello everyone!"
            },
            format = "json"
        )

        self.assertEqual(response.status_code, 201)

        message = Message.objects.get(
            content="Hello everyone!"
        )

        outbox = NotificationOutbox.objects.get(message=message)

        self.assertCountEqual(
            outbox.recipient_ids,
            [self.bob.id, self.charlie.id]
        )

        self.assertNotIn(
            self.alice.id,
            outbox.recipient_ids
        )

    def test_invalid_message_does_not_create_outbox_event(self):
        self.client.force_authenticate(user=self.alice)

        response = self.client.post(
            f"/api/conversations/{self.conversation.id}/messages/",
            {
                "content": ""
            },
            format="json"
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Message.objects.count(), 0)
        self.assertEqual(NotificationOutbox.objects.count(), 0)

    def test_outbox_dispatcher_runs_after_transaction_commit(self):

        self.client.force_authenticate(user=self.alice)

        with patch(
            "chat.views.get_channel_layer",
            return_value=InMemoryChannelLayer()
        ), patch(
            "chat.views.dispatch_pending_notification_outbox.delay"
        ) as mock_dispatch:

            with self.captureOnCommitCallbacks(
                execute=True
            ) as callbacks:

                response = self.client.post(
                    f"/api/conversations/{self.conversation.id}/messages/",
                    {
                        "content": "Testing on_commit callback"
                    },
                    format="json"
                )

            self.assertEqual(response.status_code, 201)

            # Confirm that an on_commit callback was registered.
            self.assertEqual(len(callbacks), 1)

            # Confirm that the callback triggered the dispatcher.
            mock_dispatch.assert_called_once_with()

    def test_user_can_edit_own_message(self):
        # create a message owned by Alice.
        message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Original message"
        )

        self.client.force_authenticate(user=self.alice)

        # Edit the message.

        response = self.client.patch(
            f"/api/conversations/{self.conversation.id}/messages/{message.id}/",
            {
                "content": "Updated message"
            },
            format="json"
        )

        self.assertEqual(response.status_code, 200)

        # Verify the response.

        self.assertEqual(response.data["content"], "Updated message")
        self.assertTrue(response.data["is_edited"])

        self.assertIsNotNone(response.data["edited_at"])

        # verify the database was updated.
        message.refresh_from_db()

        self.assertEqual(message.content, "Updated message")
        self.assertTrue(message.is_edited)
        self.assertIsNotNone(message.edited_at)

    def test_group_message_can_mention_multiple_members(self):
        # Create a group conversation.

        group = Conversation.objects.create(
            name="Mention Test Group",
            is_group=True
        )

        group.participants.add(
            self.alice,
            self.bob,
            self.charlie
        )

        self.client.force_authenticate(user=self.alice)

        response = self.client.post(
            f"/api/conversations/{group.id}/messages/",
            {
                "content": "Hello @bob and @charlie"
            },
            format="json"
        )

        self.assertEqual(response.status_code, 201)

        message = Message.objects.get(
            id=response.data["id"]
        )

        # Verify the mentions were persisted.

        mentioned_usernames = set(
            MessageMention.objects.filter(
                message=message
            ).values_list("user__username", flat=True)
        )

        self.assertSetEqual(
            mentioned_usernames,
            {"bob", "charlie"}
        )

        # Verify mentions are included in the API response.
        response_usernames = {
            mention["username"]
            for mention in response.data["mentions"]
        }

        self.assertEqual(
            response_usernames,
            {"bob", "charlie"}
        )

    def test_editing_group_message_updates_mentions(self):
        group = Conversation.objects.create(
            name="Mention Edit Test Group",
            is_group=True
        )

        group.participants.add(
            self.alice,
            self.bob,
            self.charlie
        )

        self.client.force_authenticate(user=self.alice)

        # First synchronize the original mention through the API.
        # The message is initially created, so create a fresh
        # message through the REST endpoint instead.

        response = self.client.post(
            f"/api/conversations/{group.id}/messages/",
            {
                "content": "Original mention: @bob"
            },
            format="json"
        )

        self.assertEqual(response.status_code, 201)

        message = Message.objects.get(
            id=response.data["id"]
        )

        self.assertSetEqual(
            set(
                message.mentions.values_list(
                    "user__username",
                    flat=True
                )
            ),
            {"bob"}
        )

        # Edit the message to mention Charlie instead.

        response = self.client.patch(
            f"/api/conversations/{group.id}/messages/{message.id}/",
            {
                "content": "Updated mention: @charlie"
            },
            format="json"
        )

        self.assertEqual(response.status_code, 200)

        message.refresh_from_db()

        mentioned_usernames = set(
            message.mentions.values_list(
                "user__username",
                flat=True
            )
        )

        self.assertSetEqual(
            mentioned_usernames,
            {"charlie"}
        )

        response_usernames = {
            mention["username"]
            for mention in response.data["mentions"]
        }

        self.assertSetEqual(
            response_usernames,
            {"charlie"}
        )

    def test_user_cannot_edit_another_users_message(self):
        message = Message.objects.create(
            conversation = self.conversation,
            sender = self.alice,
            content = "Alice's private message"
        )

        # Bob belongs to the conversation but does not own the message

        self.client.force_authenticate(user=self.bob)

        response = self.client.patch(
            f"/api/conversations/{self.conversation.id}/messages/{message.id}/",
            {
                "content": "Unauthorized edit"
            },
            format="json"
        )

        self.assertEqual(response.status_code, 403)

        # Confirm the original message remains unchanged.

        message.refresh_from_db()

        self.assertEqual(message.content, "Alice's private message")
        self.assertFalse(message.is_edited)

    def test_user_can_delete_own_message(self):
        message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Message to delete"
        )

        self.client.force_authenticate(user=self.alice)

        response = self.client.delete(
            f"/api/conversations/{self.conversation.id}/messages/{message.id}/"
        )

        self.assertEqual(response.status_code, 200)

        # verify the response

        self.assertTrue(response.data["is_deleted"])
        self.assertIsNotNone(response.data["deleted_at"])

        # verify soft deletion in the database

        message.refresh_from_db()

        self.assertTrue(message.is_deleted)
        self.assertIsNotNone(message.deleted_at)

        # The database row and original content should remain.
        self.assertEqual(message.content, "Message to delete")
        self.assertTrue(
            Message.objects.filter(id=message.id).exists()
        )

    def test_user_cannot_delete_another_users_message(self):
        message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Alice's message"
        )

        self.client.force_authenticate(user=self.bob)

        response = self.client.delete(
            f"/api/conversations/{self.conversation.id}/messages/{message.id}/"

        )

        self.assertEqual(response.status_code, 403)

        # Verify the message was not deleted

        message.refresh_from_db()

        self.assertFalse(message.is_deleted)
        self.assertIsNone(message.deleted_at)
        self.assertEqual(message.content, "Alice's message")

    def test_deleted_message_cannot_be_edited(self):
        message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Already deleted"
        )

        # Soft-delete the message.

        message.is_deleted = True

        from django.utils import timezone
        message.deleted_at = timezone.now()
        message.save()

        self.client.force_authenticate(user=self.alice)

        response = self.client.patch(
            f"/api/conversations/{self.conversation.id}/messages/{message.id}/",
            {
                "content": "Trying to edit deleted message"
            },
            format="json"
        )

        self.assertEqual(response.status_code, 400)
        message.refresh_from_db()

        self.assertEqual(message.content, "Already deleted")
        self.assertTrue(message.is_deleted)

    def test_deleted_message_cannot_be_deleted_again(self):
        message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Message to delete"
        )

        self.client.force_authenticate(user=self.alice)

        # first deletion shoud be successful

        first_response = self.client.delete(
            f"/api/conversations/{self.conversation.id}/messages/{message.id}/"
        )

        self.assertEqual(first_response.status_code, 200)

        # Second deletion should be rejected.

        second_response = self.client.delete(
            f"/api/conversations/{self.conversation.id}/messages/{message.id}/"
        )

        self.assertEqual(second_response.status_code, 400)
        message.refresh_from_db()

        self.assertTrue(message.is_deleted)

    def test_user_cannot_edit_message_with_empty_content(self):
        message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Original message"
        )

        self.client.force_authenticate(user=self.alice)

        response = self.client.patch(
            f"/api/conversations/{self.conversation.id}/messages/{message.id}/",
            {
                "content": "   "
            },
            format="json"
        )

        self.assertEqual(response.status_code, 400)
        message.refresh_from_db()

        self.assertEqual(message.content, "Original message")
        self.assertFalse(message.is_edited)

    def test_non_participant_cannot_edit_or_delete_message(self):
        message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Protected message"
        )

        self.client.force_authenticate(user=self.charlie)

        url = (
            f"/api/conversations/{self.conversation.id}"
            f"/messages/{message.id}/"
        )

        # charlie attempts to edit.

        edit_response = self.client.patch(
            url,
            {
                "content": "Unauthorized"
            },
            format="json"
        )

        self.assertEqual(edit_response.status_code, 404)

        # charlie attempts to delete

        delete_response = self.client.delete(url)

        self.assertEqual(delete_response.status_code, 404)

        # verify the message remains unchanged.

        message.refresh_from_db()

        self.assertEqual(message.content, "Protected message")
        self.assertFalse(message.is_edited)
        self.assertFalse(message.is_deleted)

    def test_unauthenticated_user_cannot_edit_or_delete_message(self):
        message = Message.objects.create(
            conversation = self.conversation,
            sender=self.alice,
            content="Protected message"
        )

        url = (
            f"/api/conversations/{self.conversation.id}"
            f"/messages/{message.id}/"
        )

        # Attempt to edit without authentication.

        edit_response = self.client.patch(
            url,
            {"content": "Unauthorized edit"},
            format= "json"
        )

        self.assertEqual(edit_response.status_code, 401)

        # Attempt to delete without authentication

        delete_response = self.client.delete(url)

        self.assertEqual(delete_response.status_code, 401)

        message.refresh_from_db()

        self.assertEqual(message.content, "Protected message")
        self.assertFalse(message.is_edited)
        self.assertFalse(message.is_deleted)

    def test_edit_message_broadcasts_websocket_event(self):
        message = Message.objects.create(
            conversation = self.conversation,
            sender=self.alice,
            content="Original message"
        )

        self.client.force_authenticate(user=self.alice)

        with patch(
            "chat.views.get_channel_layer",
            return_value=InMemoryChannelLayer()
        ), patch("chat.views.async_to_sync") as mock_async_to_sync:
            with self.captureOnCommitCallbacks(
                execute=True
            ) as callbacks:
                response = self.client.patch(
                    f"/api/conversations/{self.conversation.id}/messages/{message.id}/",
                    {
                        "content": "Edited message"
                    },
                    format = "json"
                )

        self.assertEqual(response.status_code, 200)

        # verify that the on_commit callback was registered

        self.assertEqual(len(callbacks), 1)

        # verify that the broadcast function was invoked

        mock_async_to_sync.assert_called_once()

        group_send = mock_async_to_sync.return_value

        group_send.assert_called_once()

        # Inspect the broadcast arguments

        args, kwargs = group_send.call_args

        self.assertEqual(
            args[0],
            f"chat_{self.conversation.id}"
        )

        self.assertEqual(
            args[1]["type"],
            "message_edited"
        )

        self.assertEqual(
            args[1]["message"]["content"],
            "Edited message"
        )

    def test_delete_message_broadcasts_websocket_event(self):
        message = Message.objects.create(
            conversation=self.conversation,
            sender = self.alice,
            content="Message to delete"
        )

        self.client.force_authenticate(user=self.alice)

        with patch(
            "chat.views.get_channel_layer",
            return_value=InMemoryChannelLayer()
        ), patch("chat.views.async_to_sync") as mock_async_to_sync:
            with  self.captureOnCommitCallbacks(
                execute=True
            ) as callbacks:
                response = self.client.delete(
                    f"/api/conversations/{self.conversation.id}/messages/{message.id}/"
                )

        self.assertEqual(response.status_code, 200)

        # verify transaction callback registration.

        self.assertEqual(len(callbacks), 1)

        # verify groupsend was called once

        mock_async_to_sync.assert_called_once()

        group_send = mock_async_to_sync.return_value

        group_send.assert_called_once()

        args, kwargs = group_send.call_args

        self.assertEqual(
            args[1]["type"], "message_deleted"
        )

        self.assertEqual(
            args[1]["message_id"],
            message.id
        )

    def test_user_can_react_to_message(self):
        message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Hello Bob"
        )

        self.client.force_authenticate(user=self.bob)

        response = self.client.post(
            f"/api/conversations/{self.conversation.id}/messages/{message.id}/reactions/",
            {
                "emoji": "🔥"
            },
            format="json"
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(response.data["action"], "added")

        # verify the reaction existts in the database

        reaction = MessageReaction.objects.get(
            message=message,
            user=self.bob,
            emoji="🔥"
        )

        self.assertEqual(reaction.user, self.bob)

        # verify the API returned the reaction.

        self.assertEqual(len(response.data["reactions"]), 1)

        self.assertEqual(response.data["reactions"][0]["emoji"], "🔥")

    def test_user_can_remove_own_reaction(self):
        message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Hello Bob"
        )

        self.client.force_authenticate(user=self.bob)

        url = (
            f"/api/conversations/{self.conversation.id}"
            f"/messages/{message.id}/reactions/"
        )

        # first request: Add reaction.

        first_response = self.client.post(
            url,
            {"emoji": "🔥"},
            format="json"
        )

        self.assertEqual(first_response.status_code, 200)
        self.assertEqual(first_response.data["action"], "added")

        # Second Request: Remove te same reaction

        second_response = self.client.post(
            url,
            {"emoji": "🔥"},
            format="json"
        )

        self.assertEqual(second_response.status_code, 200)

        self.assertEqual(second_response.data["action"], "removed")

        # verify reaction was removed from the database.

        self.assertFalse(
            MessageReaction.objects.filter(
                message=message,
                user=self.bob,
                emoji="🔥"
            ).exists()
        )
        self.assertEqual(len(second_response.data["reactions"]), 0)

    def test_non_participant_cannot_react_to_message(self):
        message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Protected message"
        )

        self.client.force_authenticate(user=self.charlie)

        response = self.client.post(
            f"/api/conversation/{self.conversation.id}/messages/{message.id}/reactions/",
            {
                "emoji": "🔥"
            },
            format="json"
        )

        self.assertEqual(response.status_code, 404)

        # verify no reaction was created.

        self.assertEqual(
            MessageReaction.objects.filter(
                message=message
            ).count(),
            0
        )

    def test_deleted_message_cannot_receive_reactions(self):
        message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Deleted message",
            is_deleted=True
        )

        self.client.force_authenticate(user=self.bob)

        response = self.client.post(
            f"/api/conversations/{self.conversation.id}/messages/{message.id}/reactions/",
            {
                "emoji": "🔥"
            },
            format="json"
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(MessageReaction.objects.filter(
            message=message
        ).count(), 0)

    def test_invalid_reaction_emoji_is_rejected(self):
        message = Message.objects.create(
            conversation = self.conversation,
            sender=self.alice,
            content="Hello Bob"
        )

        self.client.force_authenticate(user=self.bob)

        url = (
            f"/api/conversations/{self.conversation.id}"
            f"/messages/{message.id}/reactions/"
        )

        invalid_values = [
            {},
            {"emoji": ""},
            {"emoji": "  "},
            {"emoji": "🔥" * 33},
        ]

        for payload in invalid_values:
            response = self.client.post(
                url,
                payload,
                format="json"
            )

        self.assertEqual(response.status_code, 400)

        self.assertEqual(
            MessageReaction.objects.filter(
                message=message
            ).count(), 0
        )

    def test_reaction_broadcasts_websocket_event(self):
        message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Hello Bob"
        )

        self.client.force_authenticate(user=self.bob)

        with patch(
            "chat.views.get_channel_layer",
            return_value = InMemoryChannelLayer()
        ), patch(
            "chat.views.async_to_sync"
        ) as mock_async_to_sync:
            with self.captureOnCommitCallbacks(
                execute=True
            ) as callbacks:
                response = self.client.post(
                    f"/api/conversations/{self.conversation.id}/messages/{message.id}/reactions/",
                    {"emoji": "🔥"},
                    format="json"
                )

        self.assertEqual(len(callbacks), 1)

        self.assertEqual(response.status_code, 200)

        # verify the broadcast function was called

        mock_async_to_sync.assert_called_once()

        group_send = mock_async_to_sync.return_value

        group_send.assert_called_once()

        args, kwargs = group_send.call_args

        # verify the destination conversation group

        self.assertEqual(
            args[0],
            f"chat_{self.conversation.id}"
        )

        # verify the event type.

        self.assertEqual(
            args[1]["type"],
            "reaction_updated"
        )

        # verify the message ID

        self.assertEqual(
            args[1]["message_id"],
            message.id
        )

        # Verify the reaction payload.

        self.assertEqual(
            args[1]["reactions"][0]["emoji"], "🔥"
        )

    def test_user_can_pin_message(self):
        message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Important announcement"
        )

        self.client.force_authenticate(user=self.bob)

        response = self.client.post(
            f"/api/conversations/{self.conversation.id}/messages/{message.id}/pin/"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["action"], "pinned")
        self.assertTrue(response.data["is_pinned"])

        # verify database persistence

        message.refresh_from_db()

        self.assertTrue(message.is_pinned)
        self.assertEqual(message.pinned_by, self.bob)
        self.assertIsNotNone(message.pinned_at)

    def test_user_can_unpin_message(self):
        message = Message.objects.create(
            conversation = self.conversation,
            sender=self.alice,
            content="Important announcement",
            is_pinned=True,
            pinned_by=self.bob,
            pinned_at=timezone.now()
        )

        self.client.force_authenticate(user=self.bob)

        response = self.client.post(
            f"/api/conversations/{self.conversation.id}/messages/{message.id}/pin/"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["action"], "unpinned")
        self.assertFalse(response.data["is_pinned"])

        message.refresh_from_db()

        self.assertFalse(message.is_pinned)

        self.assertIsNone(message.pinned_by)
        self.assertIsNone(message.pinned_at)

    def test_pinning_another_message_replaces_previous_pin(self):
        first_message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="First message",
            is_pinned=True,
            pinned_by=self.bob,
            pinned_at=timezone.now()
        )

        second_message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Second message"
        )

        self.client.force_authenticate(user=self.bob)

        response = self.client.post(
            f"/api/conversations/{self.conversation.id}/messages/{second_message.id}/pin/"
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(response.data["action"], "pinned")

        first_message.refresh_from_db()
        second_message.refresh_from_db()

        self.assertFalse(first_message.is_pinned)
        self.assertTrue(second_message.is_pinned)

        self.assertEqual(
            Message.objects.filter(
                conversation=self.conversation,
                is_pinned=True
            ).count(),
            1
        )

    def test_non_participant_cannot_pin_message(self):
        message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Protected message"
        )

        self.client.force_authenticate(user=self.charlie)

        response = self.client.post(
            f"/api/conversations/{self.conversation.id}/messages/{message.id}/pin/"
        )

        self.assertEqual(response.status_code, 404)

        message.refresh_from_db()

        self.assertFalse(message.is_pinned)

    def test_deleted_message_cannot_be_pinned(self):
        message = Message.objects.create(
            conversation = self.conversation,
            sender=self.alice,
            content="Deleted message",
            is_deleted=True
        )

        self.client.force_authenticate(user=self.bob)

        response = self.client.post(
            f"/api/conversations/{self.conversation.id}/messages/{message.id}/pin/"
        )

        self.assertEqual(response.status_code, 400)

        message.refresh_from_db()

        self.assertFalse(message.is_pinned)

    def test_pin_broadcasts_websocket_event(self):
        message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Important announcement"
        )

        self.client.force_authenticate(user=self.bob)

        with patch(
            "chat.views.get_channel_layer",
            return_value = InMemoryChannelLayer()
        ), patch(
            "chat.views.async_to_sync"
        ) as mock_async_to_sync:
            with self.captureOnCommitCallbacks(
                execute=True
            ) as callbacks:
                response = self.client.post(
                    f"/api/conversations/{self.conversation.id}/messages/{message.id}/pin/"
                )

        self.assertEqual(len(callbacks), 1)
        self.assertEqual(response.status_code, 200)

        # verify broadcast was triggered

        mock_async_to_sync.assert_called_once()

        group_send = mock_async_to_sync.return_value

        group_send.assert_called_once()

        args, kwargs = group_send.call_args

        # verify destination

        self.assertEqual(
            args[0],
            f"chat_{self.conversation.id}"
        )

        # verify event type

        self.assertEqual(
            args[1]["type"],
            "pin_updated"
        )

        # verify pinned message ID

        self.assertEqual(
            args[1]["message_id"],
            message.id
        )

        self.assertTrue(args[1]["is_pinned"])

    def test_user_can_forward_message_to_another_conversation(self):
        # Create the original message in the source conversation

        original_message = Message.objects.create(
            conversation = self.conversation,
            sender = self.alice,
            content = "Important project announcement"
        )

        # create a destination conversation

        destination = Conversation.objects.create(
            name="Destination Conversation"
        )

        destination.participants.add(
            self.bob,
            self.charlie
        )

        # Bob forwards Alice's message

        self.client.force_authenticate(user=self.bob)

        response = self.client.post(
            f"/api/conversations/{self.conversation.id}/messages/{original_message.id}/forward/",
            {
                "destination_conversation_ids": [destination.id]
            },
            format="json"
        )

        # Verify the API response
        print("\nSTATUS:", response.status_code)
        print("\nRESPONSE DATA:", response.data)

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["forwarded_count"], 1)

        forwarded_data = response.data["messages"][0]

        self.assertEqual(
            forwarded_data["content"],
            "Important project announcement"
        )

        self.assertEqual(
            forwarded_data["sender"],
            str(self.bob)
        )

        self.assertEqual(
            forwarded_data["forwarded_from"],
            original_message.id
        )

        self.assertEqual(
            forwarded_data["forwarded_by"],
            str(self.bob)
        )

        self.assertEqual(
            forwarded_data["forwarded_sender"],
            str(self.alice)
        )

    def test_forwarded_message_uses_destination_expiry_settings(self):
        original_message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Forward this message."
        )

        destination = Conversation.objects.create(
            name="Disappearing Destination",
            disappearing_messages = True,
            message_expiry="90_days"
        )

        destination.participants.add(
            self.bob,
            self.charlie
        )

        self.client.force_authenticate(user=self.bob)

        before_forwarding = timezone.now()

        response = self.client.post(
            f"/api/conversations/{self.conversation.id}/messages/{original_message.id}/forward/",
            {
                "destination_conversation_ids": [destination.id]
            },
            format="json"
        )

        self.assertEqual(response.status_code, 201)

        forwarded_message = Message.objects.get(
            conversation=destination,
            forwarded_from=original_message
        )

        self.assertIsNotNone(
            forwarded_message.expires_at
        )

        self.assertGreater(
            forwarded_message.expires_at,
            before_forwarding + timedelta(days=89)
        )

        self.assertLess(
            forwarded_message.expires_at,
            before_forwarding + timedelta(days=91)
        )



    def test_non_participant_cannot_forward_message(self):
        message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Private message"
        )

        destination = Conversation.objects.create(
            name="Destination"
        )

        destination.participants.add(self.charlie)

        self.client.force_authenticate(user=self.charlie)

        response = self.client.post(
            f"/api/conversations/{self.conversation.id}/messages/{message.id}/forward/",
            {"destination_conversation_id": destination.id},
            format="json"
        )

        self.assertEqual(response.status_code, 404)

    def test_user_cannot_forward_to_non_member_conversation(self):
        message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Important message"
        )

        destination = Conversation.objects.create(
            name="Private destination"
        )

        destination.participants.add(self.charlie)

        self.client.force_authenticate(user=self.bob)

        response = self.client.post(
            f"/api/conversations/{self.conversation.id}/messages/{message.id}/forward/",
            {"destination_conversation_ids": [destination.id]},
            format="json"
        )

        self.assertEqual(response.status_code, 404)


    def test_deleted_message_cannot_be_forwaded(self):
        message = Message.objects.create(
            conversation = self.conversation,
            sender=self.alice,
            content="Deleted message",
            is_deleted=True
        )

        destination = Conversation.objects.create(
            name="Destination"
        )

        destination.participants.add(self.bob)

        self.client.force_authenticate(user=self.bob)

        self.client.force_authenticate(user=self.bob)

        response = self.client.post(
            f"/api/conversations/{self.conversation.id}/messages/{message.id}/forward/",
            {
                "destination_conversation_id": destination.id
            },
            format="json"
        )

        self.assertEqual(response.status_code, 400)

    def test_forward_message_requires_destination(self):
        message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Important message"
        )

        self.client.force_authenticate(user=self.bob)

        response = self.client.post(
            f"/api/conversations/{self.conversation.id}/messages/{message.id}/forward/",
            {},
            format="json"
        )

        self.assertEqual(response.status_code, 400)

    def test_user_can_forward_message_to_multiple_conversations(self):

        # create original message

        original_message = Message.objects.create(
            conversation = self.conversation,
            sender=self.alice,
            content="Important project announcement"
        )

        # Create first destination

        destination_one = Conversation.objects.create(
            name="Destination One"
        )

        destination_one.participants.add(
        self.bob
        )

        # Create second destination

        destination_two = Conversation.objects.create(
            name="Destination Two"
        )

        destination_two.participants.add(self.bob)

        # Authenticate Bob

        self.client.force_authenticate(user=self.bob)

        # Forward to both conversations

        response = self.client.post(
            f"/api/conversations/{self.conversation.pk}/messages/{original_message.pk}/forward/",
            {
                "destination_conversation_ids":
                [
                    destination_one.id,
                    destination_two.id
                ]
            },
            format="json"
        )

        # verify response

        self.assertEqual(response.status_code, 201)

        self.assertEqual(response.data["forwarded_count"], 2)
        self.assertEqual(len(response.data["messages"]), 2)

        # verify both messages were created

        self.assertEqual(
            Message.objects.filter(
                forwarded_from=original_message,
                forwarded_by=self.bob
            ).count(), 2
        )

        # verify each destination received a copy

        self.assertEqual(
            Message.objects.filter(
                conversation=destination_two,
                forwarded_from=original_message
            ).count(),
            1
        )

    def test_duplicate_destination_ids_are_rejected(self):
        original_message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Important project announcement"
        )

        destination = Conversation.objects.create(
            name="Destination"
        )

        destination.participants.add(self.bob)

        self.client.force_authenticate(user=self.bob)

        response = self.client.post(
            f"/api/conversations/{self.conversation.id}/messages/{original_message.id}/forward/",
            {
                "destination_conversation_ids": [
                    destination.id,
                    destination.id
                ]
            },
            format="json"
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.data["error"],
            "Duplicate destination IDs are not allowed."
        )

        self.assertEqual(
            Message.objects.filter(
                forwarded_from=original_message
            ).count(), 0
        )

    def test_user_cannot_forward_to_unauthorized_destinations(self):
        original_message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Important project announcement"
        )

        # Bob is not a participant in this conversation

        destination = Conversation.objects.create(
            name="Private Conversation"
        )

        destination.participants.add(self.alice, self.charlie)

        self.client.force_authenticate(user=self.bob)

        response = self.client.post(
            f"/api/conversations/{self.conversation.id}/messages/{original_message.id}/forward/",
            {
                "destination_conversation_ids": [destination.id]
            },
            format="json"
        )

        self.assertEqual(response.status_code, 404)

        self.assertEqual(
            response.data["error"],
            "One or more destination conversations were not found."
        )

        self.assertEqual(
            Message.objects.filter(
                forwarded_from=original_message
            ).count(),
            0
        )

    def test_empty_destination_list_is_rejected(self):
        original_message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Important project announcement"
        )

        self.client.force_authenticate(user=self.bob)

        response = self.client.post(
            f"/api/conversations/{self.conversation.pk}/messages/{original_message.pk}/forward/",
            {
                "destination_conversation_ids": []
            },
            format="json"
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.data["error"],
            "Provide at least one destination conversation ID."
        )

    def test_non_integer_destination_id_is_rejected(self):
        original_message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Important project announcement"
        )

        self.client.force_authenticate(user=self.bob)

        response = self.client.post(
            f"/api/conversations/{self.conversation.id}/messages/{original_message.id}/forward/",

            {
                "destination_conversation_ids": ["invalid"]
            },
            format="json"
        )


        self.assertEqual(response.status_code, 400)

        self.assertEqual(
            response.data["error"],
            "All destination IDs must be integers."
        )
    
    def test_forwarded_message_broadcasts_websocket_event(self):
    
        # Create original message
        original_message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Important announcement"
        )
    
        # Create destination conversation
        destination = Conversation.objects.create(
            name="destination"
        )
        destination.participants.add(self.bob, self.charlie)
    
        # Authenticate Bob
        self.client.force_authenticate(user=self.bob)
    
        with patch(
            "chat.views.get_channel_layer",
            return_value=InMemoryChannelLayer()
        ), patch(
            "chat.views.async_to_sync"
        ) as mock_async_to_sync:
    
            with self.captureOnCommitCallbacks(
                execute=True
            ) as callbacks:
    
                response = self.client.post(
                    f"/api/conversations/{self.conversation.id}/messages/{original_message.id}/forward/",
                    {
                        "destination_conversation_ids": [destination.id]
                    },
                    format="json"
                )
    
            # The callback has now executed
    
            self.assertEqual(len(callbacks), 1)
    
            # Verify API response
            self.assertEqual(response.status_code, 201)
    
            # Verify broadcast was triggered
            mock_async_to_sync.assert_called_once()
    
            group_send = mock_async_to_sync.return_value
            group_send.assert_called_once()
    
            args, kwargs = group_send.call_args
    
            # Verify destination conversation
            self.assertEqual(
                args[0],
                f"chat_{destination.id}"
            )
    
            # Verify event type
            self.assertEqual(
                args[1]["type"],
                "chat_message"
            )
    
            # Verify forwarded message content
            self.assertEqual(
                args[1]["message"]["content"],
                "Important announcement"
            )
    
            # Verify forwarding attribution
            self.assertEqual(
                args[1]["message"]["forwarded_from"],
                original_message.id
            )
    def test_user_can_reply_to_message(self):
        original = Message.objects.create(
            conversation=self.conversation,
            sender=self.bob,
            content="Original message"
        )

        self.client.force_authenticate(user=self.alice)

        response = self.client.post(
            f"/api/conversations/{self.conversation.id}/messages/",
            {
                "content": "This is a reply",
                "reply_to": original.id
            },
            format="json"
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["reply_to"], original.id)
        self.assertEqual(response.data["reply_sender"], self.bob.username)
        self.assertEqual(response.data["reply_content"], "Original message")

        reply = Message.objects.get(id=response.data["id"])

        self.assertEqual(reply.reply_to, original)
        self.assertEqual(reply.sender, self.alice)

    def test_new_message_receives_disappearing_message_expiry(self):
        self.conversation.disappearing_messages = True

        self.conversation.message_expiry = "7_days"

        self.conversation.save(
            update_fields=[
                "disappearing_messages",
                "message_expiry"
            ]
        )

        self.client.force_authenticate(user=self.alice)

        before_creation = timezone.now()

        response = self.client.post(
            f"/api/conversations/{self.conversation.id}/messages/",
            {
                "content": "This message should disappear."
            },
            format = "json"
        )

        self.assertEqual(response.status_code, 201)
        message = Message.objects.get(
            id=response.data["id"]
        )

        self.assertIsNotNone(message.expires_at)

        self.assertGreater(
            message.expires_at,
            before_creation + timedelta(days=6)
        )

        self.assertLess(
            message.expires_at,
            before_creation + timedelta(days=8)
        )

    def test_user_cannot_reply_to_message_in_another_conversation(self):
        other_conversation = Conversation.objects.create()

        other_conversation.participants.add(
            self.alice,
            self.bob
        )

        original = Message.objects.create(
            conversation=other_conversation,
            sender=self.bob,
            content="Message from another conversation"
        )

        self.client.force_authenticate(user=self.alice)

        response = self.client.post(
            f"/api/conversations/{self.conversation.id}/messages/",
            {
                "content": "Invalid reply",
                "reply_to": original.id
            },
            format="json"
        )

        self.assertEqual(response.status_code, 404)

    def test_user_cannot_reply_to_deleted_message(self):
        original = Message.objects.create(
            conversation=self.conversation,
            sender=self.bob,
            content="Deleted message",
            is_deleted=True
        )

        self.client.force_authenticate(user=self.alice)

        response = self.client.post(
            f"/api/conversations/{self.conversation.id}/messages/",
            {
                "content": "Reply to deleted message",
                "reply_to": original.id
            },
            format="json"
        )

        self.assertEqual(response.status_code, 400)

    def test_user_can_edit_own_message_and_save_history(self):
        original = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Original message"
        )

        self.client.force_authenticate(user=self.alice)

        response = self.client.patch(
            f"/api/conversations/{self.conversation.id}/messages/{original.id}/",
            {
                "content": "Updated message"
            },
            format="json"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["content"], "Updated message")
        self.assertTrue(response.data["is_edited"])

        original.refresh_from_db()

        self.assertEqual(original.content, "Updated message")
        self.assertTrue(original.is_edited)
        self.assertIsNotNone(original.edited_at)

        history = MessageEditHistory.objects.get(message=original)

        self.assertEqual(history.previous_content, "Original message")
        self.assertEqual(history.edited_by, self.alice)

    def test_editing_message_without_changes_does_not_create_history(self):
        original = Message.objects.create(
            conversation=self.conversation,
            sender = self.alice,
            content = "Same message"
        )

        self.client.force_authenticate(user=self.alice)

        response = self.client.patch(
            f"/api/conversations/{self.conversation.id}/messages/{original.id}/",
            {
                "content": "Same message"
            },
            format="json"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(MessageEditHistory.objects.filter(message=original).count(), 0)

        original.refresh_from_db()
        self.assertFalse(original.is_edited)

    def test_user_can_delete_message_for_themselves(self):
        self.client.force_authenticate(user=self.alice)

        message = Message.objects.create(
            conversation=self.conversation,
            sender=self.bob,
            content="A message to hide"
        )

        response = self.client.delete(
            f"/api/conversations/{self.conversation.id}/messages/{message.id}/",
            {"delete_for": "me"},
            format="json"
        )

        self.assertEqual(response.status_code, 200)

        message.refresh_from_db()

        self.assertFalse(message.is_deleted)
        self.assertTrue(
            message.deleted_for.filter(id=self.alice.id)
        )

    def test_sender_can_delete_message_for_everyone(self):
        self.client.force_authenticate(user=self.alice)

        message = Message.objects.create(
            conversation = self.conversation,
            sender=self.alice,
            content="This message will be deleted for everyone"
        )

        response = self.client.delete(
            f"/api/conversations/{self.conversation.id}/messages/{message.id}/",
            {"deleted_for": "everyone"},
            format="json"
        )

        self.assertEqual(response.status_code, 200)

        message.refresh_from_db()
        self.assertTrue(message.is_deleted)
        self.assertIsNotNone(message.deleted_at)

    def test_user_cannot_delete_another_users_message_for_everyone(self):
        self.client.force_authenticate(user=self.alice)

        message = Message.objects.create(
            conversation=self.conversation,
            sender=self.bob,
            content="This belongs to another user"
        )

        response = self.client.delete(
            f"/api/conversations/{self.conversation.id}/messages/{message.id}/",
            {"delete_for": "everyone"},
            format="json"
        )

        self.assertEqual(response.status_code, 403)

        message.refresh_from_db()

        self.assertFalse(message.is_deleted)

    def test_delete_for_me_does_not_affect_other_participants(self):
        message = Message.objects.create(
            conversation=self.conversation,
            sender=self.bob,
            content="Only one user should hide this"
        )

        self.client.force_authenticate(user=self.alice)

        response = self.client.delete(
            f"/api/conversations/{self.conversation.id}/messages/{message.id}/",
            {"delete_for": "me"},
            format="json"
        )

        self.assertEqual(response.status_code, 200)

        message.refresh_from_db()

        # Alice has hidden the message.

        self.assertTrue(
            message.deleted_for.filter(id=self.alice.id).exists()
        )

        # Bob has not hidden the message.

        self.assertFalse(
            message.deleted_for.filter(id=self.bob.id).exists()
        )

        # the message remains globally available

        self.assertFalse(message.is_deleted)

    def test_search_messages_by_date_range(self):
        from django.utils import timezone
        from datetime import timedelta

        old_message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Project meeting"
        )

        Message.objects.filter(id=old_message.id).update(
            created_at=timezone.now() - timedelta(days=30)
        )

        recent_message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Project meeting"
        )

        self.client.force_authenticate(user=self.alice)

        response = self.client.get(
            f"/api/conversations/{self.conversation.id}/messages/search/",
            {
                "q": "meeting",
                "date_from": (timezone.now() - timedelta(days=7)).date().isoformat()
            }
        )

        self.assertEqual(response.status_code, 200)
        returned_ids = [item["id"] for item in response.data["results"]]

        self.assertIn(recent_message.id, returned_ids)
        self.assertNotIn(old_message.id, returned_ids)

    def test_search_excludes_deleted_messages(self):
        message = Message.objects.create(
                conversation=self.conversation,
                sender=self.alice,
                content="Important project meeting"
        )

        message.is_deleted = True
        
        message.save(update_fields=["is_deleted"])

        self.client.force_authenticate(user=self.alice)

        response = self.client.get(
            f"/api/conversations/{self.conversation.id}/messages/search/",
            {"q": "meeting"}
        )

        self.assertEqual(response.status_code, 200)

        returned_ids = [item["id"] for item in response.data["results"]]

        self.assertNotIn(message.id, returned_ids)

    def test_user_can_bookmark_a_message(self):
        message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Message to bookmark"
        )

        self.client.force_authenticate(user=self.bob)

        response = self.client.post(f"/api/messages/{message.id}/bookmark/")

        self.assertEqual(response.status_code, 201)

        # verify the bookmark was saved for Bob.

        bookmark = MessageBookmark.objects.get(
            user=self.bob,
            message=message
        )

        self.assertEqual(bookmark.user, self.bob)
        self.assertEqual(bookmark.message, message)

    def test_user_cannot_create_duplicate_bookmarks(self):
        message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Message to bookmark"
        )

        self.client.force_authenticate(user=self.bob)

        url = f"/api/messages/{message.id}/bookmark/"

        first_response = self.client.post(url)
        second_response = self.client.post(url)

        self.assertEqual(first_response.status_code, 201)
        self.assertEqual(second_response.status_code, 200)

        self.assertEqual(
            MessageBookmark.objects.filter(
                user=self.bob,
                message=message
            ).count(),
            1
        )

    def test_user_only_sees_own_bookmarks(self):
        message1 = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="First bookmarked message"
        )

        message2 = Message.objects.create(
            conversation=self.conversation,
            sender=self.bob,
            content="Second bookmarked message"
        )

        MessageBookmark.objects.create(
            user=self.bob,
            message=message1
        )

        MessageBookmark.objects.create(
            user=self.alice,
            message=message2
        )

        self.client.force_authenticate(user=self.bob)

        response = self.client.get("/api/bookmarks/")

        self.assertEqual(response.status_code, 200)

        returned_ids = [
            message["id"] for message in response.data
        ]

        self.assertIn(message1.id, returned_ids)
        self.assertNotIn(message2.id, returned_ids)

    def test_user_can_remove_bookmark(self):
        message = Message.objects.create(
            conversation = self.conversation,
            sender = self.alice,
            content = "Message to remove from bookmarks"
        )

        MessageBookmark.objects.create(
            user=self.bob,
            message=message
        )

        self.client.force_authenticate(user=self.bob)

        response = self.client.delete(
            f"/api/messages/{message.id}/bookmark/"
        )

        self.assertEqual(response.status_code, 200)

        self.assertFalse(
            MessageBookmark.objects.filter(
                user=self.bob,
                message=message
            ).exists()
        )

    def test_unauthenticated_user_cannot_access_bookmarks(self):
        self.client.force_authenticate(user=None)

        response = self.client.get("/api/bookmarks/")

        self.assertEqual(response.status_code, 401)

    def test_user_can_upload_attachment_to_message(self):
        message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Here is the document"
        )

        uploaded_file = SimpleUploadedFile(
            "notes.txt",
            b"This is a test attachment.",
            content_type="text/plain"
        )

        self.client.force_authenticate(user=self.alice)

        response = self.client.post(
            f"/api/messages/{message.id}/attachments/",
            {
                "files": uploaded_file
            },
            format="multipart"
        )

        self.assertEqual(response.status_code, 201)

        # verify the attachment appears in the response

        self.assertEqual(len(response.data), 1)
        self.assertEqual(
            response.data[0]["original_filename"],
            "notes.txt"
        )

        # Verify the attachment was saved in the database.

        attachment = MessageAttachment.objects.get(
            message=message
        )

        self.assertEqual(attachment.original_filename, "notes.txt")
        self.assertEqual(attachment.file_size, len(b"This is a test attachment."))

    def test_non_participant_cannot_upload_attachment(self):
        message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Protected message"
        )

        uploaded_file = SimpleUploadedFile(
            "secret.txt",
            b"Unauthorized upload",
            content_type="text/plain"
        )

        self.client.force_authenticate(user=self.charlie)

        response = self.client.post(
            f"/api/messages/{message.id}/attachments/",
            {
                "files": uploaded_file
            },
            format="multipart"
        )

        self.assertEqual(response.status_code, 404)

        self.assertEqual(
            MessageAttachment.objects.filter(message=message).count(),
            0
        )

    def test_upload_rejects_file_larger_than_10mb(self):
        message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Large file test"
        )

        oversized_file = SimpleUploadedFile(
            "large.txt",
            b"a" * (10 * 1024 * 1024 + 1),
            content_type="text/plain"
        )

        self.client.force_authenticate(user=self.alice)

        response = self.client.post(
            f"/api/messages/{message.id}/attachments/",
            {
                "files": oversized_file
            },
            format="multipart"
        )

        self.assertEqual(response.status_code, 400)

        self.assertEqual(
            MessageAttachment.objects.filter(message=message).count(),
            0
        )

    def test_upload_rejects_unsupported_file_type(self):
        message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Unsupported file test"
        )

        uploaded_file = SimpleUploadedFile(
            "malware.exe",
            b"fake executable content",
            content_type="application/x-msdownload"
        )

        self.client.force_authenticate(user=self.alice)

        response = self.client.post(
            f"/api/messages/{message.id}/attachments/",
            {
                "files": uploaded_file
            },
            format="multipart"
        )

        self.assertEqual(response.status_code, 400)

        self.assertEqual(MessageAttachment.objects.filter(message=message).count(), 0)

    def test_user_can_upload_webm_voice_message(self):
        message = Message.objects.create(
            conversation = self.conversation,
            sender=self.alice,
            content=""
        )

        # EBML header identifies a WebM container.

        audio_content = b"\x1a\x45\xdf\xa3" + b"\x00" * 100

        uploaded_file = SimpleUploadedFile(
            "voice-message.webm",
            audio_content,
            content_type="audio/webm;codecs=opus"
        )

        self.client.force_authenticate(user=self.alice)

        response = self.client.post(
            f"/api/messages/{message.id}/attachments/",
            {"files": uploaded_file},
            format="multipart"
        )

        self.assertEqual(response.status_code, 201)

        attachment = MessageAttachment.objects.get(message=message)

        self.assertEqual(attachment.content_type, "audio/webm")

        self.assertEqual(attachment.file_size, len(audio_content))

    def test_user_can_upload_mp4_voice_message(self):
        message = Message.objects.create(
                conversation=self.conversation,
                sender=self.alice,
                content=""
            )

        # MP4 file type box.

        audio_content = (
            b"\x00\x00\x00\x18ftypM4A "
            + b"\x00" * 100
        )

        uploaded_file = SimpleUploadedFile(
            "voice-message.m4a",
            audio_content,
            content_type="audio/mp4"
        )

        self.client.force_authenticate(user=self.alice)

        response = self.client.post(
            f"/api/messages/{message.id}/attachments/",
            {"files": uploaded_file},
            format="multipart"
        )

        self.assertEqual(response.status_code, 201)

        attachment = MessageAttachment.objects.get(message=message)

        self.assertEqual(
            attachment.file_size, len(audio_content)
        )

    def test_upload_rejects_invalid_audio_signature(self):
        message = Message.objects.create(
                conversation=self.conversation,
                sender=self.alice,
                content=""
            )

        uploaded_file = SimpleUploadedFile(
            "fake-audio.webm",
            b"This is not a valid WebM file",
            content_type="audio/webm"
        )

        self.client.force_authenticate(user=self.alice)

        response = self.client.post(
            f"/api/messages/{message.id}/attachments/",
            {"files": uploaded_file},
            format="multipart"
        )

        self.assertEqual(response.status_code, 400)

        self.assertEqual(
            MessageAttachment.objects.filter(message=message).count(),
            0
        )



    def test_upload_rejects_more_than_5_files(self):
        message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Multiple attachment test"
        )

        uploaded_files = [
            SimpleUploadedFile(
                f"file_{i}.txt",
                b"Test file content",
                content_type="text/plain"
            )
            for i in range(6)
        ]

        self.client.force_authenticate(user=self.alice)
        response = self.client.post(
            f"/api/messages/{message.id}/attachments/",
            {
                "files": uploaded_files
            },
            format="multipart"
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(MessageAttachment.objects.filter(message=message).count(), 0)

    def test_user_can_download_attachment(self):
        message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Download test"
        )

        uploaded_file = SimpleUploadedFile(
            "notes.txt",
            b"Hello, attachment!",
            content_type="text/plain"
        )

        attachment = MessageAttachment.objects.create(
            message=message,
            file=uploaded_file,
            original_filename="notes.txt",
            content_type="text/plain",
            file_size=uploaded_file.size
        )

        self.client.force_authenticate(user=self.alice)

        response = self.client.get(
            f"/api/attachments/{attachment.id}/download/"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")
        self.assertEqual(
            response["Content-Disposition"],
            'attachment; filename="notes.txt"'
        )

        self.assertEqual(
            b"".join(response.streaming_content),
            b"Hello, attachment!"
        )

    def test_non_participant_cannot_download_attachment(self):
        message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Private attachment"
        )

        uploaded_file = SimpleUploadedFile(
            "private.txt",
            b"Private content",
            content_type="text/plain"
        )

        attachment = MessageAttachment.objects.create(
            message=message,
            file=uploaded_file,
            original_filename="private.txt",
            content_type="text/plain",
            file_size = uploaded_file.size
        )

        self.client.force_authenticate(user=self.charlie)
        response = self.client.get(
            f"/api/attachments/{attachment.id}/dowmload/"
        )

        self.assertEqual(response.status_code, 404)

    def test_unauthenticated_user_cannot_download_attachment(self):
        message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Protected attachment"
        )

        uploaded_file = SimpleUploadedFile(
            "protected.txt",
            b"Protected content",
            content_type="text/plain"
        )

        attachment = MessageAttachment.objects.create(
            message=message,
            file=uploaded_file,
            original_filename="protected.txt",
            content_type="text/plain",
            file_size=uploaded_file.size
        )

        response = self.client.get(
            f"/api/attachments/{attachment.id}/download/"
        )

        self.assertEqual(response.status_code, 401)

    def test_unauthenticated_user_cannot_upload_attachment(self):
        message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Protected message"
        )

        uploaded_file = SimpleUploadedFile(
            "notes.txt",
            b"Test content",
            content_type="text/plain"
        )

        response = self.client.post(
            f"/api/messages/{message.id}/attachments/",
            {"files": [uploaded_file]},
            format="multipart"
        )

        self.assertEqual(response.status_code, 401)

        self.assertEqual(MessageAttachment.objects.filter(message=message).count(), 0)

    def test_cannot_upload_attachment_to_deleted_message(self):
        message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Deleted message",
            is_deleted=True
        )

        uploaded_file = SimpleUploadedFile(
            "notes.txt",
            b"Test content",
            content_type = "text/plain"
        )

        self.client.force_authenticate(user=self.alice)

        response = self.client.post(
            f"/api/messages/{message.id}/attachments/",
            {
                "files": [uploaded_file]
            },
            format="multipart"
        )

        self.assertEqual(response.status_code, 400)

        self.assertEqual(
            MessageAttachment.objects.filter(message=message).count(),
            0
        )

    def test_upload_rejects_request_without_files(self):
        message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Attachment test"
        )

        self.client.force_authenticate(user=self.alice)

        response = self.client.post(
            f"/api/messages/{message.id}/attachments/",
            {},
            format="multipart"
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(MessageAttachment.objects.filter(message=message).count(), 0)

    def test_uploaded_rejects_mime_type_spoofing(self):
        message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="MIME spoofing test"
        )

        uploaded_file = SimpleUploadedFile(
            "fake.txt",
            b"\x7fELF\x02\x01\x01\x00maliciouscontent",
            content_type="text/plain"
        )

        self.client.force_authenticate(user=self.alice)

        response = self.client.post(
            f"/api/messages/{message.id}/attachments/",
            {"files": [uploaded_file]},
            format="multipart"
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(MessageAttachment.objects.filter(message=message).count(), 0)

    def test_deleting_attachment_removes_physical_file(self):
        message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="File cleanup test"
        )

        attachment = MessageAttachment.objects.create(
            message=message,
            file=SimpleUploadedFile(
                "cleanup.txt",
                b"test file content",
                content_type="text/plain"
            ),

            original_filename="cleanup.txt",
            content_type="text/plain",
            file_size=len(b"test file content")
        )

        file_name = attachment.file.name
        storage = attachment.file.storage

        self.assertTrue(storage.exists(file_name))

        with self.captureOnCommitCallbacks(execute=True):
            attachment.delete()

        self.assertFalse(storage.exists(file_name))

    def test_deleting_message_removes_attachment_files(self):
        message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Cascade cleanup test"
        )

        attachment = MessageAttachment.objects.create(
            message=message,
            file=SimpleUploadedFile(
                "cascade.txt",
                b"cascade test content",
                content_type="text/plain"
            ),
            original_filename="cascade.txt",
            content_type="text/plain",
            file_size=len(b"cascade test content")
        )

        file_name = attachment.file.name
        storage = attachment.file.storage

        self.assertTrue(storage.exists(file_name))

        with self.captureOnCommitCallbacks(execute=True):
            message.delete()

        self.assertFalse(storage.exists(file_name))


    def test_upload_sanitizes_unsafe_filename(self):
        message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Filename security test"
        )

        uploaded_file = SimpleUploadedFile(
            "../../unsafe file?.txt",
            b"Safe text content",
            content_type="text/plain"
        )

        self.client.force_authenticate(user=self.alice)

        response = self.client.post(
            reverse(
                "message-attachments",
                kwargs={"message_id": message.id}
            ),
            {"files": uploaded_file},
            format="multipart"
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(len(response.data), 1)
        attachment = MessageAttachment.objects.get(
            message=message
        )

        self.assertEqual(
            attachment.original_filename,
            "unsafe_file.txt"
        )

    def test_upload_truncates_long_filename(self):
        message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Long filename test"
        )

        uploaded_file = SimpleUploadedFile(
            "a" * 300 + ".txt",
            b"Valid text content",
            content_type="text/plain"
        )

        self.client.force_authenticate(user=self.alice)

        response = self.client.post(
            reverse(
                "message-attachments",
                kwargs={"message_id": message.id}
            ),
            {"files": uploaded_file},
            format="multipart"
        )

        self.assertEqual(response.status_code, 201)

        attachement = MessageAttachment.objects.get(
            message=message
        )

        self.assertLessEqual(
            len(attachement.original_filename), 255
        )

    def test_invalid_file_prevents_all_attachments_from_being_saved(self):
        message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="Multiple upload validation test"
        )

        valid_file = SimpleUploadedFile(
            "valid.txt",
            b"Valid text content",
            content_type = "text/plain"
        )

        invalid_file = SimpleUploadedFile(
            "invalid.exe",
            b"Executable content",
            content_type="application/octet-stream"
        )

        self.client.force_authenticate(user=self.alice)

        response = self.client.post(
            reverse(
                "message-attachments",
                kwargs={"message_id": message.id}
            ),
            {"files": [valid_file, invalid_file]},
            format="multipart"
        )

        self.assertEqual(response.status_code, 400)

        self.assertEqual(
            MessageAttachment.objects.filter(message=message).count(), 0
        )

    def test_blocking_prevents_private_message_sending(self):
        UserBlock.objects.create(
            blocker=self.alice,
            blocked=self.bob
        )

        self.client.force_authenticate(user=self.bob)

        response = self.client.post(
            f"/api/conversations/{self.conversation.id}/messages/",
            {"content": "This should be blocked"},
            format="json"
        )

        self.assertEqual(response.status_code, 403)

        self.assertFalse(
            Message.objects.filter(
                content="This should be blocked"
            ).exists()
        )

    def test_blocking_prevents_private_conversation_creation(self):
        UserBlock.objects.create(
            blocker=self.alice,
            blocked=self.bob,
        )

        self.client.force_authenticate(user=self.alice)

        initial_count = Conversation.objects.count()

        response = self.client.post(
            "/api/conversation/",
            {
                "name": "Private Chat",
                "participants": [self.bob.id],

            },
            format="json"
        )

        self.assertEqual(response.status_code, 403)

        self.assertEqual(Conversation.objects.count(), initial_count)

    def test_reverse_blocking_prevents_private_conversation_creation(self):
        UserBlock.objects.create(
            blocker=self.bob,
            blocked=self.alice,
        )

        self.client.force_authenticate(user=self.alice)

        response = self.client.post(
            "/api/conversation/",
            {
                "name": "Private Chat",
                "participants": [self.bob.id],
            },

            format="json"
        )


        self.assertEqual(response.status_code, 403)

    def test_blocking_does_not_prevent_group_conversation_creation(self):
        UserBlock.objects.create(
            blocker=self.alice,
            blocked=self.bob
        )

        self.client.force_authenticate(user=self.alice)

        response = self.client.post(
            "/api/conversation/",
            {
                "name": "Group Chat",
                "participants": [self.bob.id, self.charlie.id]

            },
            format="json"
        )

        self.assertEqual(response.status_code, 201)

        conversation = Conversation.objects.get(
            id=response.data["id"]
        )

        self.assertSetEqual(
            set(conversation.participants.values_list("id", flat=True)),
                {self.alice.id, self.bob.id, self.charlie.id}
        )

    def test_blocking_does_not_hide_existing_message_history(self):
        message = Message.objects.create(
            conversation=self.conversation,
            sender=self.alice,
            content="An existing message"
        )

        UserBlock.objects.create(
            blocker=self.alice,
            blocked=self.bob
        )

        self.client.force_authenticate(user=self.bob)

        response = self.client.get(
            f"/api/conversations/{self.conversation.id}/messages/"
        )

        self.assertEqual(response.status_code, 200)

        returned_ids = [
            item["id"]
            for item in response.data["results"]
        ]

        self.assertIn(message.id, returned_ids)

    def test_user_can_mute_conversation(self):
        self.client.force_authenticate(user=self.alice)

        response = self.client.post(
            f"/api/conversations/{self.conversation.id}/mute/"
        )

        self.assertEqual(
            response.status_code, 200
        )

        self.assertTrue(response.data["is_muted"])

        self.assertTrue(
            ConversationMute.objects.filter(
                user=self.alice,
                conversation=self.conversation
            ).exists()
        )

    def test_repeated_mute_requests_do_not_create_duplicates(self):
        self.client.force_authenticate(user=self.alice)

        url = f"/api/conversations/{self.conversation.id}/mute/"

        first_response = self.client.post(url)

        second_response = self.client.post(url)

        self.assertEqual(first_response.status_code, 200)

        self.assertEqual(second_response.status_code, 200)

        self.assertEqual(
            ConversationMute.objects.filter(
                user=self.alice,
                conversation=self.conversation
            ).count(),
            1
        )

    def test_user_can_check_conversation_mute_status(self):
        self.client.force_authenticate(user=self.alice)

        url = f"/api/conversations/{self.conversation.id}/mute/"

        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["is_muted"])

        ConversationMute.objects.create(
            user=self.alice,
            conversation=self.conversation
        )

        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)

        self.assertTrue(response.data["is_muted"])

    def test_user_can_unmute_conversation(self):
        ConversationMute.objects.create(
            user=self.alice,
            conversation=self.conversation
        )

        self.client.force_authenticate(user=self.alice)

        response = self.client.delete(
            f"/api/conversations/{self.conversation.id}/mute/"
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["is_muted"])

        self.assertFalse(
            ConversationMute.objects.filter(
                user=self.alice,
                conversation = self.conversation
            ).exists()
        )

    def test_non_participant_cannot_mute_conversation(self):
        self.client.force_authenticate(user=self.charlie)

        response = self.client.post(
            f"/api/conversations/{self.conversation.id}/mute/"
        )

        self.assertEqual(response.status_code, 404)

        self.assertFalse(ConversationMute.objects.filter(
            user=self.charlie,
            conversation=self.conversation
        ).exists())

    def test_user_can_archive_conversation(self):
        self.client.force_authenticate(user=self.alice)

        response = self.client.post(
            f"/api/conversations/{self.conversation.id}/archive/"
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["is_archived"])
        self.assertTrue(ConversationArchive.objects.filter(
            user=self.alice,
            conversation=self.conversation
        ).exists())

    def test_repeated_archive_requests_do_not_create_duplicates(self):
        self.client.force_authenticate(user=self.alice)

        url = f"/api/conversations/{self.conversation.id}/archive/"

        first_response = self.client.post(url)

        second_response = self.client.post(url)

        self.assertEqual(first_response.status_code, 200)
        self.assertEqual(second_response.status_code, 200)
        self.assertEqual(
            ConversationArchive.objects.filter(
                user=self.alice,
                conversation=self.conversation
            ).count(), 1
        )

    def test_archived_conversation_is_hidden_from_normal_list(self):
        ConversationArchive.objects.create(
            user=self.alice,
            conversation=self.conversation
        )

        self.client.force_authenticate(user=self.alice)

        response = self.client.get("/api/conversation/")

        self.assertEqual(response.status_code, 200)

        self.assertEqual(len(response.data), 0)

    def test_archiving_does_not_hide_conversation_from_other_participant(self):
        ConversationArchive.objects.create(
            user=self.alice,
            conversation=self.conversation
        )

        self.client.force_authenticate(user=self.bob)

        response=self.client.get("/api/conversation/")

        self.assertEqual(response.status_code, 200)

        returned_ids = [
            item["id"]
            for item in response.data
        ]

        self.assertIn(self.conversation.id, returned_ids)

    def test_user_can_list_archived_conversations(self):
        ConversationArchive.objects.create(
            user=self.alice,
            conversation=self.conversation
        )

        self.client.force_authenticate(user=self.alice)

        response = self.client.get(
            "/api/conversations/archived/"
        )

        self.assertEqual(response.status_code, 200)

        returned_ids = [
            item["id"]
            for item in response.data
        ]

        self.assertIn(self.conversation.id, returned_ids)

    def test_user_can_restore_archived_conversation(self):
        ConversationArchive.objects.create(
            user=self.alice,
            conversation=self.conversation
        )

        self.client.force_authenticate(user=self.alice)

        response = self.client.delete(
            f"/api/conversations/{self.conversation.id}/archive/"
        )

        self.assertEqual(response.status_code, 200)

        self.assertFalse(response.data["is_archived"])

        self.assertFalse(
            ConversationArchive.objects.filter(
                user=self.alice,
                conversation=self.conversation
            ).exists()
        )

        list_response = self.client.get("/api/conversation/")

        returned_ids = [
            item["id"]
            for item in list_response.data
        ]

        self.assertIn(self.conversation.id, returned_ids)

    def test_non_participant_cannot_archive_conversation(self):
        self.client.force_authenticate(user=self.charlie)

        response = self.client.post(
            f"/api/conversations/{self.conversation.id}/archive/"

        )

        self.assertEqual(response.status_code, 404)

        self.assertFalse(
            ConversationArchive.objects.filter(
                user=self.charlie,
                conversation=self.conversation
            ).exists()
        )