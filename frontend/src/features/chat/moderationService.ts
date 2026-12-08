import api from "../../api/client";

export type ReportStatus = 
| "PENDING"
| "REVIEWED"
| "DISMISSED"
| "ACTION_TAKEN";

export type ReportReason = 
| "SPAM"
| "HARASSMENT"
| "HATE_SPEECH"
| "INAPPROPRIATE"
| "THREATS"
| "SCAM"
| "OTHER"

export interface ModerationReport {
    id: number;
    message: number;
    message_content: string;
    message_sender: string;
    conversation_id: number;
    reporter: string;
    reason: ReportReason;
    explanation: string;
    status: ReportStatus;
    reviewed_by: string | null;
    review_note: string;
    created_at: string;
    reviewed_at: string | null;
}

export interface ReviewReportPayload {
    status: Exclude<ReportStatus, "PENDING">;
    review_note: string;
}

export const moderationService = {
    async getReports(status?: ReportStatus): Promise<ModerationReport[]>{
        const response = await api.get<ModerationReport[]>(
            "/api/moderation/reports/",
            {
                params: status ? { status } : undefined
            }
        );

        return response.data
    },

    async reviewReport(
        reportId: number,
        payload: ReviewReportPayload
    ): Promise<ModerationReport> {
        const response = await api.patch<ModerationReport>(
            `/api/moderation/reports/${reportId}/`,
            payload
        );

        return response.data
    }
}