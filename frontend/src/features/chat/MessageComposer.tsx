import { useState, useRef, useEffect, type FormEvent, type KeyboardEvent } from "react";
import { Send, Paperclip, X, CalendarClock } from "lucide-react";
import linkPreviewService, {
  type LinkMetadata,
} from "../../services/linkPreviewService";
import VoiceMessageRecorder from "./VoiceMessageRecorder";

interface ComposerServerError {
  type: "error";
  code?: string;
  message: string;
  retry_after?: number;
}

interface MentionCandidate {
  id: number;
  username: string;
  display_name: string;
}

interface MessageComposerProps {
  conversationId: number;
  onSend: (content: string, files: File[]) => Promise<void>;
  onSchedule?: (content: string, scheduledFor: string) => Promise<void>;
  onTyping: (isTyping: boolean) => void;
  disabled?: boolean;
  serverError: ComposerServerError | null;
  serverErrorId: number;
  templateToInsert?: string | null;
  onTemplateInserted?: () => void;
  mentionCandidates?: MentionCandidate[];
}

function extractUrl(text: string): string | null {
  const urlRegex = /https?:\/\/[^\s<>"']+/;

  const match = text.match(urlRegex);

  if (!match) {
    return null;
  }

  return match[0].replace(/[.,!?;:)]+$/, "");
}

function MessageComposer({
  conversationId,
  onSend,
  onSchedule,
  onTyping,
  disabled = false,
  serverError,
  serverErrorId,
  templateToInsert,
  onTemplateInserted,
  mentionCandidates = [],
}: MessageComposerProps) {
  const [content, setContent] = useState(() => {
    try{
      return localStorage.getItem(`chat_draft_${conversationId}`) ?? ""
    } catch (error) {
      console.error("Failed to load draft:", error)
      return "";
    }
  });
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [previewData, setPreviewData] = useState<LinkMetadata | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [previewDismissed, setPreviewDismissed] = useState(false);
  const [imageFailed, setImageFailed] = useState(false);
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showSchedule, setShowSchedule] = useState(false);
  const [scheduledFor, setScheduledFor] = useState("");
  const [scheduling, setScheduling] = useState(false);

  const [mentionQuery, setMentionQuery] = useState<string | null>(null)

  const [mentionStart, setMentionStart] = useState<number | null>(null)
  const [activeMentionIndex, setActiveMentionIndex] = useState(0)

  const messageInputRef = useRef<HTMLInputElement | null>(null)

  const filteredMentionCandidates = mentionQuery === null ? [] : mentionCandidates.filter((candidate) => candidate.username.toLowerCase().startsWith(
    mentionQuery.toLowerCase()
  ))

  const typingTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const isTypingRef = useRef(false);

  const [cooldownRemaining, setCooldownRemaining] = useState(0);

  useEffect(() => {
    const storageKey = `chat_draft_${conversationId}`;

    try {
      if (content.trim()) {
        localStorage.setItem(storageKey, content)
      } else {
        localStorage.removeItem(storageKey)
      }
    } catch (error) {
      console.error("Failsed to save message draft:", error);
    }
  }, [conversationId, content])

  useEffect(() => {
    if (!serverError || serverErrorId === 0) {
      return;
    }

    setError(serverError.message);

    if (
      serverError.code === "message_rate_limited" &&
      serverError.retry_after
    ) {
      setCooldownRemaining(serverError.retry_after);
    }
  }, [serverError, serverErrorId]);

  useEffect(() => {
    if (cooldownRemaining <= 0) {
      return;
    }

    const timer = setInterval(() => {
      setCooldownRemaining((remaining) => Math.max(0, remaining - 1));
    }, 1000);

    return () => clearInterval(timer);
  }, [cooldownRemaining]);

  useEffect(() => {
    if (!previewUrl) {
      setPreviewData(null);
      setPreviewError(null);
      setPreviewLoading(false);
      return;
    }

    setPreviewData(null);
    setPreviewLoading(true);

    const controller = new AbortController();

    const timeoutId = setTimeout(async () => {
      try {
        const metadata = await linkPreviewService.fetchMetadata(
          previewUrl,
          controller.signal,
        );
        setImageFailed(false);

        setPreviewData(metadata);
      } catch (error) {
        if (!controller.signal.aborted) {
          console.error("Link preview fetch failed:", error);

          if (
            typeof error === "object" &&
            error !== null &&
            "response" in error
          ) {
            console.error(
              "Backend response:",
              (error as { response?: { data?: unknown } }).response?.data,
            );
          }

          setPreviewError("Could not load link preview");
        }
      } finally {
        if (!controller.signal.aborted) {
          setPreviewLoading(false);
        }
      }
    }, 700);

    return () => {
      clearTimeout(timeoutId);
      controller.abort();
    };
  }, [previewUrl]);

  const handleTyping = (value: string) => {
    setContent(value);
    const detectedUrl = extractUrl(value);
    setPreviewUrl(detectedUrl);
    setPreviewDismissed(false);

    if (!value.trim()) {
      if (typingTimerRef.current) {
        clearTimeout(typingTimerRef.current);
        typingTimerRef.current = null;
      }

      if (isTypingRef.current) {
        onTyping(false);
        isTypingRef.current = false;
      }
      return;
    }

    if (!isTypingRef.current) {
      onTyping(true);
      isTypingRef.current = true;
    }

    if (typingTimerRef.current) {
      clearTimeout(typingTimerRef.current);
    }

    typingTimerRef.current = setTimeout(() => {
      onTyping(false);
      isTypingRef.current = false;
      typingTimerRef.current = null;
    }, 2000);
  };



  useEffect(() => {
    if (templateToInsert === null || templateToInsert === undefined){
      return
    }

    handleTyping(templateToInsert)
    onTemplateInserted?.()
      }, [templateToInsert])

  const handleMessageChange = (
    event: React.ChangeEvent<HTMLInputElement>,
  ) => {
    const value = event.target.value;
    const cursorPosition = event.target.selectionStart ?? value.length;

    handleTyping(value)

    const textBeforeCursor = value.slice(0, cursorPosition);

    const match = textBeforeCursor.match(
      /(?:^|\s)@([\w.@+-]*)$/,
    )

    if (match && mentionCandidates.length > 0) {
      const query = match[1];

      const start = cursorPosition - match[0].length + match[0].indexOf("@")

      setMentionStart(start)
      setMentionQuery(query)
      setActiveMentionIndex(0)
    } else {
      setMentionQuery(null)
      setMentionStart(null)
    }
  }

  const selectMention = (candidate: MentionCandidate) => {
    if (mentionStart === null) {
      return
    }

    const input = messageInputRef.current;

    const cursorPosition = input?.selectionStart ?? content.length;

    const beforeMention = content.slice(0, mentionStart)

    const afterMention = content.slice(cursorPosition)

    const insertedText = `@${candidate.username} `;

    const updatedContent = beforeMention + insertedText + afterMention;

    handleTyping(updatedContent);
    setMentionQuery(null);
    setMentionStart(null);

    const newCursorPosition = beforeMention.length + insertedText.length;

    requestAnimationFrame(() => {
      input?.focus();
      input?.setSelectionRange(
        newCursorPosition,
        newCursorPosition,
      )
    })
  }

  const handleMentionKeyDown = (
    event: KeyboardEvent<HTMLInputElement>
  ) => {
    if (
      mentionQuery === null || filteredMentionCandidates.length === 0
    ) {
      return
    }

    if (event.key === "ArrowDown") {
      event.preventDefault();

      setActiveMentionIndex((previous) => (previous + 1) %
    filteredMentionCandidates.length,)
    }

    if (event.key === "ArrowUp") {
      event.preventDefault();

      setActiveMentionIndex((previous) => (previous + 1) % filteredMentionCandidates.length,)
    }

    if (event.key === "ArrorUp") {
      event.preventDefault()

      setActiveMentionIndex((previous) => previous === 0 ? filteredMentionCandidates.length - 1 : previous - 1)
    }

    if (event.key === "Enter" || event.key === "Tab") {
      event.preventDefault();

      selectMention(
        filteredMentionCandidates[activeMentionIndex]
      )
    }

    if (event.key === "Escape") {
      setMentionQuery(null);
      setMentionStart(null)
    }
  }

  const handleFileSelect = (event: React.ChangeEvent<HTMLInputElement>) => {
    const newFiles = Array.from(event.target.files ?? []);

    setSelectedFiles((previousFiles) => {
      const combinedFiles = [...previousFiles, ...newFiles];

      // Prevent selecting more than 5 files

      return combinedFiles.slice(0, 5);
    });

    // Allow selecting the same file again later

    event.target.value = "";
  };

  const removeSelectedFile = (index: number) => {
    setSelectedFiles((previousFiles) =>
      previousFiles.filter((_, fileIndex) => fileIndex !== index),
    );
  };

  const handleSchedule = async () => {
    const trimmedContent = content.trim();

    if (!trimmedContent || !scheduledFor || !onSchedule) {
      setError("Enter a message and choose a scheduled time.");
      return;
    }

    const scheduledDate = new Date(scheduledFor);

    if (scheduledDate.getTime() <= Date.now()) {
      setError("Scheduled time must be in the future.");
      return;
    }

    setError(null);
    setScheduling(true);

    try {
      await onSchedule(trimmedContent, scheduledDate.toISOString());

      setContent("");
      setPreviewUrl(null);
      setPreviewData(null);
      setPreviewDismissed(false);
      setImageFailed(false);
      setShowSchedule(false);
      setScheduledFor("");

      if (typingTimerRef.current) {
        clearTimeout(typingTimerRef.current);
        typingTimerRef.current = null;
      }
      if (isTypingRef.current) {
        onTyping(false);
        isTypingRef.current = false;
      }
    } catch (error) {
      setError(
        error instanceof Error
          ? error.message
          : "Could not schedule this message.",
      );
    } finally {
      setScheduling(false);
    }
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();

    const trimmedContent = content.trim();

    if (
      (!trimmedContent && selectedFiles.length === 0) ||
      sending ||
      disabled ||
      cooldownRemaining > 0
    ) {
      return;
    }

    setError(null);
    setSending(true);

    try {
      await onSend(trimmedContent, selectedFiles);

      // The send operation completed successfully.
      // For text messages, this means the server acknowledged
      // the message through the websocket

      setContent("");
      setSelectedFiles([]);
      setPreviewUrl(null);
      setPreviewData(null);
      setPreviewLoading(false);
      setPreviewDismissed(false);
      setImageFailed(false);

      setError(null);

      if (typingTimerRef.current) {
        clearTimeout(typingTimerRef.current);

        typingTimerRef.current = null;
      }

      if (isTypingRef.current) {
        onTyping(false);

        isTypingRef.current = false;
      }
    } catch (error) {
      console.error("Failed to send message:", error);

      setError(
        error instanceof Error
          ? error.message
          : "Message could not be sent. Please try again.",
      );

      // Do not clear content or selectedfiles here.
      // The user's draft remains available
    } finally {
      setSending(false);
    }
  };

  useEffect(() => {
    return () => {
      if (typingTimerRef.current) {
        clearTimeout(typingTimerRef.current);
      }
      if (isTypingRef.current) {
        onTyping(false);
      }
    };
  }, [onTyping]);

  return (
    <form
      onSubmit={handleSubmit}
      className="flex flex-wrap items-center gap-3 border-t border-slate-800 bg-slate-900 p-4"
    >
      <input
        ref={fileInputRef}
        type="file"
        accept=".jpg, .jpeg, .png, .webp, .pdf, .docx, .xlsx, .txt"
        onChange={handleFileSelect}
        className="hidden"
      />
      {previewUrl && !previewDismissed && (
        <div
          className="flex w-full items-start gap-3 rounded-xl border border-slate-700
                bg-slate-800 p-3"
        >
          {previewLoading ? (
            <div className="flex-1 text-sm text-slate-400">
              Loading link preview...
            </div>
          ) : previewError ? (
            <div className="flex-1 text-sm text-slate-400">{previewError}</div>
          ) : previewData ? (
            <div className="flex min-w-0 flex-1 flex-col gap-2">
              {previewData.image && !imageFailed && (
                <img
                  src={previewData.image}
                  alt=""
                  loading="lazy"
                  referrerPolicy="no-referrer"
                  onError={() => setImageFailed(true)}
                  className="max-h-48 w-full rounded-lg object-cover"
                />
              )}

              <div className="min-w-0">
                {previewData.site_name && (
                  <p
                    className="mb-1 truncate text-xs font-medium
                                    text-slate-400"
                  >
                    {previewData.site_name}
                  </p>
                )}

                <p className="truncate text-sm font-semibold text-white">
                  {previewData.title || previewUrl}
                </p>
                {previewData.description && (
                  <p
                    className="mt-1 line-clamp-3 text-xs
                                    text-slate-400"
                  >
                    {previewData.description}
                  </p>
                )}

                <a
                  href={previewUrl ?? "#"}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="mt-1 block truncate text-xs
                                text-blue-400 hover:underline"
                >
                  {previewUrl}
                </a>
              </div>
            </div>
          ) : (
            <div className="flex-1 text-sm text-slate-400">
              Preview unavailable
            </div>
          )}
          <button
            type="button"
            onClick={() => setPreviewDismissed(true)}
            title="Dismiss link preview"
            className="shrink-0 rounded-lg p-1 text-slate-400 transition hover:bg-slate-700 hover:text-white"
          >
            <X size={16} />
          </button>
        </div>
      )}
      {selectedFiles.length > 0 && (
        <div className="flex w-full flex-wrap gap-2">
          {selectedFiles.map((file, index) => (
            <div
              key={`${file.name}-${index}`}
              className="flex items-center gap-2 rounded-lg bg-slate-800 px-3 py-2 text-xs text-slate-300"
            >
              <Paperclip size={14} />
              <span className="max-w-32 truncate">{file.name}</span>

              <button
                type="button"
                onClick={() => removeSelectedFile(index)}
                disabled={sending}
                className="text-slate-400 hover:text-red-400"
                title="Remove file"
              >
                <X size={14} />
              </button>
            </div>
          ))}
        </div>
      )}
      <button
        type="button"
        onClick={() => fileInputRef.current?.click()}
        disabled={disabled || sending || selectedFiles.length >= 5}
        className="rounded-xl p-3 text-slate-400 transition
             hover:bg-slate-800 hover:text-white disabled:opacity-50"
        title="Attach files"
      >
        <Paperclip size={20} />
      </button>

      <VoiceMessageRecorder onSend={(file) => onSend("", [file])} 
      disabled = {disabled || sending || selectedFiles.length > 0} />
      <div>
        <input
         ref={messageInputRef}
         type="text"
         value={content}
         onChange={handleMessageChange}
         onKeyDown={handleMentionKeyDown}
         placeholder="Type your message..."
         maxLength={5000}
         disabled={disabled || sending}
         className="w-full rounded-xl border border-slate-700 bg-slate-800 px-4 py-3
         text-sm text-white outline-none placeholder:text-slate-500 focus:border-blue-500 disabled:opacity-50"
         />
         {mentionQuery !== null && filteredMentionCandidates.length > 0 && (
          <div className="absolute botton-full left-0 z-50 mb-2 max-h-56
          w-full overflow-y-auto rounded-xl border border-slate-700 bg-slate-900 p-2 shadow-xl">
            {filteredMentionCandidates.map((candidate, index) => (
              <button
              key={candidate.id}
              type="button"
              onMouseDown={(event) => event.preventDefault()}
              onClick={() => selectMention(candidate)}
              className={`flex w-full items-center gap-3 rounded-lg
                px-3 py-2 text-left transition ${
                  index === activeMentionIndex ? "bg-blue-600 text-white" :
                  "text-slate-300 hover:bg-slate-800"
                }`}
              >
                <div className="flex h-8 w-8 items-center justify-center rounded-full
                bg-slate-700 text-sm font-semibold">
                  {candidate.display_name.charAt(0).toUpperCase()}
                </div>
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium">
                    {candidate.display_name}
                  </p>
                  <p className="truncate text-xs text-slate-400">
                    @{candidate.username}
                  </p>
                </div>
              </button>
            ))}
          </div>
         )}
      </div>
      {onSchedule && (
        <button
          type="button"
          onClick={() => {
            setShowSchedule((previous) => !previous);
            setError(null);
          }}
          disabled={
            disabled ||
            sending ||
            scheduling ||
            selectedFiles.length > 0 ||
            !content.trim()
          }
          title={
            selectedFiles.length > 0
              ? "Scheduling attachments is not supported"
              : "Schedule message"
          }
          className="rounded-xl p-3 text-slate-400 transition hover:bg-slate-800 hover:text-blue-400
                    disabled:opacity-40"
        >
          <CalendarClock size={20} />
        </button>
      )}

      {showSchedule && (
        <div>
          <div>
            <label>Schedule for your local time</label>
            <input
              type="datetime-local"
              value={scheduledFor}
              min={new Date(Date.now() + 60_000).toISOString().slice(0, 16)}
              onChange={(event) => setScheduledFor(event.target.value)}
              disabled={scheduling}
              className="w-full rounded-lg border border-slate-600
                        bg-slate-900 p-2 text-sm text-white outline-none
                        focus:border-blue-500"
            />
          </div>

          <button
            onClick={() => void handleSchedule()}
            disabled={scheduling}
            className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold
                    text-white hover:bg-blue-500 disabled:opacity-40"
          >
            {scheduling ? "Scheduling..." : "Confirm"}
          </button>
          <button
            type="button"
            onClick={() => setShowSchedule(false)}
            disabled={scheduling}
            className="rounded-lg p-2 text-slate-400 hover:bg-slate-700 hover:text-white"
            title="Close scheduling"
          >
            <X size={16} />
          </button>
        </div>
      )}
      <button
        type="submit"
        disabled={
          (!content.trim() && selectedFiles.length === 0) ||
          sending ||
          disabled ||
          cooldownRemaining > 0
        }
        className="flex items-center justify-center rounded-xl bg-blue-600 p-3 text-white transition hover:bg-blue-500
            disabled:cursor-not-allowed disabled:opacity-40"
        title={
          cooldownRemaining > 0
            ? `Please wait ${cooldownRemaining}s before sending`
            : "Send message"
        }
      >
        <Send size={18} />
      </button>
      {cooldownRemaining > 0 && (
        <p className="w-full  text-xs text-amber-400">
          You're sending messages too quickly. Try again in {cooldownRemaining}s
        </p>
      )}
      {error && (
        <p className="absolute bottom-20 left-4 text-xs text-red-400">
          {error}
        </p>
      )}
    </form>
  );
}

export default MessageComposer;
