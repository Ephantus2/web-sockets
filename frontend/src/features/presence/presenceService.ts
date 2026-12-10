import api from "../../api/client";

export interface UserPresence {
    user_id: number;
    online: boolean | null;
    last_seen: string | null;
}

interface PresenceResponse {
    results: UserPresence[]
}

export const presenceService = {
    async getPresence(userIds: number[]): Promise<UserPresence[]> {
        if (userIds.length === 0) {
            return []
        }

        const response = await api.get<PresenceResponse>(
            "/api/accounts/presence/",
            {
                params: {
                    user_ids: userIds.join(","),
                    
                }
            }
        )
        return response.data.results

    }
}