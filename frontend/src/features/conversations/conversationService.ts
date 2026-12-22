import api from "../../api/client";
import type { Conversation, UnreadConversation } from "./types";

interface GroupAdminResponse{
    message: string;
    admin_ids: number[];
}

interface GroupMemberResponse{
    message: string;
    member_id?:number;
    conversation_id?:number;
}

interface GroupTransferResponse{
    message:string;
    owner: number;
}

export interface UserSearchResult {
    id: number;
    username: string;
    display_name: string;
}

export interface StartConversationResponse {
    conversation: Conversation;
    created: boolean;
}

export const conversationService = {
    async getConversations(): Promise<Conversation[]>{
        const response = await api.get<Conversation[]>("/api/conversation/")

        return response.data;
    },

    async getConversation(id: number): Promise<Conversation> {
        const response = await api.get<Conversation>(
            `/api/conversations/${id}/`
        );

        return response.data
    },

    async createConversation(name: string, participants: number[]): Promise<Conversation> {
        const response = await api.post<Conversation>(
            "api/conversation/",
            {
                name,
                participants
            }
        )

        return response.data
    },

    async getUnreadCounts(): Promise<UnreadConversation[]> {
        const response = await api.get<UnreadConversation[]>("/api/conversations/unread-counts/");
        return response.data
    },

    async getArchivedConversations(): Promise<Conversation[]> {
        const response = await api.get<Conversation[]>(
            "/api/conversations/archived/"
        );

        return response.data;
    },

    async archiveConversation(id: number): Promise<void> {
        await api.post(`/api/conversations/${id}/archive/`)
    },
    
    async restoreConversation(id: number): Promise<void> {
        await api.delete(`/api/conversations/${id}/archive/`)
    },

    // group administration

    async promoteAdmin(
        conversationId: number,
        userId: number
    ): Promise<GroupAdminResponse>{
        const response = await api.post<GroupAdminResponse>(
            `/api/conversations/${conversationId}/admins/`,
            {user_id: userId}
        )

        return response.data
    },

    async demoteAdmin(
        conversationId: number,
        userId: number
    ): Promise<GroupAdminResponse> {
        const response = await api.delete<GroupAdminResponse>(
            `/api/conversations/${conversationId}/admins/`,
            {data: {user_id: userId}}
        )

        return response.data
    },

    async addMember(
        conversationId: number,
        userId: number
    ): Promise<GroupMemberResponse> {
        const response = await api.post<GroupMemberResponse>(
            `/api/conversations/${conversationId}/members/`,
            {user_id: userId}
        )

        return response.data
    },
    async removeMember(
        conversationId: number,
        userId: number
    ): Promise<GroupMemberResponse> {
        const response = await api.delete<GroupMemberResponse>(
            `/api/conversations/${conversationId}/members/`,
            {data: {user_id: userId}}
        )

        return response.data
    },

    async renameGroup(
        conversationId: number,
        name: string
    ): Promise<Conversation> {
        const response = await api.patch<Conversation>(
            `/api/conversations/${conversationId}/settings/`,
            { name }
        );

        return response.data
    },

    async leaveGroup(
        conversationId: number
    ): Promise<GroupMemberResponse>{
        const response = await api.post<GroupMemberResponse>(
            `/api/conversations/${conversationId}/leave/`
        )

        return response.data
    },

    async transferOwnership(
        conversationId: number,
        userId: number
    ): Promise<GroupTransferResponse> {
        const response = await api.post<GroupTransferResponse>(
            `/api/conversations/${conversationId}/transfer-ownership/`,
            { user_id: userId}
        )

        return response.data
    },

    async searchUsers(query: string): Promise<UserSearchResult[]> {
        const response = await api.get<{results: UserSearchResult[]}>(
            "/api/accounts/users/",
            {
                params: {search: query}
            }
        )

        return response.data.results;
    },

    async startPrivateConversation(userId: number): Promise<StartConversationResponse>{
        const response = await api.post<StartConversationResponse>(
            "/api/conversations/start/",
            {user_id: userId}
        );

        return response.data;
    }
}