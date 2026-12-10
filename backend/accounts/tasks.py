import logging

from asgiref.sync import async_to_sync
from celery import shared_task
from channels.layers import get_channel_layer
from django.utils import timezone
from redis.exceptions import RedisError

from .models import UserPresence
from .presence import (
    cleanup_expired_connections,
    redis_client
)

logger = logging.getLogger(__name__)

def get_user_presence_audience(user_id):
    """
    Get users who share conversations with this user.
    """

    from chat.models import Conversation

    return list(
        Conversation.objects.filter(
            participants__id=user_id
        ).values_list(
            "participants__id",
            flat=True,
        ).distinct()
    )

def mark_user_offline(user_id):
    """
    Update the user's last_seen timestamp.
    """

    presence, _ = UserPresence.objects.get_or_create(
        user_id=user_id
    )

    presence.last_seen = timezone.now()

    presence.save(
        update_fields=["last_seen", "updated_at"]
    )

    return presence.last_seen.isoformat()

def broadcast_offline(user_id, last_seen):
    """
    Broadcast an offline event according to the user's
    online visibility preference.
    """

    presence, _ = UserPresence.objects.get_or_create(
        user_id=user_id
    )

    visibility = presence.online_visibility

    if visibility == UserPresence.Visibility.NOBODY:
        return

    event = {
        "type": "presence_update",
        "user_id": user_id,
        "online": False,
        "last_seen": last_seen,
    }

    channel_layer = get_channel_layer()

    if visibility == UserPresence.Visibility.EVERYONE:
        async_to_sync(channel_layer.group_send)(
            "presence_global",
            {
                "type": "presence_event",
                "data": event,
            },
        )

    elif visibility == UserPresence.Visibility.CONVERSATIONS:
        audience = get_user_presence_audience(user_id)

        for participant_id in set(audience):
            if participant_id == user_id:
                continue

            async_to_sync(channel_layer.group_send)(
                f"presence_user_{participant_id}",
                {
                    "type": "presence_event",
                    "data": event,
                },
            )

@shared_task
def cleanup_stale_presence_connections():
    """
    Find expired presence connections and mark users offline.
    A user id amrked offline only when all their connections have expired.
    """

    processed_users = 0

    try:
        connection_keys = redis_client.scan_iter(
            match="presence:user:*:connections",
            count=100,
        )

        for raw_key in connection_keys:
            key = (
                raw_key.decode()

                if isinstance(raw_key, bytes)
                else raw_key
            )

            try:
                user_id = int(key.split(":")[2])

                become_offline = cleanup_expired_connections(
                    user_id
                )

                if not become_offline:
                  
                    continue

                last_seen = mark_user_offline(user_id)
                broadcast_offline(user_id, last_seen)

                processed_users += 1

                logger.info(
                    "Marked user %s offline after connection expiry",
                    user_id,
                )

            except Exception:
                logger.exception(
                    "Failed to clean up presence for Redis key %s",
                    key,
                )
    except RedisError:
        logger.exception(
            "Redis unavailable during stale presence cleanup"
        )

    return processed_users