export interface PollOption {
    id: number;
    text: string;
    vote_count: number;
}

export interface Poll {
    id: number;
    conversation: number;
    created_by: number | null;
    question: string;
    options: PollOption[];
    total_votes: number;
    current_user_vote: number | null;
    is_closed: boolean;
    closes_at: string | null;
    created_at: string;
}

export interface CreatePollPayload {
    question: string;
    options: string[];
    closes_at?: string | null;
}

