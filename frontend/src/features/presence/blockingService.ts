import api from "../../api/client";

export interface BlockedUser {
    user_id: number;
    username: string;
    display_name: string;
    blocked_at: string;
}

interface BlockedUsersResponse {
    results: BlockedUser[];
}

interface BlockActionResponse {
    message: string;
    user_id?: number;
}

export const blockingService = {
    async getBlockedUsers(): Promise<BlockedUser[]> {
        const response = await api.get<BlockedUsersResponse>(
            "/api/accounts/blocks/"
        )

        return response.data.results
    },

    async blockUser(userId: number): Promise<BlockActionResponse> {
        const response = await api.post<BlockActionResponse>(
            "/api/accounts/blocks/",
            {
                user_id: userId
            }
        )

        return response.data
    },

    async unblockUser(userId: number): Promise<BlockActionResponse> {
        const response = await api.delete<BlockActionResponse>(
            `/api/accounts/blocks/${userId}/`
        )

        return response.data;
    }
}