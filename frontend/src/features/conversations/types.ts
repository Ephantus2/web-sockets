export interface Conversation {
    id: number;
    name: string | null;
    participants: number[];
    participant_details: ConversationParticipant[];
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
    display_name: string;
}