import os
import secrets

from django.contrib.auth import get_user_model
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import AllowAny, IsAuthenticated

from rest_framework import status

from rest_framework.exceptions import ValidationError
from redis.exceptions import RedisError
import time

from chat.models import Conversation
from .models import UserPresence
from .presence import connection_key, redis_client

User = get_user_model()

class AdminBootstrapView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        #Get the bootstrap secret from environment variables

        bootstrap_token = os.getenv("ADMIN_BOOTSTRAP_TOKEN")

        if not bootstrap_token:
            return Response(
                {
                    "error":"Administrator setup is disabled."
                }
            )

        # verify the supplied token
        supplied_token = request.headers.get(
            "X-Admin-Bootstrap-Token", ""
        )
        if not secrets.compare_digest(
            bootstrap_token,
            supplied_token
        ):
            return Response({"error": "Invalid authorization Token"}, status=status.HTTP_403_FORBIDDEN)

        # prevent creation of duplicate administrators
        if User.objects.filter(is_superuser=True).exists():
            return Response(
                {
                    "error": "An administrator already exists."
                }, status=status.HTTP_409_CONFLICT
            )
        username = request.data.get("username")
        email = request.data.get("email", "")
        password = request.data.get("password")

        if not username or not password:
            return Response(
                {"error": "Username and password are required."},
                status = status.HTTP_400_BAD_REQUEST
            )

        if len(password) < 12:
            return Response(
                {
                    "error": "Password must contain atleast 12 characters."
                },
                status=status.HTTP_400_BAD_REQUEST
            )
        if User.objects.filter(username=username).exists():
            return Response(
                {"error": "Username already exists."},
                status=status.HTTP_409_CONFLICT
            )
        User.objects.create_superuser(
            username=username,
            email=email,
            password=password
        )
        return Response(
            {"message": "Administrator created successfully."},
            status=status.HTTP_201_CREATED
        )

class CurrentUserView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response({
            "id": request.user.id,
            "username": request.user.username,
            "email": request.user.email,
            "is_staff": request.user.is_staff,
        })

class UserPresenceView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        # Read the requested user IDs.

        raw_user_ids = request.query_params.get("user_ids", "")

        if not raw_user_ids:
            return Response(
                {"error": "Provide atleast one user ID."},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            user_ids = {
                int(user_id.strip())
                for user_id  in raw_user_ids.split(",")
            }

            if not user_ids or min(user_ids) <= 0:
                raise ValueError

        except ValueError:
            return Response(
                {"error": "User IDs must be positive integers."},
                status=status.HTTP_400_BAD_REQUEST
            )

        if len(user_ids) > 100:
            return Response(
                {"error": "You can request a maximum of 100 users."},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Find users who share conversations with the requester.

        shared_user_ids = set(
            Conversation.objects.filter(
                participants__id=request.user.id
            ).filter(
                participants__id__in = user_ids
            ).values_list(
                "participants__id",
                flat=True
            ).distinct()
        )

        # Users can always request their own presence.

        public_online_ids = set(
            UserPresence.objects.filter(
                user_id__in=user_ids,
                online_visibility=UserPresence.Visibility.EVERYONE
            ).values_list("user_id", flat=True)

        )

        public_last_seen_ids = set(
            UserPresence.objects.filter(
                user_id__in=user_ids,
                last_seen_visibility=UserPresence.Visibility.EVERYONE
            ).values_list("user_id", flat=True)
        )

        allowed_user_ids = (
            shared_user_ids
            | public_online_ids
            | public_last_seen_ids
            | {request.user.id}
        )

        # Reject IDs that are not accessible.

        if not user_ids.issubset(allowed_user_ids):
            return Response(
                {"error": "You cannot access one or more requested users."},
                status=status.HTTP_403_FORBIDDEN
            )

        # Retrieve stored presense preferences.

        presences = UserPresence.objects.filter(
            user_id__in=user_ids
        ).in_bulk(field_name="user_id")

        now_ms = int(time.time() * 1000 )

        results = []

        try:
            for user_id in user_ids:
                presence = presences.get(user_id)

                # Apply visibility if no presence record exists.

                online_visibility = (
                    presence.online_visibility
                    if presence else UserPresence.Visibility.CONVERSATIONS
                )

                last_seen_visibility = (
                    presence.last_seen_visibility
                    if presence else UserPresence.Visibility.CONVERSATIONS
                )

                #Determine wheather the requester can see online status.

                can_see_online = (
                    user_id == request.user.id or online_visibility == UserPresence.Visibility.EVERYONE
                    or (
                        online_visibility == UserPresence.Visibility.CONVERSATIONS and user_id in shared_user_ids
                    )
                )

                # Determine wheather the requester can see last seen

                can_see_last_seen = (
                    user_id == request.user.id
                    or last_seen_visibility ==
                    UserPresence.Visibility.EVERYONE
                    or (
                        last_seen_visibility == 
                        UserPresence.Visibility.CONVERSATIONS
                        and user_id in shared_user_ids
                    )
                )

                online = False

                if can_see_online:
                    active_connections = redis_client.zcount(
                        connection_key(user_id),
                        now_ms,
                        "+inf"
                    )

                    online = active_connections > 0

                last_seen = None

                if can_see_last_seen and presence:
                    last_seen = presence.last_seen

                results.append({
                    "user_id": user_id,
                    "online": online if can_see_online else None,
                    "last_seen": last_seen,
                })

        except RedisError:
            return Response(
                {"error": "Presence service is temporarily unavailable."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE
            )

        return Response({"results": results})

class UserPresenceSettingsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        presence, created = UserPresence.objects.get_or_create(
            user=request.user
        )

        return Response({
            "online_visibility": presence.online_visibility,
            "last_seen_visibility": presence.last_seen_visibility,
        })

    def patch(self, request):
        presence, created = UserPresence.objects.get_or_create(
            user=request.user
        )

        allowed_fields = {
            "online_visibility",
            "last_seen_visibility",
        }

        submitted_fields = set(request.data.keys())

        # Reject unsupported fields.

        invalid_fields = submitted_fields - allowed_fields

        if invalid_fields:
            return Response(
                {
                    "error": "Unsupported fields.",
                    "fields": list(invalid_fields),
                },

                status=status.HTTP_400_BAD_REQUEST
            )

        if not submitted_fields:
            return Response(
                {
                    "error": "Provide atleast one setting to update."
                },

                status = status.HTTP_400_BAD_REQUEST,
            )

        # Validate each submitted visibility value.

        valid_visibility_values = {
            choice[0]
            for choice in UserPresence.Visibility.choices
        }

        for field in submitted_fields:
            value = request.data[field]

            if value not in valid_visibility_values:
                return Response(
                    {
                        "error": f"Invalid value for {field}.",
                        "allowed_values": list(valid_visibility_values),
                    },

                    status=status.HTTP_400_BAD_REQUEST,
                )

        for field in submitted_fields:
            setattr(presence, field, request.data[field])

            presence.save(
                update_fields=[
                    *submitted_fields,
                    "updated_at"
                ]
            )

        return Response({
            "message": "Presence settings updated successfully.",
            "online_visibility": presence.online_visibility,
            "last_seen_visibility": presence.last_seen_visibility,
        })