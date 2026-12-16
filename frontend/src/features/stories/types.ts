export type StoryMediaType = "IMAGE" | "VIDEO";

export interface Story {
    id: number;
    media_type: StoryMediaType;
    media_url: string;
    caption: string;
    duration: number | null;
    created_at: string;
    expires_at: string;
    is_viewed: boolean;
}

export interface StoryGroup {
    user_id: number;
    username: string;
    stories: Story[];
    has_unseen: boolean;
}

export interface StoryFeedResponse {
    results: StoryGroup[];
}

export interface StoryUploadResponse {
    message: string;
    story: Omit<Story, "is_viewed">;
}

export interface StoryViewResponse {
    message: string;
    story_id: number;
    viewed_at: string;
    is_new_view: boolean;
}

export interface StoryViewer {
    user_id: number;
    username: string;
    viewed_at: string;
}

export interface StoryViewersResponse {
    story_id: number;
    total_views: number;
    viewers: StoryViewer[];
}

export interface StoryUploadProgress {
    loaded: number;
    total: number;
    percentage: number;
}

export const STORY_REACTIONS = [
    "❤️", "😂", "😢", "🔥", "👏", "😮"
] as const;

export type StoryReactionType = typeof STORY_REACTIONS[number]

export interface StoryReactionUser {
    user_id: number;
    username: string;
    rection: StoryReactionType;
    created_at: string;
}

export interface StoryReactionSummary {
    story_id: number;
    total_reactions: number;
    counts: Record<string, number>;
    my_reaction: StoryReactionType | null;
    reactions: StoryReactionUser[];
}

export interface StoryReactionResponse {
    message: string;
    reaction: string;
    created: boolean;
    notification_created: boolean;
}