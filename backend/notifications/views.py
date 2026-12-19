from django.shortcuts import get_object_or_404

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated

from .models import Notification, NotificationPreference
from .serializers import NotificationSerializer, NotificationPreferenceSerializer


class NotificationListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):

        # STEP 1: Retrieve only notifications belonging
        # to the currently authenticated user.

        notifications = Notification.objects.filter(
            recipient=request.user
        ).select_related(
            "sender",
            "conversation"
        )

        # STEP 2: Apply the optional unread filter.

        unread_only = request.query_params.get("unread")

        if unread_only == "true":
            notifications = notifications.filter(
                is_read=False
            )

        # STEP 3: Order consistently and limit the response.

        notifications = notifications.order_by(
            "-created_at",
            "-id"
        )[:50]

        # STEP 4: Serialize the notifications.

        serializer = NotificationSerializer(
            notifications,
            many=True
        )

        return Response(serializer.data)


class NotificationMarkReadView(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request, pk):

        # STEP 1: Retrieve the notification.
        # A user cannot access another user's notification.

        notification = get_object_or_404(
            Notification.objects.select_related(
                "sender",
                "conversation"
            ),
            pk=pk,
            recipient=request.user
        )

        # STEP 2: Update only if it is currently unread.

        if not notification.is_read:

            Notification.objects.filter(
                pk=notification.pk,
                is_read=False
            ).update(
                is_read=True
            )

            notification.is_read = True

        # STEP 3: Return the updated notification.

        serializer = NotificationSerializer(
            notification
        )

        return Response(serializer.data)


class NotificationMarkAllReadView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):

        # Update only unread notifications belonging
        # to the authenticated user.

        update_count = Notification.objects.filter(
            recipient=request.user,
            is_read=False
        ).update(
            is_read=True
        )

        return Response({
            "message": "Notifications marked as read.",
            "updated_count": update_count
        })

class NotificationUnreadCountView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        # Count only unread notofications belonging
        # to the authenticated user.

        unread_count = Notification.objects.filter(
            recipient=request.user,
            is_read=False
        ).count()

        return Response({
            "unread_count": unread_count
        })

class NotificationPreferenceView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        preferences, created = (
            NotificationPreference.objects.get_or_create(
                user=request.user
            )
        )

        serializer = NotificationPreferenceSerializer(
            preferences
        )

        return Response(serializer.data)

    def patch(self, request):
        preferences, created = (
            NotificationPreference.objects.get_or_create(
                user=request.user
            )
        )

        serializer = NotificationPreferenceSerializer(
            preferences,
            data=request.data,
            partial=True
        )

        serializer.is_valid(raise_exception=True)

        serializer.save()

        return Response(serializer.data)