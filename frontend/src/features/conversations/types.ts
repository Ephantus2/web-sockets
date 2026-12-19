export interface Conversation {
    id: number;
    name: string | null;
    is_group: boolean;
    participants: number[];
    participant_details: ConversationParticipant[];
    owner: number | null;
    admin_ids: number[];
    created_at: string;
    updated_at: string;
}

export interface UnreadConversation {
    id: number;
    name: string | null;
    unread_count: number;
}

export interface ConversationParticipant {
    id: number;
    username: string;
    display_name: string;
}
