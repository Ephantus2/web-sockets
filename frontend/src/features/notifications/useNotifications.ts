import { useCallback, useEffect, useState } from "react";
import { notificationService } from "./notificationService";
import type { Notification } from "./types";

import { useNotificationSocket } from "./useNotificationSocket";

export function useNotifications() {
    const [notifications, setNotifications] = useState<Notification[]>([]);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState<string | null>(null);
    const [unreadCount, setUnreadCount] = useState(0);


    // Handle notifications received through WebSocket.
    
    const handleIncomingNotification = useCallback((notification: Notification) => {
        let isNewNotification = false;

        setNotifications((previousNotifications) => {
            // Ignore duplicate websocket events

            const alreadyExists = previousNotifications.some((item) => item.id === notification.id)

            if (alreadyExists) {
                return previousNotifications
            }

            isNewNotification = true
            return [
                notification,
                ...previousNotifications
            ].slice(0, 50)
        })

        // Refresh the authoritative count only for a new event

        if (isNewNotification) {
            notificationService.getUnreadCount()
            .then(setUnreadCount)
            .catch((error) => {
                console.error("Failed to refresh unread count:",
                error)
            })
        }
    }, [])

    const {
        isConnected,
        connectionError,
    } = useNotificationSocket(handleIncomingNotification);


    // Fetch notifications from the backend.

    const fetchNotifications = useCallback(async () => {
        try {
            setLoading(true);
            setError(null);

            const [data, count] = await Promise.all([
                notificationService.getNotifications(),
                notificationService.getUnreadCount()
            ])

            setUnreadCount(count)

            setNotifications((previousNotifications) => {

                const existingById = new Map(
                    previousNotifications.map(
                        (notification) => [
                            notification.id,
                            notification
                        ]
                    )
                );

                const fetchedIds = new Set(
                    data.map((notification) => notification.id)
                );

                // Merge fetched notifications with existing state.
                // Preserve locally read notifications.

                const mergedNotifications = data.map((notification) => {
                    const existing = existingById.get(notification.id);

                    if (!existing) {
                        return notification;
                    }

                    return {
                        ...notification,
                        is_read: existing.is_read || notification.is_read,
                    };
                });

                // Preserve notifications received through WebSocket
                // while the API request was running.

                const websocketNotifications = previousNotifications.filter(
                    (notification) => !fetchedIds.has(notification.id)
                );

                return [
                    ...websocketNotifications,
                    ...mergedNotifications
                ].slice(0, 50);
            });

        } catch (error) {
            console.error("Failed to fetch notifications:", error);
            setError("Failed to load notifications.");
        } finally {
            setLoading(false);
        }
    }, []);

    // Recover notifications after WebSocket connection or reconnection.

    useEffect(() => {
        if (isConnected) {
            fetchNotifications();
        }
    }, [isConnected, fetchNotifications]);

    // Mark one notification as read.

    const markAsRead = async (id: number) => {
        try {
            const updatedNotification = await notificationService.markAsRead(id);

            setNotifications((previousNotifications) => previousNotifications.map((notification) => 
            notification.id === id ? updatedNotification : notification))

            // Refresh the count after the read operation

            const count = await notificationService.getUnreadCount()

            setUnreadCount(count)
        } catch (error) {
            console.error(
                "Failed to mark notification as read:",
                error
            )
        }
    }

    // Mark all notifications as read.

    const markAllAsRead = async () => {
        try {
            await notificationService.markAllAsRead();

            setNotifications((previousNotifications) => previousNotifications.map((notification) => ({
                ...notification,
                is_read: true,
            })))
            // All unread notifications have now been marked read

            setUnreadCount(0)
        } catch (error) {
            console.error(
                "Failed to mark all notifications as read:",
                error
            )
        }
    }

    // Fetch notifications when the hook is first used.

    useEffect(() => {
        fetchNotifications();
    }, [fetchNotifications]);

    return {
        notifications,
        loading,
        error,
        unreadCount,
        fetchNotifications,
        markAsRead,
        markAllAsRead,
        isConnected,
        connectionError,
    };
}