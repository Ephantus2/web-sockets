import { useState, useMemo, useEffect } from "react";
import { usePresence } from "../context/PresenceContext";
import ConversationList from "../features/conversations/ConversationList";
import { MessageCircle } from "lucide-react";
import MessagePanel from "../features/chat/MessagePanel";
import NotificationBell from "../features/notifications/NotificationBell";
import { useConversations } from "../features/conversations/useConversations";
import { Link, useLocation } from "react-router-dom";
import { ShieldCheck, Settings } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import StoriesTray from "../features/stories/components/StoriesTray";
import StoryUploadModal from "../features/stories/components/StoryUploadModal";
import type { StoryGroup } from "../features/stories/types";
import StoryViewer from "../features/stories/components/StoryViewer";

const ChatPage = () => {
  const [selectedConversationId, setSelectedConversationId] = useState<
    number | null
  >(null);
  const [pendingBookmarkMessageId, setPendingBookmarkMessageId] = useState<
    number | null
  >(null);

  const [isStoryUploadOpen, setIsStoryUploadOpen] = useState(false);
  const [storyRefreshKey, setStoryRefreshKey] = useState(0);
  const [selectedStoryGroup, setSelectedStoryGroup] =
    useState<StoryGroup | null>(null);
  const [initialStoryIndex, setInitialStoryIndex] = useState(0);
  const { conversations, loading, error, refreshConversations } =
    useConversations();

  const [requestedStoryId, setRequestedStoryId] = useState<number | null>(null);

  const location = useLocation()

  useEffect(() => {
    const joinedConversationId = (
      location.state as {joinedConversationId?: number} | null
    )?.joinedConversationId;

    if (!joinedConversationId || loading) {
      return
    }

    const joinedConversation = conversations.find(
      (conversation) => conversation.id === joinedConversationId
    )

    if (joinedConversation) {
      setSelectedConversationId(joinedConversationId);

      // Clear the navigation state so a refresh doesn't reopen it

      window.history.replaceState({}, 
        document.title, location.pathname
      )
    }
  }, [location, conversations, loading])

  const handleOpenStoryFromNotification = (storyId: number) => {
    setRequestedStoryId(storyId);
  };

  const handleRequestedStoryHandled = () => {
    setRequestedStoryId(null);
  };

  const openBookmarkedMessage = (conversationId: number, messageId: number) => {
    setPendingBookmarkMessageId(messageId);
    setSelectedConversationId(conversationId);
  };

  const handleConversationArchived = () => {
    setSelectedConversationId(null);
    refreshConversations();
  };

  const handleOpenStory = (group: StoryGroup, initialIndex: number) => {
    setSelectedStoryGroup(group);

    setInitialStoryIndex(initialIndex);
  };

  const handleStoryReplySent = (conversationId: number) => {
    // Refresh the conversation list to include newly created chats

    refreshConversations();

    // Open the conversation where the reply was sent.

    setSelectedConversationId(conversationId);

    // Close the story viewer

    setSelectedStoryGroup(null);
  };

  const { user } = useAuth();

  const { loadPresence } = usePresence();

  const participantIds = useMemo(
    () => [
      ...new Set(
        conversations.flatMap((conversation) => conversation.participants),
      ),
    ],
    [conversations],
  );

  useEffect(() => {
    loadPresence(participantIds);
  }, [participantIds, loadPresence]);

  return (
    <main className="flex h-screen flex-col overflow-hidden bg-slate-950">
      {/* Application Header */}
      <header className="flex h-16 shrink-0 items-center justify-between border-b border-slate-800 px-6">
        <div className="flex items-center gap-3">
          <MessageCircle className="text-blue-400" size={25} />
          <h1 className="text-lg font-bold text-white">RealTime Chat</h1>
        </div>
        <div className="flex items-center gap-4">
          {user?.is_staff && (
            <Link
              to="/moderation"
              className="flex items-center gap-2 rounded-lg border
                    border-slate-700 px-3 py-2 text-sm text-slate-300 transition hover:border-blue-800 hover:text-white"
            >
              <ShieldCheck size={17} />
              Moderation
            </Link>
          )}
          <Link
            to="/settings/privacy"
            className="flex items-center gap-2 rounded-lg border border-slate-700
                px-3 py-2 text-sm text-slate-300 transition hover:border-blue-800 hover:text-white"
          >
            <Settings size={17} />
            Privacy
          </Link>
          <NotificationBell
            onOpenConversation={setSelectedConversationId}
            onOpenStory={handleOpenStoryFromNotification}
          />
        </div>
      </header>

      {/* Stories and Main application Layout */}
      <div className="flex min-h-0 flex-1 flex-col overflow-hidden">
        <StoriesTray
          onCreateStory={() => setIsStoryUploadOpen(true)}
          onOpenStory={handleOpenStory}
          refreshKey={storyRefreshKey}
          requestedStoryId={requestedStoryId}
          onRequestedStoryHandled={handleRequestedStoryHandled}
        />
        <div className="flex min-h-0 flex-1 overflow-hidden">
          {/* Left Sidebar */}
          <section
            className={`min-h-0 h-full w-full overflow-y-auto border-r border-slate-800 md:w-80 lg:w-96 ${
              selectedConversationId !== null ? "hidden" : "block"
            }`}
          >
            <ConversationList
              selectedConversationId={selectedConversationId}
              onSelectConversation={setSelectedConversationId}
              conversations={conversations}
              loading={loading}
              error={error}
              refreshConversations={refreshConversations}
            />
          </section>

          {/* Main Chat Area */}
          <section
            className={`min-h-0 min-w-0 flex-1 overflow-y-auto ${
              selectedConversationId !== null ? "block" : "hidden"
            } md:block`}
          >
            {selectedConversationId !== null ? (
              <MessagePanel
                conversationId={selectedConversationId}
                onBack={() => setSelectedConversationId(null)}
                conversations={conversations}
                onOpenBookmarkedMessage={openBookmarkedMessage}
                pendingBookmarkMessageId={pendingBookmarkMessageId}
                onClearPendingBookmark={() => setPendingBookmarkMessageId(null)}
                onConversationArchived={handleConversationArchived}
                onConversationUpdated={refreshConversations}
              />
            ) : (
              <div className="flex h-full items-center justify-center text-center">
                <div>
                  <MessageCircle
                    size={40}
                    className="mx-auto mb-4 text-blue-400"
                  />
                  <h2 className="text-lg font-semibold text-white">
                    Welcome to RealTime chat
                  </h2>
                  <p className="mt-2 text-sm text-slate-400">
                    Select a conversation to start messaging.
                  </p>
                </div>
              </div>
            )}
          </section>
        </div>
      </div>

      {/* Story Upload Modal */}
      <StoryUploadModal
        isOpen={isStoryUploadOpen}
        onClose={() => setIsStoryUploadOpen(false)}
        onUploaded={() => {
          setStoryRefreshKey((previous) => previous + 1);
        }}
      />

      {/* Full screen Story viewer */}

      <StoryViewer
        group={selectedStoryGroup}
        initialStoryIndex={initialStoryIndex}
        currentUserId={user?.id ?? null}
        onClose={() => setSelectedStoryGroup(null)}
        onDeleted={() => {
          setSelectedStoryGroup(null);
          setStoryRefreshKey((previous) => previous + 1);
        }}
        conversations={conversations}
        onReplySent={handleStoryReplySent}
      />
    </main>
  );
};

export default ChatPage;
