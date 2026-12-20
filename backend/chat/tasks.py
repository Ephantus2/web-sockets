import logging

from celery import shared_task
from django.db import transaction
from django.utils import timezone

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer

from .models import ScheduledMessage, Message, Story, calculate_message_expiry
from .serializers import MessageSerializer

from notifications.models import NotificationOutbox

import cloudinary.uploader


logger = logging.getLogger(__name__)

def broadcast_scheduled_message(
        conversation_id,
        message_data,
        has_recipients,
):
    """
    Broadcast a delivery message and dispatch its notifications.
    This function runs after the database transaction commits.
    """

    channel_layer = get_channel_layer()

    if channel_layer is not None:
        try:
            async_to_sync(channel_layer.group_send)(
                f"chat_{conversation_id}",
                {
                    "type": "chat_message",
                    "message": message_data,
                }
            )

        except Exception:
            logger.exception(
                "Failed to broadcast scheduled message "
                "in conversation %s.",
                conversation_id
            )

    if has_recipients:
        try:
            from notifications.tasks import (
                dispatch_pending_notification_outbox
            )

            dispatch_pending_notification_outbox.delay()

        except Exception:
            logger.exception(
                "Failed to dispatch notification outbox "
                "for scheduled message in conversation %s.",
                conversation_id
            )

@shared_task
def deliver_due_scheduled_messages(batch_size=50):
    """
    Deliver scheduled messages whose delivery time has arrived.

    Row locking prevents concurrent Celery worker from
    delivering the same scheduled message.
    """

    due_ids = list(
        ScheduledMessage.objects.filter(
            status=ScheduledMessage.Status.PENDING,
            scheduled_for__lte=timezone.now(),
        )
        .order_by("scheduled_for", "id")
        .values_list("id", flat=True)[:batch_size]
    )

    delivered_count = 0

    for scheduled_id in due_ids:
        with transaction.atomic():
            scheduled = (
                ScheduledMessage.objects.select_for_update(skip_locked=True)
                .select_related(
                    "conversation",
                    "sender",
                )
                .filter(
                    id=scheduled_id,
                    status=ScheduledMessage.Status.PENDING,
                    scheduled_for__lte=timezone.now(),
                )
                .first()
            )

            if scheduled is None:
                continue

            conversation = scheduled.conversation
            sender = scheduled.sender

            recipient_ids = list(
                conversation.participants
                .exclude(id=sender.id)
                .values_list("id", flat=True)
            )

            # Create or retrieve the actual chat message
            # The stable client_message_id protects against
            # duplicate message creation

            message, created = Message.objects.get_or_create(
                conversation=conversation,
                sender=sender,
                client_message_id=str(
                    scheduled.client_message_id
                ),
                defaults={
                    "content": scheduled.content,
                    "expires_at": calculate_message_expiry(conversation)
                },
            )

            # Update conversation activity.

            conversation.updated_at = timezone.now()

            conversation.save(
                update_fields=["updated_at"]
            )

            # Create the notification outbox event.

            if recipient_ids:
                NotificationOutbox.objects.get_or_create(
                    message=message,
                    defaults={
                        "recipient_ids": recipient_ids,
                    },
                )

            # Mark the scheduled message as delivered.

            scheduled.status = ScheduledMessage.Status.SENT
            scheduled.sent_message = message
            scheduled.sent_at = timezone.now()


            scheduled.save(
                update_fields=[
                    "status",
                    "sent_message",
                    "sent_at",
                    "updated_at"
                ]
            )

            # Serialize before leaving the transaction.

            message_data = MessageSerializer(message).data

            transaction.on_commit(
                lambda conversation_id=conversation.id,
                data = message_data,
                has_recipients=bool(recipient_ids) : (
                    broadcast_scheduled_message(
                        conversation_id,
                        data,
                        has_recipients
                    )
                )
            )

            delivered_count += 1

            logger.info(
                "Delivered scheduled message %s "
                "as message %s in conversation %s.",
                scheduled.id,
                message.id,
                conversation.id
            )

    return delivered_count

@shared_task
def delete_expired_stories(batch_size=100):
    """
    Delete expired stories from Cloudinary and the database.
    Failed Cloudinary deletions leave their database records
    intact so a future cleanup can retry them
    """

    expired_stories = Story.objects.filter(
        expires_at__lte=timezone.now()
    ).order_by(
        "expires_at",
        "id"
    )[:batch_size]

    deleted_count = 0
    failed_count = 0

    for story in expired_stories:

        resource_type = (
            "video"
            if story.media_type == Story.MediaType.VIDEO
            else "image"
        )

        try:
            result = cloudinary.uploader.destroy(
                story.public_id,
                resource_type=resource_type
            )

            if result.get("result") not in ("ok", "not found"):
                failed_count += 1
                logger.error(
                    "Cloudinary refused to delete expired story %s: %s",
                    story.id,
                    result
                )

                continue

            story.delete()
            deleted_count += 1

        except Exception:
            failed_count += 1

            logger.exception(
                "Failed to clean up expired story %s.",
                story.id
            )

    logger.info(
        "Expired story cleanup completed."
        "Deleted: %s, Failed: %s",
        deleted_count,
        failed_count
    )

    return {
        "deleted": deleted_count,
        "failed": failed_count
    }

def broadcast_expired_messages(expired_messages):
    """
    Notify connected users that expired messages have been deleted.
    """

    channel_layer = get_channel_layer()

    if channel_layer is None:
        return

    for conversation_id, message_id in expired_messages:
        try:
            async_to_sync(channel_layer.group_send)(
                f"chat_{conversation_id}",
                {
                    "type": "message_expired",
                    "message_id": message_id,
                }
            )

        except Exception:
            logger.exception(
                "Failed to broadcast expiry of message %s"
                "in conversation %s",
                message_id,
                conversation_id
            )

@shared_task
def delete_expired_messages(batch_size=500):
    """
    Delete expired messages in batches and notify connected users.
    """

    now = timezone.now()

    with transaction.atomic():
        expired_messages = list(
            Message.objects.select_for_update(
                skip_locked=True
            )
            .filter(
                expires_at__lte=now
            )
            .order_by(
                "expires_at",
                "id"
            )
            .values_list(
                "conversation_id",
                "id"
            )[:batch_size]
        )

        if not expired_messages:
            return 0

        message_ids = [
            message_id
            for conversation_id, message_id in expired_messages
        ]

        Message.objects.filter(
            id__in=message_ids
        ).delete()

        transaction.on_commit(
            lambda: broadcast_expired_messages(
                expired_messages
            )
        )

    logger.info(
        "Deleted %s expired messages.",
        len(expired_messages)
    )

    return len(expired_messages)