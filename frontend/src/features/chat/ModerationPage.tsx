import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle,
  Clock,
  Filter,
  RefreshCw,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { Link } from "react-router-dom";

import {
  moderationService,
  type ModerationReport,
  type ReportStatus,
} from "./moderationService";

const statuses: { value: ReportStatus | "ALL"; label: string }[] = [
  { value: "ALL", label: "All reports" },
  { value: "PENDING", label: "Pending" },
  { value: "REVIEWED", label: "Reviewed" },
  { value: "DISMISSED", label: "Dismissed" },
  { value: "ACTION_TAKEN", label: "Action taken" },
];

const reasonLabels: Record<string, string> = {
  SPAM: "Spam",
  HARASSMENT: "Harassment or bullying",
  HATE_SPEECH: "Hate speech",
  INAPPROPRIATE: "Inappropriate content",
  THREATS: "Threats or violence",
  SCAM: "Scam or fraud",
  OTHER: "Other",
};

const statusStyles: Record<ReportStatus, string> = {
  PENDING: "bg-amber-500/10 text-amber-400 border-amber-500/30",
  REVIEWED: "bg-blue-500/10 text-blue-400 border-blue-500/30",
  DISMISSED: "bg-slate-500/10 text-slate-400 border-slate-500/30",
  ACTION_TAKEN: "bg-red-500/10 text-red-400 border-red-500/30",
};

function formatDate(date: string) {
  return new Date(date).toLocaleDateString();
}

function ModerationPage() {
  const [reports, setReports] = useState<ModerationReport[]>([]);
  const [selectedReport, setSelectedReport] = useState<ModerationReport | null>(
    null,
  );
  const [activeFilter, setActiveFilter] = useState<ReportStatus | "ALL">("ALL");
  const [reviewNote, setReviewNote] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const fetchReports = useCallback(async () => {
    setLoading(true);
    setError("");

    try {
      const data = await moderationService.getReports(
        activeFilter === "ALL" ? undefined : activeFilter,
      );

      setReports(data);

      setSelectedReport((current) => {
        if (!current) return null;

        return data.find((report) => report.id === current.id) ?? null;
      });
    } catch {
      setError("Failed to load moderation reports. Please try again.");
    } finally {
      setLoading(false);
    }
  }, [activeFilter]);

  useEffect(() => {
    void fetchReports();
  }, [fetchReports]);

  useEffect(() => {
    setReviewNote(selectedReport?.review_note ?? "");
    setSuccess("");
  }, [selectedReport]);

  const handleReview = async (status: Exclude<ReportStatus, "PENDING">) => {
    if (!selectedReport) return;

    setSaving(true);
    setError("");
    setSuccess("");

    try {
      const updated = await moderationService.reviewReport(selectedReport.id, {
        status,
        review_note: reviewNote.trim(),
      });

      setSelectedReport(updated);
      setSuccess("Report successfully updated.");

      await fetchReports();
    } catch {
      setError("Unable to update this report. Please try again.");
    } finally {
      setSaving(false);
    }
  };

  const pendingCount = reports.filter(
    (report) => report.status === "PENDING",
  ).length;

  const reviewedCount = reports.filter(
    (report) => report.status === "REVIEWED",
  ).length;

  const dismissedCount = reports.filter(
    (report) => report.status === "DISMISSED",
  ).length;

  const actionTakenCount = reports.filter(
    (report) => report.status === "ACTION_TAKEN",
  ).length;

  return (
    <main className="min-h-screen bg-slate-950 text-white">
      {/* Header */}
      <header className="border-b border-slate-800 bg-slate-900/70">
        <div
          className="mx-auto flex max-w-7xl items-center
            justify-between px-4 py-5 sm:px-6"
        >
          <div className="flex items-center gap-3">
            <ShieldCheck className="text-blue-400" size={30} />
            <div>
              <h1 className="text-xl font-bold">Moderation Center</h1>
              <p className="text-xs text-slate-400">
                Manage and review reported messages
              </p>
            </div>
          </div>
          <Link
            to="/dashboard"
            className="flex items-center gap-2 rounded-lg border border-slate-300
                px-3 py-2 text-sm text-slate-300
                transition hover:bg-slate-800 hover:text-white"
          >
            <ArrowLeft size={16} />
            Back to chat
          </Link>
        </div>
      </header>

      <div
        className="mx-auto max-w-7xl space-y-6 px-4
        py-8 sm:px-6"
      >
        {/* Page heading */}

        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 className="text-2xl font-bold">Reports overview</h2>
            <p className="mt-1 text-sm text-slate-400">
              Review user reports and take appropriate action.
            </p>
          </div>
          <button
            onClick={() => void fetchReports()}
            disabled={loading}
            className="flex items-center gap-2 rounded-lg bg-blue-600 px-4
                py-2 text-sm font-semibold transition hover:bg-blue-500 disabled:opacity-50"
          >
            <RefreshCw size={16} className={loading ? "animate-spin" : ""} />
            Refresh
          </button>
        </div>

        {/* Statistics */}

        <section
          className="grid grid-cols-1 gap-4
            sm:grid-cols-2 lg:grid-cols-4"
        >
          <StatCard
            title="Pending"
            count={pendingCount}
            icon={<Clock size={22} />}
            color="text-amber-400"
          />

          <StatCard
            title="Reviewed"
            count={reviewedCount}
            icon={<CheckCircle size={22} />}
            color="text-blue-400"
          />
          <StatCard
            title="Dismissed"
            count={dismissedCount}
            icon={<XCircle size={22} />}
            color="text-slate-400"
          />
          <StatCard
            title="Action taken"
            count={actionTakenCount}
            icon={<AlertTriangle size={22} />}
            color="text-red-400"
          />
        </section>

        {/* filters */}
        <section
          className="rounded-xl border border-slate-800
            bg-slate-900 p-4"
        >
          <div className="mb-3 flex items-center gap-2 text-sm font-semibold text-slate-300">
            <Filter size={17} />
            Filter reports
          </div>

          <div className="flex flex-wrap gap-2">
            {statuses.map((status) => (
              <button
                key={status.value}
                onClick={() => {
                  setActiveFilter(status.value);
                  setSelectedReport(null);
                }}
                className={`rounded-lg px-4 py-2 text-sm font-medium transition
                            ${activeFilter === status.value ? "bg-blue-600 text-white" : "bg-slate-800 text-slate-400 hover:bg-slate-700 hover:text-white"}`}
              >
                {status.label}
              </button>
            ))}
          </div>
        </section>

        {error && (
          <div
            className="rounded-lg border border-red-500/30
                bg-red-500/10 p-3 text-sm text-red-300"
          >
            {error}
          </div>
        )}

        {/* Main Content */}

        <div className="grid grid-cols-1 items-start gap-6 lg:grid-cols-5">
          {/* Report List */}

          <section className="space-y-3 lg:col-span-2">
            <h3 className="font-semibold text-slate-200">
              Submitted reports ({reports.length})
            </h3>
            {loading ? (
              <div
                className="rounded-xl border border-slate-800 bg-slate-900 p-8
                        text-center text-sm text-slate-400"
              >
                Loading reports...
              </div>
            ) : reports.length === 0 ? (
              <div
                className="rounded-xl border border-slate-800 bg-slate-900
                            p-8 text-center"
              >
                <ShieldCheck
                  size={35}
                  className="mx-auto mb-3 text-slate-600"
                />
                <p className="font-medium text-slate-300">No reports found</p>
                <p className="mt-1 text-sm text-slate-500">
                  There are no reports under this filter.
                </p>
              </div>
            ) : (
              reports.map((report) => (
                <button
                  key={report.id}
                  onClick={() => setSelectedReport(report)}
                  className={`w-full rounded-xl border p-4 text-left transition
                     ${ selectedReport?.id === report.id ? "border-blue-500 bg-blue-500/10" : "border-slate-800 bg-slate-900 hover:border-slate-600"}`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-semibold">
                        Report #{report.id}
                    </span>
                    <span className={`rounded-full border px-2 py-1 text-xs
                        ${statusStyles[report.status]}`}>
                        {report.status.replace("-", " ")}
                    </span>

                  </div>
                  <p className="mt-3 text-sm text-slate-300">
                    {reasonLabels[report.reason]}
                  </p>
                  <p  className="mt-1 text-sm text-slate-300">
                    Message by {report.message_sender}
                  </p>
                  <p className="mt-2 text-xs text-slate-500">
                    {formatDate(report.created_at)}
                  </p>
                </button>
              ))
            )}
          </section>

          {/* Report details */}
          <section className="lg:col-span-3">
            {!selectedReport ? (
                <div className="flex min-h-80 flex-col items-center justify-center rounded-xl
                border border-dashed border-slate-700 bg-slate-900/50 text-center">
                    <AlertTriangle className="mb-4 text-slate-600" size={40} />
                    <h3 className="font-semibold text-slate-300">Select a report</h3>
                    <p className="mt-2 text-sm text-slate-500">
                        Choose a report from the list to inspect its details
                        and review it.
                    </p>
                </div>
                ) : (<div className="space-y-5 rounded-xl border border-slate-800
                bg-slate-900 p-5">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                        <h3 className="text-lg font-bold">
                            Report #{selectedReport.id}
                        </h3>
                        <span className={`rounded-full border px-3 py-1 text-xs
                            ${statusStyles[selectedReport.status]}`}>
                            {selectedReport.status.replace("-", " ")}
                        </span>
                    </div>

                    {/* Report information */}
                    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                        <InfoItem
                        label="Reported by"
                        value={selectedReport.reporter}
                         />
                         <InfoItem
                         label="Message sender"
                         value={selectedReport.message_sender}
                          />
                          <InfoItem
                         label="Reason"
                         value={reasonLabels[selectedReport.reason]}
                          />
                          <InfoItem
                         label="Conversation ID"
                         value={`#${selectedReport.conversation_id}`}
                          />
                          <InfoItem
                         label="Submitted"
                         value={formatDate(selectedReport.created_at)}
                          />
                          <InfoItem
                         label="Reviewed by"
                         value={selectedReport.reviewed_by ?? "Not reviewed"}
                          />
                    </div>

                    {/* Original message */}
                    <div>
                        <h4 className="mb-2 text-sm font-semibold text-slate-300">
                            Reported message
                        </h4>
                        <div className="rounded-lg border border-slate-700
                        bg-slate-950 p-4">
                            <p className="mb-2 text-xs text-slate-500">
                                {selectedReport.message_sender}
                            </p>
                            <p className="whitespace-pre-wrap break-words text-sm text-slate-200">
                                {selectedReport.message_content}
                            </p>
                        </div>
                    </div>
                    {/* Explanation */}<div>
                        <h4 className="mb-2 text-sm font-semibold text-slate-300">
                            Report explanation
                        </h4>
                        <div className="rounded-lg bg-slate-800/70 p-4 text-sm text-slate-300">
                            {selectedReport.explanation || "No additional explanation provided."}
                        </div>
                    </div>
                    {/* Review section */}
                    <div className="border-t border-slate-800 pt-5">
                        <h4 className="mb-3 font-semibold">
                            Moderation Review
                        </h4>
                        <label className="mb-2 block text-sm text-slate-400">
                            Review note
                        </label>
                        <textarea
                        value={reviewNote}
                        onChange={(event) => setReviewNote(event.target.value)}
                        maxLength={1000}
                        rows={4}
                        placeholder="Explain the decision taken..."
                        className="w-full resize-y rounded-lg border border-slate-700 bg-slate-950
                        p-3 text-sm text-white outline-none focus:border-blue-500"
                         />
                         <div className="mt-3 text-right text-xs text-slate-500">
                            {reviewNote.length}/1000
                         </div>
                         {success && (
                            <p className="mt-3 text-sm text-green-400">
                                {success}
                            </p>
                         )}
                         {selectedReport.status === "PENDING" ? (
                            <div className="mt-4 flex flex-wrap gap-3">
                                <button
                                disabled={saving}
                                onClick={() => void handleReview("REVIEWED")}
                                className="flex items-center gap-2 rounded-lg bg-blue-600
                                px-4 py-2 text-sm font-semibold hover:bg-blue-500 disabled:opacity-50"
                                >
                                    <CheckCircle size={16} />
                                    Mark reviewed
                                </button>
                                <button
                                disabled={saving}
                                onClick={() => void handleReview("DISMISSED")}
                                className="flex items-center gap-2 rounded-lg bg-slate-700 px-4 py-2 text-sm
                                font-semibold hover:bg-slate-600 disabled:opacity-50"
                                >
                                    <XCircle size={16} />
                                    Dismiss report
                                </button>
                                <button
                                disabled={saving}
                                onClick={() => void handleReview("ACTION_TAKEN")}
                                className="flex items-center gap-2 rounded-lg bg-red-600 px-4 py-2 text-sm font-semi-bold hover:bg-red-500
                                disabled:opacity-50"
                                >
                                    <AlertTriangle size={16} />
                                    Action taken
                                </button>
                            </div>
                         ) : (
                            <p className="mt-4 text-sm text-slate-400">
                                This report has already been processed.
                            </p>
                         )}

                         {saving && (
                            <p className="mt-3 text-sm text-blue-400">
                                Saving moderation decision... 
                            </p>
                         )}
                    </div>
                </div>)}
          </section>
        </div>
      </div>
    </main>
  );
}

function StatCard({
  title,
  count,
  icon,
  color,
}: {
  title: string;
  count: number;
  icon: React.ReactNode;
  color: string;
}) {
  return (
    <div
      className="rounded-xl border border-slate-800 bg-slate-900
        p-5"
    >
      <div className="flex items-center justify-between">
        <p className="text-sm text-slate-400">{title}</p>
        <span className={color}>{icon}</span>
      </div>
      <p className="mt-3 text-3xl font-bold text-white">{count}</p>
    </div>
  );
}

function InfoItem ({
    label,
    value
}: {
    label: string;
    value: string;
}) {
    return (
        <div>
            <p className="text-xs text-slate-500">{label}</p>
            <p className="mt-1 break-words text-sm font-medium text-slate-200">{value}</p>
        </div>
    )
}

export default ModerationPage;
