import { useCallback, useEffect, useRef, useState } from "react";
import {
  MessageCircle,
  RefreshCw,
  Search,
  X,
  ArrowLeft,
  Pin,
  PinOff,
  Forward,
  Reply,
  MoreHorizontal,
  Bookmark,
  File,
  Download,
  CalendarClock,
  FileText,
  UserX,
  Bell,
  BellOff,
  Archive,
  Clock,
} from "lucide-react";

import { Users } from "lucide-react";
import GroupDetailsPanel from "../conversations/GroupDetailsPanel";

import { useMessages } from "./useMessages";
import { useChatSocket } from "./useChatSocket";
import MessageComposer from "./MessageComposer";
import { messageService } from "./messageService";
import MessageEditHistory from "./MessageEditHistory";
import type { Message } from "./types";
import type { Conversation } from "../conversations/types";

import AttachmentImage from "./AttachmentImage";
import AttachmentPDF from "./AttachmentPDF";
import LinkPreview from "./LinkPreview";
import { useAuth } from "../../context/AuthContext";

import MessageReactions from "./MessageReactions";

import type { Poll } from "./polls/pollTypes";
import { pollService } from "./polls/pollService";
import PollCard from "./polls/PollCard";
import PollComposer from "./polls/PollComposer";
import type { CreatePollPayload } from "./polls/pollTypes";

import ScheduledMessagesPanel from "./ScheduledMessagesPanel";
import { scheduledMessageService } from "./scheduledMessageService";

import MessageTemplatesPanel from "./MessageTemplatesPanel";
import MessageReportPanel from "./MessageReportPanel";

import { conversationMuteService } from "./conversationMuteService";

import { conversationService } from "../conversations/conversationService";

import VoiceMessagePlayer from "./VoiceMessagePlayer";

import {
  disappearingMessageService,
  type DisappearingMessageSettings,
  type MessageExpiry,
} from "./disappearingMessageService";

import {
  translationService,
  SUPPORTED_LANGUAGES,
  type LanguageCode,
  type TranslationResponse,
} from "./translationService";

import { blockingService } from "../presence/blockingService";
interface MessagePanelProps {
  conversationId: number;
  onBack: () => void;
  onConversationArchived: () => void;
  conversations: Conversation[];
  onOpenBookmarkedMessage: (conversationId: number, messageId: number) => void;
  pendingBookmarkMessageId: number | null;
  onClearPendingBookmark: () => void;
  onConversationUpdated: () => void | Promise<void>;
}

const formatFileSize = (bytes: number) => {
  if (bytes < 1024) return `${bytes} B`;

  if (bytes < 1024 * 1024) {
    return `${(bytes / 1024).toFixed(1)} KB`;
  }

  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
};

const MessagePanel = ({
  conversationId,
  onBack,
  onConversationArchived,
  conversations,
  onOpenBookmarkedMessage,
  pendingBookmarkMessageId,
  onClearPendingBookmark,
  onConversationUpdated,
}: MessagePanelProps) => {
  const {
    messages,
    setMessages,
    updateMessage,
    updateMessageReactions,
    updatePinnedMessage,
    markMessageDeleted,
    removeExpiredMessage,
    loading,
    loadingOlder,
    hasMore,
    error,
    refreshMessages,
    loadOlderMessages,
  } = useMessages(conversationId);

  const { user } = useAuth();

  const [searchQuery, setSearchQuery] = useState("");
  const [searchSender, setSearchSender] = useState("");
  const [searchDateFrom, setSearchDateFrom] = useState("");
  const [searchDateTo, setSearchDateTo] = useState("");
  const [searchResults, setSearchResults] = useState<Message[]>([]);
  const [searchNextUrl, setSearchNextUrl] = useState<string | null>(null);
  const [loadingMoreSearch, setLoadingMoreSearch] = useState(false);
  const [searching, setSearching] = useState(false);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [showSearch, setShowSearch] = useState(false);
  const [hasSearched, setHasSearched] = useState(false);
  const [readMessageIds, setReadMessageIds] = useState<number[]>([]);
  const [deliveredMessageIds, setDeliveredMessageIds] = useState<number[]>([]);
  const [editingMessageId, setEditingMessageId] = useState<number | null>(null);
  const [editContent, setEditContent] = useState("");
  const [savingEdit, setSavingEdit] = useState(false);
  const [editError, setEditError] = useState<string | null>(null);
  const [historyMessageId, setHistoryMessageId] = useState<number | null>(null);
  const [openActionMenuId, setOpenActionMenuId] = useState<number | null>(null);
  const [reportMessageId, setReportMessageId] = useState<number | null>(null);
  const [bookmarkedMessages, setBookmarkedMessages] = useState<number[]>([]);
  const [showBookmarks, setShowBookmarks] = useState(false);
  const [savedMessages, setSavedMessages] = useState<Message[]>([]);
  const [downloadingAttachmentId, setDownloadingAttachmentId] = useState<
    number | null
  >(null);
  const [attachmentDownloadError, setAttachmentDownloadError] = useState<
    string | null
  >(null);
  const [failedAttachment, setFailedAttachment] = useState<{
    attachmentId: number;
    filename: string;
  } | null>(null);

  // message forwading

  const [forwardingMessage, setForwardingMessage] = useState<Message | null>(
    null,
  );
  const [selectedDestinations, setSelectedDestinations] = useState<number[]>(
    [],
  );
  const [forwarding, setForwarding] = useState(false);
  const [forwardError, setForwardError] = useState<string | null>(null);

  const [replyingTo, setReplyingTo] = useState<Message | null>(null);

  const [translationMessageId, setTranslationMessageId] = useState<
    number | null
  >(null);

  const [translations, setTranslations] = useState<
    Record<number, TranslationResponse>
  >({});

  const [sourceLanguage, setSourceLanguage] = useState<LanguageCode>("en");
  const [targetLanguage, setTargetLanguage] = useState<LanguageCode>("sw");
  const [translatingMessageId, setTranslatingMessageId] = useState<
    number | null
  >(null);
  const [translationError, setTranslationError] = useState<string | null>(null);
  const [showGroupDetails, setShowGroupDetails] = useState(false);

  const bottomRef = useRef<HTMLDivElement | null>(null);

  const messagesContainerRef = useRef<HTMLDivElement | null>(null);
  const previousScrollHeightRef = useRef<number | null>(null);

  const actionMenuRef = useRef<HTMLDivElement | null>(null);

  const [highlightedMessageId, setHighlightedMessageId] = useState<
    number | null
  >(null);

  const [polls, setPolls] = useState<Poll[]>([]);
  const [pollIsLoading, setPollIsLoading] = useState(false);
  const [pollError, setPollError] = useState<string | null>(null);
  const [showPollComposer, setShowPollComposer] = useState(false);

  const [showPolls, setShowPolls] = useState(false);

  const pendingJumpMessageIdRef = useRef<number | null>(null);

  const [showScheduledMessages, setShowScheduledMessages] = useState(false);
  const [scheduledRefreshKey, setScheduledRefreshKey] = useState(0);

  const [showMessageTemplates, setShowMessageTemplates] = useState(false);

  const [templateToInsert, setTemplateToInsert] = useState<string | null>(null);

  const [isMuted, setIsMuted] = useState(false);
  const [isUpdatingMute, setIsUpdatingMute] = useState(false);

  const [isArchiving, setIsArchiving] = useState(false);

  // Disappearing message settings

  const [showDisappearingSettings, setShowDisappearingSettings] =
    useState(false);
  const [disappearingSettings, setDisappearingSettings] =
    useState<DisappearingMessageSettings | null>(null);

  const [isLoadingDisappearingSettings, setIsLoadingDisappearingSettings] =
    useState(false);

  const [isSavingDisappearingSettings, setIsSavingDisappearingSettings] =
    useState(false);

  const [disappearingSettingsError, setDisappearingSettingsError] = useState<
    string | null
  >(null);

  // Restore read indicators from messages loaded through the rest API.

  useEffect(() => {
    if (!user) return;

    const previouslyReadIds = messages
      .filter((message) => {
        const isOwnMessage = message.sender === user.username;

        const wasReadBySomeoneElse =
          Array.isArray(message.read_by) &&
          message.read_by.some((reader) => reader !== user.username);

        return isOwnMessage && wasReadBySomeoneElse;
      })
      .map((message) => message.id);

    setReadMessageIds((previousIds) => [
      ...new Set([...previousIds, ...previouslyReadIds]),
    ]);
  }, [messages, user]);

  // Restore delivery indicators from messages loaded through the REST API.

  useEffect(() => {
    if (!user) return;

    const previouslyDeliveredIds = messages
      .filter((message) => {
        const isOwnMessage = message.sender === user.username;

        const wasDeliveredToSomeoneElse =
          Array.isArray(message.delivered_to) &&
          message.delivered_to.some((recipient) => recipient !== user.username);

        return isOwnMessage && wasDeliveredToSomeoneElse;
      })
      .map((message) => message.id);

    setDeliveredMessageIds((previousIds) => [
      ...new Set([...previousIds, ...previouslyDeliveredIds]),
    ]);
  }, [messages, user]);

  const handlePollUpdated = useCallback((incomingPoll: Poll) => {
    setPolls((previousPolls) => {
      const exists = previousPolls.some((poll) => poll.id === incomingPoll.id);

      if (exists) {
        return previousPolls.map((poll) =>
          poll.id === incomingPoll.id ? incomingPoll : poll,
        );
      }

      return [incomingPoll, ...previousPolls];
    });
  }, []);

  useEffect(() => {
    let isActive = true;

    const loadPolls = async () => {
      try {
        setPollIsLoading(true);
        setPollError(null);
        setPolls([]);

        const response = await pollService.getPolls(conversationId);

        if (isActive) {
          setPolls(response);
        }
      } catch (error) {
        console.error("Failed to load polls:", error);

        if (isActive) {
          setPollError("Unable to load polls.");
        }
      } finally {
        if (isActive) {
          setPollIsLoading(false);
        }
      }
    };

    loadPolls();

    return () => {
      isActive = false;
    };
  }, [conversationId]);

  const handleCreatePoll = async (payload: CreatePollPayload) => {
    const createdPoll = await pollService.createPoll(conversationId, payload);

    handlePollUpdated(createdPoll);
  };

  const handleVote = async (pollId: number, optionId: number) => {
    const updatedPoll = await pollService.vote(
      conversationId,
      pollId,
      optionId,
    );

    handlePollUpdated(updatedPoll);
  };

  const handleClosePoll = async (pollId: number) => {
    const updatedPoll = await pollService.closePoll(conversationId, pollId);

    handlePollUpdated(updatedPoll);
  };

  const handleSearch = async () => {
    const query = searchQuery.trim();

    if (!query) return;

    try {
      setSearching(true);
      setSearchError(null);

      // Reset previous search pagination
      setSearchResults([]);
      setSearchNextUrl(null);

      const response = await messageService.searchMessages(
        conversationId,
        query,
        {
          ...(searchSender ? { sender: Number(searchSender) } : {}),
          ...(searchDateFrom ? { date_from: searchDateFrom } : {}),
          ...(searchDateTo ? { date_to: searchDateTo } : {}),
        },
      );

      console.log("Search API response:", response);
      console.log("Search results:", response.results);

      setSearchResults(response.results);
      setSearchNextUrl(response.next);
      setHasSearched(true);
    } catch (error) {
      console.error("Message search failed:", error);
      setSearchError("Unable to search messages. Please try again.");
    } finally {
      setSearching(false);
    }
  };

  const handleLoadMoreSearch = async () => {
    if (!searchNextUrl || loadingMoreSearch) return;

    try {
      setLoadingMoreSearch(true);
      setSearchError(null);

      const response = await messageService.getNextSearchPage(searchNextUrl);

      setSearchResults((previousResults) => {
        // prevent duplicate messages

        const existingIds = new Set(
          previousResults.map((message) => message.id),
        );

        const newMessages = response.results.filter(
          (message) => !existingIds.has(message.id),
        );

        return [...previousResults, ...newMessages];
      });

      setSearchNextUrl(response.next);
    } catch (error) {
      console.error("Failed to load more search results:", error);
      setSearchError("Unable to load more search results.");
    } finally {
      setLoadingMoreSearch(false);
    }
  };

  const handleJumpToMessage = async (messageId: number) => {
    const messageElement = document.getElementById(`message-${messageId}`);

    // if the message is already rendered, scroll directly to it.

    if (messageElement) {
      messageElement.scrollIntoView({
        behavior: "smooth",
        block: "center",
      });

      setHighlightedMessageId(messageId);

      setTimeout(() => {
        setHighlightedMessageId((currentId) =>
          currentId === messageId ? null : currentId,
        );
      }, 2500);
      return;
    }

    // otherwise, retrieve the message from the backend.

    try {
      const message = await messageService.getMessageById(
        conversationId,
        messageId,
      );

      pendingJumpMessageIdRef.current = messageId;

      setMessages((previousMessages) => {
        const alreadyExists = previousMessages.some(
          (item) => item.id === message.id,
        );

        if (alreadyExists) {
          return previousMessages;
        }

        return [...previousMessages, message].sort((a, b) => a.id - b.id);
      });

      // we'll handle scrolling after react renders the message.

      setHighlightedMessageId(messageId);
    } catch (error) {
      console.error("Failed to retrieve message", error);
      setSearchError("Unable to retrieve this message");
    }
  };

  useEffect(() => {
    if (pendingBookmarkMessageId === null || loading) return;

    const messageId = pendingBookmarkMessageId;

    onClearPendingBookmark();
    handleJumpToMessage(messageId);
  }, [
    pendingBookmarkMessageId,
    loading,
    conversationId,
    onClearPendingBookmark,
  ]);

  // Receive messages from the websocket

  const handleIncomingMessage = useCallback(
    (message: (typeof messages)[number]) => {
      setMessages((previousMessages) => {
        //prevent duplicate messages

        if (previousMessages.some((item) => item.id == message.id)) {
          return previousMessages;
        }
        return [...previousMessages, message];
      });
    },
    [setMessages],
  );

  const handleTooglePin = async (messageId: number) => {
    try {
      const response = await messageService.togglePin(
        conversationId,
        messageId,
      );
      updatePinnedMessage(
        response.message_id,
        response.is_pinned,
        response.pinned_at,
        response.pinned_by,
      );
    } catch (error) {
      console.error("Failed to toggle message pin:", error);
    }
  };

  // Establish the websocket connection

  const lastMessageId = messages.reduce(
    (lastId, message) => Math.max(lastId, message.id),
    0,
  );

  const {
    isConnected,
    connectionError,
    serverError,
    serverErrorId,
    sendMessage,
    readReceipt,
    deliveryReceipt,
    markAsRead,
    sendTyping,
    typingUsers,
  } = useChatSocket(
    conversationId,
    handleIncomingMessage,
    lastMessageId,
    updateMessage,
    markMessageDeleted,
    updateMessageReactions,
    updatePinnedMessage,
    handlePollUpdated,
    removeExpiredMessage,
  );

  // clear previous conversation's read statuses.
  useEffect(() => {
    setReadMessageIds([]);
    setDeliveredMessageIds([]);
  }, [conversationId]);

  // Load the mute status for the selected conversation.

  useEffect(() => {
    let isActive = true;

    const loadMuteStatus = async () => {
      try {
        setIsMuted(false);

        const muted =
          await conversationMuteService.getMuteStatus(conversationId);

        if (isActive) {
          setIsMuted(muted);
        }
      } catch (error) {
        console.error("Failed to load conversation mute status:", error);
      }
    };

    loadMuteStatus();

    return () => {
      isActive = false;
    };
  }, [conversationId]);

  // track messages deliverd and read by other participants

  useEffect(() => {
    if (!deliveryReceipt) return;

    console.log("DELIVERY DEBUG:", {
      receiptConversationId: deliveryReceipt.conversation_id,
      activeConversationId: conversationId,
      receiptType: typeof deliveryReceipt.conversation_id,
      activeType: typeof conversationId,
      receiptUser: deliveryReceipt.user,
      currentUser: user?.username,
      messageIds: deliveryReceipt.message_ids,
    });

    if (Number(deliveryReceipt.conversation_id) !== Number(conversationId)) {
      return;
    }

    // Ignore receipts generated by the current user.

    if (deliveryReceipt.user === user?.username) {
      return;
    }

    setDeliveredMessageIds((previousIds) => [
      ...new Set([...previousIds, ...deliveryReceipt.message_ids]),
    ]);
  }, [deliveryReceipt, conversationId, user?.username]);

  // Track messages read by other participants.

  useEffect(() => {
    if (!readReceipt) return;

    if (Number(readReceipt.conversation_id) !== conversationId) {
      return;
    }

    if (readReceipt.user === user?.username) {
      return;
    }

    // Reading a message also means it was delivered.

    setDeliveredMessageIds((previousIds) => [
      ...new Set([...previousIds, ...readReceipt.message_ids]),
    ]);

    setReadMessageIds((previousIds) => [
      ...new Set([...previousIds, ...readReceipt.message_ids]),
    ]);
  }, [readReceipt, conversationId, user?.username]);

  useEffect(() => {
    if (isConnected && document.visibilityState === "visible") {
      markAsRead();
    }
  }, [isConnected, messages, markAsRead]);

  useEffect(() => {
    const handleVisibilityChange = () => {
      if (document.visibilityState === "visible" && isConnected) {
        markAsRead();
      }
    };

    document.addEventListener("visibilitychange", handleVisibilityChange);

    return () => {
      document.removeEventListener("visibilitychange", handleVisibilityChange);
    };
  }, [isConnected, markAsRead]);

  const handleScheduleMessage = async (
    content: string,
    scheduledFor: string,
  ) => {
    if (replyingTo) {
      throw new Error("Scheduled replies are not supported yet.");
    }

    await scheduledMessageService.createScheduledMessage(conversationId, {
      content,
      scheduled_for: scheduledFor,
    });

    setScheduledRefreshKey((previous) => previous + 1);
  };

  // send messages through the websocket

  const handleSendMessage = async (content: string, files: File[]) => {
    try {
      // Keep Websocket messaging for ordinary text messages.

      if (files.length === 0) {
        await sendMessage(content, replyingTo?.id ?? null);
        return
      }

      // Send the message and attachments together through REST.

      await messageService.sendMessage(
        conversationId,
        content,
        replyingTo?.id ?? null,
        null,
        files
      );

      // Refresh to display the message with its attachments.

      await refreshMessages()

      setReplyingTo(null)
    } catch (error) {
      console.error("Failed to send message:", error);
      throw error;
    }
  }

  const handleEditMessage = async (messageId: number) => {
    const content = editContent.trim();
    if (!content || savingEdit) return;

    try {
      setSavingEdit(true);
      setEditError(null);
      const updatedMessage = await messageService.editMessage(
        conversationId,
        messageId,
        content,
      );

      updateMessage(updatedMessage);

      setEditingMessageId(null);
      setEditContent("");
    } catch (error) {
      console.error("Failed to edit message:", error);
      setEditError("Unable to edit message. Please try again.");
    } finally {
      setSavingEdit(false);
    }
  };

  useEffect(() => {
    if (openActionMenuId === null) return;

    const handleOutsideClick = (event: MouseEvent) => {
      if (
        actionMenuRef.current &&
        !actionMenuRef.current.contains(event.target as Node)
      ) {
        setOpenActionMenuId(null);
      }
    };

    const handleEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setOpenActionMenuId(null);
      }
    };

    document.addEventListener("mousedown", handleOutsideClick);
    document.addEventListener("keydown", handleEscape);

    return () => {
      document.removeEventListener("mousedown", handleOutsideClick);
      document.removeEventListener("keydown", handleEscape);
    };
  }, [openActionMenuId]);

  // handle delete message

  const handleDeleteMessage = async (
    messageId: number,
    deleteFor: "me" | "everyone",
  ) => {
    try {
      const response = await messageService.deleteMessage(
        conversationId,
        messageId,
        deleteFor,
      );

      if (deleteFor === "me") {
        setMessages((previousMessages) =>
          previousMessages.filter((message) => message.id !== messageId),
        );
      } else {
        updateMessage(response as Message);
      }
    } catch (error) {
      console.error("Failed to delete message:", error);
    }
  };

  const handleDownloadAttachment = async (
    attachmentId: number,
    filename: string,
  ) => {
    try {
      setAttachmentDownloadError(null);
      setFailedAttachment(null);
      setDownloadingAttachmentId(attachmentId);
      const blob = await messageService.downloadAttachment(attachmentId);

      const downloadUrl = URL.createObjectURL(blob);

      const link = document.createElement("a");

      link.href = downloadUrl;
      link.download = filename;

      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);

      setTimeout(() => {
        URL.revokeObjectURL(downloadUrl);
      }, 1000);
    } catch (error) {
      console.error("Failed to download attachment:", error);
      setAttachmentDownloadError(
        "Unable to download this attachment. please try again.",
      );
      setFailedAttachment({
        attachmentId,
        filename,
      });
    } finally {
      setDownloadingAttachmentId(null);
    }
  };

  const handleReact = async (messageId: number, emoji: string) => {
    try {
      const response = await messageService.toggleReaction(
        conversationId,
        messageId,
        emoji,
      );
      updateMessageReactions(messageId, response.reactions);
    } catch (error) {
      console.error("Failed to toogle reaction:", error);
    }
  };

  const handleOpenTranslation = (messageId: number) => {
    setTranslationMessageId((previous) =>
      previous === messageId ? null : messageId,
    );
    setTranslationError(null);
    setOpenActionMenuId(null);
  };

  const handleTranslateMessage = async (message: Message) => {
    if (translatingMessageId !== null) return;

    if (sourceLanguage === targetLanguage) {
      setTranslationError("Choose two different languages.");
      return;
    }

    try {
      setTranslationError(null);

      setTranslatingMessageId(message.id);

      const result = await translationService.translateMessage(
        conversationId,
        message.id,
        {
          source_language: sourceLanguage,
          target_language: targetLanguage,
        },
      );

      setTranslations((previous) => ({
        ...previous,
        [message.id]: result,
      }));
    } catch (error) {
      console.error("Message translation failed:", error);
      setTranslationError(
        "Unable to translate this message. Please try again.",
      );
    } finally {
      setTranslatingMessageId(null);
    }
  };

  const handleCopyTranslation = async (messageId: number) => {
    const translation = translations[messageId];

    if (!translation) return;

    try {
      await navigator.clipboard.writeText(translation.translated_text);
    } catch (error) {
      console.error("Failed to copy translation:", error);
      setTranslationError("Unable to copy the translation.");
    }
  };

  const handleOpenForward = (message: Message) => {
    setForwardingMessage(message);
    setSelectedDestinations([]);
    setForwardError(null);
  };

  const handleToggleDestination = (conversationId: number) => {
    setSelectedDestinations((previous) =>
      previous.includes(conversationId)
        ? previous.filter((id) => id !== conversationId)
        : [...previous, conversationId],
    );
  };

  const handleForwardMessage = async () => {
    if (!forwardingMessage || selectedDestinations.length === 0) {
      return;
    }

    try {
      setForwarding(true);
      setForwardError(null);

      const response = await messageService.forwardMessage(
        conversationId,
        forwardingMessage.id,
        selectedDestinations,
      );

      // if the current conversation is also a destination
      // refresh its message to display the forwarded copy

      if (selectedDestinations.includes(conversationId)) {
        await refreshMessages();
      }

      console.log(`
        Successfully forwarded a message to ${response.forwarded_count} conversations.`);

      setForwardingMessage(null);
      setSelectedDestinations([]);
    } catch (error: any) {
      console.error("Failed to forward message:", error);

      setForwardError(
        error.response?.data?.error ||
          "Unable to forward message. Please try again.",
      );
    } finally {
      setForwarding(false);
    }
  };

  // scroll to the latest message
  // Handle scroll when the message changes

  useEffect(() => {
    const container = messagesContainerRef.current;
    if (!container) return;

    // First, check wheather we are jumping to a search result.

    const pendingMessageId = pendingJumpMessageIdRef.current;

    if (pendingMessageId !== null) {
      const targetMessage = document.getElementById(
        `message-${pendingMessageId}`,
      );

      if (targetMessage) {
        targetMessage.scrollIntoView({
          behavior: "smooth",
          block: "center",
        });
        setHighlightedMessageId(pendingMessageId);

        pendingJumpMessageIdRef.current = null;
        setTimeout(() => {
          setHighlightedMessageId((currentId) =>
            currentId ? null : currentId,
          );
        }, 2500);
        return;
      }
    }

    // preserve scroll position when older messages are loaded.

    const previousHeight = previousScrollHeightRef.current;

    if (previousHeight !== null) {
      const heightDifference = container.scrollHeight - previousHeight;

      container.scrollTop += heightDifference;

      previousScrollHeightRef.current = null;

      return;
    }

    // otherwise, scroll to the  latest message.

    bottomRef.current?.scrollIntoView({
      behavior: "smooth",
    });
  }, [messages]);

  const pinnedMessage = messages.find((message) => message.is_pinned);

  const toggleBookmark = async (messageId: number) => {
    try {
      if (bookmarkedMessages.includes(messageId)) {
        await messageService.removeBookmark(messageId);

        setBookmarkedMessages((prev) => prev.filter((id) => id !== messageId));
      } else {
        await messageService.bookmarkMessage(messageId);

        setBookmarkedMessages((prev) => [...prev, messageId]);
      }

      setSavedMessages((previous) =>
        bookmarkedMessages.includes(messageId)
          ? previous.filter((message) => message.id !== messageId)
          : previous,
      );
    } catch (error) {
      console.error("failed to update bookmark", error);
    }
  };

  useEffect(() => {
    const fetchBookmarks = async () => {
      try {
        const bookmarks = await messageService.getBookmarkedMessages();

        setBookmarkedMessages(bookmarks.map((message: Message) => message.id));
      } catch (error) {
        console.error("Failed to load bookmarks:", error);
      }
    };
    fetchBookmarks();
  }, []);

  useEffect(() => {
    let isActive = true;
    const loadDisappearingSettings = async () => {
      try {
        setIsLoadingDisappearingSettings(true);

        setDisappearingSettingsError(null);
        setDisappearingSettings(null);

        const settings =
          await disappearingMessageService.getSettings(conversationId);

        if (isActive) {
          setDisappearingSettings(settings);
        }
      } catch (error) {
        console.error("Failed to load disappearing message settings:", error);

        if (isActive) {
          setDisappearingSettingsError(
            "Unable to load disappearing message settings.",
          );
        }
      } finally {
        if (isActive) {
          setIsLoadingDisappearingSettings(false);
        }
      }
    };

    loadDisappearingSettings();

    return () => {
      isActive = false;
    };
  }, [conversationId]);

  const currentConversation = conversations.find(
    (conversation) => conversation.id === conversationId,
  );

  const isPrivateConversation = currentConversation
    ? !currentConversation.is_group
    : false;

  const canManageDisappearingMessages =
    !!currentConversation &&
    (!currentConversation.is_group ||
      currentConversation.owner === user?.id ||
      currentConversation.admin_ids.includes(user?.id ?? -1));

  const otherParticipant = currentConversation?.participant_details.find(
    (participant) => participant.id !== user?.id,
  );

  const handleBlockUser = async () => {
    if (!otherParticipant || !isPrivateConversation) return;

    const confirmed = window.confirm(
      `Are you sure you want to block ${otherParticipant.display_name}?
      They will no longer be able to send you private messages.`,
    );

    if (!confirmed) return;

    try {
      await blockingService.blockUser(otherParticipant.id);

      window.alert(`${otherParticipant.display_name} has been blocked.`);

      onBack();
    } catch (error) {
      console.error("Failed to unblock user:", error);

      window.alert("Unable to block this user. Please try again.");
    }
  };

  const handleUpdateDisappearingSettings = async (
    updates: Partial<
      Pick<
        DisappearingMessageSettings,
        "disappearing_messages" | "message_expiry"
      >
    >,
  ) => {
    try {
      setIsSavingDisappearingSettings(true);

      setDisappearingSettingsError(null);

      const updateSettings = await disappearingMessageService.updateSettings(
        conversationId,
        updates,
      );

      setDisappearingSettings(updateSettings);
    } catch (error) {
      console.error("Failed to update disappearing message settings:", error);

      setDisappearingSettingsError(
        "Unable to update settings. Please try again.",
      );
    } finally {
      setIsSavingDisappearingSettings(false);
    }
  };

  const handleToggleMute = async () => {
    try {
      setIsUpdatingMute(true);

      if (isMuted) {
        await conversationMuteService.unmuteConversation(conversationId);
        setIsMuted(false);
      } else {
        await conversationMuteService.muteConversation(conversationId);
        setIsMuted(true);
      }
    } catch (error) {
      console.error("Failed to update conversation mute status:", error);
      window.alert("Unable to update mute settings. Please try again.");
    } finally {
      setIsUpdatingMute(false);
    }
  };

  const handleArchiveConversation = async () => {
    const confirmed = window.confirm(
      "Are yoy sure you want to archive this conversation?",
    );

    if (!confirmed) {
      return;
    }

    try {
      setIsArchiving(true);

      await conversationService.archiveConversation(conversationId);

      onConversationArchived();
    } catch (error) {
      console.error("Failed to archieve conversation:", error);
      window.alert("Unable to archive conversation. Please try again.");
    } finally {
      setIsArchiving(false);
    }
  };

  return (
    <div className="relative flex h-full flex-col bg-slate-950">
      {/* Header */}
      <header className="flex items-center justify-between border-b border-slate-800 p-5">
        <div className="flex min-w-0 items-center gap-3">
          <button
            onClick={onBack}
            className="shrink-0 rounded-lg p-2 text-slate-400
                hover:bg-slate-800 hover:text-white md:hidden"
          >
            <ArrowLeft size={20} />
          </button>
          <div>
            <h2 className="font-semibold text-white">
              {currentConversation?.name || `Conversation #${conversationId}`}
            </h2>
            {currentConversation?.is_group && (
              <p className="mt-1 text-xs text-slate-400">
                {currentConversation.participants.length} members
              </p>
            )}

            <p className="mt-1 text-xs text-slate-400">
              {isConnected ? "Connected" : "Connecting..."}
            </p>
            {readReceipt &&
              Number(readReceipt.conversation_id) === conversationId && (
                <p className="mt-2 text-xs text-green-400">
                  <span className="font-semibold">{readReceipt.user}</span> read{" "}
                  {readReceipt.count}
                  message(s), Unread: {readReceipt.unread_count}
                </p>
              )}
          </div>
        </div>

        <div className="flex items-center gap-3">
          <span
            className={`h-2.5 w-2.5 rounded-full ${isConnected ? "bg-green-500" : "bg-yellow-500"}`}
            title={isConnected ? "Connected" : "Disconnected"}
          />

          {currentConversation?.is_group && (
            <button
              type="button"
              onClick={() => setShowGroupDetails(true)}
              title="Group details and administration"
              className={`flex items-center gap-2 rounded-lg px-3 py-2 text-xs
              font-medium transition hover:bg-slate-800 ${
                showGroupDetails
                  ? "text-blue-400"
                  : "text-slate-400 hover:text-white"
              }`}
            >
              <Users size={17} />
              <span>Group Details</span>
            </button>
          )}

          {isPrivateConversation && otherParticipant && (
            <button
              type="button"
              onClick={handleBlockUser}
              title={`Block ${otherParticipant.display_name}`}
              className="flex items-center gap-2 rounded-lg px-3
            py-2 text-xs font-medium text-red-400 transition hover:bg-red-500/10 hover:text-red-300"
            >
              <UserX size={16} />
              <span>Block User</span>
            </button>
          )}

          <button
            type="button"
            onClick={() => setShowDisappearingSettings((previous) => !previous)}
            title="Disappearing message settings"
            className={`flex items-center gap-2 rounded-lg px-3 py-2 text-xs
            font-medium transition hover:bg-slate-800 ${showDisappearingSettings ? "text-blue-400" : "text-slate-400 hover:text-white"}`}
          >
            <Clock size={16} />
            <span>Disappearing</span>
          </button>

          <button
            type="button"
            onClick={handleToggleMute}
            disabled={isUpdatingMute}
            title={isMuted ? "Unmute conversation" : "Mute conversation"}
            className={`flex items-center gap-2 rounded-lg px-3 py-2 text-xs
            font-medium transition hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-50 ${
              isMuted
                ? "text-yellow-400 hover:text-yellow-300"
                : "text-slate-400 hover-text-white"
            }`}
          >
            {isMuted ? <BellOff size={16} /> : <Bell size={16} />}
            <span>
              {isUpdatingMute ? "Updating..." : isMuted ? "Unmute" : "Mute"}
            </span>
          </button>

          <button
            onClick={handleArchiveConversation}
            disabled={isArchiving}
            title="Archive conversation"
            className="flex items-center gap-2 rounded-lg px-3 py-2 text-xs
          font-medium text-slate-400 transition hover:bg-slate-800 hover:text-white disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Archive size={16} />
            <span>{isArchiving ? "Archiving..." : "Archive"}</span>
          </button>

          <button
            type="button"
            onClick={() => setShowMessageTemplates((previous) => !previous)}
            title="Message templates"
            className={`rounded-lg p-2 transition hover:bg-slate-800 hover:text-white
            ${showMessageTemplates ? "text-blue-400" : "text-slate-400"}`}
          >
            <FileText size={18} />
          </button>

          <button
            type="button"
            onClick={() => setShowScheduledMessages((previous) => !previous)}
            title="Scheduled messages"
            className={`rounded-lg p-2 transition hover:bg-slate-800 hover:text-white ${
              showScheduledMessages ? "text-blue-400" : "text-slate-400"
            }`}
          >
            <CalendarClock size={18} />
          </button>

          <button
            onClick={() => {
              setShowSearch((previous) => !previous);
              setSearchQuery("");
              setSearchSender("");
              setSearchDateFrom("");
              setSearchDateTo("");
              setSearchResults([]);
              setSearchError(null);
              setHasSearched(false);
            }}
            title="Search messages"
            className="rounded-lg p-2 text-slate-400 transition hover:bg-slate-800 hover:text-white"
          >
            <Search size={18} />
          </button>

          <button
            type="button"
            onClick={async () => {
              try {
                const bookmarks = await messageService.getBookmarkedMessages();

                setSavedMessages(bookmarks);
                setShowBookmarks(true);
              } catch (error) {
                console.error("Failed to fetch bookmarks:", error);
              }
            }}
            title="Saved Messages"
            className="rounded-lg p-2 text-slate-400 transition hover:bg-slate-800 hover:text-white"
          >
            <Bookmark size={18} />
          </button>

          <button
            onClick={refreshMessages}
            disabled={loading}
            title="Refresh Messages"
            className="rounded-lg p-2 text-slate-400 transition  hover:bg-slate-800
                hover:text-white disabled:opacity-50"
          >
            <RefreshCw size={18} className={loading ? "animate-spin" : ""} />
          </button>
        </div>
      </header>

      {showDisappearingSettings && (
        <section className="border-b border-slate-800 bg-slate-900 p-5">
          <div className="mx-auto max-w-2xl">
            <div className="mb-4 flex items-center justify-between">
              <h3 className="font-semibold text-white">
                Disappearing Messages
              </h3>
              <button
                type="button"
                onClick={() => setShowDisappearingSettings(false)}
                className="rounded-lg p-1 text-slate-400 hover:bg-slate-800 hover:text-white"
              >
                <X size={18} />
              </button>
            </div>

            {isLoadingDisappearingSettings && (
              <p className="text-sm text-slate-400">Loading settings...</p>
            )}

            {disappearingSettingsError && (
              <p className="mb-3 text-sm text-red-400">
                {disappearingSettingsError}
              </p>
            )}

            {disappearingSettings && (
              <div className="space-y-5">
                <div className="flex items-center justify-between gap-4">
                  <div>
                    <p className="text-sm font-medium text-white">
                      Disappearing messages
                    </p>
                    <p className="mt-1 text-xs text-slate-400">
                      New messages will automatically expire.
                    </p>
                  </div>

                  <button
                    type="button"
                    disabled={
                      isSavingDisappearingSettings ||
                      !canManageDisappearingMessages
                    }
                    onClick={() =>
                      handleUpdateDisappearingSettings({
                        disappearing_messages:
                          !disappearingSettings.disappearing_messages,
                      })
                    }
                    className={`rounded-full px-4 py-2  text-xs font-semibold transition 
                    disabled:cursor-not-allowed disabled:opacity-50 ${
                      disappearingSettings.disappearing_messages
                        ? "bg-green-600 text-white hover:bg-green-500"
                        : "bg-slate-700 text-slate-300 hover:bg-slate-600"
                    }`}
                  >
                    {disappearingSettings.disappearing_messages
                      ? "Enabled"
                      : "Disabled"}
                  </button>
                </div>
                <div>
                  <label
                    htmlFor="message-expiry"
                    className="mb-2 block text-sm font-medium text-white"
                  >
                    Message expiry duration
                  </label>

                  <select
                    id="message-expiry"
                    value={disappearingSettings.message_expiry}
                    disabled={
                      isSavingDisappearingSettings ||
                      !canManageDisappearingMessages
                    }
                    onChange={(event) =>
                      handleUpdateDisappearingSettings({
                        message_expiry: event.target.value as MessageExpiry,
                      })
                    }
                    className="w-full rounded-lg border border-slate-700 bg-slate-800 px-3
                  py-2 text-sm text-white outline-none focus:border-blue-500 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    <option value="24_hours">24 Hours</option>
                    <option value="7_days">7 Days</option>
                    <option value="90_days">90 Days</option>
                  </select>
                </div>

                {!canManageDisappearingMessages && (
                  <p className="text-xs text-yellow-400">
                    Only group administrators and owners can change this
                    settings.
                  </p>
                )}

                {isSavingDisappearingSettings && (
                  <p className="text-xs text-blue-400">Saving settings...</p>
                )}
                <p className="text-xs leading-relaxed text-slate-500">
                  Changes apply to new messages only. Existing messages keep
                  their original expiry times.
                </p>
              </div>
            )}
          </div>
        </section>
      )}
      {showScheduledMessages && (
        <ScheduledMessagesPanel
          conversationId={conversationId}
          refreshKey={scheduledRefreshKey}
          onClose={() => setShowScheduledMessages(false)}
        />
      )}
      {showMessageTemplates && (
        <MessageTemplatesPanel
          onClose={() => setShowMessageTemplates(false)}
          onUseTemplate={(content) => {
            setTemplateToInsert(content);
            setShowMessageTemplates(false);
          }}
        />
      )}
      {showBookmarks && (
        <div className="border-b border-slate-800 bg-slate-900 p-4">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-white">Saved Messages</h3>
            <button
              type="button"
              onClick={() => setShowBookmarks(false)}
              className="rounded-lg p-1 text-slate-400 hover:bg-slate-800 hover:text-white"
            >
              <X size={18} />
            </button>
          </div>

          {savedMessages.length === 0 ? (
            <p className="text-sm text-slate-400">No saved messages yet</p>
          ) : (
            <div className="max-h-64 space-y-2 overflow-y-auto">
              {savedMessages.map((message) => (
                <button
                  key={message.id}
                  type="button"
                  onClick={() => {
                    setShowBookmarks(false);
                    if (message.conversation !== conversationId) {
                      onOpenBookmarkedMessage(message.conversation, message.id);
                      return;
                    }
                    handleJumpToMessage(message.id);
                  }}
                  className="block w-full rounded-lg border border-slate-700 bg-slate-800
                p-3 text-left hover:bg-slate-700"
                >
                  <p className="text-xs text-slate-400">{message.sender}</p>
                  <p className="mt-1 text-sm text-white">{message.content}</p>
                </button>
              ))}
            </div>
          )}
        </div>
      )}

      {showSearch && (
        <div className="border-b border-slate-800 bg-slate-900 p-4">
          <form
            onSubmit={(event) => {
              event.preventDefault();
              handleSearch();
            }}
            className="flex gap-2"
          >
            <input
              type="text"
              value={searchQuery}
              onChange={(event) => setSearchQuery(event.target.value)}
              placeholder="Search messages..."
              className="min-w-0 flex-1 rounded-lg border border-slate-700 bg-slate-800
                        px-4 py-2 text-sm text-white oultline-none focus:border-blue-500"
            />
            <button
              type="submit"
              disabled={searching || !searchQuery.trim()}
              className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-500 disabled:opacity-50"
            >
              {searching ? "Searching..." : "Search"}
            </button>
            <button
              type="button"
              onClick={() => {
                setShowSearch(false);
                setSearchQuery("");
                setSearchSender("");
                setSearchDateFrom("");
                setSearchDateTo("");
                setSearchResults([]);
                setSearchError(null);
                setHasSearched(false);
              }}
              title="Close search"
              className="rounded-lg p-2 text-slate-400 hover:bg-slate-800 hover:text-white"
            >
              <X size={18} />
            </button>
          </form>
          <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-3">
            {/* Sender filter */}
            <div>
              <label
                className="mb-1 block text-xs font-medium
              text-slate-400"
              >
                Sender ID
              </label>
              <input
                type="number"
                min="1"
                value={searchSender}
                onChange={(event) => setSearchSender(event.target.value)}
                placeholder="Any sender"
                className="w-full rounded-lg border border-slate-700 bg-slate-800 px-3 py-2
              text-sm text-white outline-none focus:border-blue-500"
              />
            </div>

            {/* Start date */}
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-400">
                From
              </label>
              <input
                type="date"
                value={searchDateFrom}
                onChange={(event) => setSearchDateFrom(event.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-800
              px-3 py-2 text-sm text-white outline-none focus:border-blue-500"
              />
            </div>
            {/* End date */}
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-400">
                To
              </label>
              <input
                type="date"
                value={searchDateTo}
                onChange={(event) => setSearchDateTo(event.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-800
              px-3 py-2 text-sm text-white outline-none focus:border-blue-500"
              />
            </div>
          </div>
        </div>
      )}

      {/* connection error */}

      {connectionError && (
        <div
          className="border-b border-red-500/20 bg-red-500/10
            p-3 text-center text-xs text-red-400"
        >
          {connectionError}
        </div>
      )}

      {/* Search results */}

      {showSearch && hasSearched && (
        <div className="border-b border-slate-800 bg-slate-900 p-4">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-white">Search Results</h3>
            <span className="text-xs text-slate-400">
              {searchResults.length} found
            </span>
          </div>
          {searchError && (
            <p className="text-xs text-slate-400">{searchError}</p>
          )}
          <div className="max-h-64 space-y-3 overflow-y-auto">
            {searchResults.map((message) => (
              <div
                key={message.id}
                onClick={() => {
                  setShowSearch(false);
                  handleJumpToMessage(message.id);
                }}
                className=" cursor-pointer rounded-lg border border-slate-700 bg-slate-800 p-3
                transition hover:border-blue-500 hover:bg-blue-700"
              >
                <p className="mb-1 text-xs font-semibold text-blue-400">
                  {message.sender}
                </p>
                <p className="text-sm text-slate-200">
                  {message.is_deleted
                    ? "This message was deleted"
                    : message.content}
                </p>
                <p className="mt-2 text-xs text-slate-500">
                  {new Date(message.created_at).toLocaleString()}
                </p>
              </div>
            ))}
          </div>
          {searchNextUrl && (
            <div className="mt-4 flex justify-center">
              <button
                type="button"
                onClick={handleLoadMoreSearch}
                disabled={loadingMoreSearch}
                className="rounded-lg border border-slate-700 bg-slate-800
              px-4 py-2 text-xs font-medium  text-slate-300 
              transition hover:bg-slate-700 disabled:opacity-50"
              >
                {loadingMoreSearch ? "Loading..." : "Load More Results"}
              </button>
            </div>
          )}
        </div>
      )}

      {pinnedMessage && (
        <div
          onClick={() => {
            document
              .getElementById(`message-${pinnedMessage.id}`)
              ?.scrollIntoView({
                behavior: "smooth",
                block: "center",
              });
          }}
          className="border-b border-slate-800 bg-slate-900 px-4 py-3 cursor-pointer"
        >
          <div className="mx-auto flex max-w-4xl items-center gap-3">
            <Pin size={18} className="shrink-0 text-blue-400" />
            <div className="min-w-0 flex-1">
              <p className="text-xs font-semibold text-blue-400">
                Pinned message . {pinnedMessage.sender}
              </p>
              <p className="truncate text-sm text-slate-200">
                {pinnedMessage.is_deleted
                  ? "This message was deleted "
                  : pinnedMessage.content}
              </p>
            </div>
            <span className="shrink-0 text-xs text-slate-500">
              {new Date(pinnedMessage.pinned_at!).toLocaleDateString()}
            </span>
          </div>
        </div>
      )}

      {/* Polls */}

      {/* Collapsible Polls Section */}

      <section className="shrink-0 border-b border-slate-800 bg-slate-950/50">
        {/* Polls Header */}

        <div className="flex items-center justify-between px-4 py-3">
          <button
            type="button"
            onClick={() => setShowPolls((previous) => !previous)}
            className="flex min-w-0 flex-1 items-center gap-3 text-left"
          >
            <div>
              <h3 className="text-sm font-semibold text-slate-200">
                Conversation polls
                <span className="ml-2 rounded-full bg-slate-800 px-2 py-0.5 text-xs text-slate-400">
                  {polls.length}
                </span>
              </h3>

              <p className="text-xs text-slate-500">
                {showPolls
                  ? "Vote and see what everyone thinks."
                  : "Click to view conversation polls."}
              </p>
            </div>

            <span className="ml-auto mr-3 text-slate-400">
              {showPolls ? "▲" : "▼"}
            </span>
          </button>

          <button
            type="button"
            onClick={() => {
              setShowPolls(true);
              setShowPollComposer((previous) => !previous);
            }}
            className="shrink-0 rounded-lg bg-teal-600 px-3 py-2 text-xs font-medium text-white transition hover:bg-teal-700"
          >
            {showPollComposer ? "Cancel" : "+ Create poll"}
          </button>
        </div>

        {/* Expandable Poll Content */}

        {showPolls && (
          <div className="max-h-80 space-y-3 overflow-y-auto px-4 pb-3">
            {showPollComposer && (
              <PollComposer
                onCreate={handleCreatePoll}
                onCancel={() => setShowPollComposer(false)}
              />
            )}

            {pollIsLoading && (
              <p className="py-3 text-xs text-slate-400">Loading polls...</p>
            )}

            {pollError && (
              <p className="py-3 text-xs text-red-400">{pollError}</p>
            )}

            {!pollIsLoading && !pollError && polls.length === 0 && (
              <p className="py-3 text-sm text-slate-400">
                No polls yet. Create one to get the conversation started.
              </p>
            )}

            {polls.map((poll) => (
              <PollCard
                key={poll.id}
                poll={poll}
                currentUserId={user?.id ?? null}
                onVote={handleVote}
                onClose={handleClosePoll}
              />
            ))}
          </div>
        )}
      </section>
      {/* Messages */}

      <div
        ref={messagesContainerRef}
        className="min-h-0 flex-1 overflow-y-auto px-3 py-4 sm:p-5"
      >
        {loading && messages.length === 0 && (
          <p className="py-10 text-center text-sm text-slate-400">
            Loading Messages...
          </p>
        )}

        {error && (
          <div className="mx-auto max-w-md rounded=lg bg-red-500/10 p-4 text-center text-sm text-red-400">
            <p>{error}</p>

            <button
              onClick={refreshMessages}
              className="mt-2 font-semibold underline"
            >
              Try again
            </button>
          </div>
        )}

        {!loading && !error && messages.length === 0 && (
          <div className="flex h-full flex-col items-center justify-center text-center">
            <MessageCircle size={40} className="mb-3 text-slate-600" />
            <p className="font-medium text-slate-300">No messages yet</p>

            <p className="mt-1 text-sm text-slate-500">
              Messages will appear here.
            </p>
          </div>
        )}

        <div className="space-y-4">
          {hasMore && (
            <div className="flex justify-center pb-4">
              <button
                onClick={() => {
                  if (messagesContainerRef.current) {
                    previousScrollHeightRef.current =
                      messagesContainerRef.current.scrollHeight;
                  }

                  loadOlderMessages();
                }}
                disabled={loadingOlder}
                className="rounded-lg border border-slate-700 bg-slate-800 px-4 py-2 text-xs font-medium text-slate-300 transition hover:bg-slate-700 disabled:opacity-50"
              >
                {loadingOlder
                  ? "Loading older messages..."
                  : "Load older messages"}
              </button>
            </div>
          )}
          {attachmentDownloadError && (
            <div
              className="mx-auto max-w-md rounded-lg border border-red-500/20
              bg-red-500/10 p-3 text-center text-sm text-red-400"
            >
              <p>{attachmentDownloadError}</p>

              {failedAttachment && (
                <button
                  type="button"
                  onClick={() =>
                    handleDownloadAttachment(
                      failedAttachment.attachmentId,
                      failedAttachment.filename,
                    )
                  }
                  className="mt-2 font-semibold text-red-300 underline
                  transition hover:text-red-200"
                >
                  Retry Download
                </button>
              )}
            </div>
          )}
          {messages.map((message) => {
            const isOwnMessage = message.sender === user?.username;

            const isRead = isOwnMessage && readMessageIds.includes(message.id);

            const isDelivered =
              isOwnMessage && deliveredMessageIds.includes(message.id);

            return (
              <div
                key={message.id}
                id={`message-${message.id}`}
                className={`flex w-full rounded-xl transition-all duration-500 ${
                  isOwnMessage ? "justify-end" : "justify-start"
                } ${
                  highlightedMessageId === message.id
                    ? "bg-yellow-500/20 ring-2 ring-yellow-400"
                    : ""
                }`}
              >
                <div className="min-w-0 w-full max-w-[90%] sm:max-w-2xl">
                  <div
                    className={`mb-1 text-xs text-slate-500 ${isOwnMessage ? "text-right" : "text-left"}`}
                  >
                    {isOwnMessage ? "You" : message.sender}
                  </div>
                  {message.is_deleted ? (
                    <div
                      className=" inline-block rounded-2xl bg-slate-800
                                    px-4 py-3 text-sm italic text-slate-400
                                    "
                    >
                      This message was deleted
                    </div>
                  ) : editingMessageId === message.id ? (
                    <div
                      className="w-full min-w-[240px] rounded-xl
                                    border border-slate-700 bg-slate-900 p-3"
                    >
                      <textarea
                        value={editContent}
                        onChange={(event) => setEditContent(event.target.value)}
                        maxLength={5000}
                        rows={3}
                        className="w-full resize-y rounded-lg border border-slate-700
                                            bg-slate-800 p-3 text-sm text-white outline-none focus:border-blue-500"
                        autoFocus
                      />
                      {editError && (
                        <p className="mt-2 text-xs text-red-400">{editError}</p>
                      )}

                      <div className="mt-3 flex justify-end gap-2">
                        <button
                          onClick={() => {
                            setEditingMessageId(null);
                            setEditContent("");
                            setEditError(null);
                          }}
                          disabled={savingEdit}
                          className="rounded-lg px-3 py-2 text-xs text-slate-700
                                            disabled:opacity-50"
                        >
                          Cancel
                        </button>
                        <button
                          onClick={() => {
                            handleEditMessage(message.id);
                          }}
                          disabled={savingEdit || !editContent.trim()}
                          className="rounded-lg bg-blue-600 px-3 py-2 text-xs front-medium text-white hover:bg-blue-500
                                            disabled:opacity-50"
                        >
                          {savingEdit ? "Saving..." : "Save"}
                        </button>
                      </div>
                    </div>
                  ) : (
                    <>
                      {message.forwarded_from && (
                        <div
                          className="mb-1 flex items-center gap-1.5
                        text-xs italic-xs italic text-slate-400"
                        >
                          <Forward size={13} />
                          <span>
                            Forwarded from{" "}
                            {message.forwarded_sender || "another user"}
                          </span>
                        </div>
                      )}

                      <div
                        className={`inline-block min-w-0 max-w-full rounded-2xl px-4 py-3 text-sm
                                    ${isOwnMessage ? "rounded-tr-sm bg-blue-600 text-white" : "rounded-tl-sm bg-slate-800 text-slate-200"}`}
                      >
                        {message.story_reply_id && message.story_reply_url && (
                          <div
                            className="mb-2 flex max-w-xs overflow-hidden
                            rounded-lg border border-purple-500/30 bg-slate-900/70"
                          >
                            <div className="h-20 w-20 shrink-0 overflow-hidden bg-slate-800">
                              {message.story_reply_type === "VIDEO" ? (
                                <video
                                  src={message.story_reply_url}
                                  muted
                                  playsInline
                                  preload="metadata"
                                  className="h-full w-full object-cover"
                                />
                              ) : (
                                <img
                                  src={message.story_reply_url}
                                  alt="Story Preview"
                                  className="h-full w-full object-cover"
                                />
                              )}
                            </div>
                            <div className="min-w-0 px-3 py-2">
                              <p className="text-xs font-semibold text-purple-400">
                                Replied to{" "}
                                {message.story_reply_owner || "a story"}
                              </p>

                              {message.story_reply_caption && (
                                <p className="mt-1 line-clamp-3 text-xs text-slate-300">
                                  {message.story_reply_caption}
                                </p>
                              )}
                              {message.story_reply_caption === "VIDEO" && (
                                <span className="mt-1 inline-block text-[10px] font-medium text-slate-400">
                                  VIDEO STORY
                                </span>
                              )}
                            </div>
                          </div>
                        )}
                        {message.reply_to && (
                          <button
                            type="button"
                            onClick={() => {
                              document
                                .getElementById(`message-${message.reply_to}`)
                                ?.scrollIntoView({
                                  behavior: "smooth",
                                  block: "center",
                                });
                            }}
                            className="mb-2 block w-full max-w-full rounded-lg border-l-4 border-blue-500 bg-slate-800/80 px-3 py-2 text-left hover:bg-slate-700 transition"
                          >
                            <p className="text-xs font-semibold text-slate-400">
                              {message.reply_sender || "Original sender"}
                            </p>
                            <p className="truncate text-xs text-slate-300">
                              {message.reply_content || "Original Message"}
                            </p>
                          </button>
                        )}
                        {message.content && (
                          <LinkPreview
                            content={message.content}
                            mentions={message.mentions}
                          />
                        )}

                        {message.attachments &&
                          message.attachments.length > 0 && (
                            <div className="mt-2 space-y-2">
                              {message.attachments.map((attachment) => {
                                const isAudio = [
                                  "audio/webm",
                                  "audio/mp4"
                                ].includes(attachment.content_type);

                                const isImage = [
                                  "image/jpeg",
                                  "image/png",
                                  "image/webp",
                                ].includes(attachment.content_type);

                                const isPDF =
                                  attachment.content_type === "application/pdf";
                                const fileExtension =
                                  attachment.original_filename
                                    .split(".")
                                    .pop()
                                    ?.toUpperCase() || "FILE";
                                const fileColor =
                                  fileExtension === "PDF"
                                    ? "text-red-400 bg-red-500/10"
                                    : ["DOC", "DOCX"].includes(fileExtension)
                                      ? "text-blue-400 bg-blue-500/10"
                                      : ["XLS", "XLSX", "CSV"].includes(
                                            fileExtension,
                                          )
                                        ? "text-green-400 bg-green-500/10"
                                        : "text-slate-400 bg-slate-500/10";

                                if (isAudio) {
                                  return (
                                    <div key={attachment.id}>
                                      <VoiceMessagePlayer
                                      attachmentId={attachment.id}
                                      filename={attachment.original_filename}
                                       />

                                    </div>
                                  )
                                }

                                if (isImage) {
                                  return (
                                    <div key={attachment.id}>
                                      <AttachmentImage
                                        attachmentId={attachment.id}
                                        filename={attachment.original_filename}
                                      />
                                    </div>
                                  );
                                }

                                if (isPDF) {
                                  return (
                                    <div key={attachment.id}>
                                      <AttachmentPDF
                                        attachmentId={attachment.id}
                                        filename={attachment.original_filename}
                                      />
                                    </div>
                                  );
                                }

                                return (
                                  <button
                                    key={attachment.id}
                                    type="button"
                                    disabled={
                                      downloadingAttachmentId === attachment.id
                                    }
                                    aria-label={`Download ${attachment.original_filename}`}
                                    onClick={() =>
                                      handleDownloadAttachment(
                                        attachment.id,
                                        attachment.original_filename,
                                      )
                                    }
                                    className="flex w-full items-center gap-3 rounded-lg border border-slate-600 bg-slate-900/50 p-3 text-left transition hover:bg-slate-700
                                focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-400 focus-visible:ring-offset-2 focus-visible:ring-offset-slate-900 disabled:cursor-not-allowed disabled:opacity-60"
                                  >
                                    <div
                                      className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-lg
                                   text-xs font-bold transition-colors duration-200 ${fileColor}`}
                                    >
                                      <div className="flex items-center gap-1">
                                        <File size={14} />
                                        {fileExtension}
                                      </div>
                                    </div>
                                    <div className="min-w-0  flex-1">
                                      <p className="min-w-0 break-all text-sm font-medium text-white">
                                        {attachment.original_filename}
                                      </p>
                                      <p className="mt-1 text-xs text-slate-400">
                                        {formatFileSize(attachment.file_size)}
                                      </p>
                                      <p className="mt-1 text-xs text-slate-500">
                                        {new Date(
                                          attachment.uploaded_at,
                                        ).toLocaleString([], {
                                          dateStyle: "medium",
                                          timeStyle: "short",
                                        })}
                                      </p>
                                    </div>
                                    <span
                                      className="flex shrink-0 items-center gap-1 text-xs font-medium text-blue-400
                                  transition-colors group-hover:text-blue-300"
                                    >
                                      {downloadingAttachmentId ===
                                      attachment.id ? (
                                        <>
                                          <RefreshCw
                                            size={14}
                                            className="animate-spin"
                                          />
                                          Downloading...
                                        </>
                                      ) : (
                                        <>
                                          <Download size={14} />
                                          Download
                                        </>
                                      )}
                                    </span>
                                  </button>
                                );
                              })}
                            </div>
                          )}
                      </div>

                      <MessageReactions
                        reactions={message.reactions ?? []}
                        currentUsername={user?.username}
                        onReact={(emoji) => handleReact(message.id, emoji)}
                        disabled={!isConnected}
                      />
                      {reportMessageId === message.id && (
                        <MessageReportPanel
                          messageId={message.id}
                          onClose={() => setReportMessageId(null)}
                        />
                      )}
                      {translationMessageId === message.id && (
                        <div className="mt-3 w-full rounded-xl border border-slate-700 bg-slate-900 p-3">
                          <div className="mb-3 flex items-center justify-between">
                            <p className="text-xs font-semibold text-blue-400">
                              Message translation
                            </p>
                            <button
                              type="button"
                              onClick={() => {
                                setTranslationMessageId(null);
                                setTranslationError(null);
                              }}
                              className="text-xs text-slate-400 hover:text-white"
                            >
                              Close
                            </button>
                          </div>

                          <div className="grid grid-cols-2 gap-2">
                            <select
                              value={sourceLanguage}
                              onChange={(event) =>
                                setSourceLanguage(
                                  event.target.value as LanguageCode,
                                )
                              }
                              className="min-w-0 rounded-lg border border-slate-700 bg-slate-800
                              px-2 py-2 text-xs text-white"
                            >
                              {SUPPORTED_LANGUAGES.map((language) => (
                                <option
                                  key={language.code}
                                  value={language.code}
                                >
                                  {language.name}
                                </option>
                              ))}
                            </select>

                            <select
                              value={targetLanguage}
                              onChange={(event) =>
                                setTargetLanguage(
                                  event.target.value as LanguageCode,
                                )
                              }
                              className="min-w-0 rounded-lg border border-slate-700 bg-slate-800 px-2 py-2 text-xs text-white"
                            >
                              {SUPPORTED_LANGUAGES.map((language) => (
                                <option
                                  key={language.code}
                                  value={language.code}
                                >
                                  {language.name}
                                </option>
                              ))}
                            </select>
                          </div>

                          <button
                            type="button"
                            onClick={() => handleTranslateMessage(message)}
                            disabled={translatingMessageId !== null}
                            className="mt-3 w-full rounded-lg bg-blue-600 px-3py-2 text-xs font-medium text-white transition hover:bg-blue-500
                            disabled:cursor-not-allowed disabled:opacity-50"
                          >
                            {translatingMessageId === message.id
                              ? "Translating..."
                              : "Translate"}
                          </button>
                          {translationError && (
                            <p className="mt-2 text-xs text-red-400">
                              {translationError}
                            </p>
                          )}

                          {translations[message.id] && (
                            <div>
                              <p className="whitespace-pre-wrap break-words text-sm text-white">
                                {translations[message.id].translated_text}
                              </p>
                              <button
                                type="button"
                                onClick={() =>
                                  handleCopyTranslation(message.id)
                                }
                                className="mt-3 text-xs text-blue-400 transition hover:text-blue-300"
                              >
                                Copy translation
                              </button>
                            </div>
                          )}
                        </div>
                      )}
                    </>
                  )}
                  <div
                    className={`mt-1 flex items-center gap-1 text-xs ${
                      isOwnMessage ? "justify-end" : "justify-start"
                    }`}
                  >
                    {!message.is_deleted && editingMessageId !== message.id && (
                      <div className="mb-1 flex items-center justify-end gap-3">
                        <button
                          onClick={() => setReplyingTo(message)}
                          title="Reply to message"
                          className="rounded p-1.5 text-slate-400 hover:bg-slate-700 hover:text-white transition"
                        >
                          <Reply size={16} />
                        </button>

                        <button
                          onClick={() => handleTooglePin(message.id)}
                          disabled={!isConnected}
                          title={
                            message.is_pinned ? "Unpin message" : "Pin message"
                          }
                          className={`flex items-center gap-1 text-xs transition 
                              ${message.is_pinned ? "text-blue-400 hover:text-blue-300" : "text-slate-400 hover:text-blue-400"} disabled:opacity-50`}
                        >
                          {message.is_pinned ? (
                            <PinOff size={13} />
                          ) : (
                            <Pin size={13} />
                          )}
                          {message.is_pinned ? "Unpin" : "Pin"}
                        </button>
                        {isOwnMessage && (
                          <>
                            <button
                              onClick={() => {
                                setEditingMessageId(message.id);
                                setEditContent(message.content);
                                setEditError(null);
                              }}
                              className="text-xs text-slate-400 transition hover:text-blue-400"
                            >
                              Edit
                            </button>

                            <button
                              onClick={() => handleOpenForward(message)}
                              title="Forward message"
                              className="rounded-lg p-2 text-slate-400 transition hover:bg-slate-700 hover:text-white"
                            >
                              <Forward size={16} />
                            </button>
                          </>
                        )}

                        <div
                          className="relative"
                          ref={
                            openActionMenuId === message.id
                              ? actionMenuRef
                              : null
                          }
                        >
                          <button
                            type="button"
                            onClick={() =>
                              setOpenActionMenuId((previous) =>
                                previous === message.id ? null : message.id,
                              )
                            }
                            title="More message actions"
                            className="rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-700 hover:text-white"
                          >
                            <MoreHorizontal size={18} />
                          </button>
                          {openActionMenuId === message.id && (
                            <div className="absolute right-0 bottom-full z-30 mb-2 w-44 overflow-hidden rounded-lg border border-slate-700 bg-slate-900 shadow-xl ">
                              <button
                                type="button"
                                onClick={() =>
                                  handleOpenTranslation(message.id)
                                }
                                className="flex w-full items-center gap-2 px-3
                                py-2.5 text-left text-xs text-slate-200 transition hover:bg-slate-800"
                              >
                                Translate message
                              </button>
                              {!isOwnMessage && !message.is_deleted && (
                                <button
                                  type="button"
                                  onClick={() => {
                                    setReportMessageId(message.id);
                                    setOpenActionMenuId(null);
                                  }}
                                  className="block w-full border-t border-slate-700
                                px-3 py-2.5 text-left text-xs text-red-400 transition hover:bg-slate-800"
                                >
                                  Report Message
                                </button>
                              )}
                              <button
                                onClick={() => {
                                  toggleBookmark(message.id);
                                  setOpenActionMenuId(null);
                                }}
                                className="w-full text-left px-3 py-2 text-sm hover:bg-gray-100
                                dark:hover:bg-gray-700 flex items-center gap-2 text-slate-500 "
                              >
                                <Pin size={15} />
                                {bookmarkedMessages.includes(message.id)
                                  ? "Remove Bookmark"
                                  : "Bookmark Message"}
                              </button>
                              <button
                                onClick={() => {
                                  handleDeleteMessage(message.id, "me");
                                  setOpenActionMenuId(null);
                                }}
                                className="block w-full px-3 py-2.5 text-left text-xs text-slate-200 transition hover:bg-slate-800"
                              >
                                Delete for me
                              </button>
                              {isOwnMessage && (
                                <button
                                  onClick={() => {
                                    handleDeleteMessage(message.id, "everyone");
                                    setOpenActionMenuId(null);
                                  }}
                                  className="block w-full border-t border-slate-700 px-3 py-2.5 text-left text-xs text-red-400 transition hover:bg-slate-800"
                                >
                                  Delete for everyone
                                </button>
                              )}
                            </div>
                          )}
                        </div>
                      </div>
                    )}
                    <span className="text-slate-500">
                      {new Date(message.created_at).toLocaleTimeString([], {
                        hour: "2-digit",
                        minute: "2-digit",
                      })}
                    </span>
                    {message.is_edited && !message.is_deleted && (
                      <>
                        <span className="text-slate-500 italic">Edited</span>

                        <button
                          type="button"
                          onClick={() => setHistoryMessageId(message.id)}
                          className="text-blue-400 transition hover:text-blue-300"
                          title="View edit history"
                        >
                          View History
                        </button>
                      </>
                    )}
                    {isOwnMessage && (
                      <span
                        title={
                          isRead ? "Read" : isDelivered ? "Delivered" : "Sent"
                        }
                        className={
                          isRead
                            ? "text-blue-400"
                            : isDelivered
                              ? "text-slate-300"
                              : "text-slate-500"
                        }
                      >
                        {isRead || isDelivered ? "✓✓" : "✓"}
                      </span>
                    )}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
        <div ref={bottomRef} />
      </div>
      {/* Typing indicator */}

      {typingUsers.length > 0 && (
        <div className="border-t border-slate-800 px-5 py-2">
          <p className="text-xs italic text-blue-400">
            {typingUsers.length === 1
              ? `${typingUsers[0]} is typing...`
              : typingUsers.length === 2
                ? `${typingUsers[0]} and ${typingUsers[1]} are typing...`
                : `${typingUsers.length} people are typing`}
          </p>
        </div>
      )}

      {/* Message input */}

      {replyingTo && (
        <div
          className="flex items-center justify-between gap-3
          border-t border-slate-700 bg-slate-800 px-4 py-3"
        >
          <div className="min-w-0 border-l-4 border-blue-500 pl-3">
            <p className="text-xs font-semibold text-blue-400">
              Replying to {replyingTo.sender}
            </p>
            <p className="truncate text-sm text-slate-300">
              {replyingTo.content}
            </p>
          </div>
          <button
            type="button"
            onClick={() => setReplyingTo(null)}
            title="Cancel reply"
            className="shrink-0 rounded-lg p-2 text-slate-400 hover:bg-slate-700 hover:text-white"
          >
            <X size={18} />
          </button>
        </div>
      )}

      <MessageComposer
        key={conversationId}
        conversationId={conversationId}
        onSend={handleSendMessage}
        onSchedule={replyingTo ? undefined : handleScheduleMessage}
        onTyping={sendTyping}
        disabled={!isConnected}
        serverError={serverError}
        serverErrorId={serverErrorId}
        templateToInsert={templateToInsert}
        onTemplateInserted={() => setTemplateToInsert(null)}
        mentionCandidates={
          currentConversation?.is_group
            ? currentConversation.participant_details.filter(
                (participant) => participant.id !== user?.id,
              )
            : []
        }
      />

      {forwardingMessage && (
        <div className="fixed inset-o z-50 flex items-center justify-center bg-black/70 p-4">
          <div className="w-full max-w-md rounded-xs border border-slate-700 bg-slate-900 p-5 shadow-2xl">
            {/* Dialog header */}
            <div className="mb-4 flex items-center justify-between">
              <div>
                <h2 className="text-lg font-bold text-white">
                  Forward message
                </h2>
                <p className="mt-1 text-xs text-slate-400">
                  Select one or more conversations
                </p>
              </div>
              <button
                onClick={() => setForwardingMessage(null)}
                disabled={forwarding}
                className="rounded-lg p-2 text-slate-400 hover:bg-slate-800 hover:text-white"
              >
                <X size={20} />
              </button>
            </div>

            {/* Message preview */}

            <div className="mb-4 rounded-lg bg-slate-800 p-3">
              <p className="text-xs font-semibold text-slate-400">
                {forwardingMessage.sender}
              </p>
              <p className="mt-1 line-clamp-3 text-sm text-slate-200">
                {forwardingMessage.content}
              </p>
            </div>
            {/* Available destinations */}

            <div className="max-h-64 space-y-2 overflow-y-auto">
              {conversations
                .filter((conversation) => conversation.id !== conversationId)
                .map((conversation) => (
                  <label
                    key={conversation.id}
                    className="flex cursor-pointer items-center gap-3 rounded-lg
                    p-3 transition hover:bg-slate-800"
                  >
                    <input
                      type="checkbox"
                      checked={selectedDestinations.includes(conversation.id)}
                      onChange={() => handleToggleDestination(conversation.id)}
                      disabled={forwarding}
                      className="h-4 w-4 accent-blue-500"
                    />
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-white">
                        {conversation.name || `Conversation ${conversation.id}`}
                      </p>
                      <p className="text-xs text-slate-400">
                        {conversation.participants.length} participants
                      </p>
                    </div>
                  </label>
                ))}

              {conversations.filter(
                (conversation) => conversation.id !== conversationId,
              ).length === 0 && (
                <p className="py-8 text-center text-sm text-slate-400">
                  No other conversations available.
                </p>
              )}
            </div>
            {/* Error */}

            {forwardError && (
              <p className="mt-3 rounded-lg bg-red-500/10 p-3 text-sm text-red-400">
                {forwardError}
              </p>
            )}

            {/* Footer */}
            <div className="mt-5 flex justify-end gap-3">
              <button
                onClick={() => setForwardingMessage(null)}
                disabled={forwarding}
                className="rounded-lg px-4 py-2 text-sm text-slate-300 hover:bg-slate-800 disabled:opacity-50"
              >
                Cancel
              </button>
              <button
                onClick={handleForwardMessage}
                disabled={forwarding || selectedDestinations.length === 0}
                className="flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2
                text-sm font-semibold text-white transition hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-50"
              >
                <Forward size={16} />
                {forwarding ? "Forwarding..." : "Forward"}
              </button>
            </div>
          </div>
        </div>
      )}

      {historyMessageId && (
        <MessageEditHistory
          conversationId={conversationId}
          messageId={historyMessageId}
          onClose={() => setHistoryMessageId(null)}
        />
      )}

      {showGroupDetails && currentConversation?.is_group && user && (
        <GroupDetailsPanel
          conversation={currentConversation}
          currentUserId={user.id}
          onClose={() => setShowGroupDetails(false)}
          onUpdated={onConversationUpdated}
          onLeft={() => {
            setShowGroupDetails(false);
            onConversationUpdated();
            onBack();
          }}
        />
      )}
    </div>
  );
};

export default MessagePanel;
