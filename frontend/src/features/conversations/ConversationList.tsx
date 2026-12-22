import {
  MessageCircle,
  RefreshCw,
  Users,
  Archive,
  RotateCcw,
  Plus,
  Search,
  X,
  MessageSquare
} from "lucide-react";
import { conversationService } from "./conversationService";
import { useCallback, useEffect, useState } from "react";
import type { UnreadConversation, Conversation } from "./types";
import { usePresence } from "../../context/PresenceContext";

import type { UserSearchResult } from "./conversationService";
import { useAuth } from "../../context/AuthContext";

interface ConversationListProps {
  selectedConversationId: number | null;
  onSelectConversation: (id: number) => void;

  conversations: Conversation[];
  loading: boolean;
  error: string | null;
  refreshConversations: () => Promise<void>;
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

  const { user } = useAuth();

  const[showNewChat, setShowNewChat] = useState(false)
  const [searchQuery, setSearchQuery] = useState("")
  const [searchResults, setSearchResults] = useState<UserSearchResult[]>([])
  const [searching, setSearching] = useState(false)
  const [startingUserId, setStartingUserId] = useState<number | null>(null)
  const [searchError, setSearchError] = useState("")
  const [startError, setStartError] = useState("")


  useEffect(() => {
    const query = searchQuery.trim()

    if (query.length < 2) {
      setSearchResults([])
      setSearchError("")
      setSearching(false)
      return
    }

    let cancelled = false;

    const timer = setTimeout(async () => {
      try {
        setSearching(true)
        setSearchError("")

        const results = await conversationService.searchUsers(query);

        if (!cancelled) {
          setSearchResults(results)
        }
      } catch (error) {
        console.error("Unable to search users. Please try again.")

        if (!cancelled) {
          setSearchResults([])
          setSearchError("Unable to search users. Please try again.")
        }
      } finally {
        if (!cancelled) {
          setSearching(false)
        }
      }
    }, 300);

    return () => {
      cancelled = true;
      clearTimeout(timer)
    }
  }, [searchQuery]);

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

  const handleStartConversation = async (selectedUser: UserSearchResult) => {
    try {
      setStartingUserId(selectedUser.id);
      setStartError("");

      const response = await conversationService.startPrivateConversation(
        selectedUser.id
      );

      // Load the conversation in to the sidebar before selecting it.

      await refreshConversations()

      setShowNewChat(false)
      setSearchQuery("")
      setSearchResults([])

      onSelectConversation(response.conversation.id);

    } catch (error) {
      console.error("Failed to start conversation:", error);

      setStartError(
        "Unable to start this conversation. The user may have blocked you, or the request may have failed."
      )
    } finally {
      setStartingUserId(null)
    }
  }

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
        type="button"
        onClick={() => {
          setShowNewChat(true)
          setStartError("")
        }}

        className="inline-flex items-center gap-2 rounded-lg bg-blue-600
        px-3 py-2 text-sm font-medium text-white transition hover:bg-blue-500"
        >
          <Plus size={16} />
          <span>New Chat</span>
        </button>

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
                      {conversation.is_group ? conversation.name || `Group ${conversation.id}` : 
                       conversation.participant_details.find(
                        (participant) => participant.id !== user?.id
                       )?. display_name || `Conversation ${conversation.id}`}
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
      {showNewChat && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4">
          <div className="w-full max-w-md overfow-hidden rounded-2xl border border-slate-700 bg-slate-900 shadow-2xl">
            <div className="flex items-center justify-center justify-between border-b border-slate-700 px-5 py-4">
              <div>
              <h2 className="text-lg font-semibold text-white">
                New conversation
              </h2>
              <p className="text-sm text-slate-400">
                search for someone to start chatting with.
              </p>
              </div>

              <button
              type="button"
              onClick={() => {
                setShowNewChat(false)
                setSearchQuery("")
                setSearchResults([])
                setStartError("")
              }}

              className="rounded-lg p-2 text-slate-400 transition hover:bg-slate-800
              hover:text-white"
              aria-label="Close new conversation"
              >
                <X size={20} />
              </button>
            </div>
            <div className="p-5">
              <div className="relative">
                <Search size={18} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
                <input 
                type="text"
                value={searchQuery}
                onChange={(event) => setSearchQuery(event.target.value)}
                placeholder="Search by username or name..."
                autoFocus
                className="w-full rounded-xl border border-slate-700 bg-slate-800 py-3
                pl-10 pr-4 text-sm text-white outline-none transition placeholder:text-slate-500 focus:border-blue-500"
                 />
              </div>

              {startError && (
                <p className="mt-3 rounded-lg bg-red-500/10 p-3 text-sm text-red-400">
                  {startError}
                </p>
              )}

              <div className="mt-4 max-h-80 space-y-2 overflow-y-auto">
                {searchQuery.trim().length < 2 && (
                  <div className="py-8 text-center text-sm text-slate-400">
                    Enter at least 2 characters to search for users.
                  </div>
                )}

                {searching && (
                  <div className="py-8 text-center text-sm text-slate-400">
                    Searching users...
                  </div>
                )}

                {searchError && (
                  <div className="py-6 text-center text-sm text-red-400">
                    {searchError}
                  </div>
                )}

                {!searching && !searchError && searchQuery.trim().length >= 2 && searchResults.length === 0 && (
                  <div className="py-8 text-center text-sm text-slate-400">
                    No users found.
                  </div>
                )}

                {searchResults.map((result) => (
                  <div
                  key={result.id}
                  className="flex items-center justify-between gap-3 rounded-xl border
                  border-slate-800 p-3 transition hover:bg-slate-800/70"
                  >
                    <div className="flex min-w-0 items-center gap-3">
                      <div className="flex h-10 w-10 shrink-0 items-center justify-center
                      rounded-full bg-blue-600/20 text-blue-400">
                        <MessageCircle size={19} />
                      </div>
                      <div className="min-w-0">
                        <p className="truncate text-sm font-medium text-white">
                          {result.display_name}
                        </p>
                        <p className="truncate text-xs text-slate-400">
                          @{result.username}
                        </p>
                      </div>
                    </div>

                    <button
                    type="button" 
                    disabled={startingUserId !== null}
                    onClick={() => handleStartConversation(result)}
                    className="inline-flex shrink-o items-center gap-2 rounded-lg bg-blue-600 px-3
                    py-2 text-xs font-medium text-white transition hover:bg-blue-500 disabled:cursor-not-allowed disabled:-opacity-50"
                    >
                      <MessageSquare size={14} />
                      {startingUserId === result.id ? "Opening..." : "Message"}
                    </button>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}
    </aside>
  );
};

export default ConversationList;
