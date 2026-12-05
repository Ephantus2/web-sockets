import api from "../../api/client";
import type {
    ScheduledMessage,
    ScheduledMessageWritePayload,
} from "./types"

interface ScheduledMessageListResponse {
    results?: ScheduledMessage[];
}

export const scheduledMessageService = {
    async getScheduledMessages(
        conversationId: number,
    ): Promise<ScheduledMessage[]> {
        const response = await api.get<
        ScheduledMessage[] |
        ScheduledMessageListResponse
        >(`/api/conversations/${conversationId}/scheduled-messages/`);

        // Support both a plain array and a paginated DRF response.

        return Array.isArray(response.data) ? response.data :
        response.data.results ?? [];
    },

    async createScheduledMessage(
        conversationId: number,
        payload: Required<ScheduledMessageWritePayload>
    ): Promise<ScheduledMessageWritePayload> {
        const response = await api.post<ScheduledMessage>(
            `/api/conversations/${conversationId}/scheduled-messages/`,
            payload,
        )

        return response.data
    },

    async updateScheduledMessage(
        conversationId: number,
        scheduledMessageId: number,
        payload: ScheduledMessageWritePayload
    ): Promise<ScheduledMessage> {
        const response = await api.patch<ScheduledMessage>(
            `/api/conversations/${conversationId}/scheduled-messages/${scheduledMessageId}/`,
            payload
        )

        return response.data
    },

    async cancelScheduledMessage(
        conversationId: number,
        scheduledMessageId: number
    ): Promise<ScheduledMessage> {
        const response = await api.delete<ScheduledMessage>(
            `/api/conversations/${conversationId}/scheduled-messages/${scheduledMessageId}/`
        )

        return response.data
    }

}

