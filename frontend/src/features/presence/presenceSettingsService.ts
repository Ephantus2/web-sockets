import api from "../../api/client";

export type PresenceVisibility = 
| "EVERYONE"
| "CONVERSATIONS"
| "NOBODY"


export interface PresenceSettings {
    online_visibility: PresenceVisibility;
    last_seen_visibility: PresenceVisibility
}

export const presenceSettingsService = {
    async getSettings(): Promise<PresenceSettings> {
        const response = await api.get<PresenceSettings> (
            "/api/accounts/presence/settings/"
        )

        return response.data
    },

    async updateSettings(
        settings: Partial<PresenceSettings>
    ): Promise<PresenceSettings> {
        const response = await api.patch<PresenceSettings>(
            "/api/accounts/presence/settings/",
            settings
        );

        return response.data
    }
}