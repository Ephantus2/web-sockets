import json
import logging

from asgiref.sync import sync_to_async
from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer
from django.utils import timezone
from redis.exceptions import RedisError

from .models import UserPresence
from .presence import (
    HEARTBEAT_INTERVAL,
    register_connection,
    refresh_connection,
    remove_connection,
)

logger = logging.getLogger(__name__)


@database_sync_to_async
def get_presence_audience(user_id):
    """
    Return users who share at least one conversation
    with the given user.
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


@database_sync_to_async
def get_online_visibility(user_id):
    """
    Retrieve the user's online visibility preference.
    """
    presence, _ = UserPresence.objects.get_or_create(
        user_id=user_id
    )

    return presence.online_visibility


@database_sync_to_async
def update_last_seen(user_id):
    """
    Update last_seen when the user has no active connections.
    """
    presence, _ = UserPresence.objects.get_or_create(
        user_id=user_id
    )

    presence.last_seen = timezone.now()

    presence.save(
        update_fields=["last_seen", "updated_at"]
    )

    return presence.last_seen.isoformat()


class PresenceConsumer(AsyncWebsocketConsumer):

    async def connect(self):
        self.user = self.scope["user"]

        if not self.user.is_authenticated:
            await self.close(code=4401)
            return

        self.user_id = self.user.id
        self.connection_id = None
        self.groups_joined = []

        self.global_group = "presence_global"

        try:
            (
                self.connection_id,
                became_online,
            ) = await sync_to_async(
                register_connection,
                thread_sensitive=False,
            )(self.user_id)

            await self.channel_layer.group_add(
                self.global_group,
                self.channel_name,
            )

            self.groups_joined.append(self.global_group)

            audience = await get_presence_audience(self.user_id)

            for participant_id in set(audience):
                if participant_id == self.user_id:
                    continue

                group_name = f"presence_user_{participant_id}"

                await self.channel_layer.group_add(
                    group_name,
                    self.channel_name,
                )

                self.groups_joined.append(group_name)

            await self.accept()

            await self.send(text_data=json.dumps({
                "type": "presence_connected",
                "heartbeat_interval": HEARTBEAT_INTERVAL,
            }))

            if became_online:
                await self.broadcast_presence(online=True)

        except RedisError:
            logger.exception(
                "Redis unavailable while registering presence "
                "for user %s",
                self.user_id,
            )

            await self.close(code=1013)

        except Exception:
            logger.exception(
                "Failed to establish presence connection for user %s",
                self.user_id,
            )

            await self.close(code=1011)

    async def disconnect(self, close_code):
        if not getattr(self, "connection_id", None):
            return

        try:
            became_offline = await sync_to_async(
                remove_connection,
                thread_sensitive=False,
            )(self.user_id, self.connection_id)

            if became_offline:
                last_seen = await update_last_seen(self.user_id)

                await self.broadcast_presence(
                    online=False,
                    last_seen=last_seen,
                )

        except RedisError:
            logger.exception(
                "Redis unavailable while removing presence "
                "connection for user %s",
                self.user_id,
            )

        except Exception:
            logger.exception(
                "Error during presence disconnect for user %s",
                self.user_id,
            )

        for group_name in getattr(self, "groups_joined", []):
            await self.channel_layer.group_discard(
                group_name,
                self.channel_name,
            )

    async def receive(self, text_data=None, bytes_data=None):
        if not text_data:
            return

        try:
            data = json.loads(text_data)

        except json.JSONDecodeError:
            return

        if data.get("type") != "heartbeat":
            return

        try:
            became_online = await sync_to_async(
                refresh_connection,
                thread_sensitive=False,
            )(self.user_id, self.connection_id)

            await self.send(text_data=json.dumps({
                "type": "heartbeat_ack",
            }))

            if became_online:
                await self.broadcast_presence(online=True)

        except RedisError:
            logger.exception(
                "Redis heartbeat failed for user %s",
                self.user_id,
            )

            await self.close(code=1013)

    async def broadcast_presence(self, online, last_seen=None):
        """
        Broadcast status only to recipients permitted by
        the user's online visibility preference.
        """
        visibility = await get_online_visibility(self.user_id)

        if visibility == UserPresence.Visibility.NOBODY:
            return

        event = {
            "type": "presence_update",
            "user_id": self.user_id,
            "online": online,
            "last_seen": last_seen,
        }

        if visibility == UserPresence.Visibility.EVERYONE:
            await self.channel_layer.group_send(
                self.global_group,
                {
                    "type": "presence_event",
                    "data": event,
                },
            )

        elif visibility == UserPresence.Visibility.CONVERSATIONS:
            audience = await get_presence_audience(self.user_id)

            for participant_id in set(audience):
                if participant_id == self.user_id:
                    continue

                await self.channel_layer.group_send(
                    f"presence_user_{participant_id}",
                    {
                        "type": "presence_event",
                        "data": event,
                    },
                )

    async def presence_event(self, event):
        await self.send(text_data=json.dumps(event["data"]))