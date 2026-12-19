from datetime import timedelta

from celery import shared_task
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from channels.layers import get_channel_layer
from asgiref.sync import async_to_sync

from chat.models import Message, ConversationMute, MessageMention
from .models import Notification, NotificationOutbox, NotificationPreference

import logging

logger = logging.getLogger(__name__)

User = get_user_model()

@shared_task
def create_message_notifications(message_id, recipient_ids, outbox_id=None):

    # STEP 1: Acquire a processing lease.

    if outbox_id is not None:

        with transaction.atomic():

            try:
                outbox = (
                    NotificationOutbox.objects
                    .select_for_update()
                    .get(id=outbox_id)
                )

            except NotificationOutbox.DoesNotExist:
                logger.warning(
                    "Outbox event %s no longer exists.",
                    outbox_id
                )
                return 0

            # A completed or permanently failed event
            # must not be processed again.

            if (
                outbox.completed_at is not None
                or outbox.failed_at is not None
            ):
                return 0

            # Prevent another worker from processing an
            # event that already has an active lease.

            lease_before = timezone.now() - timedelta(minutes=6)

            if (
                outbox.processing_at is not None
                and outbox.processing_at >= lease_before
            ):
                logger.info(
                    "Outbox event %s is already being processed.",
                    outbox_id
                )
                return 0

            # Acquire or renew the processing lease.

            outbox.processing_at = timezone.now()

            outbox.save(
                update_fields=["processing_at"]
            )

    # STEP 2: Process the notification event.

    try:

        message = Message.objects.select_related(
            "sender",
            "conversation"
        ).get(id=message_id)

        mentioned_user_ids = set(
            MessageMention.objects.filter(
                message=message
            ).values_list("user_id", flat=True)
        )

        muted_user_ids = set(
            ConversationMute.objects.filter(
                conversation=message.conversation,
                user_id__in=recipient_ids,

            ).values_list("user_id", flat=True)
        )

        eligible_recipient_ids = [
            recipient_id
            for recipient_id in recipient_ids
            if recipient_id not in muted_user_ids
        ]

        notifications = []

        # Load all existing preferences in one query
        # missing preference records use the default: enabled

        preferences_by_user = {
            preference.user_id: preference
            for preference in NotificationPreference.objects.filter(
                user_id__in=eligible_recipient_ids
            )
        }

        # create or retrieve notifications transactionally

        with transaction.atomic():
            for recipient in User.objects.filter(
                id__in=eligible_recipient_ids
            ):
                is_story_reply = (
                    message.story_reply_to_id is not None
                )

                is_mentioned = (
                    recipient.id in mentioned_user_ids
                )


                preference = preferences_by_user.get(
                    recipient.id
                )

                # STORY REPLY takes priority over mentions.

                if is_story_reply:
                    if (
                        preference is not None
                        and not preference.story_reply_notifications
                    ):
                        continue

                    notification_type = "STORY_REPLY"

                    notification_title = (
                        f"{message.sender} replied to your story"
                    )

                    notification_message = message.content[:200]

                    # A mention can fall back to an ordinary message.

                elif is_mentioned:
                    # Missing preferences mean notifications are enabled.

                    if (
                        preference is None
                        or preference.mention_notifications
                    ):
                        notification_type = "MENTION"

                        notification_title = (
                            f"{message.sender} mentioned you."
                        )

                        # If mentions are disabled, fall back to messages
                        # when ordinary message notifications are enabled.

                    elif preference.message_notifications:
                        notification_type = "MESSAGE"

                        notification_title = (
                            f"{message.sender} sent you a message"
                        )

                    else:
                        continue

                    notification_message = message.content[:200]

                # ordinary message

                else:
                    if(preference is not None
                       and not preference.message_notifications):
                        continue

                    notification_type = "MESSAGE"

                    notification_title = (
                        f"{message.sender} sent you a message"
                    )

                    notification_message = message.content[:200]


                notification, created = (
                    Notification.objects.get_or_create(
                        recipient=recipient,
                        source_message=message,
                        defaults={
                            "sender": message.sender,
                            "notification_type": notification_type,
                            "title": notification_title,
                            "message": notification_message,
                            "conversation": message.conversation
                        }
                    )
                )
                notifications.append(notification)

        # STEP 3: Broadcast notifications through WebSockets.
        if notifications:

                channel_layer = get_channel_layer()
        
                if channel_layer is None:
                    raise RuntimeError(
                        "Could not connect to the channel layer."
                    )
        
                for notification in notifications:
                
                    event = {
                        "id": notification.id,
                        "sender": str(notification.sender),
                        "notification_type": notification.notification_type,
                        "title": notification.title,
                        "message": notification.message,
                        "conversation": message.conversation_id,
                        "story_id": None,
                        "is_read": notification.is_read,
                        "created_at": notification.created_at.isoformat()
                    }
        
                    async_to_sync(channel_layer.group_send)(
                        f"user_{notification.recipient_id}_notifications",
                        {
                            "type": "notification_message",
                            "notification": event
                        }
                    )
        
        # STEP 4: Mark the event as successfully completed.

        if outbox_id is not None:

            NotificationOutbox.objects.filter(
                id=outbox_id,
                completed_at__isnull=True,
                failed_at__isnull=True
            ).update(
                completed_at=timezone.now(),
                processing_at=None,
                last_error=""
            )

            logger.info(
                "Outbox event %s completed successfully.",
                outbox_id
            )

        return len(notifications)

    except Exception as error:

        # STEP 5: Release the processing lease after failure.
        #
        # The dispatcher can retry this event later.

        if outbox_id is not None:

            NotificationOutbox.objects.filter(
                id=outbox_id,
                completed_at__isnull=True,
                failed_at__isnull=True
            ).update(
                processing_at=None,
                last_error=str(error)[:2000]
            )

        logger.exception(
            "Failed to process notification outbox event %s",
            outbox_id
        )

        raise

@shared_task
def dispatch_pending_notification_outbox(batch_size=50):

    lease_before = timezone.now() - timedelta(minutes=6)

    # STEP 1: Move exhausted events into the dead-letter state.
    #
    # An event is eligible for dead-lettering when:
    # - It has never been claimed or dispatched.
    # - Its claim expired before successful dispatch.
    # - Its last successful dispatch is older than the lease.

    eligible_events = (
       ( Q(
            claimed_at__isnull=True,
            dispatched_at__isnull=True
        )
        |
        Q(
            dispatched_at__isnull=True,
            claimed_at__lt=lease_before
        )
        |
        Q(
            dispatched_at__lt=lease_before
        )
       ) & (
           Q(processing_at__isnull=True)
           | 
           Q(processing_at__lt=lease_before)
       )
    )

    failed_count = (
        NotificationOutbox.objects
        .filter(
            completed_at__isnull=True,
            failed_at__isnull=True,
            attempts__gte=10
        )
        .filter(eligible_events)
        .update(
            failed_at=timezone.now(),
            last_error=(
                "Maximum dispatch attempts (10) reached "
                "without completion."
            )
        )
    )

    if failed_count:
        logger.warning(
            "%s outbox events moved to dead-letter state",
            failed_count
        )

    # STEP 2: Find events eligible for dispatch.

    pending_ids = list(
        NotificationOutbox.objects
        .filter(
            completed_at__isnull=True,
            failed_at__isnull=True,
            attempts__lt=10
        )
        .filter(eligible_events)
        .order_by("created_at", "id")
        .values_list("id", flat=True)[:batch_size]
    )

    dispatched_count = 0

    # STEP 3: Claim each event inside a short transaction.

    for outbox_id in pending_ids:

        claimed_outbox = None

        with transaction.atomic():

            try:
                outbox = (
                    NotificationOutbox.objects
                    .select_for_update()
                    .get(
                        id=outbox_id,
                        completed_at__isnull=True,
                        failed_at__isnull=True
                    )
                )

            except NotificationOutbox.DoesNotExist:
                continue

            # Recheck eligibility after acquiring the row lock.


            if (
                outbox.dispatched_at is not None
                and outbox.dispatched_at >= lease_before
            ):
                continue

            if (
                outbox.dispatched_at is None
                and outbox.claimed_at is not None
                and outbox.claimed_at >= lease_before
            ):
                continue

            if (
                outbox.processing_at is not None
                and outbox.processing_at >= lease_before
            ):
                continue

            if outbox.attempts >= 10:
                continue

            # Acquire the claim.

            claimed_time = timezone.now()

            outbox.claimed_at = claimed_time
            outbox.attempts += 1

            outbox.save(
                update_fields=[
                    "claimed_at",
                    "attempts"
                ]
            )

            # Preserve task arguments before leaving
            # the transaction.

            claimed_outbox = {
                "id": outbox.id,
                "message_id": outbox.message_id,
                "recipient_ids": outbox.recipient_ids,
            }

        # STEP 4: Dispatch AFTER the transaction commits.
        #
        # Redis communication must not happen while holding
        # the database row lock.

        try:

            create_message_notifications.delay(
                claimed_outbox["message_id"],
                claimed_outbox["recipient_ids"],
                claimed_outbox["id"]
            )

        except Exception as error:

            NotificationOutbox.objects.filter(
                id=claimed_outbox["id"]
            ).update(
                last_error=str(error)[:2000]
            )

            logger.exception(
                "Failed to dispatch outbox event %s",
                claimed_outbox["id"]
            )

        else:

            # Record the actual successful submission time.

            NotificationOutbox.objects.filter(
                id=claimed_outbox["id"]
            ).update(
                dispatched_at=timezone.now(),
                last_error=""
            )

            dispatched_count += 1

            logger.info(
                "Outbox event %s dispatched successfully",
                claimed_outbox["id"]
            )

    return dispatched_count