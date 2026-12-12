import {
  MessageCircle,
  RefreshCw,
  Users,
  Archive,
  RotateCcw,
} from "lucide-react";
import { conversationService } from "./conversationService";
import { useCallback, useEffect, useState } from "react";
import type { UnreadConversation, Conversation } from "./types";
import { usePresence } from "../../context/PresenceContext";

interface ConversationListProps {
  selectedConversationId: number | null;
  onSelectConversation: (id: number) => void;

  conversations: Conversation[];
  loading: boolean;
  error: string | null;
  refreshConversations: () => void;
}

function formatLastSeen(value: string): string {
  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return "";
  }

  return date.toLocaleString([], {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

const ConversationList = ({
  selectedConversationId,
  onSelectConversation,
  conversations,
  loading,
  error,
  refreshConversations,
}: ConversationListProps) => {
  const { presence } = usePresence();

  const [unreadCounts, setUnreadCounts] = useState<UnreadConversation[]>([]);

  const [showArchived, setShowArchived] = useState(false);
  const [archivedConversations, setArchivedConversations] = useState<
    Conversation[]
  >([]);
  const [loadingArchived, setLoadingArchived] = useState(false);

  const fetchUnreadCounts = useCallback(async () => {
    try {
      const data = await conversationService.getUnreadCounts();
      setUnreadCounts(data);
    } catch (error) {
      console.error("Failed to fetch unread counts:", error);
    }
  }, []);

  const fetchArchivedConversations = useCallback(async () => {
    try {
      setLoadingArchived(true);

      const data = await conversationService.getArchivedConversations();

      setArchivedConversations(data);
    } catch (error) {
      console.error("Failed to fetch archived conversations:", error);
    } finally {
      setLoadingArchived(false);
    }
  }, []);

  const handleRestoreConversation = async (conversationId: number) => {
    try {
      await conversationService.restoreConversation(conversationId);

      await fetchArchivedConversations();
      refreshConversations();
    } catch (error) {
      console.error("Failed to restore conversation:", error);

      window.alert("Unable to restore conversation. Please try again.");
    }
  };

  useEffect(() => {
    if (showArchived) {
      fetchArchivedConversations();
    }
  }, [showArchived, fetchArchivedConversations]);

  const displayedConversations = showArchived
    ? archivedConversations
    : conversations;

  useEffect(() => {
    fetchUnreadCounts();

    const interval = setInterval(fetchUnreadCounts, 15000);
    return () => clearInterval(interval);
  }, [fetchUnreadCounts]);
  return (
    <aside className="flex, h-full flex-col border-r border-slate-800 bg-slate-900">
      {/* Header */}
      <div className="flex items-center justify-between border-b border-slate-800 p-5">
        <div>
          <h2 className="text-xl font-bold text-white">Messages</h2>
          <p className="mt-1 text-xs text-slate-400">Your conversations</p>
        </div>

        <button
          onClick={refreshConversations}
          disabled={loading}
          title="Refresh conversations"
          className="rounded-lg text-slate-400 transition hover:bg-slate-800 hover:text-white disabled:opacity-50"
        >
          <RefreshCw size={18} className={loading ? "animate-spin" : ""} />
        </button>
      </div>
      <div>
        <button
          type="button"
          onClick={() => setShowArchived(false)}
          className={`flex-1 rounded-lg px-3 py-2 text-sm
          font-medium transition ${!showArchived ? "bg-blue-600/20 text-blue-400" : "text-slate-400 hover:bg-slate-800 hover:text-white"}`}
        >
          All
        </button>

        <button
          type="button"
          onClick={() => setShowArchived(true)}
          className={`flex flex-1 items-center justify-center gap-2 rounded-lg
          px-3 py-2 text-sm font-medium transition ${
            showArchived
              ? "bg-blue-600/20 text-blue-400"
              : "text-slate-400 hover:bg-slate-800 hover:text-white"
          }`}
        >
          <Archive size={15} />
          Archived
        </button>
      </div>
      {/* conversation list */}

      <div className="flex-1 overflw-y-auto p-3">
        {(showArchived ? loadingArchived : loading) &&
          displayedConversations.length === 0 && (
            <div className="py-10 text-center text-sm text-slate-400">
              Loading conversations...
            </div>
          )}

        {error && (
          <div className="rounded-lg bg-red-500/10 p-3 text-sm text-red-400">
            {error}
            <button
              onClick={refreshConversations}
              className="mt-2 block font-semibold text-red-300 underline"
            >
              Try again
            </button>
          </div>
        )}
        {!(showArchived ? loadingArchived : loading) &&
          !error &&
          displayedConversations.length === 0 && (
            <div className="flex flex-col items-center py-12 text-center">
              <MessageCircle size={35} className="mb-3 text-slate-600" />
              <p className="text-sm font-medium text-slate-300">
                No conversations yet
              </p>
              <p className="mt-1 text-xs text-slate-500">
                Your conversations will appear here
              </p>
            </div>
          )}

        <div className="space-y-2">
          {displayedConversations.map((conversation) => {
            const unreadCount =
              unreadCounts.find((item) => item.id === conversation.id)
                ?.unread_count ?? 0;
            return (
              <div
                key={conversation.id}
                className={`flex w-full items-center gap-2 rounded-xl p-3 transition ${
                  selectedConversationId === conversation.id
                    ? "bg-blue-600/20 ring-1 ring-blue-500/30"
                    : "hover:bg-slate-800"
                }`}
              >
                {/* Main conversation button */}
                <button
                  type="button"
                  onClick={() => onSelectConversation(conversation.id)}
                  className="flex min-w-0 flex-1 items-center gap-3 text-left"
                >
                  <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-slate-700">
                    <Users size={20} className="text-slate-300" />
                  </div>

                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-semibold text-white">
                      {conversation.name || `Conversation ${conversation.id}`}
                    </p>

                    <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1">
                      {conversation.participant_details.map((participant) => {
                        const status = presence[participant.id];

                        return (
                          <span
                            key={participant.id}
                            className="inline-flex items-center gap-1 text-xs text-slate-400"
                          >
                            <span>{participant.display_name}</span>

                            {status?.online === true && (
                              <>
                                <span className="h-2 w-2 rounded-full bg-green-500" />
                                <span className="text-green-400">Online</span>
                              </>
                            )}

                            {status?.online === false && (
                              <>
                                <span className="h-2 w-2 rounded-full bg-slate-500" />
                                {status.last_seen && (
                                  <span>
                                    {formatLastSeen(status.last_seen)}
                                  </span>
                                )}
                              </>
                            )}
                          </span>
                        );
                      })}
                    </div>
                  </div>

                  {/* Unread count: normal conversations only */}
                  {!showArchived && unreadCount > 0 && (
                    <span className="flex h-6 min-w-6 shrink-0 items-center justify-center rounded-full bg-blue-600 px-2 text-xs font-bold text-white">
                      {unreadCount > 99 ? "99+" : unreadCount}
                    </span>
                  )}
                </button>

                {/* Restore button: archived conversations only */}
                {showArchived && (
                  <button
                    type="button"
                    onClick={() => handleRestoreConversation(conversation.id)}
                    title="Restore conversation"
                    className="flex shrink-0 items-center gap-1 rounded-lg px-2 py-2 text-xs font-medium text-blue-400 transition hover:bg-blue-500/10 hover:text-blue-300"
                  >
                    <RotateCcw size={15} />
                    Restore
                  </button>
                )}
              </div>
            );
          })}
        </div>
      </div>
    </aside>
  );
};

export default ConversationList;
