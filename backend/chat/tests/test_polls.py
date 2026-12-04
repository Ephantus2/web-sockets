from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone

from config.settings import SECURE_SSL_REDIRECT
from rest_framework.test import APIClient

from chat.models import (
    Conversation,
    Poll,
    PollOption,
    PollVote
)

User = get_user_model()

@override_settings(SECURE_SSL_REDIRECT=False)
class PollAPITests(TestCase):
    def setUp(self):
        self.alice = User.objects.create_user(
            username="alice",
            password="testpassword123"
        )
        self.bob = User.objects.create_user(
            username="bob",
            password="testpassword123",
        )

        self.charlie = User.objects.create_user(
            username="charlie",
            password="testpassword123"
        )

        self.conversation = Conversation.objects.create(
            name="Poll Testing Conversation",
        )

        self.conversation.participants.add(
            self.alice,
            self.bob
        )

        self.client = APIClient()

        self.poll_url = (
            f"/api/conversations/{self.conversation.id}/polls/"
        )

        self.client.force_authenticate(user=self.alice)

    def create_poll(self):
        poll = Poll.objects.create(
            conversation=self.conversation,
            created_by=self.alice,
            question="Which language do you prefer?",
        )

        option_one = PollOption.objects.create(
            poll=poll,
            text="Python",
        )

        option_two = PollOption.objects.create(
            poll=poll,
            text="Javascript"
        )

        return poll, option_one, option_two

    # Poll creation

    def test_user_can_create_poll(self):
        response = self.client.post(
            self.poll_url,
            {
                "question": "Which language do you prefer?",
                "options": [
                    "Python",
                    "JavaScript",
                    "Java"
                ],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(Poll.objects.count(), 1,)

        poll = Poll.objects.get()

        self.assertEqual(
            poll.created_by,
            self.alice
        )

        self.assertEqual(
            poll.options.count(),
            3
        )

        self.assertEqual(
            response.data["question"],
            "Which language do you prefer?"
        )

    def test_poll_requires_at_least_two_options(self):
        response = self.client.post(
            self.poll_url,
            {
                "question": "Choose a language",
                "options": ["Python"],
            },
            format="json"
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Poll.objects.count(), 0)

    def test_poll_cannot_have_more_than_ten_options(self):
        response = self.client.post(
            self.poll_url,
            {
                "question": "Choose a language",
                "options": [
                    f"Option {number}"
                    for number in range(11)
                ],
            },
            format="json"
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Poll.objects.count(), 0)

    def test_poll_rejects_duplicate_options(self):
        response = self.client.post(
            self.poll_url,
            {
                "question": "Choose a language",
                "options": [
                    "Python",
                    "python",
                ],
            },

            format = "json"
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Poll.objects.count(), 0)

    def test_poll_requires_a_question(self):
        response = self.client.post(
            self.poll_url,
            {
                "question": "",
                "options": [
                    "Python",
                    "Javascript"
                ],

            },
            format="json"
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Poll.objects.count(), 0)

    def test_poll_rejects_past_closing_time(self):
        response = self.client.post(
            self.poll_url,
            {
                "question": "Choose a language",
                "options": [
                    "Python",
                    "Javascript"
                ],
                "closes_at": (
                    timezone.now() - timedelta(minutes=5)
                ).isoformat(),
            },
            format = "json"
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Poll.objects.count(), 0)

    def test_non_participant_cannot_create_poll(self):
        self.client.force_authenticate(
            user=self.charlie
        )

        response = self.client.post(
            {
                "question": "Choose a language",
                "options": [
                    "Python",
                    "JavaScript"
                ],
            },
            format="json"
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(Poll.objects.count(), 0)

    # Poll retrival

    def test_participant_can_list_polls(self):
        poll, option_one, option_two = self.create_poll()

        response = self.client.get(
            self.poll_url,
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)

        self.assertEqual(response.data[0]["id"], poll.id)
        self.assertEqual(len(response.data[0]["options"]), 2)

    def test_non_participant_cannot_list_polls(self):
        self.client.force_authenticate(user=self.charlie)
        response = self.client.get(
            self.poll_url
        )

        self.assertEqual(response.status_code, 404)


    # Voting

    def test_user_can_vote_in_poll(self):
        poll, option_one, option_two = self.create_poll()

        response = self.client.post(
            f"{self.poll_url}{poll.id}/vote/",
            {
                "option_id": option_one.id,
            },

            format="json"
        )

        self.assertEqual(response.status_code, 200)

        self.assertTrue(
            PollVote.objects.filter(
                poll=poll,
                user=self.alice,
                option=option_one
            ).exists()

        )

        self.assertEqual(
            response.data["current_user_vote"],
            option_one.id
        )


    def test_user_can_change_vote(self):
        poll, option_one, option_two = self.create_poll()

        PollVote.objects.create(
            poll=poll,
            option=option_one,
            user=self.alice
        )

        response = self.client.post(
            f"{self.poll_url}{poll.id}/vote/",
            {
                "option_id": option_two.id
            },
            format="json"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(PollVote.objects.filter(
            poll=poll,
            user=self.alice,

        ).count(), 1)

        vote = PollVote.objects.get(
            poll=poll,
            user=self.alice
        )

        self.assertEqual(
            vote.option,
            option_two
        )

    def test_user_cannot_vote_using_another_polls_option(self):
        poll, option_one, option_two = self.create_poll()

        another_poll = Poll.objects.create(
            conversation = self.conversation,
            created_by = self.alice,
            question="Another question?"
        )

        another_option = PollOption.objects.create(
            poll=another_poll,
            text = "Another option"
        )

        response = self.client.post(
            f"{self.poll_url}{poll.id}/vote/",
            {
                "option_id": another_option.id
            },
            format="json"
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(PollVote.objects.filter(poll=poll).count(), 0)

    def test_user_cannot_vote_in_closed_poll(self):
        poll, option_one, option_two = self.create_poll()

        poll.is_closed = True

        poll.save(update_fields=["is_closed"])

        response = self.client.post(
            f"{self.poll_url}{poll.id}/vote/",
            {
                "option_id": option_one.id
            },
            format="json"
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            PollVote.objects.filter(poll=poll).count(), 0
        )

    def test_user_cannot_vote_in_expired_poll(self):
        poll, option_one, option_two = self.create_poll()

        poll.closes_at = (
            timezone.now() - timedelta(minutes=5)
        )

        poll.save(update_fields=["closes_at"])

        response = self.client.post(
            f"{self.poll_url}{poll.id}/vote/",
            {
                "option_id": option_one.id
            },
            format="json"
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(PollVote.objects.filter(poll=poll).count(), 0)

    def test_non_participant_cannot_vote(self):
        poll, option_one, option_two = self.create_poll()

        self.client.force_authenticate(
            user=self.charlie,
        )

        response = self.client.post(
            f"{self.poll_url}{poll.id}/vote/",
            {
                "option_id": option_one.id,
            },
            format="json"
        )

        self.assertEqual(response.status_code, 404)

    # Closing polls

    def test_poll_creator_can_close_poll(self):
        poll, option_one, option_two = self.create_poll()

        response = self.client.post(
            f"{self.poll_url}{poll.id}/close/",
        )

        self.assertEqual(response.status_code, 200)
        poll.refresh_from_db()
        self.assertTrue(poll.is_closed)

    def test_non_creator_cannot_close_poll(self):
        poll, option_one, option_two = self.create_poll()

        self.client.force_authenticate(
            user=self.bob
        )

        response = self.client.post(
            f"{self.poll_url}{poll.id}/close/"
        )

        self.assertEqual(response.status_code, 403)
        poll.refresh_from_db()
        self.assertFalse(poll.is_closed)

    def test_closing_poll_twice_does_not_repeat_broadcast(self):
        poll, option_one, option_two = self.create_poll()

        with patch(
            "chat.views.broadcast_poll_event"
        ) as broadcast:
            with self.captureOnCommitCallbacks(
                execute=True,
            ):
                first_response = self.client.post(
                    f"{self.poll_url}{poll.id}/close/",
                )

            with self.captureOnCommitCallbacks(
                execute=True,
            ):
                second_response = self.client.post(
                    f"{self.poll_url}{poll.id}/close/",
                )

        self.assertEqual(first_response.status_code, 200)
        self.assertEqual(second_response.status_code, 200)
        self.assertEqual(broadcast.call_count, 1)


    # Real time broadcasts

    def test_poll_creation_broadcasts_event(self):
        with patch(
            "chat.views.broadcast_poll_event"
        ) as broadcast:
            with self.captureOnCommitCallbacks(
                execute=True
            ):
                response = self.client.post(
                    self.poll_url,
                    {
                        "question": "Choose a language",
                        "options": [
                            "Python", "Javascript"
                        ],
                    },
                    format="json"
                )

        self.assertEqual(response.status_code, 201)
        broadcast.assert_called_once()
        self.assertEqual(
            broadcast.call_args.args[1],
            "poll_created"
        )

    def test_voting_broadcasts_updated_poll(self):
        poll, option_one, option_two = self.create_poll()

        with patch(
            "chat.views.broadcast_poll_event"
        ) as broadcast:
            with self.captureOnCommitCallbacks(
                execute=True,
            ):
                response = self.client.post(
                    f"{self.poll_url}{poll.id}/vote/",
                    {
                        "option_id": option_one.id
                    },
                    format="json"
                )

        self.assertEqual(response.status_code, 200)
        broadcast.assert_called_once()
        self.assertEqual(
            broadcast.call_args.args[1],
            "poll_updated"
        )

    def test_closing_poll_broadcasts_closed_event(self):
        poll, option_one, option_two = self.create_poll()

        with patch(
            "chat.views.broadcast_poll_event"
        ) as broadcast:
            with self.captureOnCommitCallbacks(
                execute=True
            ):
                response = self.client.post(
                    f"{self.poll_url}{poll.id}/close/",
                )

        self.assertEqual(response.status_code, 200)
        broadcast.assert_called_once()
        self.assertEqual(
            broadcast.call_args.args[1],
            "poll_closed"
        )



