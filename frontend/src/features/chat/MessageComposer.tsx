import {useState, useRef,  useEffect, type FormEvent} from "react";
import { Send, Paperclip, X } from "lucide-react";
import linkPreviewService, {type LinkMetadata} from "../../services/linkPreviewService";

interface ComposerServerError {
    type: "error";
    code: string;
    message: string;
    retry_after?: number;
}

interface MessageComposerProps {
    onSend: (content: string, files: File[]) => Promise<void>;
    onTyping: (isTyping: boolean) => void;
    disabled?: boolean;
    serverError: ComposerServerError | null;
    serverErrorId: number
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
    onSend,
    onTyping,
    disabled=false,
    serverError,
    serverErrorId
}: MessageComposerProps) {
    const [content, setContent] = useState("");
    const [previewUrl, setPreviewUrl] = useState<string | null>(null)
    const [previewData, setPreviewData] = useState<LinkMetadata | null>(null);
    const [previewLoading, setPreviewLoading] = useState(false);
    const [previewError, setPreviewError] = useState<string | null>(null)
    const [previewDismissed, setPreviewDismissed] = useState(false)
    const [imageFailed, setImageFailed] = useState(false)
    const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
    const fileInputRef = useRef<HTMLInputElement | null>(null)
    const [sending, setSending] = useState(false)
    const [error, setError] = useState<string | null>(null)
    const typingTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
    const isTypingRef = useRef(false)
    const pendingDraftRef = useRef<string | null>(null)
    const [cooldownRemaining, setCooldownRemaining] = useState(0)

    useEffect(() => {
        if (!serverError || serverErrorId === 0){
            return
        }

        const isRateLimited = serverError.code === "message_rate_limited";

        const isRateLimitUnavailable = serverError.code === "rate_limit_unavailable"

        if (!isRateLimited && !isRateLimitUnavailable) {
            return
        }

        setError(serverError.message);

        // Restore the nessage rejected by the server.

        const pendingDraft = pendingDraftRef.current;

        if (pendingDraft !== null) {
            setContent((currentContent) => {
                if (!currentContent.trim()) {
                    return pendingDraft
                }

                // Preserve both the rejected message and annything the user
                // started typing after sending it.

                return `${pendingDraft}\n${currentContent}`;
            })

            pendingDraftRef.current = null;
        }

        if (isRateLimited) {
            const retryAfter = Math.max(
                1,
                Math.ceil(serverError.retry_after ?? 1)
            )

            setCooldownRemaining(retryAfter)
        }
    }, [serverError, serverErrorId])

    useEffect(() => {
        if (cooldownRemaining <= 0) {
            return
        }

        const timer = setInterval(() => {
            setCooldownRemaining((remaining) => Math.max(0, remaining - 1))
        }, 1000);

        return () => clearInterval(timer)
    }, [cooldownRemaining])

    useEffect(() => {
        if (!previewUrl){
            setPreviewData(null)
            setPreviewError(null)
            setPreviewLoading(false)
            return
        }

        setPreviewData(null);
        setPreviewLoading(true)

        const controller = new AbortController();

        const timeoutId = setTimeout(async () => {
            try {
                const metadata = await linkPreviewService.fetchMetadata(
                    previewUrl,
                    controller.signal
                )
                setImageFailed(false)

                setPreviewData(metadata);
            } catch (error) {
                if (!controller.signal.aborted) {
                    console.error("Link preview fetch failed:", error);
                    
                    if (
                        typeof error === "object" && error !== null && "response" in error
                    ) {
                        console.error(
                            "Backend response:",
                            (error as { response?: {data?: unknown}}).response?.data
                        )
                    }
                    
                    setPreviewError("Could not load link preview")
                }
            } finally {
                if (!controller.signal.aborted) {
                    setPreviewLoading(false)
                }
            }
        }, 700);

        return () => {
            clearTimeout(timeoutId);
            controller.abort()
        }
    }, [previewUrl])

    const handleTyping = (value: string) => {
        setContent(value);
        const detectedUrl = extractUrl(value);
        setPreviewUrl(detectedUrl);
        setPreviewDismissed(false);

        if (!value.trim()) {
            if (typingTimerRef.current) {
                clearTimeout(typingTimerRef.current)
                typingTimerRef.current = null;
            }

            if (isTypingRef.current) {
                onTyping(false)
                isTypingRef.current = false
            }
            return
        }

        if (!isTypingRef.current){
            onTyping(true)
            isTypingRef.current = true;
        }

        if (typingTimerRef.current) {
            clearTimeout(typingTimerRef.current)
        }

        typingTimerRef.current = setTimeout(() => {
            onTyping(false)
            isTypingRef.current = false;
            typingTimerRef.current = null
        }, 2000);
    }

    const handleFileSelect = (event: React.ChangeEvent<HTMLInputElement>) =>{
        const newFiles = Array.from(event.target.files ?? []);

        setSelectedFiles((previousFiles) => {
            const combinedFiles = [...previousFiles, ...newFiles]

            // Prevent selecting more than 5 files

            return combinedFiles.slice(0, 5);
        });

        // Allow selecting the same file again later

        event.target.value = "";
    }

    const removeSelectedFile = (index: number) => {
        setSelectedFiles((previousFiles) => previousFiles.filter((_, fileIndex) => fileIndex !== index))
    }

    const handleSubmit = async (event:FormEvent<HTMLFormElement>) => {
        event.preventDefault();

        const trimmedContent = content.trim();
        if ((!trimmedContent && selectedFiles.length === 0) || sending || disabled || cooldownRemaining > 0) {
            return;
        }
        setError(null)

        try {
            setSending(true);
            // keep a copy incase the server rejects the Websocket message

            pendingDraftRef.current = selectedFiles.length === 0 ?  trimmedContent : null
            await onSend(trimmedContent, selectedFiles);
            setContent("")
            setSelectedFiles([])

            setPreviewUrl(null)
            setPreviewData(null)
            setPreviewError(null)
            setPreviewLoading(false)
            setPreviewDismissed(false)
            setImageFailed(false)

            setError(null)

            if (typingTimerRef.current) {
                clearTimeout(typingTimerRef.current);
                typingTimerRef.current = null
            }

            if (isTypingRef.current) {
                onTyping(false)
                isTypingRef.current = false;
            }
        } catch (error) {
            console.error(
                "Failed to send message:", error
            )
            setError("Message could not be sent. Please try again")
        }finally{
            setSending(false)
        }
    }

    useEffect(() => {
        return () => {
            if (typingTimerRef.current) {
                clearTimeout(typingTimerRef.current)
            }
            if (isTypingRef.current) {
                onTyping(false)
            }
        }
    }, [onTyping])

    return(
        <form onSubmit={handleSubmit}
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
                <div className="flex w-full items-start gap-3 rounded-xl border border-slate-700
                bg-slate-800 p-3">
                    {previewLoading ? (
                        <div className="flex-1 text-sm text-slate-400">
                            Loading link preview...
                        </div>
                    ) : previewError ? (
                        <div className="flex-1 text-sm text-slate-400">
                            {previewError}
                        </div>
                    ) : previewData ? (
                        <div className="flex min-w-0 flex-1 flex-col gap-2">
                            {previewData.image && !imageFailed && (
                                <img src={previewData.image} alt="" loading="lazy" 
                                referrerPolicy="no-referrer"
                                onError={() => setImageFailed(true)}
                                className="max-h-48 w-full rounded-lg object-cover"
                                />
                            )}

                            <div className="min-w-0">
                                {previewData.site_name && (
                                    <p className="mb-1 truncate text-xs font-medium
                                    text-slate-400">
                                        {previewData.site_name}
                                    </p>
                                )}

                                <p className="truncate text-sm font-semibold text-white">
                                    {previewData.title || previewUrl}
                                </p>
                                {previewData.description && (
                                    <p className="mt-1 line-clamp-3 text-xs
                                    text-slate-400">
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
                            <span className="max-w-32 truncate">
                                {file.name}
                            </span>

                            <button
                            type="button"
                            onClick= {() => removeSelectedFile(index)}
                            disabled={sending}
                            className="text-slate-400 hover:text-red-400"
                            title="Remove file"
                            >
                                <X size={14}/>
                            </button>

                        </div>
                    ))}
                </div>
             )}
             <button
             type="button"
             onClick={() =>  fileInputRef.current?.click()}
             disabled={disabled || sending || selectedFiles.length >= 5}
             className="rounded-xl p-3 text-slate-400 transition
             hover:bg-slate-800 hover:text-white disabled:opacity-50"
             title="Attach files"
             >
                <Paperclip size={20} />
             </button>
            <input 
            type="text"
            value={content}
            onChange={(event) => handleTyping(event.target.value)}
            placeholder="Type your message..."
            maxLength={5000}
            disabled={disabled || sending}
            className="min-w-0 flex-1 rounded-xl border border-slate-700 bg-slate-800
            px-4 py-3 text-sm text-white outline-none placeholder:text-slate-500 focus:border-blue-500 disabled:opacity-50"
            />
            <button
            type="submit"
            disabled={(!content.trim() && selectedFiles.length === 0) || sending || disabled || cooldownRemaining > 0}
            className="flex items-center justify-center rounded-xl bg-blue-600 p-3 text-white transition hover:bg-blue-500
            disabled:cursor-not-allowed disabled:opacity-40"

            title={
                cooldownRemaining > 0 ? `Please wait ${cooldownRemaining}s before sending` : "Send message"
            }
            >
                <Send size={18}/>
            </button>
            {
                cooldownRemaining > 0 && (
                    <p className="w-full  text-xs text-amber-400">
                        You're sending messages too quickly. Try again in{" "}
                        {cooldownRemaining}s
                    </p>
                )
            }
            {error && (
                <p className="absolute bottom-20 left-4 text-xs text-red-400">
                    {error}
                </p>
            )}
        </form>
    )
}

export default MessageComposer