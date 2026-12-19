import api from "../../api/client";

export interface NotificationPreferences {
    message_notifications: boolean;
    mention_notifications: boolean;
    story_reply_notifications: boolean;
    story_reaction_notifications: boolean;
    updated_at: string;
}

export const notificationPreferencesService = {
    async getPreferences(): Promise<NotificationPreferences> {
        const response = await api.get<NotificationPreferences>(
            "/api/notifications/preferences/"
        )

        return response.data
    },

    async updatePreferences(
        preferences: Partial<NotificationPreferences> 
    ): Promise<NotificationPreferences>{
        const response = await api.patch<NotificationPreferences>(
            "/api/notifications/preferences/",
            preferences
        )

        return response.data
    }
}