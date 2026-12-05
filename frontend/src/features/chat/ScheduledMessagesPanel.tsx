import { useCallback, useState, useEffect } from "react";
import { X, CalendarClock, Check, Clock, Edit2 } from "lucide-react";

import { scheduledMessageService } from "./scheduledMessageService";
import type { ScheduledMessage } from "./types";

interface ScheduledMessagesPanelProps {
  conversationId: number;
  refreshKey: number;
  onClose: () => void;
}

const formatDate = (value: string) =>
  new Date(value).toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });

const ScheduledMessagesPanel = ({
  conversationId,
  refreshKey,
  onClose,
}: ScheduledMessagesPanelProps) => {
  const [scheduledMessages, setScheduledMessages] = useState<
    ScheduledMessage[]
  >([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editContent, setEditContent] = useState("");
  const [editDate, setEditDate] = useState("");
  const [saving, setSaving] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const loadScheduledMessages = useCallback(async () => {
    setLoading(true);
    setError(null);

    try {
      const data =
        await scheduledMessageService.getScheduledMessages(conversationId);
      setScheduledMessages(data);
    } catch {
      setError("Could not load scheduled messages.");
    } finally {
      setLoading(false);
    }
  }, [conversationId]);

  useEffect(() => {
    void loadScheduledMessages();
  }, [loadScheduledMessages, refreshKey]);

  const startEditing = (message: ScheduledMessage) => {
    const localDate = new Date(message.scheduled_for);

    // Convert UTC date into datetime-local value.

    const offset = localDate.getTimezoneOffset() * 60_000;
    const localValue = new Date(localDate.getTime() - offset)
      .toISOString()
      .slice(0, 16);

    setEditingId(message.id);
    setEditContent(message.content);
    setEditDate(localValue);
    setActionError(null);
  };

  const handleSave = async (messageId: number) => {
    if (!editContent.trim() || !editDate) {
      setActionError("Content and scheduled time are required.");
      return;
    }

    const scheduledDate = new Date(editDate);

    if (scheduledDate.getTime() <= Date.now()) {
      setActionError("Choose a time in the future.");
      return;
    }

    setSaving(true);
    setActionError(null);

    try {
      await scheduledMessageService.updateScheduledMessage(
        conversationId,
        messageId,
        {
          content: editContent.trim(),
          scheduled_for: scheduledDate.toISOString(),
        },
      );
      setEditingId(null);
      await loadScheduledMessages();
    } catch {
      setActionError("Could not update this scheduled message.");
    } finally {
      setSaving(false);
    }
  };

  const handleCancel = async (messageId: number) => {
    const confirmed = window.confirm("Cancel this scheduled message?");

    if (!confirmed) return;

    setActionError(null);

    try {
      await scheduledMessageService.cancelScheduledMessage(
        conversationId,
        messageId,
      );

      await loadScheduledMessages();
    } catch {
      setActionError("Could not cancel this scheduled message.");
    }
  };

  const statusClasses: Record<string, string> = {
    PENDING: "bg-amber-500/10, text-amber-400",
    SENT: "bg-green-500/10 text-green-400",
    CANCELED: "bg-slate-700 text-slate-400",
  };

  return (
    <section className="border-b border-slate-800 bg-slate-900 p-4">
      <div className="mb-4 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <CalendarClock size={18} className="text-blue-400" />
          <h3 className="font-semi-bold text-white">Scheduled messages</h3>
        </div>
        <button
          type="button"
          onClick={onClose}
          title="Close scheduled messages"
          className="rounded-lg p-2 text-slate-400 hover:bg-slate-800 hover:text-white"
        >
          <X size={18} />
        </button>
      </div>
      {loading && (
        <p className="py-4 text-sm text-slate-400">
          Loading scheduled messages...
        </p>
      )}

      {error && (
        <p className="mb-3 rounded-lg bg-red-500/10 p-3 text-sm text-red-400">
          {error}
        </p>
      )}

      {actionError && (
        <p
          className="mb-3 rounded-lg bg-red-500/10 p-3
            text-sm text-red-400"
        >
          {actionError}
        </p>
      )}

      {!loading && !error && scheduledMessages.length === 0 && (
        <p className="py-4 text-sm text-slate-400">
          You have no scheduled messages in this conversation.
        </p>
      )}

      <div>
        {scheduledMessages.map((message) => (
          <article key={message.id}>
            {editingId === message.id ? (
              <div className="space-y-3">
                <textarea
                  value={editContent}
                  onChange={(event) => setEditContent(event.target.value)}
                  maxLength={5000}
                  rows={3}
                  className="w-full rounded-lg border border-slate-600 bg-slate-900
                            text-sm text-white outline-none focus:border-blue-500"
                />

                <input
                  type="date"
                  value={editDate}
                  min={new Date(Date.now() + 60_000).toISOString().slice(0, 16)}
                  className="w-full rounded-lg border border-slate-600
                             bg-slate-900 p-2 text-sm text-white"
                />
                <div className="flex justify-end gap-2">
                  <button
                    type="button"
                    onClick={() => setEditingId(null)}
                    className="rounded-lg px-3 py-2 text-sm text-slate-400 hover:bg-slate-700"
                  >
                    Cancel
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleSave(message.id)}
                    disabled={saving}
                    className="flex items-center gap-2 rounded-lg bg-blue-600 px-3 py-2 text-sm text-white hover:bg-blue-500 disabled:opacity-50"
                  >
                    <Check size={15} />
                    {saving ? "Saving..." : "Save"}
                  </button>
                </div>
              </div>
            ) : (
              <>
                <div className="flex items-start justify-between gap-3">
                  <p className="whitespace-pre-wrap break-words text-sm text-slate-200">
                    {message.content}
                  </p>
                  <span
                    className={`shrink-0 rounded-full px-2 py-1
                            text-xs ${statusClasses[message.status]}`}
                  >
                    {message.status}
                  </span>
                </div>
                <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
                  <span className="flex items-center gap-1 text-xs text-slate-400">
                    <Clock size={13} />
                    {formatDate(message.scheduled_for)}
                  </span>
                  {message.status == "PENDING" && (
                    <div className="flex gap-2">
                      <button
                        type="button"
                        onClick={() => startEditing(message)}
                        className="flex items-center gap-1 rounded-lg
                                px-2 py-1 text-xs text-blue-400 hover:bg-slate-700"
                      >
                        <Edit2 size={13} />
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleCancel(message.id)}
                        className="flex items-center gap-1 rounded-lg px-2
                                py-1 text-xs text-red-400 hover:bg-slate-700"
                      >
                        <X size={13} />
                        Cancel
                      </button>
                    </div>
                  )}
                </div>
              </>
            )}
          </article>
        ))}
      </div>
    </section>
  );
};

export default ScheduledMessagesPanel;
