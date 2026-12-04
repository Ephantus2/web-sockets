import api from "../../../api/client";
import type {
    Poll,
    CreatePollPayload,
} from "./pollTypes"

export const pollService = {

    // Retrieve polls belonging to a conversation.

    async getPolls(conversationId: number): Promise<Poll[]> {
        const response = await api.get<Poll[]> (
            `/api/conversations/${conversationId}/polls/`
        )

        return response.data
    },

    // Create new poll

    async createPoll(
        conversationId: number,
        payload: CreatePollPayload
    ): Promise<Poll>{
        const response = await api.post<Poll>(
        `/api/conversations/${conversationId}/polls/`,
        payload
    );
    return response.data
},

// vote or change an existing vote.
async vote(
    conversationId: number,
    pollId: number,
    optionId: number
): Promise<Poll>{
    const response = await api.post<Poll>(
        `api/conversations/${conversationId}/polls/${pollId}/vote/`,
        {
            option_id: optionId
        }
    )

    return response.data
},

// Close a poll

async closePoll(
    conversationId: number,
    pollId: number
): Promise<Poll> {
    const response = await api.post<Poll>(
        `/api/conversations/${conversationId}/polls/${pollId}/close/`
    )

    return response.data
}
}