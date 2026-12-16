import api from "../../../api/client";

import type {
    StoryFeedResponse,
    StoryUploadResponse,
    StoryViewResponse,
    StoryViewersResponse,
    StoryReactionSummary,
    StoryReactionResponse,
    StoryReactionType
} from "../types"

export const storyService = {
    // fetch active stories grouped by user.
    async getFeed(): Promise<StoryFeedResponse>{
        const response = await api.get<StoryFeedResponse>(
            "/api/stories/"
        )

        return response.data
    },

    // Upload an image or video story

    async uploadStory(
        media: File,
        caption: string = "",
        onProgress?: (percentage: number) => void
    ): Promise<StoryUploadResponse> {
        const formData = new FormData()

        formData.append("media", media);

        formData.append("caption", caption)

        const response = await api.post<StoryUploadResponse>(
            "/api/stories/upload/",
            formData,
            {
                headers: {
                    "Content-Type": "multipart/form-data",
                },
                timeout: 120000,
                onUploadProgress: (progressEvent) => {
                    if(progressEvent.total) {
                        const percentage = Math.round(
                            (progressEvent.loaded * 100) / progressEvent.total
                        );

                        onProgress?.(percentage)
                    }
                }

            }
        )
        return response.data
    },

    // Register viewers of our own story.

    async getViewers(storyId: number): Promise<StoryViewersResponse>{
        const response = await api.get<StoryViewersResponse>(
            `/api/stories/${storyId}/viewers/`
        );

        return response.data
    },

    // Delete our own story.
    async deleteStory(storyId: number): Promise<{message: string}>{
       const response = await api.delete<{message: string}>(
         `/api/stories/${storyId}/delete/`
       )
       return response.data
    },

    async recordView(storyId: number): Promise<StoryViewResponse> {
        const response = await api.post<StoryViewResponse>(
            `/api/stories/${storyId}/view/`
        );

        return response.data
    },
     // Get reactions counts and the current user's reaction

     async getReactions(storyId: number): Promise<StoryReactionSummary>{
        const response = await api.get<StoryReactionSummary>(
            `/api/stories/${storyId}/reactions/`
        )

        return response.data;
     },

     // Add or update a reaction.

     async reactToStory(
        storyId: number,
        reaction: StoryReactionType
     ): Promise<StoryReactionResponse>{
     const response = await api.post<StoryReactionResponse>(
        `/api/stories/${storyId}/reactions/`,
        {reaction}
     );

     return response.data
     },

     // Remove the current users reaction

     async removeStoryReaction(
        storyId: number
     ): Promise<{message: string}> {
        const response = await api.delete<{message: string}>(
            `/api/stories/${storyId}/reactions/`
        )

        return response.data
     }
}

