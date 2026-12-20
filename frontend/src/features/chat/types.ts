export interface MessageAttachment {
    id: number;
    file: string;
    original_filename: string;
    content_type: string;
    file_size: number;
    uploaded_at: string;
}

export interface MessageMention {
    id: number;
    username: string;
    display_name: string;
}

export interface Message {
    id: number;
    conversation: number;
    sender: string;
    content: string;
    created_at: string;
    read_by: string[];
    delivered_to: string[];
    is_edited: boolean;
    edited_at: string | null;
    is_deleted: boolean;
    deleted_at: string | null;
    reactions?: MessageReaction[];
    attachments?: MessageAttachment[];
    is_pinned: boolean;
    pinned_at: string | null;
    pinned_by: string | null;
    forwarded_from: number | null;
    forwarded_by: string | null;
    forwarded_sender: string | null;
    reply_to: number | null;
    reply_sender: string | null;
    reply_content: string | null;
    story_reply_to: number | null;
    story_reply_id: number | null;
    story_reply_url: string | null;
    story_reply_type: "IMAGE" | "VIDEO" | null;
    story_reply_caption: string | null;
    story_reply_owner: string | null;
    mentions?: MessageMention[];
}

export interface PaginatedMessages {
    next: string | null;
    previous: string | null;
    results: Message[]
}

export interface MessageReaction {
    id: number;
    message: number;
    user: string;
    emoji: string;
    created_at: string;
}

export interface ReactionUpdate {
    message_id: number;
    conversation_id: number;
    reactions?: MessageReaction[];
}

export interface MessageEditHistory {
    id: number;
    previous_content: string;
    edited_by: string | null;
    edited_at: string;
}

export type ScheduledMessageStatus = "PENDING" | "SENT" | "CANCELED";

export interface ScheduledMessage {
    id: number;
    conversation: number;
    sender: string;
    content: string;
    scheduled_for: string;
    status: ScheduledMessageStatus;
    sent_message: number | null;
    sent_at: string | null;
    created_at: string | null;
    updated_at: string
}

export interface ScheduledMessageWritePayload {
    content?: string;
    scheduled_for?: string;
}

export interface MessageTemplate {
    id: number;
    user: number;
    title: string;
    content: string;
    created_at: string;
    updated_at: string;
}

export interface MessageTemplateWritePayload {
    title: string;
    content: string;
}

