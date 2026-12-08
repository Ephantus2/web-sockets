import { useState } from "react";
import {
  messageReportService,
  type ReportReason,
} from "./messageReportService";

interface MessageReportPanelProps {
  messageId: number;
  onClose: () => void;
}

const reportReasons: {
  value: ReportReason;
  label: string;
}[] = [
  { value: "SPAM", label: "Spam" },
  { value: "HARASSMENT", label: "Harassment or bullying" },
  { value: "HATE_SPEECH", label: "Hate speech" },
  { value: "INAPPROPRIATE", label: "Inappropriate content" },
  { value: "THREATS", label: "Threats or violence" },
  { value: "SCAM", label: "Scam or fraud" },
  { value: "OTHER", label: "Other" },
];

const MessageReportPanel = ({
  messageId,
  onClose,
}: MessageReportPanelProps) => {
  const [reason, setReason] = useState<ReportReason>("SPAM");
  const [explanation, setExplanation] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState(false);

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();

    if (submitting) return;

    try {
      setSubmitting(true);
      setError(null);

      await messageReportService.reportMessage(messageId, {
        reason,
        explanation: explanation.trim(),
      });

      setSuccess(true);
    } catch (err) {
      console.error("Message reporting failed:", err);

      const response = (
        err as {
          response?: {
            status?: number;
            data?: { error?: string };
          };
        }
      ).response;

      if (response?.status === 409) {
        setError("You have already reported this message.");
      } else {
        setError(
          response?.data?.error ??
            "Unable to submit your report. Please try again.",
        );
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="mt-3 w-full rounded-xl border border-slate-700 bg-slate-900 p-4">
        <div className="mb-3 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-white">Report message</h3>
            <button
            type="button"
            onClick={onClose}
            className="text-xs text-slate-400 hover:text-white"
            >
                Close
            </button>
        </div>

        {success ? (
            <div>
                <p className="text-sm text-green-400">Your reported message has been submitted successfully</p>
                <button
                type="button"
                onClick={onClose}
                className="mt-3 rounded-lg bg-slate-700 px-3 py-2
                text-xs text-white hover:bg-slate-600"
                >
                    Done
                </button>
            </div>) : (
                <form onSubmit={handleSubmit} className="space-y-3">
                    <div>
                        <label className="mb-1 block text-xs text-slate-400">
                            Reason for reporting
                        </label>
                        <select
                        value={reason}
                        onChange={(event) => setReason(event.target.value as ReportReason)}
                        className="w-full rounded-lg border border-slate-700 bg-slate-800
                        p-2 text-sm text-white outline-none focus:border-blue-500"
                        >
                            {reportReasons.map((item) => (
                                <option key={item.value} value={item.value}>
                                    {item.label}
                                </option>
                            ))}
                        </select>
                    </div>

                    <div>
                        <label className="mb-1 block text-xs text-slate-400">
                            Additional explanation (optional)
                        </label>
                        <textarea
                        value={explanation}
                        onChange={(event) => setExplanation(event.target.value.slice(0, 1000))}
                        maxLength={1000}
                        rows={3}
                        placeholder="Explain why you are reporting this message..."
                        className="w-full resize-none rounded-lg border border-slate-700
                        bg-slate-800 p-2 text-sm text-white outline-none placeholder:text-slate-500
                        focus:border-blue-500"
                        />

                        <p className="mt-1 text-right text-xs text-slate-500">
                            {explanation.length}/1000
                        </p>

                    </div>
                    {error && (
                        <p className="text-xs text-red-400">
                            {error}
                        </p>
                    )}

                    <button
                    type="submit"
                    disabled={submitting}
                    className="w-full rounded-lg bg-red-600 px-3 py-2
                    text-sm font-medium text-white transition hover:bg-red-500
                    disabled:cursor-not-allowed disabled:opacity-50"
                    >
                        {submitting ? "Submitting..." : "Submit report"}
                    </button>

                </form>
            )}
    </div>
  )

}

export default MessageReportPanel