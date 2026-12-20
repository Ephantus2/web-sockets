from email import message
import json
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async

from django.contrib.auth.models import AnonymousUser
from django.shortcuts import get_object_or_404

from .models import Conversation, Message, MessageRead, MessageDelivery, calculate_message_expiry
from .serializers import MessageSerializer
from django.utils import timezone

from django.db import transaction, IntegrityError

from notifications.models import NotificationOutbox
from notifications.tasks import dispatch_pending_notification_outbox

import logging

from .rate_limit import (
    check_message_rate_limit,
    RateLimitBackendUnavailable,
)

from django.db.models import Q
from accounts.models import UserBlock

from .mentions import sync_message_mentions

logger = logging.getLogger(__name__)

@database_sync_to_async
def is_conversation_participant(conversation_id, user):
    return Conversation.objects.filter(
        id=conversation_id,
        participants=user
    ).exists()

@database_sync_to_async
def is_blocked_in_private_conversation(conversation_id, user):
    """
    Check whether either participant has blocked the other.
    Group conversations are not affected.
    """

    conversation = Conversation.objects.filter(
        id=conversation_id,
        participants=user,
    ).first()

    if conversation is None:
        return False

    other_user_ids = list(
        conversation.participants.exclude(
            id=user.id
        ).values_list(
            "id",
            flat=True
        )
    )

    # Only enforce blocking in one-to-one conversations.
    if len(other_user_ids) != 1:
        return False

    other_user_id = other_user_ids[0]

    return UserBlock.objects.filter(
        Q(blocker_id=user.id, blocked_id=other_user_id)
        | Q(blocker_id=other_user_id, blocked_id=user.id)
    ).exists()

@database_sync_to_async
def save_message(
    conversation_id,
    user,
    content,
    reply_to_id=None,
    client_message_id=None
):
    def build_message_data(message):
        return {
            "id": message.id,
            "conversation": message.conversation_id,
            "sender": str(message.sender),
            "content": message.content,
            "created_at": message.created_at.isoformat(),
            "reply_to": message.reply_to_id,
            "reply_sender": (
                message.reply_to.sender.username
                if message.reply_to else None
            ),
            "reply_content": (
                message.reply_to.content
                if message.reply_to else None
            ),
            "mentions": [
                {
                    "id": mention.user_id,
                    "username": mention.user.username,
                    "display_name": (
                        mention.user.get_full_name().strip()
                        or mention.user.username
                    )
                }
                for mention in 
                message.mentions.select_related("user").all()
            ],
        }

    def get_existing_message():
        if not client_message_id:
            return None

        return (
            Message.objects.filter(
                conversation_id=conversation_id,
                sender=user,
                client_message_id=client_message_id
            ).select_related(
                "conversation",
                "sender",
                "reply_to__sender"
            )
            .first()
        )

    #  Handle a previously saved message before creating anything.

    existing_message = get_existing_message()

    if existing_message is not None:
        return {
            "message": build_message_data(existing_message),
            "recipient_ids": [],
            "created": False
        }

    try:
        with transaction.atomic():
            conversation = get_object_or_404(
                Conversation,
                id=conversation_id
            )

            # Final protection before creating a message.

            other_user_ids = list(
                conversation.participants.exclude(
                    id=user.id
                ).values_list("id", flat=True)
            )

            if len(other_user_ids) == 1:
                is_blocked = UserBlock.objects.filter(
                    Q(blocker=user, blocked_id=other_user_ids[0])
                    | Q(blocker_id=other_user_ids[0], blocked=user)
                ).exists()

                if is_blocked:
                    return {
                        "error": (
                            "Messaging is unavailable because "
                            "of a blocking restriction."
                        )
                    }

            reply_to_message = None

            # Validate the reply, if this message is a reply.
            # Message creation must happen outside this condition
            # so normal messages are also saved.

            if reply_to_id is not None:
                reply_to_message = (
                    Message.objects.filter(
                        id=reply_to_id,
                        conversation=conversation
                    )
                    .select_related("sender")
                    .first()
                )

                if reply_to_message is None:
                    return {
                        "error": (
                            "The message you are replying to "
                            "does not exist in this conversation."
                        )
                    }

                if reply_to_message.is_deleted:
                    return {
                        "error": "Cannot reply to a deleted message."
                    }

            # Create the message whether or not it is a reply.

            message = Message.objects.create(
                conversation=conversation,
                sender=user,
                content=content,
                reply_to=reply_to_message,
                client_message_id=client_message_id,
                expires_at=calculate_message_expiry(conversation)
            )

            # Extract and save group mentions in the same transaction

            mentions = sync_message_mentions(message)

            # Update conversation activity timestamp.

            conversation.save(
                update_fields=["updated_at"]
            )

            # Find the other participants.

            recipient_ids = list(
                conversation.participants
                .exclude(id=user.id)
                .values_list("id", flat=True)
            )

            # Create a notification outbox event only when
            # there are recipients.

            if recipient_ids:
                outbox = NotificationOutbox.objects.create(
                    message=message,
                    recipient_ids=recipient_ids
                )

                logger.info(
                    "Created outbox event %s for Websocket message %s",
                    outbox.id,
                    message.id
                )

            # Always return the saved message.
            # This must not be inside if recipient_ids.

            message_data = build_message_data(message)

            return {
                "message": message_data,
                "recipient_ids": recipient_ids,
                "created": True
            }

    except IntegrityError:
        # Another request may have created the same message
        #between our initial lookup and the database insert.

        existing_message = get_existing_message()

        if existing_message is None:
            # This was a different database integrity failure.

            raise

        return {
            "message": build_message_data(existing_message),
            "recipient_ids": [],
            "created": False
        }

@database_sync_to_async
def get_existing_message_data(
    conversation_id,
    user,
    client_message_id
):
    if not client_message_id:
        return None

    message = (
        Message.objects.filter(
            conversation_id=conversation_id,
            sender=user,
            client_message_id=client_message_id
        )
        .select_related(
            "sender",
            "reply_to__sender"
        )
        .first()
    )

    if message is None:
        return None

    return {
        "id": message.id,
        "conversation": message.conversation_id,
        "sender": str(message.sender),
        "content": message.content,
        "created_at": message.created_at.isoformat(),
        "reply_to": message.reply_to_id,
        "reply_sender": (
            message.reply_to.sender.username
            if message.reply_to else None
        ),
        "reply_content": (
            message.reply_to.content
            if message.reply_to else None
        )
    }

@database_sync_to_async
def mark_messages_as_read(conversation_id, user):
    unread_messages = Message.objects.filter(
        conversation_id=conversation_id,
        is_deleted=False
    ).exclude(
        sender=user
    ).exclude(
        deleted_for=user
    ).exclude(
        read_receipts__user=user
    )

    message_ids = list(
        unread_messages.values_list("id", flat=True)

    )

    read_records = [
        MessageRead(
            message_id=message_id,
            user=user
        )

        for message_id in message_ids
    ]

    MessageRead.objects.bulk_create(
        read_records,
        ignore_conflicts=True
    )

    # Every read message must also have a delivery receipt.
    # Include previously read messages that might not have
    # received delivery records before this feature

    read_message_ids = MessageRead.objects.filter(
        user=user,
        message__conversation_id=conversation_id
    ).exclude(
        message__delivery_receipts__user=user
    ).values_list(
        "message_id",
        flat=True
    )

    MessageDelivery.objects.bulk_create(
        [
            MessageDelivery(
                message_id=message_id,
                user=user
            )
            for message_id in read_message_ids
        ],
        ignore_conflicts=True
    )

    return message_ids

@database_sync_to_async
def mark_messages_as_delivered(
    conversation_id,
    user,
    message_ids
):
    # Only acknowledge valid messages belongong to this conversation.

    messages = Message.objects.filter(
        conversation_id=conversation_id,
        id__in=message_ids,
        is_deleted=False
    ).exclude(
        sender=user
    ).exclude(
        deleted_for=user
    ).values(
        "id",
        "sender_id"
    )

    valid_messages = list(messages)

    valid_message_ids = [
        message["id"]
        for message in valid_messages
    ]

    if not valid_message_ids:
        return {}

    # Find acknowledgements that already exists.

    existing_ids = set(
        MessageDelivery.objects.filter(
            user=user,
            message_id__in=valid_message_ids
        ).values_list(
            "message_id",
            flat=True
        )
    )

    # Only create records for newly acknowledged messages.

    new_messages = [
        message
        for message in valid_messages
        if message["id"] not in existing_ids
    ]

    MessageDelivery.objects.bulk_create(
        [
            MessageDelivery(
                message_id=message["id"],
                user=user
            )
            for message in new_messages
        ],
        ignore_conflicts=True
    )

    # Group message IDs by their original sender.
    # This allows us to notify only the relevant sender.

    sender_receipts = {}

    for message in new_messages:
        sender_id = message["sender_id"]

        sender_receipts.setdefault(
            sender_id,
            []
        ).append(message["id"])

    return sender_receipts

@database_sync_to_async
def get_unread_message_count(conversation_id, user):
    return Message.objects.filter(
        conversation_id=conversation_id,
        is_deleted=False
    ).exclude(
        sender=user
    ).exclude(
        deleted_for=user
    ).exclude(
        read_receipts__user=user
    ).count()

@database_sync_to_async
def get_missed_messages(conversation_id, user, last_message_id):
    # Confirm that the user belongs to this conversation.

    is_member = Conversation.objects.filter(
        id=conversation_id,
        participants=user
    ).exists()

    if not is_member:
        return None

    # Do not synchronize messages from a blocked private conversation.

    other_user_ids = list(
        Conversation.objects.filter(
            id=conversation_id
        ).exclude(
            participants=user
        ).values_list(
            "participants__id",
            flat=True
        )
    )

    if len(other_user_ids) == 1:
        is_blocked = UserBlock.objects.filter(
            Q(blocker=user, blocked_id=other_user_ids[0])
            | Q(blocker_id=other_user_ids[0], blocked=user)
        ).exists()

        if is_blocked:
            return None

    # Retrieve messages created after the client's last received message.

    messages = list(Message.objects.filter(
        conversation_id=conversation_id,
        id__gt=last_message_id,
        is_deleted=False
    ).exclude(
        deleted_for=user
    ).select_related(
        "sender",
        "reply_to__sender",
    ).order_by("id")[:101]
    )

    has_more = len(messages) > 100
    messages = messages[:100]

    serialized_messages = [
        {
            "id": message.id,
            "conversation": message.conversation_id,
            "sender": str(message.sender),
            "content": message.content,
            "created_at": message.created_at.isoformat(),
             # Reply information

             "reply_to": message.reply_to_id,
             "reply_sender": (
                 message.reply_to.sender.username
                 if message.reply_to
                 else None
             ),
             "reply_content": (
                 message.reply_to.content if message.reply_to
                 else None
             ),
             "mentions": [
                 {
                     "id": mention.user_id,
                     "username": mention.user.username,
                     "display_name": (
                         mention.user.get_full_name().strip()
                         or mention.user.username
                     )
                 }
                 for mention in message.mentions.select_related("user").all()
             ]
        }
        for message in messages
    ]

    return {
        "messages": serialized_messages,
        "has_more": has_more
    }

class ChatConsumer(AsyncWebsocketConsumer):
    async def connect(self):
    
    # Keep the rest of your existing code.
        self.user = self.scope["user"]
        self.conversation_id = self.scope["url_route"]["kwargs"]["conversation_id"]
        self.room_group_name = f"chat_{self.conversation_id}"

        # reject unauthenticated users
        if isinstance(self.user, AnonymousUser) or not self.user.is_authenticated:
            await self.close(code=4401)
            return

        is_member = await is_conversation_participant(
            self.conversation_id,
            self.user
        )

        if not is_member:
            await self.close(code=4403)
            return

        # reject blocked one-to-one conversations.

        is_blocked = await is_blocked_in_private_conversation(
            self.conversation_id,
            self.user
        )

        if is_blocked:
            await self.close(
                code=4403
            )

            return

        await self.channel_layer.group_add(
            self.room_group_name,
            self.channel_name
        )

        await self.accept()

        logger.info(
            "WebSocket connected: user=%s conversation=%s",
            self.user.id,
            self.conversation_id
        )

        await self.send(text_data=json.dumps({
            "type": "connection_established",
            "conversation_id": self.conversation_id,
            "message": "Successfully connected to conversation"
        }))

    async def receive(self, text_data):
        try:
            data = json.loads(text_data)
        except json.JSONDecodeError:
            await self.send(text_data=json.dumps({
                "type": "error",
                "message": "Invalid JSON format."
            }))
            return
        message_type = data.get("type", "message")

        # Recheck blocking for every interaction.
        # This also protects connections established before a block was created.

        is_blocked = await is_blocked_in_private_conversation(
            self.conversation_id,
            self.user
        )

        if is_blocked:
            await self.close(code=4403)
            return

        client_message_id = data.get("client_message_id")

        async def send_message_error(
                message,
                code=None,
                retry_after=None
        ):
            response = {
                "type": "error",
                "message": message,
                "client_message_id": client_message_id,
            }

            if code is not None:
                response["code"] = code

            if retry_after is not None:
                response["retry_after"] = retry_after

            await self.send(text_data=json.dumps(response))

        if message_type == "sync":
            last_message_id = data.get("last_message_id", 0)

            if (
                not isinstance(last_message_id, int)
                or isinstance(last_message_id, bool)
                or last_message_id < 0
            ):
                await self.send(text_data=json.dumps({
                    "type": "error",
                    "message": "Invalid last_massage_id."
                }))

                return
            await self.sync_messages(last_message_id)
            return

        if message_type == "read":
            await self.mark_as_read()
            return

        if message_type == "delivered":
            message_ids = data.get("message_ids")

            if (
                not isinstance(message_ids, list)
                or not message_ids
                or len(message_ids) > 100
                or any(
                    not isinstance(message_id, int)
                    or isinstance(message_id, bool)
                    or message_id <= 0
                    for message_id in message_ids
                )
            ):
                await self.send(text_data=json.dumps({
                    "type": "error",
                    "message": "Invalid delivery acknowledgement."
                }))

                return

            # Confirm membership again before processing acknowledgement.
            is_member = await is_conversation_participant(
                self.conversation_id,
                self.user
            )

            if not is_member:
                await self.close(code=4403)
                return

            sender_receipts = await mark_messages_as_delivered(
                self.conversation_id,
                self.user,
                list(set(message_ids))
            )

            # Notify each original sender separately.

            for sender_id, delivered_ids in sender_receipts.items():
                await self.channel_layer.group_send(
                    self.room_group_name,
                    {
                        "type": "message_delivered",
                        "sender_id": sender_id,
                        "user": str(self.user),
                        "conversation_id": self.conversation_id,
                        "message_ids": delivered_ids,
                        "count": len(delivered_ids)
                    }
                )

            return

        if message_type == "typing":
            print("TYPING EVENT RECEIVED")
            is_typing = data.get("is_typing", False)

            if not isinstance(is_typing, bool):
                await self.send(text_data = json.dumps({
                    "type": "error",
                    "message": "Invalid typing status."
                }))

                return
            await self.channel_layer.group_send(
                self.room_group_name,
                {
                    "type": "typing_indicator",
                    "user": str(self.user),
                    "is_typing": is_typing
                }
            )

            return

        reply_to_id = data.get("reply_to")

        if reply_to_id is not None:
            if (
                not isinstance(reply_to_id, int)
                or isinstance(reply_to_id, bool)
                or reply_to_id <= 0
            ):
                await send_message_error(
                    "Invalid reply message ID"
                )

                return
        
        content = data.get("message", "")
        if not isinstance(content, str) or not content.strip():
            await send_message_error(
                "Message cannot be empty."
            )
            return
        if len(content) > 5000:
            await send_message_error(
                "Message exceeds 5000 characters."
            )
            return
        # verify membership again before saving
        is_member = await is_conversation_participant(
            self.conversation_id,
            self.user
        )
        if not is_member:
            await self.close(code=4403)
            return

        # Check for an already saved message before rate limiting.
        # A retry with the same ID must recover its acknowledgement,
        # even if the user has reached the message rate limit.

        existing_message = await get_existing_message_data(
            self.conversation_id,
            self.user,
            client_message_id
        )

        if existing_message is not None:
            await self.send(
                text_data=json.dumps({
                    "type": "chat_message",
                    "message": existing_message,
                    "client_message_id": client_message_id
                })
            )

            return 

        # Rate-limit new message sends.
        # Typing, read receipts, and sync events are not limited here.

        try:
            allowed, retry_after = (
                await check_message_rate_limit(self.user.id)
            )

        except RateLimitBackendUnavailable:
            logger.exception(
                "Redis rate-limit check failed for user=%s",
                self.user.id
            )

            await send_message_error(
                (
                    "Message sending is temporarily unavailable. "
                    "Please try again."
                ),
                code = "rate_limit_unavailable",
            )

            return

        if not allowed:
            await send_message_error(
                (
                    "You're sending messages too quickly. "
                    "Please wait before sending another message."
                ),
                code = "message_rate_limited",
                retry_after=retry_after
            )

            return

        saved = await save_message(
            self.conversation_id,
            self.user,
            content.strip(),
            reply_to_id,
            client_message_id
        )

        if "error" in saved:
            await send_message_error(
                saved["error"]
            )

            return

        # A concurrent request may have created this message
        # after our initial lookup. Acknowledge it directly.

        if not saved["created"]:
            await self.send(
                text_data=json.dumps({
                    "type": "chat_message",
                    "message": saved["message"],
                    "client_message_id": client_message_id
                })
            )

            return

        # Only newly created messages are broadcast

        await self.channel_layer.group_send(
            self.room_group_name,
            {
                "type": "chat_message",
                "message": saved["message"],
                "client_message_id": client_message_id,
            }
        )

        # only newly created messages trigger notification dispatch.

        if saved["recipient_ids"]:
            try:
                dispatch_pending_notification_outbox.delay()
                logger.info(
                    "Notification outbox dispatcher triggered "
                    "for WebSocket message in conversation %s",
                    self.conversation_id
                )
            except Exception:
                logger.exception(
                    "Failed to trigger notification outbox dispatcher "
                    "for conversation %s",
                    self.conversation_id
                )

    async def sync_messages(self, last_message_id):
        result = await get_missed_messages(
            self.conversation_id,
            self.user,
            last_message_id
        )

        if result is None:
            await self.close(code=4403)
            return

        messages = result["messages"]

        next_cursor = (
            messages[-1]["id"]
            if messages
            else last_message_id
        )

        await self.send(text_data=json.dumps({
            "type": "sync_batch",
            "conversation_id": self.conversation_id,
            "messages": messages,
            "next_cursor": next_cursor,
            "has_more": result["has_more"]
        }))

    async def typing_indicator(self, event):
        print("BROADCASTING TYPING EVENT:", event)
        # dont send the typing indicator back to the sender
        if event["user"] == str(self.user):
            return
        
        await self.send(text_data=json.dumps({
            "type": "typing",
            "user": event["user"],
            "is_typing": event["is_typing"]
        }))

    async def chat_message(self, event):
        await self.send(text_data = json.dumps({
            "type": "chat_message",
            "message": event["message"],
            "client_message_id": event.get("client_message_id"),
        }))

    async def message_edited(self, event):
        await self.send(
            text_data=json.dumps({
                "type": "message_edited",
                "message": event["message"]
            })
        )

    async def message_deleted(self, event):
        await self.send(
            text_data=json.dumps({
                "type": "message_deleted",
                "message_id": event["message_id"],
                "conversation_id": self.conversation_id
            })
        )

    async def message_expired(self, event):
        await self.send(
            text_data= json.dumps({
                "type": "message_expired",
                "message_id": event["message_id"],
                "conversation_id": self.conversation_id
            })
        )

    async def reaction_updated(self, event):
        await self.send(
            text_data=json.dumps({
                "type": "reaction_updated",
                "message_id": event["message_id"],
                "conversation_id": event["conversation_id"],
                "reactions": event["reactions"]
            })
        )

    async def pin_updated(self, event):
        await self.send(
            text_data=json.dumps({
                "type": "pin_updated",
                "conversation_id": event["conversation_id"],
                "message_id": event["message_id"],
                "is_pinned": event["is_pinned"],
                "pinned_at": event["pinned_at"],
                "pinned_by": event["pinned_by"]
            })
        )

    async def poll_created(self, event):
        await self.send(
            text_data = json.dumps({
                "type": "poll_created",
                "poll": event["poll"],
            })
        )

    async def poll_updated(self, event):
        await self.send(
            text_data = json.dumps({
                "type": "poll_updated",
                "poll": event["poll"]
            })
        )

    async def poll_closed(self, event):
        await self.send(
            text_data=json.dumps({
                "type": "poll_closed",
                "poll": event["poll"],
            })
        )

    async def disconnect(self, close_code):
        if hasattr(self, "room_group_name"):
            await self.channel_layer.group_discard(
                self.room_group_name,
                self.channel_name
            )

            logger.info(
                "WebSocket disconnected: user=%s conversation=%s close_code=%s",
                self.user.id if hasattr(self, "user") else None,
                getattr(self, "conversation_id", None),
                close_code
            )

    async def mark_as_read(self):
        message_ids = await mark_messages_as_read(
            self.conversation_id,
            self.user
        )

        unread_count = await get_unread_message_count(
            self.conversation_id,
            self.user
        )

        await self.channel_layer.group_send(
            self.room_group_name,
            {
                "type": "read_receipt",
                "user": str(self.user),
                "conversation_id": self.conversation_id,
                "message_ids": message_ids,
                "count": len(message_ids),
                "unread_count": unread_count
            }
        )

    async def read_receipt(self, event):
        await self.send(
            text_data=json.dumps({
                "type": "read_receipt",
                "user": event["user"],
                "conversation_id": event["conversation_id"],
                "message_ids": event["message_ids"],
                "count": event["count"],
                "unread_count": event["unread_count"]
            })
        )

    async def message_delivered(self, event):
        # Only the original sender should receive this event.

        if self.user.id != event["sender_id"]:
            return

        await self.send(
            text_data=json.dumps({
                "type": "message_delivered",
                "user": event["user"],
                "conversation_id": event["conversation_id"],
                "message_ids": event["message_ids"],
                "count": event["count"]
            })
        )

