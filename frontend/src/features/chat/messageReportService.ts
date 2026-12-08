import api from "../../api/client"

export type ReportReason = 
| "SPAM"
| "HARASSMENT"
| "HATE_SPEECH"
| "INAPPROPRIATE"
| "THREATS"
| "SCAM"
| "OTHER";

export interface MessageReportPayload {
    reason: ReportReason;
    explanation: string;
}

export interface MessageReport {
    id: number;
    message: number;
    reporter: string;
    reason: ReportReason;
    explanation: string;
    status: "PENDING" | "REVIEWED" | "DISMISSED" | "ACTION_TAKEN";
    created_at: string;
}

export const messageReportService = {
    async reportMessage(
        messageId: number,
        payload: MessageReportPayload,
    ): Promise<MessageReport> {
        const response = await api.post<MessageReport>(`/api/messages/${messageId}/reports/`,
            payload
        )

        return response.data;
},
};