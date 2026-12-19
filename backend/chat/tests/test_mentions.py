from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from chat.models import Conversation, Message, MessageMention
from chat.mentions import sync_message_mentions

User = get_user_model()

@override_settings(
    PASSWORD_HASHERS=[
        "django.contrib.auth.hashers.MD5PasswordHasher"
    ]
)
class MessageMentionServiceTests(TestCase):
    def setUp(self):
        self.sender = User.objects.create_user(
            username="mention_sender",
            password="testpassword123"
        )

        self.alice = User.objects.create_user(
            username="mention_alice",
            password="testpassword123"
        )

        self.bob = User.objects.create_user(
            username="mention_bob",
            password="testpassword123"
        )

        self.outsider = User.objects.create_user(
            username="mention_outsider",
            password="testpassword123"
        )

        self.group = Conversation.objects.create(
            name="Mention Test Group",
            owner=self.sender,
            is_group=True
        )

        self.group.participants.add(
            self.sender,
            self.alice,
            self.bob
        )


        self.message = Message.objects.create(
            conversation=self.group,
            sender=self.sender,
            content=""
        )

    def get_mentioned_usernames(self):
        return set(
            self.message.mentions.values_list(
                "user__username",
                flat=True
            )
        )

    def test_multiple_group_members_can_be_mentioned(self):
        self.message.content = (
            "Hello @mention_alice and @mention_bob"
        )

        self.message.save(update_fields=["content"])

        mentions = sync_message_mentions(self.message)

        self.assertEqual(
            self.get_mentioned_usernames(),
            {"mention_alice", "mention_bob"}
        )

        self.assertEqual(len(mentions), 2)

    def test_duplicate_username_creates_only_one_mention(self):
        self.message.content = (
            "Hello @mention_alice and @mention_alice"
        )

        self.message.save(update_fields=["content"])

        sync_message_mentions(self.message)

        self.assertEqual(
            self.message.mentions.count(),
            1
        )

        self.assertSetEqual(
            self.get_mentioned_usernames(),
            {"mention_alice"}
        )

    def test_non_member_cannot_be_mentioned(self):
        self.message.content = "Hello @mention_outsider"

        self.message.save(update_fields=["content"])

        sync_message_mentions(self.message)

        self.assertEqual(
            self.message.mentions.count(),
            0
        )

    def test_sender_cannot_mention_themselves(self):
        self.message.content = "Hello @mention_sender"

        self.message.save(update_fields=["content"])

        sync_message_mentions(self.message)

        self.assertEqual(
            self.message.mentions.count(),
            0
        )

    def test_editing_message_replaces_previous_mentions(self):
        self.message.content = "hello @mention_alice"

        self.message.save(update_fields=["content"])

        sync_message_mentions(self.message)

        self.assertSetEqual(
            self.get_mentioned_usernames(),
            {"mention_alice"}
        )

        # Edit the message to mention bob instead.

        self.message.content = "Hello @mention_bob"

        self.message.save(update_fields=["content"])

        sync_message_mentions(self.message)

        self.assertSetEqual(
            self.get_mentioned_usernames(),
            {"mention_bob"}
        )

    def test_private_conversation_does_not_create_mentions(self):
        private_conversation = Conversation.objects.create(
            name="Private Mention Test",
            owner=self.sender,
            is_group=False
        )

        private_conversation.participants.add(
            self.sender,
            self.alice
        )

        private_message = Message.objects.create(
            conversation=private_conversation,
            sender=self.sender,
            content="Hello @mention_alice"
        )

        sync_message_mentions(private_message)

        self.assertEqual(
            private_message.mentions.count(),
            0
        )

    def test_removing_all_mentions_clears_previous_records(self):
        self.message.content = "Hello @mention_alice"

        self.message.save(update_fields=["content"])

        sync_message_mentions(self.message)

        self.assertEqual(self.message.mentions.count(), 1)

        self.message.content = "Hello everyone"

        self.message.save(update_fields=["content"])

        sync_message_mentions(self.message)

        self.assertEqual(self.message.mentions.count(), 0)

    def test_username_matching_is_case_insensitive(self):
        self.message.content = (
            "Hello @MENTION_ALICE"
        )

        self.message.save(update_fields=["content"])

        sync_message_mentions(self.message)

        self.assertEqual(
            self.get_mentioned_usernames(),
            {"mention_alice"}
        )