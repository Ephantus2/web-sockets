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
from django.db.models import Q

from chat.models import Conversation
from .models import UserPresence, UserBlock
from .presence import connection_key, redis_client

from rest_framework.throttling import ScopedRateThrottle
from rest_framework_simplejwt.tokens import RefreshToken
from .serializers import RegisterSerializer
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

class RegisterView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "registration"

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)

        serializer.is_valid(raise_exception=True)

        user = serializer.save()

        refresh = RefreshToken.for_user(user)

        return Response(
            {
                "access": str(refresh.access_token),
                "refresh": str(refresh),
                "user": {
                    "id": user.id,
                    "username": user.username,
                    "email": user.email,
                    "is_staff": user.is_staff,
                }
            },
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

class UserSearchView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        query = request.query_params.get("search", "").strip()

        if len(query) < 2:
            return Response(
                {"result": []},
                status=status.HTTP_200_OK
            )

        users = User.objects.filter(
            Q(username__icontains=query)
            | Q(first_name__icontains=query)
            |Q(last_name__icontains=query)
        ).exclude(
            id=request.user.id
        ).order_by("username")[:20]

        results = [
            {
                "id": user.id,
                "username": user.username,
                "display_name": (
                    user.get_full_name().strip()
                    or user.username
                ),

            }
            for user in users
        ]

        return Response({"results": results})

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

        # Find users involved in a block withe the requester.
        # Blocking works in both directions

        blocked_by_requester = set(
            UserBlock.objects.filter(
                blocker=request.user,
                blocked_id__in=user_ids
            ).values_list("blocked_id", flat=True)
        )

        blocked_requester = set(
    UserBlock.objects.filter(
        blocked=request.user,
        blocker_id__in=user_ids,
    ).values_list("blocker_id", flat=True)
)



        blocked_user_ids = blocked_by_requester | blocked_requester

        print(
    "\nBLOCK DEBUG:",
    {
        "requester_id": request.user.id,
        "requested_ids": user_ids,
        "blocked_by_requester": blocked_by_requester,
        "blocked_requester": blocked_requester,
        "blocked_user_ids": blocked_user_ids,
    }
)

        allowed_user_ids = (
            shared_user_ids
            | public_online_ids
            | public_last_seen_ids
            | blocked_user_ids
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
                    user_id not in blocked_user_ids and (
                        user_id == request.user.id
                        or online_visibility == UserPresence.Visibility.EVERYONE
                        or (
                            online_visibility == UserPresence.Visibility.CONVERSATIONS
                            and user_id in shared_user_ids
                        )
                    )
                )

                # Determine wheather the requester can see last seen

                can_see_last_seen = (
                    user_id not in blocked_user_ids and (
                        user_id == request.user.id
                        or last_seen_visibility == UserPresence.Visibility.EVERYONE
                        or (
                            last_seen_visibility == UserPresence.Visibility.CONVERSATIONS
                            and user_id in shared_user_ids
                        )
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

class UserBlockListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        blocks = UserBlock.objects.filter(
            blocker=request.user
        ).select_related("blocked")

        results = [
            {
                "user_id": block.blocked.id,
                "username": block.blocked.get_username(),
                "display_name": (
                    block.blocked.get_full_name()
                    or
                    block.blocked.get_username()
                ),
                "blocked_at": block.created_at,
            }
            for block in blocks
        ]

        return Response({"results": results})

    def post(self, request):
        user_id = request.data.get("user_id")

        try:
            user_id = int(user_id)

        except (TypeError, ValueError):
            return Response(
                {"error": "A valid user_id is required."},
                status=status.HTTP_400_BAD_REQUEST
            )

        if user_id <= 0:
            return Response(
                {"error": "A valid user_id is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if user_id == request.user.id:
            return Response(
                {"error": "You cannot block yourself."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        blocked_user = User.objects.filter(
            id=user_id
        ).first()

        if not blocked_user:
            return Response(
                {"error": "User not found."},
                status = status.HTTP_404_NOT_FOUND
            )

        block, created = UserBlock.objects.get_or_create(
            blocker=request.user,
            blocked=blocked_user,
        )

        return Response(
            {
                "message": (
                    "User blocked successfully."

                    if created else "User is already blocked."
                ),

                "user_id": blocked_user.id,
            },

            status=(status.HTTP_201_CREATED
                    if created else status.HTTP_200_OK
                    ),
        )

class UserUnblockView(APIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request, user_id):
        UserBlock.objects.filter(
            blocker=request.user,
            blocked_id=user_id
        ).delete()

        return Response(
            {"message": "User unblocked successfully."},
            status=status.HTTP_200_OK,
        )