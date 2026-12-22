from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from django.db import models
from rest_framework.permissions import IsAuthenticated, IsAdminUser
from django.shortcuts import get_list_or_404, get_object_or_404
from .models import (Conversation, Message, MessageReaction, 
                     MessageEditHistory, MessageBookmark, MessageAttachment,
                       Poll, PollOption, PollVote, ScheduledMessage,
                       MessageTemplate, MessageReport, ConversationMute,  ConversationArchive, Story, StoryView, StoryReaction,
                       GroupInvitation, calculate_message_expiry)
from .serializers import (
    ConversationSerializer,
    MessageSerializer,
    MessageReactionSerializer,
    MessageEditHistorySerializer,
    MessageBookmarkSerializer,
    MessageAttachmentSerializer,
    PollCreateSerializer,
    PollSerializer,
    PollVoteSerializer,
    ScheduledMessageSerializer,
    ScheduledMessageWriteSerializer,
    MessageTemplateSerializer,
    MessageTranslationSerializer,
    MessageReportCreateSerializer,
    MessageReportSerializer,
    MessageReportReviewSerializer
)

from .pagination import MessageCursorPagination
from .translation import translate_text, TranslationError

from django.contrib.postgres.search import SearchVector, SearchQuery, SearchRank
from rest_framework.exceptions import ValidationError

from django.db.models import (Count, OuterRef, Subquery, IntegerField,
                               Value, Prefetch, Q)
from django.db.models.functions import Coalesce
from channels.layers import get_channel_layer

from notifications.tasks import create_message_notifications

from django.db import transaction

import logging

from django.http import Http404

from notifications.models import NotificationOutbox, Notification, NotificationPreference
from notifications.tasks import dispatch_pending_notification_outbox

from django.utils import timezone
from asgiref.sync import async_to_sync

import mimetypes
from django.http import FileResponse
import zipfile
from io import BytesIO
import os
from django.utils.text import get_valid_filename

from accounts.models import UserBlock

import ipaddress
import socket
import re

import http.client
import ssl

from datetime import timedelta
import cloudinary.uploader

from html.parser import HTMLParser
from urllib.parse import urlparse, urljoin
from urllib.request import Request, build_opener, HTTPRedirectHandler

from rest_framework.throttling import ScopedRateThrottle

from django.contrib.auth import get_user_model

from .mentions import sync_message_mentions

User = get_user_model()


logger = logging.getLogger(__name__)

def users_have_block_between(user_a, user_b):
    """
    Return True if either user has blocked
    the other.
    """

    return UserBlock.objects.filter(
        Q(blocker=user_a, blocked=user_b)
        | Q(blocker=user_b, blocked=user_a)
    ).exists()

def get_group_for_user(conversation_id, user):
    conversation = get_object_or_404(
        Conversation.objects.prefetch_related(
            "participants",
            "admins"
        ),
        id=conversation_id,
        participants=user
    )

    if not conversation.is_group:
        raise ValidationError(
            "Group administration is only available for group conversations."
        )

    return conversation

def get_locked_group_for_user(conversation_id, user):
    """
    Retrieve and lock a group conversation before
    performing membership or administration changes.
    """

    conversation = get_object_or_404(
        Conversation.objects.select_for_update(),
        id=conversation_id
    )

    if not conversation.participants.filter(id=user.id).exists():
        raise Http404("Conversation not found.")

    if not conversation.is_group:
        raise ValidationError(
            "Group administration is only available for group conversations."
        )

    return conversation

def is_group_admin(conversation, user):
    return (
        conversation.owner_id == user.id
        or conversation.admins.filter(id=user.id).exists()
    )

def require_group_admin(conversation, user):
    if not is_group_admin(conversation, user):
        return Response(
            {"error": "You do not have permissions to perform this action."},
            status=status.HTTP_403_FORBIDDEN
        )

    return None

class ConversationListCreateView(APIView):
    permission_classes=[IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "link_preview"

    def get(self, request):
        conversation = (
            Conversation.objects.filter(participants=request.user)
            .exclude(archives__user=request.user)
            .prefetch_related("participants")
            .distinct()
            .order_by("-updated_at")
        )

        serializer = ConversationSerializer(
            conversation,
            many=True
        )
        return Response(serializer.data)

    def post(self, request):
        serializer = ConversationSerializer(
            data=request.data
        )

        if serializer.is_valid():
            # Include the creator when checking conversation participants.

            participant_ids = {
                participant.id
                for participant in serializer.validated_data["participants"]
            }

            participant_ids.add(request.user.id)

            # Apply blocking restrictions to one-to-one conversations.

            if len(participant_ids) == 2:
                other_user_id = next(
                    user_id
                    for user_id in participant_ids
                    if user_id != request.user.id
                )

                if UserBlock.objects.filter(
                    Q(blocker=request.user, blocked_id=other_user_id)
                    | Q(blocker_id=other_user_id, blocked=request.user)
                ).exists():
                    return Response(
                        {
                            "error": "You cannot create a private conversation with this user."
                        },

                        status=status.HTTP_403_FORBIDDEN
                    )

            conversation = serializer.save(
                owner=request.user,
                is_group=len(participant_ids) > 2
            )

            # Ensure the creator is a participant

            conversation.participants.add(request.user)
            return Response(
                ConversationSerializer(conversation).data,
                status=status.HTTP_201_CREATED
            )
        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST
        )

class StartPrivateConversationView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request):
        user_id = request.data.get("user_id")

        # Validate the supplied user ID.

        try:
            user_id = int(user_id)

            if user_id <= 0:
                raise ValueError

        except (TypeError, ValueError):
            return Response(
                {"error": "A valid positive user_id is required."},
                status=status.HTTP_400_BAD_REQUEST
            )

        if user_id == request.user.id:
            return Response(
                {"error": "You cannot start a conversation with yourself."},
                status=status.HTTP_400_BAD_REQUEST
            )

        # lock both user records in a consistent order.
        # This helps prevent simultaneous duplicates.

        locked_users = list(
            User.objects.select_for_update()
            .filter(id__in=[request.user.id, user_id])
            .order_by("id")
        )

        if len(locked_users) != 2:
            return Response(
                {"error": "User not found."},
                status=status.HTTP_404_NOT_FOUND
            )

        other_user = next(
            user for user in locked_users
            if user.id == user_id
        )

        # Respect blocking in either direction.

        if UserBlock.objects.filter(
            Q(blocker=request.user, blocked=other_user)
            | Q(blocker=other_user, blocked=request.user)
        ).exists():
            return Response(
                {
                    "error": (
                        "You cannot start a private conversation "
                        "with this user."
                    )
                },
                status=status.HTTP_403_FORBIDDEN
            )

        # Look for an existing private conversation
        # containing exactly these two participants.

        conversation = (
            Conversation.objects.filter(
                is_group=False,
                participants=request.user
            )
            .filter(
                participants=other_user
            )
            .annotate(
                participant_count=Count("participants", distinct=True)

            )
            .filter(participant_count = 2)
            .first()
        )

        if conversation:
            # Restore the conversation if the requester archived if.

            ConversationArchive.objects.filter(
                user=request.user,
                conversation=conversation
            ).delete()

            return Response(
                {
                    "conversation":
                    ConversationSerializer(
                        conversation
                    ).data,
                    "created": False
                },
                status=status.HTTP_200_OK
            )

        # No existing private conversation: create one.

        conversation = Conversation.objects.create(
            owner=request.user,
            is_group=False
        )

        conversation.participants.add(
            request.user,
            other_user
        )

        return Response(
            {
                "conversation":
                ConversationSerializer(
                    conversation
                ).data,
                "created": True
            },
            status=status.HTTP_201_CREATED
        )
            

class ConversationDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        conversation = get_object_or_404(
            Conversation.objects.prefetch_related("participants"),
            pk=pk,
            participants=request.user
        )

        serializer = ConversationSerializer(conversation)
        return Response(serializer.data)

class GroupAdminView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request, conversation_id):
        conversation = get_locked_group_for_user(
            conversation_id,
            request.user
        )

        if conversation.owner_id != request.user.id:
            return Response(
                {
                    "error": "Only the group owner can promote administarators"
                },
                status = status.HTTP_403_FORBIDDEN
            )

        user_id = request.data.get("user_id")

        if not user_id:
            return Response(
                {"error": "user_id is required."},
                status=status.HTTP_400_BAD_REQUEST
            )

        member = get_object_or_404(
            User,
            id=user_id
        )

        if not conversation.participants.filter(id=member.id).exists():
            return Response(
                {"error": "This user is not a group member."},
                status=status.HTTP_400_BAD_REQUEST
            )

        if member.id == conversation.owner_id:
            return Response(
                {"error": "The owner is already an administrator."},
                status=status.HTTP_400_BAD_REQUEST
            )

        conversation.admins.add(member)

        return Response({
            "message": "Administrator promoted successfully.",
            "admin_ids": list(
                conversation.admins.values_list("id", flat=True)
            )
        })

    @transaction.atomic
    def delete(self, request, conversation_id):
        conversation = get_locked_group_for_user(
            conversation_id,
            request.user
        )

        if conversation.owner_id != request.user.id:
            return Response(
                {
                    "error":
                    "Only the group owner can demote administrators."
                },
                status=status.HTTP_403_FORBIDDEN
            )

        user_id = request.data.get("user_id")

        if not user_id:
            return Response(
                {"error": "user_id is required."},
                status=status.HTTP_400_BAD_REQUEST
            )

        admin = get_object_or_404(
            User,
            id=user_id
        )

        if admin.id == conversation.owner_id:
            return Response(
                {"error": "The group owner cannot be demoted"},
                status= status.HTTP_400_BAD_REQUEST
            )
        
        if not conversation.admins.filter(id=admin.id).exists():
            return Response(
                {"error": "This user is not a group administrator."},
                status=status.HTTP_400_BAD_REQUEST
            )

        conversation.admins.remove(admin)

        return Response({
            "message": "Administrator demoted successfully.",
            "admin_ids": list(
                conversation.admins.values_list("id", flat=True)
            )
        })

class GroupMemberView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request, conversation_id):
        conversation = get_locked_group_for_user(
            conversation_id,
            request.user
        )

        permission_error = require_group_admin(
            conversation,
            request.user
        )

        if permission_error:
            return permission_error

        user_id = request.data.get("user_id")

        if not user_id:
            return Response(
                {
                    "error": "user_id is required."
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        member = get_object_or_404(User, id=user_id)

        if conversation.participants.filter(id=member.id).exists():
            return Response(
                {
                    "error": "User is already a group member."
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        conversation.participants.add(member)

        return Response(
            {
                "message": "Member added successfully.",
                "member_id": member.id
            },
            status=status.HTTP_200_OK
        )

       
    @transaction.atomic
    def delete(self, request, conversation_id):
        conversation = get_locked_group_for_user(
            conversation_id,
            request.user
        )

        permission_error = require_group_admin(
            conversation,
            request.user
        )

        if permission_error:
            return permission_error

        user_id = request.data.get("user_id")

        if not user_id:
            return Response(
                {"error": "user_id is required."},
                status=status.HTTP_400_BAD_REQUEST
            )

        member = get_object_or_404(User, id=user_id)

        if member.id == conversation.owner_id:
            return Response(
                {"error": "The group owner cannot be removed."},
                status=status.HTTP_400_BAD_REQUEST
            )

        if (
            conversation.admins.filter(id=member.id).exists()
            and
            conversation.owner_id != request.user.id
        ):
            return Response({
                "error": "Only the owner can remove another administrator."
            },
            status=status.HTTP_403_FORBIDDEN
            )

        if not conversation.participants.filter(id=member.id).exists():
            return Response(
                {"error": "User is not a group member."},
                status=status.HTTP_404_NOT_FOUND
            )

        conversation.participants.remove(member)
        conversation.admins.remove(member)

        return Response({
            "message": "Member removed successfully.",
            "member_id": member.id
        })

class GroupSettingsView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def patch(self, request, conversation_id):
        conversation = get_locked_group_for_user(
            conversation_id,
            request.user
        )

        permission_error = require_group_admin(
            conversation,
            request.user
        )

        if permission_error:
            return permission_error

        name = request.data.get("name")

        if not isinstance(name, str) or not name.strip():
            return Response(
                {"error": "A valid group name is required."},
                status=status.HTTP_400_BAD_REQUEST
            )

        name = name.strip()

        if len(name) > 255:
            return Response(
                {"error": "Group name cannot exceed 225 characters."},
                status=status.HTTP_400_BAD_REQUEST
            )
        conversation.name = name

        conversation.save(update_fields=["name", "updated_at"])

        return Response(
            ConversationSerializer(conversation).data,
            status=status.HTTP_200_OK
        )



class GroupLeaveView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request, conversation_id):
        conversation = get_locked_group_for_user(
            conversation_id,
            request.user
        )

        if conversation.owner_id == request.user.id:
            return Response(
                {
                    "error": "Transfer ownership before leaving the group."
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        conversation.participants.remove(request.user)

        conversation.admins.remove(request.user)

        return Response({
            "message": "You have left the group.",
            "conversation_id": conversation.id
        })

class GroupTransferOwnershipView(APIView):
    permission_classes = [IsAuthenticated]

    def post (self, request, conversation_id):
        with transaction.atomic():
            # Lock the conversation row before checking ownership.

            conversation = get_object_or_404(
                Conversation.objects.select_for_update(),
                id=conversation_id
            )

            # Only group members can access this operation.

            if not conversation.participants.filter(
                id=request.user.id
            ).exists():
                return Response(
                    {"error": "Conversation not found."},
                    status=status.HTTP_404_NOT_FOUND
                )

            if not conversation.is_group:
                raise ValidationError(
                    "Group administration is only available for group conversations."
                )

            # Check ownership after acquiring the lock

            if conversation.owner_id != request.user.id:
                return Response(
                    {"error": "Only the owner can transfer ownership."},
                    status=status.HTTP_403_FORBIDDEN
                )

            user_id = request.data.get("user_id")

            if not user_id:
                return Response(
                    {"error": "user_id is required"},
                    status=status.HTTP_400_BAD_REQUEST
                )

            new_owner = get_object_or_404(User, id=user_id)

            if new_owner.id == request.user.id:
                return Response(
                    {"error": "You are already the group owner."},
                    status=status.HTTP_400_BAD_REQUEST
                )

            if not conversation.participants.filter(
                id=new_owner.id
            ).exists():
                return Response(
                    {"error": "The new owner must be a group member."},
                    status=status.HTTP_400_BAD_REQUEST
                )

            old_owner = request.user

            conversation.owner = new_owner
            conversation.save(update_fields=["owner", "updated_at"])

            # Previous owner retains administration priviledges.

            conversation.admins.add(old_owner)

            # Ownership itself grants administration priviledges

            conversation.admins.remove(new_owner)

            return Response({
                "message": "Group ownership transferred successfully.",
                "owner": conversation.owner_id
            })

class GroupInvitationListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, conversation_id):
        conversation = get_group_for_user(
            conversation_id,
            request.user
        )

        permission_error = require_group_admin(
            conversation,
            request.user
        )

        if permission_error:
            return permission_error

        invitations = conversation.invitations.all()

        data = [
            {
                "id": invitation.id,
                "token": invitation.token,
                "created_by": invitation.created_by_id,
                "created_at": invitation.created_at,
                "expires_at": invitation.expires_at,
                "max_uses": invitation.max_uses,
                "uses": invitation.uses,
                "is_valid": invitation.is_valid,
                "revoked_at": invitation.revoked_at,
            }
            for invitation in invitations
        ]

        return Response(data)

    @transaction.atomic
    def post(self, request, conversation_id):
        conversation = get_locked_group_for_user(
            conversation_id,
            request.user
        )

        permission_error = require_group_admin(
            conversation,
            request.user
        )

        if permission_error:
            return permission_error

        max_uses = request.data.get("max_uses")
        expires_in_hours = request.data.get("expires_in_hours")

        if max_uses is not None:
            try:
                max_uses = int(max_uses)

                if max_uses <= 0:
                    raise ValueError
            except (TypeError, ValueError):
                return Response(
                    {"error": "max_uses must be a positive integer."},
                    status=status.HTTP_400_BAD_REQUEST
                )

        expires_at = None

        if expires_in_hours is not None:
            try:
                expires_in_hours = int(expires_in_hours)

                if expires_in_hours <= 0:
                    raise ValueError

                expires_at = timezone.now() + timedelta(hours=expires_in_hours)

            except (TypeError, ValueError):
                return Response(
                    {
                        "error": (
                            "expires_in_hours must be a positive integer."
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )

        invitation = GroupInvitation.objects.create(
            conversation=conversation,
            created_by=request.user,
            max_uses=max_uses,
            expires_at=expires_at
        )

        return Response(
            {
                "message": "Invitation created successfully.",
                "id": invitation.id,
                "token": invitation.token,
                "expires_at": invitation.expires_at,
                "max_uses": invitation.max_uses,
                "uses": invitation.uses
            },
            status=status.HTTP_201_CREATED
        )

class GroupInvitationDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def delete(self, request, conversation_id, invitation_id):
        conversation = get_locked_group_for_user(
            conversation_id,
            request.user
        )

        permission_error = require_group_admin(
            conversation,
            request.user
        )

        if permission_error:
            return permission_error

        invitation = get_object_or_404(
            GroupInvitation.objects.select_for_update(),
            id=invitation_id,
            conversation=conversation
        )

        if invitation.revoked_at:
            return Response(
                {"error": "Invitation has already been revoked."},
                status=status.HTTP_400_BAD_REQUEST
            )

        invitation.revoked_at = timezone.now()

        invitation.save(update_fields=["revoked_at"])

        return Response({
            "message": "Invitation revoked successfully."
        })


class GroupInvitationAcceptView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request, token):
        invitation_info = get_object_or_404(
            GroupInvitation.objects.only(
                "id",
                "conversation_id"
            ),
            token=token
        )

        conversation = get_object_or_404(
            Conversation.objects.select_for_update(),
            id=invitation_info.conversation_id
        )

        invitation = get_object_or_404(
            GroupInvitation.objects.select_for_update(),
            id=invitation_info.id
        )

        if not conversation.is_group:
            return Response(
                {"error": "This invitation is not for a group."},
                status=status.HTTP_400_BAD_REQUEST
            )

        if not invitation.is_valid:
            return Response(
                {"error": "This invitation is expired, revoked, or exhausted."},
                status=status.HTTP_400_BAD_REQUEST
            )

        if conversation.participants.filter(
            id=request.user.id
        ).exists():
            return Response(
                {"error": "You are already a group member."},
                status=status.HTTP_400_BAD_REQUEST
            )

        conversation.participants.add(request.user)

        invitation.uses += 1

        invitation.save(update_fields=["uses"])

        return Response({
            "message": "You joined the group successfully.",
            "conversation_id": conversation.id,
            "conversation_name": conversation.name
        },
        status=status.HTTP_200_OK
        )

class ConversationMuteView(APIView):
    permission_classes = [IsAuthenticated]

    def get_conversation(self, request, conversation_id):
        return get_object_or_404(
            Conversation,
            id=conversation_id,
            participants=request.user
        )

    def get(self, request, conversation_id):
        conversation = self.get_conversation(
            request,
            conversation_id
        )

        is_muted = ConversationMute.objects.filter(
            user=request.user,
            conversation=conversation
        ).exists()

        return Response({
            "conversation_id": conversation.id,
            "is_muted": is_muted
        })

    def post(self, request, conversation_id):
        conversation = self.get_conversation(
            request, conversation_id
        )

        mute, created = ConversationMute.objects.get_or_create(
            user=request.user,
            conversation=conversation
        )

        return Response({
            "message": (
                "Conversation muted successfully."
                if created else "Conversation is already muted."
            ),

            "conversation_id": conversation.id,

            "is_muted": True
        }, status=status.HTTP_200_OK)

    def delete(self, request, conversation_id):
        conversation = self.get_conversation(
            request,
            conversation_id
        )

        ConversationMute.objects.filter(
            user=request.user,
            conversation=conversation
        ).delete()

        return Response({
            "message": "Conversation unmuted successfully.",
            "conversation_id": conversation.id,
            "is_muted": False
        }, status=status.HTTP_200_OK)

class DisappearingMessageSettingsView(APIView):
    permission_classes = [IsAuthenticated]

    ALLOWED_EXPIRY_OPTIONS = {
        "24_hours",
        "7_days",
        "90_days"
    }

    def get_conversation(self, request, conversation_id):
        return get_object_or_404(
            Conversation,
            id=conversation_id,
            participants=request.user
        )

    def get_settings_data(self, conversation):
        return {
            "conversation_id": conversation.id,
            "disappearing_messages": conversation.disappearing_messages,
            "message_expiry": conversation.message_expiry
        }

    def get(self, request, conversation_id):
        conversation = self.get_conversation(
            request,
            conversation_id
        )

        return Response(
            self.get_settings_data(conversation),
            status=status.HTTP_200_OK
        )

    @transaction.atomic
    def patch(self, request, conversation_id):

        if not request.data:
            return Response(
                {"error": "Provide at least one setting to update."},
                status=status.HTTP_400_BAD_REQUEST
            )

        conversation = get_object_or_404(
            Conversation.objects.select_for_update(),
            id=conversation_id,
            participants=request.user
        )

        # Only group administrators and owners can update settings.

        if conversation.is_group:
            is_admin = (
                conversation.owner_id == request.user.id
                or conversation.admins.filter(
                    id=request.user.id
                ).exists()
            )

            if not is_admin:
                return Response(
                    {
                        "error": (
                            "Only group administrators can "
                            "change disappearing-message settings."
                        )
                    },
                    status=status.HTTP_403_FORBIDDEN
                )

        # Start with the existing settings.
        # This allows partial updates.

        enabled = conversation.disappearing_messages
        expiry = conversation.message_expiry

        # Validate disappearing_messages if provided.

        if "disappearing_messages" in request.data:

            enabled = request.data["disappearing_messages"]

            if not isinstance(enabled, bool):
                return Response(
                    {
                        "error": (
                            "disappearing_messages must be "
                            "a boolean."
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )

        # Validate message_expiry if provided.

        if "message_expiry" in request.data:

            expiry = request.data["message_expiry"]

            if (
                not isinstance(expiry, str)
                or expiry not in self.ALLOWED_EXPIRY_OPTIONS
            ):
                return Response(
                    {
                        "error": (
                            "Invalid message expiry. Choose "
                            "24_hours, 7_days, or 90_days."
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )

        # Apply the validated settings.

        conversation.disappearing_messages = enabled
        conversation.message_expiry = expiry

        conversation.save(
            update_fields=[
                "disappearing_messages",
                "message_expiry",
                "updated_at"
            ]
        )

        return Response(
            {
                "message": "Disappearing-message settings updated.",
                **self.get_settings_data(conversation)
            },
            status=status.HTTP_200_OK
        )

class ConversationArchiveView(APIView):
    permission_classes = [IsAuthenticated]

    def get_conversation(self, request, conversation_id):
        return get_object_or_404(
            Conversation,
            id=conversation_id,
            participants=request.user
        )

    def post(self, request, conversation_id):
        conversation = self.get_conversation(
            request,
            conversation_id
        )

        archive, created = ConversationArchive.objects.get_or_create(
            user=request.user,
            conversation=conversation
        )

        return Response(
            {
                "message": (
                    "Conversation archived successfully."
                    if created
                    else "Conversation is already archived."
                ),

                "conversation_id": conversation.id,
                "is_archived": True
            },
            status = status.HTTP_200_OK
        )

    def delete(self, request, conversation_id):
        conversation = self.get_conversation(
            request,
            conversation_id
        )

        ConversationArchive.objects.filter(
            user=request.user,
            conversation=conversation
        ).delete()

        return Response(
            {
                "message": "Conversation restored successfully.",
                "conversation_id": conversation.id,
                "is_archived": False
            },
            status=status.HTTP_200_OK
        )

class ArchivedConversationListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        archives = (
            ConversationArchive.objects.filter(
                user=request.user
            )
            .select_related("conversation")
            .prefetch_related("conversation__participants")
        )

        conversations = [
            archive.conversation
            for archive in archives
        ]

        serializer = ConversationSerializer(
            conversations,
            many=True
        )

        return Response(serializer.data)
class MessageListCreateView(APIView):
    permission_classes=[IsAuthenticated]

    def get(self, request, conversation_id):
        #check wheather the user belongs to this conversation

        conversation = get_object_or_404(
            Conversation,
            id=conversation_id,
            participants=request.user
        )

        # Retrieve messages efficiently

        messages = Message.objects.filter(
            conversation=conversation
        ).exclude(deleted_for=request.user).select_related("sender",
                         "forwarded_from__sender",
                         "forwarded_by",
                         "reply_to__sender"
                         ).prefetch_related(
            "read_receipts__user",
            "reactions__user"
        ).order_by("-id")

        #create paginator
        paginator = MessageCursorPagination()

        #Retrieve only requested page

        page = paginator.paginate_queryset(
            messages,
            request,
            view=self
        )

        #serialize message

        serializer = MessageSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)

    def post(self, request, conversation_id):

        conversation = get_object_or_404(
            Conversation,
            pk=conversation_id,
            participants=request.user
        )

        # Check blocking restrictions in one to one conversations

        other_participants = list(
            conversation.participants.exclude(
                id=request.user.id
            ).values_list("id", flat=True)
        )

        if len(other_participants) == 1:
            if users_have_block_between(
                request.user,
                User.objects.get(id=other_participants[0])
            ):
                return Response(
                    {
                        "error": "Messaging is unavailable because of a blocking restriction."
                    },
                    status=status.HTTP_403_FORBIDDEN
                )
        # Identify tge message being replied to, if provided.

        reply_to_id = request.data.get("reply_to")
        reply_to_message = None

        if reply_to_id not in (None, ""):
            try:
                reply_to_id = int(reply_to_id)
            except (TypeError, ValueError):
                return Response(
                    {"error": "Invalid reply_to_message ID."},
                    status=status.HTTP_400_BAD_REQUEST
                )

            # The original message must belong to this conversation.

            reply_to_message = get_object_or_404(
                Message,
                id=reply_to_id,
                conversation=conversation
            )

            # |Do not allow replies to deleted messages.

            if reply_to_message.is_deleted:
                return Response(
                    {"error": "Cannot reply to a deleted message."},
                    status=status.HTTP_400_BAD_REQUEST
                )
        uploaded_files = request.FILES.getlist("files")

        if len(uploaded_files) > 5:
            return Response(
                {"error": "You can upload a maximum of 5 files at once"},
                status=status.HTTP_400_BAD_REQUEST
            )

        validated_files = []

        for uploaded_file in uploaded_files:
            if uploaded_file.size > 10 * 1024 * 1024:
                return Response(
                    {"error": f"{uploaded_file.name} exceeds the 10 MB limit."},
                    status=status.HTTP_400_BAD_REQUEST
                )

            normalized_content_type = (
                uploaded_file.content_type
                .split(";", 1)[0]
                .strip()
                .lower()
            )

            if normalized_content_type not in MessageAttachmentUploadView.ALLOWED_TYPES:
                return Response(
                    {"error": f"{uploaded_file.name} has an unsupported file type."},
                    status=status.HTTP_400_BAD_REQUEST
                )

            if not validate_attachment_content(uploaded_file):
                return Response(
                    {
                        "error": f"{uploaded_file.name} does not match its file type."
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )

            validated_files.append(
                (uploaded_file, normalized_content_type)
            )

        serializer = MessageSerializer(
            data=request.data,
            context={"request": request}
        )

        if serializer.is_valid():

            story = serializer.validated_data.get("story_reply_to")

            if story:
                participant_ids = set(
                    conversation.participants.values_list(
                        "id",
                        flat=True
                    )
                )

                # Story replies must be private conversations
                # between the sender and the story owner

                if (
                    len(participant_ids) != 2 or
                    story.user_id not in participant_ids
                ):
                    return Response(
                        {
                            "error": (
                                "You can only reply to a story "
                                "in a private conversation with its owner."
                            )
                        },
                        status=status.HTTP_400_BAD_REQUEST
                    )

            # 1. Save message and outbox event atomically
            with transaction.atomic():

                message = serializer.save(
                    conversation=conversation,
                    sender=request.user,
                    reply_to=reply_to_message,
                    expires_at=calculate_message_expiry(conversation)
                )

                # Save uploaded attachments with the message.

                for uploaded_file, normalized_content_type in validated_files:
                    safe_filename = sanitize_attachment_filename(
                        uploaded_file.name
                    )

                    MessageAttachment.objects.create(
                        message=message,
                        file=uploaded_file,
                        original_filename=safe_filename,
                        content_type=normalized_content_type,
                        file_size=uploaded_file.size
                    )

                mentions = sync_message_mentions(message)

                conversation.save(update_fields=["updated_at"])

                # 2. Identify recipients
                recipient_ids = list(
                    conversation.participants
                    .exclude(id=request.user.id)
                    .values_list("id", flat=True)
                )

                # 3. Create persistent notification event
                if recipient_ids:

                    outbox = NotificationOutbox.objects.create(
                        message=message,
                        recipient_ids=recipient_ids
                    )

                    logger.info(
                        "Created outbox event %s for message %s",
                        outbox.id,
                        message.id
                    )

                # 4. Serialize message before leaving transaction
                message_data = MessageSerializer(message).data

                # 5. Schedule real-time operations after commit
                def after_commit():

                    channel_layer = get_channel_layer()

                    if channel_layer is None:
                        logger.error(
                            "Channel layer unavailable. "
                            "Could not broadcast message %s",
                            message.id
                        )

                    else:

                        # Broadcast message to conversation participants
                        try:
                            async_to_sync(channel_layer.group_send)(
                                f"chat_{conversation_id}",
                                {
                                    "type": "chat_message",
                                    "message": message_data
                                }
                            )
    
                        except Exception as error:
                            logger.exception(
                                "Failed to broadcast message %s",
                                message.id,
                                conversation_id
                            )

                    # Trigger outbox dispatcher
                    if recipient_ids:
                        try:
                            dispatch_pending_notification_outbox.delay()

                            logger.info(
                                "Notification outbox dispatcher triggered "
                                "after message %s was committed",
                                message.id
                            )

                        except Exception as error:
                            logger.exception(
                                "Failed to trigger notification outbox dispatcher "
                                "for message %s",
                                message.id
                            )

                transaction.on_commit(after_commit)

            return Response(
                message_data,
                status=status.HTTP_201_CREATED
            )

        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST
        )
class MessageSearchView(APIView):
    permission_classes = [IsAuthenticated]
    pagination_class = MessageCursorPagination

    def get(self, request, conversation_id):
        conversation = get_object_or_404(
            Conversation,
            id=conversation_id,
            participants=request.user
        )

        search_text = request.query_params.get("q", "").strip()

        if not search_text:
            raise ValidationError({
                "error": "Search query is required"
            })

        if len(search_text) > 200:
            raise ValidationError({
                "error": "Search query cannot exceed 200 characters"
            })

        search_vector = SearchVector(
            "content",
            config="english"
        )

        search_query = SearchQuery(
            search_text,
            config="english"
        )

        messages = Message.objects.filter(
            conversation=conversation,
            is_deleted=False
        ).exclude(
            deleted_for=request.user
        )

        # Apply full-text search
        messages = messages.annotate(
            search=search_vector,
            rank=SearchRank(search_vector, search_query)
        ).filter(
            search=search_query
        )

        # Optional sender filter
        sender_id = request.query_params.get("sender")

        if sender_id:
            try:
                sender_id = int(sender_id)
            except (TypeError, ValueError):
                raise ValidationError({
                    "sender": "Sender ID must be an integer."
                })

            if sender_id <= 0:
                raise ValidationError({
                    "sender": "Sender ID must be positive."
                })

            messages = messages.filter(
                sender_id=sender_id
            )

        # Optional date filters
        date_from = request.query_params.get("date_from")
        date_to = request.query_params.get("date_to")

        if date_from:
            messages = messages.filter(
                created_at__date__gte=date_from
            )

        if date_to:
            messages = messages.filter(
                created_at__date__lte=date_to
            )

        # Optimize database queries
        messages = messages.select_related(
            "sender",
            "forwarded_from__sender",
            "reply_to__sender"
        ).prefetch_related(
            "read_receipts__user",
            "reactions__user"
        ).order_by(
            "-id"
        )

        # Serialize results
        paginator = self.pagination_class()

        paginated_messages = paginator.paginate_queryset(
            messages,
            request,
            view=self
        )

        serializer = MessageSerializer(
            paginated_messages,
            many=True
        )

        return paginator.get_paginated_response(
            serializer.data
        )

class MessageByIdView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, conversation_id, message_id):
        conversation = get_object_or_404(
            Conversation,
            id=conversation_id,
            participants=request.user
        )

        message = get_object_or_404(
            Message.objects.select_related(
                "sender",
                "forwarded_from__sender",
                "forwarded_by",
                "reply_to__sender"
            ).prefetch_related(
                "read_receipts__user",
                "reactions__user"
            ),
            id=message_id,
            conversation=conversation,
            is_deleted=False
        )

        if message.deleted_for.filter(id=request.user.id).exists():
            return Response(
                {"detail": "Message not found."},
                status=status.HTTP_404_NOT_FOUND
            )

        serializer = MessageSerializer(message)

        return Response(serializer.data)

class UnreadCountView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        unread_messages = (
            Message.objects.filter(conversation_id=OuterRef("pk"))
            .exclude(sender=request.user)
            .exclude(read_receipts__user=request.user)
            .order_by()
            .values("conversation_id")
            .annotate(total=Count("id", distinct=True))
            .values("total")
        )

        conversations = (
            Conversation.objects.filter(participants=request.user)
            .annotate(
                unread_count=Coalesce(
                    Subquery(
                        unread_messages,
                        output_field=IntegerField()
                    ),
                    Value(0)
                )
            )
            .values("id", "name", "unread_count")
        )
        return Response(list(conversations))

class MessageUpdateDeleteView(APIView):
    permission_classes = [IsAuthenticated]

    def get_message(self, request, conversation_id, message_id):
        # Confirm that the user belongs to this conversation.

        conversation = get_object_or_404(
            Conversation,
            id=conversation_id,
            participants=request.user
        )

        # Retrieve the message from chat conversation

        message = get_object_or_404(
            Message,
            id=message_id,
            conversation=conversation
        )

        # only the original sender can modify the message.

        if message.sender_id != request.user.id:
            return None, Response({
                "error": "You can only modify your own messages."
            }, status=status.HTTP_403_FORBIDDEN)
        return message, None

    def patch(self, request, conversation_id, message_id):
        message, error = self.get_message(
            request,
            conversation_id,
            message_id
        )

        if error:
            return error

        if message.is_deleted:
            return Response({
                "error": "Deleted messages cannot be edited."
            }, status=status.HTTP_400_BAD_REQUEST)

        content = request.data.get("content")

        if not isinstance(content, str) or not content.strip():
            return Response({
                "error": "Message content cannot be empty."
            }, status=status.HTTP_400_BAD_REQUEST)

        content = content.strip()

        if content == message.content:
            return Response(
                MessageSerializer(message).data,
                status=status.HTTP_200_OK
            )

        serializer = MessageSerializer(
            message,
            data={"content": content.strip()},
            partial=True
        )

        if serializer.is_valid():
            with transaction.atomic():
                MessageEditHistory.objects.create(
                    message=message,
                    previous_content=message.content,
                    edited_by = request.user
                )

                message = serializer.save(
                    is_edited=True,
                    edited_at=timezone.now()
                )

                sync_message_mentions(message)

            message_data = MessageSerializer(message).data

            # Broadcast the edit after the database transaction commits

            def broadcast_edit():
                channel_layer = get_channel_layer()

                if channel_layer is not None:
                    async_to_sync(channel_layer.group_send)(
                        f"chat_{conversation_id}",
                        {
                            "type": "message_edited",
                            "message": message_data
                        }
                    )
            transaction.on_commit(broadcast_edit)

            return Response(
                message_data,
                status=status.HTTP_200_OK
            )
        
        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST
        )

    def delete(self, request, conversation_id, message_id):
        #1 Confirm that the user belongs to the conversation.

        conversation = get_object_or_404(
            Conversation,
            id=conversation_id,
            participants=request.user
        )

        # 2. Retrieve the message.

        message = get_object_or_404(
            Message,
            id=message_id,
            conversation=conversation
        )

        # 3. Determine the requested deletion type

        delete_for = request.data.get("delete_for", "everyone")

        if delete_for not in ["me", "everyone"]:
            return Response(
                {
                    "error": "Invalid deletion type. Use 'me' or 'everyone'."
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        # 4. Delete for the requesting user only.

        if delete_for == "me":
            if message.deleted_for.filter(id=request.user.id).exists():
                return Response(
                    {
                        "error": "Message is already deleted for you."
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )
            message.deleted_for.add(request.user)

            return Response({
                "message": "Message deleted for you.",
                "message_id": message.id,
                "deleted_for": "me"
            },
            status=status.HTTP_200_OK
            )

        # 5. Delete for everyone.
        # Only the original sender can perform this operation

        if message.sender_id != request.user.id:
            return Response(
                {
                    "error": "Only the sender can delete a message for everyone"
                }, status=status.HTTP_403_FORBIDDEN
            )

        if message.is_deleted:
            return Response(
                {"error": "message has already been deleted."},
                status=status.HTTP_400_BAD_REQUEST
            )

        with transaction.atomic():
            message.is_deleted = True
            message.deleted_at = timezone.now()

            message.save(
                update_fields=["is_deleted", "deleted_at"]
            )

            message_data = MessageSerializer(message).data

        # Broadcast the deletion after the database transaction commits

            def broadcast_delete():
                channel_layer = get_channel_layer()

                if channel_layer is not None:
                    async_to_sync(channel_layer.group_send)(
                        f"chat_{conversation_id}",
                        {
                            "type": "message_deleted",
                            "message_id": message.id,
                            "conversation_id": conversation_id,
                            "deleted_for": "everyone"
                        }
                    )

        transaction.on_commit(broadcast_delete)

        return Response(
            message_data,
            status=status.HTTP_200_OK
        )

class MessageEditHistoryView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, conversation_id, message_id):
        # confirm that the user belongs to this conversation.

        conversation = get_object_or_404(
            Conversation,
            id=conversation_id,
            participants=request.user
        )

        # Find the message within this conversation.

        message = get_object_or_404(
            Message,
            id=message_id,
            conversation=conversation
        )

        # Retrieve previous versions, newest first

        history = MessageEditHistory.objects.filter(
            message=message
        ).select_related(
            "edited_by"
        ).order_by("-edited_at")

        serializer = MessageEditHistorySerializer(
            history,
            many=True
        )

        return Response(serializer.data, status=status.HTTP_200_OK)

class MessageReactionView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, conversation_id, message_id):
        # 1. verify conversation membership

        conversation = get_object_or_404(
            Conversation,
            id=conversation_id,
            participants=request.user
        )

        # 2. Retrieve the message
        message = get_object_or_404(
            Message,
            id=message_id,
            conversation=conversation
        )

        # 3. Prevent reactions to deleted messages

        if message.is_deleted:
            return Response(
                {
                    "error": "Cannot react to a deleted message."
                },

                status=status.HTTP_400_BAD_REQUEST
            )

        # validate the emoji

        emoji = request.data.get("emoji")

        if not isinstance(emoji, str) or not emoji.strip():
            return Response(
                {
                    "error": "A valid emoji is required."
                },
                status=status.HTTP_400_BAD_REQUEST
            )
        emoji = emoji.strip()

        if len(emoji) > 32:
            return Response(
                {"error": "Emoji cannot exceed 32 characters."},
                status=status.HTTP_400_BAD_REQUEST
            )

        # 5. Toogle the reaction

        reaction, created = MessageReaction.objects.get_or_create(
            message=message,
            user=request.user,
            emoji=emoji
        )

        if not created:
            reaction.delete()

        #6. Retrieve updated reactions

        reactions = (
            MessageReaction.objects
            .filter(message=message)
            .select_related("user")
            .order_by("created_at")
        )

        reaction_data = MessageReactionSerializer(
            reactions,
            many=True
        ).data

        # 7. Broadcast updated reactions after databese commit

        def broadcast_reaction():
            channel_layer = get_channel_layer()

            if channel_layer is None:
                logger.error(
                    "Channel layer unavailable. "
                    "Could not broadcast reactions for message %s",
                    message.id
                )
                return

            try:
                async_to_sync(channel_layer.group_send)(
                    f"chat_{conversation_id}",
                    {
                        "type": "reaction_updated",
                        "message_id": message.id,
                        "conversation_id": conversation_id,
                        "reactions": reaction_data
                    }
                )

            except Exception:
                logger.exception(
                    "Failed to broadcast reactions for message %s",
                    message.id
                )
        transaction.on_commit(broadcast_reaction)

        return Response(
            {
                "message_id": message.id,
                "conversation_id": conversation.id,
                "action": "added" if created else "removed",
                "reactions": reaction_data
            },
            status=status.HTTP_200_OK
        )

class MessagePinView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request, conversation_id, message_id):
        # 1. Verify conversation membership.

        conversation = get_object_or_404(
            Conversation.objects.select_for_update(),
            id=conversation_id,
            participants=request.user
        )

        # 2. Retrieve the message

        message = get_object_or_404(
            Message,
            id=message_id,
            conversation=conversation
        )

        # 3. Prevent pinning deleted messages

        if message.is_deleted:
            return Response(
                {
                    "error": "Cannot pin a deleted message."
                }, status=status.HTTP_400_BAD_REQUEST
            )

        # 4. Toggle pinning

        if message.is_pinned:
            message.is_pinned = False
            message.pinned_at = None
            message.pinned_by = None
            action = "unpinned"

        else:
            # Unpin the previously pinned message.

            Message.objects.filter(
                conversation=conversation,
                is_pinned=True
            ).update(
                is_pinned=False,
                pinned_at=None,
                pinned_by=None
            )

            # pin the selected message

            message.is_pinned = True
            message.pinned_at = timezone.now()
            message.pinned_by = request.user
            action="pinned"

        message.save(
            update_fields=[
                "is_pinned",
                "pinned_at",
                "pinned_by"
            ]
        )

        # Broadcast the updated pinned message state.

        def broadcast_pin_update():
            channel_layer = get_channel_layer()

            if channel_layer is None:
                logger.error(
                    "Channel layer unavailable. "
                    "Could not broadcast pin update for message %s",
                    message.id
                )
                return
            try:
                async_to_sync(channel_layer.group_send)(
                    f"chat_{conversation_id}",
                    {
                        "type": "pin_updated",
                        "conversation_id": conversation.id,
                        "message_id": (
                            message.id if message.is_pinned else None
                        ),
                        "is_pinned": message.is_pinned,
                        "pinned_at": (
                            message.pinned_at.isoformat()
                            if message.pinned_at else None
                        ),
                        "pinned_by": (
                            str(message.pinned_by)
                            if message.pinned_by else None
                        )
                    }
                )

            except Exception:
                logger.exception(
                    "Failed to broadcast pin update for message %s",
                    message.id
                )
                
        transaction.on_commit(broadcast_pin_update)

        return Response(
            {
                "message_id": message.id,
                "conversation_id": conversation.id,
                "action": action,
                "is_pinned": message.is_pinned,
                "pinned_at": message.pinned_at,
                "pinned_by": (
                    str(message.pinned_by)
                    if message.pinned_by else None
                )
            },
            status=status.HTTP_200_OK
        )

class MessageForwadedView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request, conversation_id, message_id):

        # 1. Verify membership in the source conversation

        source_conversation = get_object_or_404(
            Conversation,
            id=conversation_id,
            participants=request.user
        )

        # 2. Retrieve the original message

        original_message = get_object_or_404(
            Message,
            id=message_id,
            conversation=source_conversation
        )

        # 3. Prevent forwarding deleted messages

        if original_message.is_deleted:
            return Response(
                {"error": "Deleted messages cannot be forwarded."},
                status=status.HTTP_400_BAD_REQUEST
            )

        # 4. Validate destination conversation IDs

        destination_ids = request.data.get(
            "destination_conversation_ids"
        )

        if not isinstance(destination_ids, list) or not destination_ids:
            return Response(
                {"error": "Provide at least one destination conversation ID."},
                status=status.HTTP_400_BAD_REQUEST
            )

        if not all(
            isinstance(pk, int) and not isinstance(pk, bool)
            for pk in destination_ids
        ):
            return Response(
                {"error": "All destination IDs must be integers."},
                status=status.HTTP_400_BAD_REQUEST
            )

        if len(destination_ids) != len(set(destination_ids)):
            return Response(
                {"error": "Duplicate destination IDs are not allowed."},
                status=status.HTTP_400_BAD_REQUEST
            )

        # 5. Retrieve conversations the user belongs to

        destinations = list(
            Conversation.objects.filter(
                id__in=destination_ids,
                participants=request.user
            )
        )

        if len(destinations) != len(destination_ids):
            return Response(
                {"error": "One or more destination conversations were not found."},
                status=status.HTTP_404_NOT_FOUND
            )

        # 6. Create forwarded messages

        forwarded_messages = []

        for destination in destinations:

            forwarded_message = Message.objects.create(
                conversation=destination,
                sender=request.user,
                content=original_message.content,
                forwarded_from=original_message,
                forwarded_by=request.user,
                expires_at=calculate_message_expiry(destination)
            )

            destination.save(update_fields=["updated_at"])

            forwarded_messages.append(forwarded_message)

        # 7. Serialize all forwarded messages

        message_data = MessageSerializer(
            forwarded_messages,
            many=True
        ).data

        # 8. Broadcast after transaction commits

        def broadcast_forwarded_messages():

            channel_layer = get_channel_layer()

            if channel_layer is None:
                logger.error(
                    "Channel layer unavailable. "
                    "Could not broadcast forwarded messages."
                )
                return

            for forwarded_message, serialized_message in zip(
                forwarded_messages,
                message_data
            ):
                try:
                    async_to_sync(channel_layer.group_send)(
                        f"chat_{forwarded_message.conversation_id}",
                        {
                            "type": "chat_message",
                            "message": serialized_message
                        }
                    )

                except Exception:
                    logger.exception(
                        "Failed to broadcast forwarded message %s",
                        forwarded_message.id
                    )

        transaction.on_commit(broadcast_forwarded_messages)

        # 9. Return the forwarded messages

        return Response(
            {
                "forwarded_count": len(forwarded_messages),
                "messages": message_data
            },
            status=status.HTTP_201_CREATED
        )

class MessageBookmarkView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, message_id):
        message = get_object_or_404(
            Message,
            id=message_id,
            conversation__participants=request.user
        )

        bookmark, created = MessageBookmark.objects.get_or_create(
            user=request.user,
            message=message
        )

        serializer = MessageBookmarkSerializer(bookmark)

        return Response(
            serializer.data,
            status=status.HTTP_201_CREATED
            if created else status.HTTP_200_OK
        )

    def delete(self, request, message_id):
        message = get_object_or_404(
            Message,
            id=message_id,
            conversation__participants = request.user
        )

        bookmark = get_object_or_404(
            MessageBookmark,
            user=request.user,
            message=message
        )

        bookmark.delete()

        return Response(
            {"detail": "Bookmark removed successfully."},
            status=status.HTTP_200_OK
        )
    

class BookmarkedMessagesView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        bookmarks = MessageBookmark.objects.filter(
            user=request.user
        ).select_related(
            "message",
            "message__sender",
            "message__conversation"
        ).order_by("-created_at")

        messages = [bookmark.message for bookmark in bookmarks]

        serializer = MessageSerializer(
            messages,
            many=True,
            context={"request": request}
        )

        return Response(serializer.data, status=status.HTTP_200_OK)

def validate_attachment_content(uploaded_file):
    content_type = (
        uploaded_file.content_type
        .split(";", 1)[0]
        .strip()
        .lower()
    )
    
    file_header = uploaded_file.read(16)
    uploaded_file.seek(0)

    if uploaded_file.content_type == "image/jpeg":
        return file_header.startswith(b"\xff\xd8\xff")

    if uploaded_file.content_type == "image/png":
        return file_header.startswith(b"\x89PNG\r\n\x1a\n")

    if uploaded_file.content_type == "image/webp":
        return (
            file_header.startswith(b"RIFF")
            and file_header[8:12] == b"WEBP"
        )

    if uploaded_file.content_type == "application/pdf":
        return file_header.startswith(b"%PDF-")

    if uploaded_file.content_type in {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    }:
        try:
            with zipfile.ZipFile(uploaded_file) as archive:
                names = archive.namelist()

                if uploaded_file.content_type.endswith("wordprocessingml.document"):
                    return "word/document.xml" in names

                if uploaded_file.content_type.endswith("spreadsheetml.sheet"):
                    return "xl/workbook.xml" in names

        except (zipfile.BadZipFile, OSError):
            return False

        finally:
            uploaded_file.seek(0)

        return False

    if uploaded_file.content_type == "text/plain":
        try:
            content = uploaded_file.read()

            if b"\x00" in content:
                return False
            content.decode("utf-8")
            return True

        except UnicodeDecodeError:
            
            return False

        finally:
            uploaded_file.seek(0)

    # WebM audio container signature (EBML)

    if content_type == "audio/webm":
        return file_header.startswith(b"\x1a\x45\xdf\xa3")

    # MP4/M4A container signature.

    if content_type == "audio/mp4":
        return file_header[4:8] == b"ftyp"
        
    uploaded_file.seek(0)
    return False

def sanitize_attachment_filename(filename):
    # Remove directory paths, including Windows-style paths.

    filename = os.path.basename(filename.replace("\\", "/"))

    # Remove unsafe filename characters
    filename = get_valid_filename(filename)

    # Provide a fallback if the filename becomes empty.
    if not filename:
        filename = "attachment"

    # Respect the database field's maximum length.

    return filename[:255]

def validate_story_content(uploaded_file):
    """
    Validate the actual file signature of a story image or video.
    """
    header = uploaded_file.read(16)
    uploaded_file.seek(0)

    if uploaded_file.content_type == "image/jpeg":
        return header.startswith(b"\xff\xd8\xff")

    if uploaded_file.content_type == "image/png":
        return header.startswith(b"\x89PNG\r\n\x1a\n")

    if uploaded_file.content_type == "image/webp":
        return header.startswith(b"RIFF") and header[8:12] == b"WEBP"

    if uploaded_file.content_type == "video/mp4":
        return header[4:8] == b"ftyp"

    if uploaded_file.content_type == "video/webm":
        return header.startswith(b"\x1a\x45\xdf\xa3")

    return False



class LinkMetadataParser(HTMLParser):
    def __init__(self):
        super().__init__()

        # Final metadata consumed by fetch_link_metadata

        self.title = ""
        self.description = ""
        self.image = ""
        self.site_name = ""

        # Title candidates

        self.og_title = ""
        self.twitter_title = ""
        self.html_title = ""

        # Description candidates

        self.og_description = ""
        self.twitter_description = ""
        self.html_description = ""

        # Image candidates
        self.og_image = ""
        self.og_secure_image = ""
        self.twitter_image = ""
        self.html_image = ""

        # site name candidates
        self.og_site_name = ""
        self.twitter_site = ""
        self.application_name = ""

        # HTML title tracking
        self.in_title = False
        self.title_found = False

    @staticmethod
    def clean(value):
        """Normalize whitespace in extracted metadata."""

        return " ".join(value.split()) if value else ""

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)

        # Capture the HTML title as a fallback.

        if tag == "title" and  not self.title_found:
            self.in_title = True

        # Support the standard HTML image_src link fallback.

        if tag == "link":
            rel = attributes.get("rel", "").lower().split()

            if "image_src" in rel and not self.html_image:
                self.html_image = attributes.get("href", "").strip()

            self.update_metadata()
            return

        if tag != "meta":
            return

        # Metadata can use either property or name.

        property_name = (
            attributes.get("property")
            or attributes.get("name")
            or ""
        ).lower().strip()

        content = self.clean(attributes.get("content", ""))

        if not content:
            return

        # Open Graph metadata
        if property_name == "og:title":
            if not self.og_title:
                self.og_title = content

        elif property_name == "og:description":
            if not self.og_description:
                self.og_description = content

        elif property_name == "og:image":
            if not self.og_image:
                self.og_image = content

        elif property_name == "og:image:secure_url":
            if not self.og_secure_image:
                self.og_secure_image = content

        elif property_name == "og:site_name":
            if not self.og_site_name:
                self.og_site_name = content

        # Twitter cart metadata

        elif property_name == "twitter:title":
            if not self.twitter_title:
                self.twitter_title = content

        elif property_name == "twitter:description":
            if not self.twitter_description:
                self.twitter_description = content
        elif property_name in {
            "twitter:image",
            "twitter:image:src"
        }:
            if not self.twitter_image:
                self.twitter_image = content

        elif property_name == "twitter:site":
            if not self.twitter_site:
                self.twitter_site = content

        # Standard HTML metadata

        elif property_name == "description":
            if not self.html_description:
                self.html_description = content

        elif property_name == "application-name":
            if not self.application_name:
                self.application_name = content

        elif property_name == "image":
            if not self.html_image:
                self.html_image = content

        self.update_metadata()

    def handle_data(self, data):
        if self.in_title:
            self.html_title += data

    def handle_endtag(self, tag):
        if tag == "title" and self.in_title:
            self.in_title = False
            self.title_found = True
            self.html_title = self.clean(self.html_title)
            self.update_metadata()

    def update_metadata(self):
        # Title priority:
        # Open Graph > Twitter > HTML title

        self.title = (
            self.og_title
            or self.twitter_title
            or self.html_title
        )

        # Description priority:
        # Open Graph > Twitter > standard HTML

        self.description = (
            self.og_description
            or self.twitter_description
            or self.html_description
        )

        # Image priority:
        # Open Graph > secure open Graph URL > Twitter > HTML

        self.image = (
            self.og_image
            or self.og_secure_image
            or self.twitter_image
            or self.html_image
        )

        # Site name priority:
        # Open Graph > Twitter > application-name

        self.site_name = (
            self.og_site_name
            or self.twitter_site
            or self.application_name
        )
    

def resolve_safe_preview_ip(url):

    try:

        parsed = urlparse(url)

        # only HTTP and HTTPS are allowed
        if parsed.scheme not in {"http", "https"}:
            return None

        # A hostname is required
        if not parsed.hostname:
            return None

        # Reject embedded credentials
        if parsed.username or parsed.password:
            return None

        # Restrict  ports to standard web ports
        port = parsed.port
        if parsed.scheme == "http":
            if port is not None and port != 80:
                return None
            port = 80

        elif parsed.scheme == "https":
            if port is not None and port != 443:
                return None
            port = 443

        hostname = parsed.hostname

        # Reject malformed hostnames

        if not hostname or hostname.endswith("."):
            return None

        # Resolve hostname
        addresses = socket.getaddrinfo(
            hostname,
            port,
            type=socket.SOCK_STREAM
        )

        if not addresses:
            return None

        resolved_ips = []
        seen_ips = set()

        for address in addresses:
            ip = address[4][0]

            try:
                ip_obj = ipaddress.ip_address(ip)

            except ValueError:
                return None

            # Reject private, loopback, reserved, link-local,
            # and other non-global IP addresses.

            if not ip_obj.is_global:
                return None

            # Keep unique IPs while preserving DNS result order.

            if ip not in seen_ips:
                seen_ips.add(ip)
                resolved_ips.append(ip)

            # All resolved IPs have been validated as public.
            # Pin the connection to the first validated address.

            if not resolved_ips:
                return None

            return resolved_ips[0]

    except (ValueError, socket.socket.gaierror, OSError):
        return None

class PinnedHTTPConnection(http.client.HTTPConnection):
    def __init__(self, host, ip, port, timeout=5):
        super().__init__(
            host,
            port=port,
            timeout=timeout
        )

        self.ip = ip
    def connect(self):
        self.sock = socket.create_connection(
            (self.ip, self.port), 
            self.timeout
        )

class PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(
            self,
            host,
            ip,
            port,
            timeout=5
    ):
        super().__init__(
            host,
            port=port,
            timeout=timeout,
            context=ssl.create_default_context()
        )

        self.ip = ip
    def connect(self):
        raw_socket = socket.create_connection(
            (self.ip, self.port),
            self.timeout
        )

        self.sock = self._context.wrap_socket(
            raw_socket,
            server_hostname=self.host
        )
class SafeRedirectHandler(HTTPRedirectHandler):
    def redirect_request(
            self,
            request,
            response,
            code,
            message,
            headers,
            new_url
    ):
        raise ValueError("Website redirects are not supported.")
    
def resolve_preview_image_url(page_url, image_url):
    if not image_url:
        return None

    try:
        # Resolve relative and protocal-relative image URLs

        absolute_url = urljoin(
            page_url, image_url.strip()
        )

        parsed = urlparse(absolute_url)

        # only HTTP and HTTPS images are allowed

        if parsed.scheme not in {"http", "https"}:
            return None

        # Require a valid hostname

        if not parsed.hostname:
            return None

        # Reject embedded credentials

        if parsed.username or parsed.password:
            return None

        # Reject non-standard ports

        if parsed.port is not None:
            expected_port = (
                443 if parsed.scheme == "https" else 80
            )

            if parsed.port != expected_port:
                return None

        return absolute_url
    except (ValueError, TypeError):
        return None

def fetch_link_metadata(url, validated_ip):
    parsed = urlparse(url)

    hostname = parsed.hostname
    scheme = parsed.scheme

    port = parsed.port or (
        443 if scheme == "https" else 80
    )

    # Preserve the original URL path and query
    path = parsed.path or "/"

    if parsed.query:
        path += f"?{parsed.query}"

    connection = None

    try:
        # Connect directly to the previously validated IP
        if scheme == "https":
            connection = PinnedHTTPSConnection(
                hostname,
                validated_ip,
                port,
                timeout=5
            )
        else:
            connection = PinnedHTTPConnection(
                hostname,
                validated_ip,
                port,
                timeout=5
            )

        connection.request(
            "GET",
            path,
            headers={
                "Host": hostname,
                "User-Agent": "LoggyLinkPreview/1.0",
                "Accept": "text/html",
            }
        )

        response = connection.getresponse()

        # Reject redirects and unsuccessful responses
        if response.status != 200:
            raise ValueError("Unexpected HTTP response")

        content_type = response.getheader("Content-Type", "")

        if "text/html" not in content_type.lower():
            raise ValueError("Response is not HTML")

        # Reject oversized responses before downloading
        content_length = response.getheader("Content-Length")

        if content_length is not None:
            try:
                if int(content_length) > 1_000_000:
                    raise ValueError("Response is too large")

            except ValueError as exc:
                if str(exc) == "Response is too large":
                    raise

                raise ValueError("Invalid content length") from exc

        # Enforce a maximum read size even if Content-Length is absent
        html_bytes = response.read(1_000_001)

        if len(html_bytes) > 1_000_000:
            raise ValueError("Response is too large")

        html = html_bytes.decode("utf-8", errors="replace")

        parser = LinkMetadataParser()
        parser.feed(html)

        # Resolve the image URL relative to the page URL

        image_url = resolve_preview_image_url(
            url,
            parser.image
        )

        # Use metadata site name, falling back to the hostname.

        site_name = parser.site_name

        if not site_name and hostname:
            site_name = hostname.removeprefix("www.")

        return {
            "title": parser.title[:300]
            if parser.title else None,

            "description": parser.description[:500]
            if parser.description else None,

            "image": image_url,

            "site_name": site_name[:200] if site_name else None,
        }

    finally:
        if connection is not None:
            connection.close()
    


class LinkPreviewView(APIView):
    permission_classes = [IsAuthenticated]

    throttle_classes = [ScopedRateThrottle]

    def post(self, request):
        url = request.data.get("url", "").strip()

        validated_ip = resolve_safe_preview_ip(url)

        if not validated_ip:
            return Response(
                {"error": "Invalid or unsafe URL."},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            metadata = fetch_link_metadata(url, validated_ip)
            return Response(
                metadata,
                status=status.HTTP_200_OK
            )

        except ValueError as error:
            return Response(
                {"error": str(error)},
                status=status.HTTP_400_BAD_REQUEST
            )

        except Exception:
            logger.exception(
                "Failed to fetch link metadata for user %s",
                request.user.id
            )

            return Response(
                {"error": "Unable to fetch link preview."},
                status=status.HTTP_502_BAD_GATEWAY
            )

class MessageAttachmentUploadView(APIView):
    permission_classes = [IsAuthenticated]

    MAX_FILE_SIZE = 10 * 1024 * 1024 # 10 MB

    MAX_ATTACHMENTS = 5

    ALLOWED_TYPES = {
        "image/jpeg",
        "image/png",
        "image/webp",
        "application/pdf",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "text/plain",
        "audio/webm",
        "audio/mp4",
    }


    def post(self, request, message_id):

        # 1. Verify conversation membership

        message = get_object_or_404(
            Message,
            id=message_id,
            conversation__participants=request.user
        )

        if message.is_deleted:
            return Response(
                {"error": "Cannot attach files to a deleted message."},
                status = status.HTTP_400_BAD_REQUEST
            )

        # 2. Retrieve uploadeded files

        files = request.FILES.getlist("files")

        if not files:
            return Response(
                {"error": "At least one file is required"},
                status=status.HTTP_400_BAD_REQUEST
            )

        if len(files) > self.MAX_ATTACHMENTS:
            return Response(
                {"error": "You can upload a maximum of 5 files at once"},
                status=status.HTTP_400_BAD_REQUEST
            )

        # 3. validate all files before saving any

        for uploaded_file in files:
            if uploaded_file.size > self.MAX_FILE_SIZE:
                return Response({
                    "error":  f"{uploaded_file.name} exceeds the 10 MB limit."
                },
                status=status.HTTP_400_BAD_REQUEST
                )

            normalized_content_type = (
                uploaded_file.content_type
                .split(";", 1)[0]
                .strip()
                .lower()
            )

            if normalized_content_type not in self.ALLOWED_TYPES:
                return Response(
                    {
                        "error": f"{uploaded_file.name} has an unsupported file type."
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )

            if not validate_attachment_content(uploaded_file):
                return Response(
                    {"error": f"{uploaded_file.name} does not match its file type."},
                    status=status.HTTP_400_BAD_REQUEST
                )

            # 4. Save the attachments

        attachments = []

        for uploaded_file in files:
            safe_filename = sanitize_attachment_filename(
                uploaded_file.name
            )

            attachment = MessageAttachment.objects.create(
                message=message,
                file=uploaded_file,
                original_filename=safe_filename,
                content_type = normalized_content_type,
                file_size=uploaded_file.size
            )

            attachments.append(attachment)

        
        # return serialized attachments
        serializer = MessageAttachmentSerializer(
            attachments,
            many=True,
            context={"request": request}
        )
        return Response(
            serializer.data,
            status=status.HTTP_201_CREATED
        )

class MessageAttachmentDownloadView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, attachment_id):
        attachment = get_object_or_404(
            MessageAttachment.objects.select_related(
                "message__conversation"
            ),
            id= attachment_id,
            message__conversation__participants = request.user
        )

        response = FileResponse(
            attachment.file.open("rb"),
            as_attachment=True,
            filename = attachment.original_filename,
            content_type=attachment.content_type
        )

        response["X-Content-Type-Options"] = "nosniff"

        return response

def get_poll_queryset(request):
    """
    Return polls with vote counts and the current user's vote
    prefetched to avoid repeated queries during serialization.
    """

    current_user_votes = PollVote.objects.filter(
        user=request.user,
    )

    options_queryset = PollOption.objects.annotate(
        vote_count=Count("votes"),
    ).order_by("id")

    return (
        Poll.objects.annotate(total_votes=Count("votes"))
        .prefetch_related(
            Prefetch(
                "options",
                queryset=options_queryset
            ),
            Prefetch(
                "votes",
                queryset=current_user_votes,
                to_attr="current_user_votes",
            ),
        )
    )

def serialize_poll(poll, request):
    return PollSerializer(
        poll,
        context={"request": request}
    ).data

def broadcast_poll_event(
        conversation_id,
        event_type,
        poll_data,
):
    channel_layer = get_channel_layer()

    if channel_layer is None:
        return

    async_to_sync(channel_layer.group_send)(
        f"chat_{conversation_id}",
        {
            "type": event_type,
            "poll": poll_data
        }
    )

class PollListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get_conversation(self, conversation_id, user):
        return get_object_or_404(
            Conversation.objects.filter(
                participants=user
            ),
            id=conversation_id,
        )

    def get(self, request, conversation_id):
        conversation = self.get_conversation(
            conversation_id,
            request.user,
        )

        polls = (
            get_poll_queryset(request)
            .filter(conversation=conversation)
            .order_by("created_at")
        )

        serializer = PollSerializer(
            polls,
            many=True,
            context={"request": request},
        )

        return Response(serializer.data)

    def post(self, request, conversation_id):
        conversation = self.get_conversation(
            conversation_id,
            request.user
        )

        input_serializer = PollCreateSerializer(
            data=request.data,
        )

        input_serializer.is_valid(raise_exception=True)

        validated_data = input_serializer.validated_data

        with transaction.atomic():
            poll = Poll.objects.create(
                conversation=conversation,
                created_by=request.user,
                question=validated_data["question"],
                closes_at=validated_data.get("closes_at"),
            )

            PollOption.objects.bulk_create(
                [
                    PollOption(
                        poll=poll,
                        text=option_text
                    )
                    for option_text in validated_data["options"]
                ]
            )

            poll = get_poll_queryset(request).get(
                id=poll.id,
            )

            poll_data = serialize_poll(
                poll,
                request,
            )

            transaction.on_commit(
                lambda: broadcast_poll_event(
                    conversation.id,
                    "poll_created",
                    poll_data,
                )
            )

            return Response(
                poll_data,
                status=status.HTTP_201_CREATED,
            )

class PollVoteView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, conversation_id, poll_id):
        conversation = get_object_or_404(
            Conversation.objects.filter(
                participants=request.user,
            ),
            id=conversation_id
        )

        input_serializer = PollVoteSerializer(
            data=request.data,
        )

        input_serializer.is_valid(raise_exception=True)

        option_id = input_serializer.validated_data["option_id"]

        with transaction.atomic():
            poll = get_object_or_404(
                Poll.objects.select_for_update(),
                id=poll_id,
                conversation=conversation,
            )

            if poll.is_closed:
                raise ValidationError(
                    {"detail": "This poll is closed."}
                )

            if (
                poll.closes_at is not None and poll.closes_at <= timezone.now()
            ):
                raise ValidationError(
                    {"detail": "This poll has expired."}
                )

            option = get_object_or_404(
                PollOption,
                id=option_id,
                poll=poll,
            )

            PollVote.objects.update_or_create(
                poll=poll,
                user=request.user,
                defaults={
                    "option": option,
                }
            )

            poll = get_poll_queryset(request).get(
                id=poll.id,
            )

            poll_data = serialize_poll(
                poll,
                request,
            )

            transaction.on_commit(
                lambda: broadcast_poll_event(
                    conversation_id,
                    "poll_updated",
                    poll_data
                )
            )

        return Response(poll_data)

class PollCloseView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, conversation_id, poll_id):
        conversation = get_object_or_404(
            Conversation.objects.filter(
                participants=request.user,
            ),
            id=conversation_id,
        )

        newly_closed = False

        with transaction.atomic():
            poll = get_object_or_404(
                Poll.objects.select_for_update(),
                id=poll_id,
                conversation=conversation,
            )

            if poll.created_by_id != request.user.id:
                return Response(
                    {
                        "detail": (
                            "Only the poll creator "
                            "can close this poll."
                        )
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )

            if not poll.is_closed:
                poll.is_closed = True
                poll.save(update_fields=["is_closed"])
                newly_closed = True

            poll = get_poll_queryset(request).get(
                id=poll.id,
            )

            poll_data = serialize_poll(
                poll,
                request,
            )

            if newly_closed:
                transaction.on_commit(
                    lambda: broadcast_poll_event(
                        conversation.id,
                        "poll_closed",
                        poll_data,
                    )
                )

        return Response(poll_data)

class ScheduledMessageListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get_conversation(self, conversation_id, user):
        return get_object_or_404(
            Conversation.objects.filter(
                participants=user,
            ),
            id=conversation_id,
        )

    def get(self, request, conversation_id):
        conversation = self.get_conversation(
            conversation_id,
            request.user,
        )

        scheduled_messages = (
            ScheduledMessage.objects.filter(
                conversation=conversation,
                sender=request.user,
            )
            .select_related("sent_message")
            .order_by("scheduled_for")
        )

        serializer = ScheduledMessageSerializer(
            scheduled_messages,
            many=True
        )

        return Response(serializer.data)

    def post(self, request, conversation_id):
        conversation = self.get_conversation(
            conversation_id,
            request.user,
        )

        input_serializer = ScheduledMessageWriteSerializer(
            data=request.data
        )

        input_serializer.is_valid(raise_exception=True)

        scheduled_message = ScheduledMessage.objects.create(
            conversation=conversation,
            sender=request.user,
            **input_serializer.validated_data,
        )

        serializer = ScheduledMessageSerializer(
            scheduled_message
        )

        return Response(
            serializer.data,
            status=status.HTTP_201_CREATED,
        )

class ScheduledMessageDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get_conversation(self, conversation_id, user):
        return get_object_or_404(
            Conversation.objects.filter(
                participants=user,
            ),
            id=conversation_id
        )

    def get_scheduled_message(
            self,
            conversation,
            scheduled_message_id,
            user
    ): 
        return get_object_or_404(
            ScheduledMessage.objects.select_for_update(),
            id=scheduled_message_id,
            conversation=conversation,
            sender=user
        )

    def patch(
            self,
            request,
            conversation_id,
            scheduled_message_id
    ):
        conversation = self.get_conversation(
            conversation_id,
            request.user
        )

        with transaction.atomic():
            scheduled_message = self.get_scheduled_message(
                conversation,
                scheduled_message_id,
                request.user,
            )

            if scheduled_message.status != ScheduledMessage.Status.PENDING:
                return Response(
                    {
                        "detail": (
                            "Only pending scheduled messages "
                            "can be edited."
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            input_serializer = ScheduledMessageWriteSerializer(
                data=request.data,
                partial=True
            )

            input_serializer.is_valid(raise_exception=True)

            for field, value in input_serializer.validated_data.items():
                setattr(scheduled_message, field, value)

                scheduled_message.save()

                serializer = ScheduledMessageSerializer(
                    scheduled_message,
                )

        return Response(serializer.data)

    def delete(
            self,
            request,
            conversation_id,
            scheduled_message_id
    ):
        conversation  = self.get_conversation(
            conversation_id,
            request.user
        )

        with transaction.atomic():
            scheduled_message = self.get_scheduled_message(
                conversation,
                scheduled_message_id,
                request.user
            )

            if scheduled_message.status != ScheduledMessage.Status.PENDING:
                return Response(
                    {
                        "detail": (
                            "Only pending scheduled messages "
                            "can be cancelled."
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            scheduled_message.status = ScheduledMessage.Status.CANCELED

            scheduled_message.save(
                update_fields=["status", "updated_at"]

            )

            serializer = ScheduledMessageSerializer(
                scheduled_message
            )

        return Response(serializer.data)

class MessageTemplateListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        templates = MessageTemplate.objects.filter(
            user=request.user,
        )

        search_query = request.query_params.get("search", "").strip()

        if search_query:
            templates = templates.filter(
                models.Q(title__icontains=search_query) |
                models.Q(content__icontains=search_query)
            )

        serializer = MessageTemplateSerializer(
            templates,
            many=True
        )
        return Response(serializer.data)

    def post(self, request):
        serializer = MessageTemplateSerializer(
            data=request.data
        )

        serializer.is_valid(raise_exception=True)

        template = serializer.save(
            user=request.user,
        )

        return Response(
            MessageTemplateSerializer(template).data,
            status=status.HTTP_201_CREATED,
        )

class MessageTemplateDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get_template(self, template_id, user):
        return get_object_or_404(
            MessageTemplate,
            id=template_id,
            user=user,
        )

    def get(self, request, template_id):
        template = self.get_template(
            template_id,
            request.user
        )

        serializer = MessageTemplateSerializer(template)

        return Response(serializer.data)

    def patch(self, request, template_id):
        template = self.get_template(
            template_id,
            request.user,
        )

        serializer = MessageTemplateSerializer(
            template,
            data=request.data,
            partial=True,
        )

        serializer.is_valid(raise_exception=True)

        serializer.save()

        return Response(serializer.data)

    def delete(self, request, template_id):
        template = self.get_template(
            template_id,
            request.user,
        )

        template.delete()

        return Response(
            status=status.HTTP_204_NO_CONTENT
        )

class MessageTranslateView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "translation"

    def post(self, request, conversation_id, message_id):
        #1. confirm that the requesting user belongs 
        # to the conversation

        conversation = get_object_or_404(
            Conversation,
            id=conversation_id,
            participants=request.user
        )

        #2. Retrieve the message from that conversation.

        message = get_object_or_404(
            Message,
            id=message_id,
            conversation=conversation
        )

        #3. Prevent translation of deleted messages. 

        if message.is_deleted:
            return Response(
                {"error": "Deleted messages cannot be translated."},
                status=status.HTTP_400_BAD_REQUEST
            )

        # 4. Prevent translation of messages hidden
        # from the requesting user.

        if message.deleted_for.filter(
            id=request.user.id
        ).exists():
            return Response(
                {"error": "This message is no longer available."},
                status=status.HTTP_404_NOT_FOUND
            )

        # 5. Validate the requested languages.

        serializer = MessageTranslationSerializer(
            data=request.data
        )

        serializer.is_valid(raise_exception=True)

        source_language = serializer.validated_data["source_language"]

        target_language = serializer.validated_data["target_language"]

        # 6. Check message content.

        if not message.content.strip():
            return Response(
                {"error": "There is no message content to translate."},
                status=status.HTTP_400_BAD_REQUEST
            )

        # 7. Call the external translation provider.

        try:
            translated_text = translate_text(
                text=message.content,
                source_language=source_language,
                target_language=target_language
            )
        except TranslationError as exc:
            logger.warning(
                "Message translation failed for message %s: %s",
                message_id,
                exc
            )

            return Response(
                {"error": str(exc)},
                 status=status.HTTP_502_BAD_GATEWAY
            )
        # 8. Return the translation without modyfying
        # the original message

        return Response(
            {
                "original_text": message.content,
                "translated_text": translated_text,
                "source_language": source_language,
                "target_language": target_language,
            },

            status=status.HTTP_200_OK
        )

class MessageReportCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, message_id):
        # 1. Retrieve the message

        message = get_object_or_404(
            Message.objects.select_related("conversation", "sender"),
            id=message_id
        )

        # 2. Confirm the user belongs to the conversation.

        if not message.conversation.participants.filter(
            id=request.user.id
        ).exists():
            return Response(
                {"error": "You cannot report messages from this conversation."},
                status = status.HTTP_404_NOT_FOUND
            )
        # 3. Prevent reporting yourown message

        if message.sender_id == request.user.id:
            return Response(
                {"error": "You cannot report your own message."},
                status=status.HTTP_400_BAD_REQUEST
            )

        # 4. Reject deleted or hidden messages.

        if message.is_deleted or message.deleted_for.filter(
            id=request.user.id
        ).exists():
            return Response(
                {"error": "This message is no longer available."},
                status=status.HTTP_400_BAD_REQUEST
            )

        # 5 Validate the report information.

        serializer = MessageReportCreateSerializer(
            data=request.data
        )

        serializer.is_valid(raise_exception=True)

        # 6. Prevent duplicate reports.

        report, created = MessageReport.objects.get_or_create(
            message=message,
            reporter=request.user,
            defaults=serializer.validated_data
        )

        if not created:
            return Response(
                {"error": "You have already reported this message."},
                status=status.HTTP_409_CONFLICT
            )

        return Response(
            MessageReportSerializer(report).data,
            status=status.HTTP_201_CREATED
        )


class MessageReportListView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):

        reports = MessageReport.objects.select_related(
            "message",
            "reporter",
            "reviewed_by"
        )

        # Optional status filtering.

        report_status = request.query_params.get("status")

        if report_status:
            if report_status not in MessageReport.Status.values:
                return Response(
                    {"error": "Invalid report status."},
                    status = status.HTTP_400_BAD_REQUEST
                )

            reports = reports.filter(status=report_status)
        serializer = MessageReportSerializer(
            reports,
            many=True
        )
        return Response(serializer.data)

class MessageReportReviewView(APIView):
    permission_classes = [IsAdminUser]

    def patch(self, request, report_id):
        report = get_object_or_404(
            MessageReport,
            id=report_id
        )

        serializer = MessageReportReviewSerializer(
            report,
            data=request.data,
            partial=True
        )

        serializer.is_valid(raise_exception=True)

        serializer.save(
            reviewed_by=request.user,
            reviewed_at = timezone.now()
        )

        return Response(
            MessageReportSerializer(report).data,
            status=status.HTTP_200_OK
        )

class StoryUploadView(APIView):
    permission_classes = [IsAuthenticated]

    MAX_FILE_SIZE = 50 * 1024 * 1024
    # 50 MB
    MAX_VIDEO_DURATION = 30

    ALLOWED_TYPES = {
        "image/jpeg": ("IMAGE", "image"),
        "image/png": ("IMAGE", "image"),
        "image/webp": ("IMAGE", "image"),
        "video/mp4": ("VIDEO", "video"),
        "video/webm": ("VIDEO", "video"),
    }

    def post(self, request):
        #1. Retrieve the uploaded media.

        uploaded_file = request.FILES.get("media")

      

        if not uploaded_file:
            return Response(
                {"error": "A story media file is required."},
                status=status.HTTP_400_BAD_REQUEST
            )

        # 2. Validate file size.

        if uploaded_file.size > self.MAX_FILE_SIZE:
            return Response({"error": "Story media cannot exceed 50 MB."},
                            status=status.HTTP_400_BAD_REQUEST
                            )

        # 3. validate media type

        media_info = self.ALLOWED_TYPES.get(
            uploaded_file.content_type
        )

        if not media_info:
            return Response(
                {
                    "error": "Unsupported story media type."
                },
                status = status.HTTP_400_BAD_REQUEST
            )

        media_type, resource_type = media_info

        # 4. Validate actual file content

        if not validate_story_content(uploaded_file):
            return Response(
                {
                    "error": "The uploaded file does not match its media type."
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        # 5. Validate caption.

        caption = request.data.get("caption", "")

        if len(caption) > 500:
            return Response(
                {"error": "Caption cannot exceed 500 characters."},
                status=status.HTTP_400_BAD_REQUEST
            )

        # 6. Upload media to cloudinary.

        try:
            uploaded_file.seek(0)

            cloudinary_result = cloudinary.uploader.upload(
                uploaded_file,
                resource_type=resource_type,
                folder="tealtime stories",
                timeout=120
            )

        except Exception:
            logger.exception(
                "Story media upload failed."
            )

            return Response(
                {
                    "error": "Unable to upload story media."
                },
                status=status.HTTP_502_BAD_GATEWAY
            )

        public_id = cloudinary_result.get("public_id")

        # 7. Validate video duration using Cloudinary metadata.

        duration = None

        if media_type == Story.MediaType.VIDEO:
            video_duration = cloudinary_result.get("duration")

            if video_duration is None:
                cloudinary.uploader.destroy(
                    public_id,
                    resource_type="video"
                )

                return Response(
                    {"error": "Unable to verify video duration."},
                    status=status.HTTP_400_BAD_REQUEST
                )

            if video_duration > self.MAX_VIDEO_DURATION:
                cloudinary.uploader.destroy(
                    public_id,
                    resource_type="video"
                )

                return Response(
                    {"error": "Videos cannot exceed 30 seconds."},
                    status=status.HTTP_400_BAD_REQUEST
                )

            duration = int(video_duration)

        # 8. Create the database record.
        # This must be outside the video-validation block.

        try:
            story = Story.objects.create(
                user=request.user,
                media_type=media_type,
                media_url=cloudinary_result["secure_url"],
                public_id=public_id,
                caption=caption,
                duration=duration,
                file_size=uploaded_file.size,
                expires_at=timezone.now() + timedelta(hours=24)
            )

        except Exception:
            logger.exception("Failed to save story database record.")

            cloudinary.uploader.destroy(
                public_id,
                resource_type=resource_type
            )

            return Response(
                {"error": "Unable to save story."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

        # 9. Return the created story.

        return Response(
            {
                "message": "Story uploaded successfully.",
                "story": {
                    "id": story.id,
                    "media_type": story.media_type,
                    "media_url": story.media_url,
                    "caption": story.caption,
                    "duration": story.duration,
                    "created_at": story.created_at,
                    "expires_at": story.expires_at
                }
            },
            status=status.HTTP_201_CREATED
        )
    
class StoryFeedView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        #1 Find users blocked in either diraction.

        blocked_by_me = request.user.blocks_created.values_list(
            "blocked_id",
            flat=True
        )

        blocked_me = request.user.blocks_received.values_list(
            "blocker_id",
            flat=True
        )

        excluded_users = set(blocked_by_me) | set(blocked_me)

        # 2. Retrieve active stories
        # Include our own stories, but exclude blocked users.

        stories = Story.objects.filter(
            expires_at__gt=timezone.now()
        ).exclude(
            user_id__in=excluded_users
        ).select_related(
            "user"
        ).order_by(
            "user_id",
            "-created_at"
        )

        #3. Retrieve Ids of stories already viewed by this user

        story_ids = [story.id for story in stories]

        viewed_story_ids = set(
            StoryView.objects.filter(
                viewer=request.user,
                story_id__in = story_ids
            ).values_list(
                "story_id",
                flat=True
            )
        )

        # 4. Group stories by their owner

        grouped_stories = {}

        for story in stories:
            user_id = story.user_id

            if user_id not in grouped_stories:
                grouped_stories[user_id] = {
                    "user_id": user_id,
                    "username": story.user.username,
                    "stories": [],
                    "has_unseen": False
                }

            is_viewed = story.id in viewed_story_ids

            grouped_stories[user_id]["stories"].append({
                "id": story.id,
                "media_type": story.media_type,
                "media_url": story.media_url,
                "caption": story.caption,
                "duration": story.duration,
                "created_at": story.created_at,
                "expires_at": story.expires_at,
                "is_viewed": is_viewed
            })

            if not is_viewed:
                grouped_stories[user_id]["has_unseen"] = True

        #5: return grouped stories

        return Response({
            "results": list(grouped_stories.values())
        }, status=status.HTTP_200_OK)

class StoryViewCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self,request, story_id):
        #1. Retrieve an active story

        story = get_object_or_404(
            Story.objects.select_related("user"),
            id=story_id,
            expires_at__gt=timezone.now()
        )

        # 2. Prevent owners from viewing their own stories.

        if story.user_id == request.user.id:
            return Response(
                {"error": "You cannot register a view on your own story"},
                status=status.HTTP_400_BAD_REQUEST
            )

        #3. Check blocking in both directions

        if users_have_block_between(request.user, story.user):
            return Response(
                {"error": "You cannot access this Story"},
                status=status.HTTP_403_FORBIDDEN
            )

        # 4 create the view record once.

        story_view, created = StoryView.objects.get_or_create(
            story=story,
            viewer=request.user
        )

        return Response(
            {
                "message": (
                    "Story viewed successfully."

                    if created else
                    "Story was already viewed."
                ),
                "story_id": story.id,
                "viewed_at": story_view.viewed_at,
                "is_new_view": created

            },

            status = (
                status.HTTP_201_CREATED
                if created else
                status.HTTP_200_OK
            )
        )

class StoryViewersListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, story_id):
        # 1. Retrieve the story.

        story = get_object_or_404(
            Story,
            id=story_id,
            user=request.user
        )

        # 2. retrieve viewers

        viewers = StoryView.objects.filter(
            story=story
        ).select_related(
            "viewer"
        ).order_by(
            "-viewed_at"
        )

        # 3. Prepare viewer information

        results = []

        for story_view in viewers:
            results.append({
                "user_id": story_view.viewer_id,
                "username": story_view.viewer.username,
                "viewed_at": story_view.viewed_at
            })

        # return results

        return Response({
            "story_id": story.id,
            "total_views": len(results),
            "viewers": results
        }, status=status.HTTP_200_OK)

class StoryDeleteView(APIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request, story_id):
        # 1. only the owner can delete the story.

        story = get_object_or_404(
            Story,
            id=story_id,
            user=request.user
        )

        # 2. Determine Cloudinary response type.

        resource_type = (
            "video"
            if story.media_type == Story.MediaType.VIDEO
            else "image"
        )

        #3. Delete the cloudinary asset first

        try:
            result = cloudinary.uploader.destroy(
                story.public_id,
                resource_type=resource_type
            )

            if result.get("result") not in ("ok", "not found"):
                logger.error(
                    "Cloudinary refused to delete story %s: %s",
                    story.id,
                    result
                )

                return Response(
                    {"error": "Unable to delete story media."},
                    status=status.HTTP_502_BAD_GATEWAY
                )

        except Exception:
            logger.exception(
                "Cloudinary deletion failed for story %s",
                story.id
            )

            return Response(
                {"error": "Unable to delete story media."},
                status=status.HTTP_502_BAD_GATEWAY
            )

        # 4. Delete the database record
        # Related Storyview records are deleted automatically

        story.delete()

        return Response(
            {"message": "Story deleted successfully."},
            status=status.HTTP_200_OK
        )

class StoryReactionView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, story_id):
        story = get_object_or_404(
            Story.objects.select_related("user"),
            id=story_id,
            expires_at__gt=timezone.now()
        )

        # Enforce the same restrictions as POST

        if story.user_id != request.user.id:
            blocked = UserBlock.objects.filter(
                Q(blocker=request.user, blocked=story.user)
                | Q(blocker=story.user, blocked=request.user)
            ).exists()

            if blocked:
                return Response(
                    {"error": "You should access this story."},
                    status=status.HTTP_403_FORBIDDEN
                )
        reaction_queryset = (
            StoryReaction.objects.filter(story=story)
            .select_related("user")
        )

        # Aggregate reaction counts

        count_rows = (
            reaction_queryset.values("reaction")
            .annotate(total=models.Count("id"))
        )

        counts = {
            item["reaction"]: item["total"]
            for item in count_rows
        }

        my_reaction = (
            reaction_queryset
            .filter(user=request.user)
            .values_list("reaction", flat=True)
            .first()
        )

        # Only the owner can see the identitiez of reactors

        reactions = []

        if story.user_id == request.user.id:
            reactions = [
                {
                "user_id": item.user_id,
                "username": item.user.username,
                "reaction": item.reaction,
                "created_at": item.created_at.isoformat(),
                }

                for item in reaction_queryset.order_by("-created_at")
            ]

        return Response(
            {
                "story_id": story.id,
                "total_reactions": sum(counts.values()),
                "counts": counts,
                "my_reaction": my_reaction,
                "reactions": reactions,
            },
            status=status.HTTP_200_OK
        )

    @transaction.atomic
    def post(self, request, story_id):
        story = get_object_or_404(
            Story.objects.select_related("user"),
            id=story_id,
            expires_at__gt=timezone.now()
        )

        # User cannot react to their own stories.

        if story.user_id == request.user.id:
            return Response (
                {"error": "You cannot react to your own story."},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Check blocking in both directions.
        blocked = UserBlock.objects.filter(
            Q(blocker=request.user, blocked=story.user)
            | Q(blocker=story.user, blocked=request.user)
        ).exists()

        if blocked:
            return Response(
                {"error": "You cannot react to this story."},
                status=status.HTTP_403_FORBIDDEN
            )

        reaction = request.data.get("reaction")

        # Validate against the model's actual reaction choices

        if reaction not in StoryReaction.ReactionType.values:
            return Response(
                {"error": "Invalid story reaction."},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Create the reaction or update the user's existing reaction.

        story_reaction, created = StoryReaction.objects.update_or_create(
            story=story,
            user=request.user,
            defaults={"reaction": reaction}
        )

        # Check wheather the story awner allows story reaction notifications.
        # Missing preference records mean notifications are enabled.

        preference = NotificationPreference.objects.filter(
            user_id=story.user_id
        ).only(
            "story_reaction_notifications"
        ).first()

        notifications_enabled = (
            preference is None
            or preference.story_reaction_notifications
        )

        notification_created = False

        if notifications_enabled:
            # Create one notification per reaction record.

            notification, notification_created = (
                Notification.objects.get_or_create(
                    source_story_reaction=story_reaction,
                    defaults = {
                        "recipient": story.user,
                        "sender": request.user,
                        "notification_type": "STORY_REACTION",
                        "title": f"{request.user} reacted to your story",
                        "message": reaction,
                        "conversation": None
                    }
                )
            )

            # Update the existing notifications whn the user
            # changes their reaction.

            if not notification_created:
                notification.sender = request.user

                notification.notification_type = "STORY_REACTION"

                notification.title = (
                    f"{request.user} reacted to your story"
                )

                notification.message = reaction

                notification.is_read = False

                notification.created_at = timezone.now()

                notification.save(
                    update_fields=[
                        "sender",
                        "notification_type",
                        "title",
                        "message",
                        "is_read",
                        "created_at"
                    ]
                )


            # Deliver the persistent notification after the 
            # transaction commits

            def broadcast_story_reaction():
                channel_layer = get_channel_layer()

                if channel_layer is None:
                    return

                event = {
                    "id": notification.id,
                    "sender": (
                        str(notification.sender)
                        if notification.sender else None
                    ),
                    "notification_type": notification.notification_type,
                    "title": notification.title,
                    "message": notification.message,
                    "conversation": None,
                    "story_id": story.id,
                    "is_read": notification.is_read,
                    "created_at": notification.created_at.isoformat()

                }

                try:
                    async_to_sync(channel_layer.group_send)(
                        f"user_{story.user_id}_notifications",
                        {
                            "type": "notification_message",
                            "notification": event
                        }
                    )

                except Exception:
                    logger.exception(
                        "failed to broadcast story reaction notification"
                        "for story %s",
                        story.id
                    )
            transaction.on_commit(broadcast_story_reaction)

        return Response(
            {
                "message": "Reaction saved successfully.",
                "reaction": story_reaction.reaction,
                "created": created,
                "notification_created": notification_created
            },
            status=status.HTTP_200_OK
        )

    def delete(self, request, story_id):
        story_reaction = get_object_or_404(
            StoryReaction,
            story_id=story_id,
            user=request.user
        )

        story_reaction.delete()

        return Response(
            {
                "message": "Reaction removed successfully."
            },
            status=status.HTTP_200_OK)
        