import api from "../../api/client";
export type MessageExpiry = "24_hours" | "7_days" | "90_days";
export interface DisappearingMessageSettings {
    conversation_id: number;
    disappearing_messages: boolean;
    message_expiry: MessageExpiry;
}

export interface disappearingMessageSettings {
    conversation_id: number;
    disappearing_messages: boolean;
    message_expiry: MessageExpiry;
}

export const disappearingMessageService = {
    async getSettings(
        conversationId: number,
    ): Promise<DisappearingMessageSettings> {
        const response = await api.get<DisappearingMessageSettings>(
            `/api/conversations/${conversationId}/disappearing-settings/`,
        )

        return response.data;
    },

    async updateSettings(
        conversationId: number,
        settings: Partial<
        Pick<
        DisappearingMessageSettings,
        "disappearing_messages" | "message_expiry"
        >
        >
    ): Promise<DisappearingMessageSettings> {
        const response = await api.patch<DisappearingMessageSettings>(
            `/api/conversations/${conversationId}/disappearing-settings/`,
            settings,
        )

        return response.data;
    }
}