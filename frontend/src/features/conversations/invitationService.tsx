import api from "../../api/client";

export interface GroupInvitation {
    id: number;
    token: string;
    created_by: number;
    created_at: string;
    expires_at: string | null;
    max_uses: number | null;
    uses: number;
    is_valid: boolean;
    revoked_at: string | null;
}

export interface CreateInvitationData{
    max_uses?: number;
    expires_in_hours?: number;
}

export interface CreatedInvitation {
    message: string;
    id: number;
    token: string;
    expires_at: string | null;
    max_uses: number | null;
    uses: number;
}

export interface AcceptedInvitation {
    message: string;
    conversation_id: number;
    conversation_name: string;
}

export const invitationService = {
    async list(conversationId: number) : Promise<GroupInvitation[]>{
        const response = await api.get(`/api/conversations/${conversationId}/invitations/`);
        return response.data;
    },

    async create(conversationId: number, data: CreateInvitationData): Promise<CreatedInvitation> {
        const response = await api.post(
            `/api/conversations/${conversationId}/invitations/`,
            data
        )

        return response.data
    },

    async revoke(
        conversationId: number,
        invitationId: number
    ): Promise<void> {
        await api.delete(
            `/api/conversations/${conversationId}/invitations/${invitationId}/`
        )
    },

    async accept(token: string): Promise<AcceptedInvitation> {
        const response = await api.post(
            `/api/invitations/${encodeURIComponent(token)}/accept/`
        )

        return response.data
    }
}