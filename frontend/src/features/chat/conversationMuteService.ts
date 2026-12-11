import api from "../../api/client";

interface ConversationMuteResponse {
    conversation_id: number;
    is_muted: boolean;
    message?: string;
}

export const conversationMuteService = {
    async getMuteStatus(conversationId: number): Promise<boolean> {
        const response = await api.get<ConversationMuteResponse>(`/api/conversations/${conversationId}/mute/`)
         return response.data.is_muted;
    },

    async muteConversation(conversationId: number): Promise<void>{
        await api.post(
            `/api/conversations/${conversationId}/mute/`,
        )
    },

    async unmuteConversation(conversationId: number): Promise<void> {
        await api.delete(
            `/api/conversations/${conversationId}/mute/`,
        )
    }

   
}