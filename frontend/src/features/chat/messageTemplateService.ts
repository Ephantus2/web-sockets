import api from "../../api/client";

import type {
    MessageTemplate,
    MessageTemplateWritePayload,
} from "./types";

export const messageTemplateService = {
    async getTemplates(search = ""): Promise<MessageTemplate[]> {
        const response = await api.get<MessageTemplate[]>(
            "/api/message-templates/",
            {
                params: search.trim() ? 
                {search: search.trim()} : {},
            },

        )

        return response.data
    },

    async createTemplate(
        payload: MessageTemplateWritePayload,
    ): Promise<MessageTemplate> {
        const response = await api.post<MessageTemplate>(
            "/api/message-templates/",
            payload,
        );

        return response.data
    },

    async updateTemplate(
        id: number,
        payload: Partial<MessageTemplateWritePayload>,
    ): Promise<MessageTemplate>{
        const response = await api.patch<MessageTemplate>(
            `/api/message-templates/${id}/`,
            payload,
        )

        return response.data
    },

    async deleteTemplate(id: number): Promise<void> {
        await api.delete(`/api/message-templates/${id}/`);
    },
}