import { useCallback, useEffect, useRef, useState } from "react";
import { X, Volume2, VolumeX, Pause, Play, Eye, Loader2, AlertCircle, Trash2, Send, Heart } from "lucide-react";

import { storyService } from "../services/storyService";
import type { StoryGroup, StoryViewer as StoryViewerRecord,
    
    StoryReactionSummary,
    StoryReactionType
 } from "../types";
 import { STORY_REACTIONS } from "../types";
import { messageService } from "../../chat/messageService";
import { conversationService } from "../../conversations/conversationService";
import type { Conversation } from "../../conversations/types";

interface StoryViewerProps {
    group: StoryGroup | null;
    initialStoryIndex: number;
    currentUserId: number | null;
    onClose: () => void;
    onDeleted: () => void;
    conversations: Conversation[];
    onReplySent: (conversationId: number) => void
}

const IMAGE_DURATION = 5000;

export default function StoryViewer({
    group,
    initialStoryIndex,
    currentUserId,
    onClose,
    onDeleted,
    conversations,
    onReplySent
}: StoryViewerProps) {
    const [currentIndex, setCurrentIndex] = useState(initialStoryIndex);
    const [progress, setProgress] = useState(0);
    const [isPaused, setIsPaused] = useState(false);
    const [isMuted, setIsMuted] = useState(true);

    const [showViewers, setShowViewers] = useState(false)
    const [viewers, setViewers] = useState<StoryViewerRecord[]>([])
    const [totalViews, setTotalViews] = useState(0)
    const [viewersLoading, setViewersLoading] = useState(false)
    const [viewersError, setViewersError] = useState("")

    const [isDeleting, setIsDeleting] = useState(false)
    const [deleteError, setDeleteError] = useState("")

    const [replyText, setReplyText] = useState("")
    const [isSendingReply, setIsSendingReply] = useState(false)
    const [replyError, setReplyError] = useState("")

    const [reactionSummary, setReactionSummary] = useState<StoryReactionSummary | null>(null)
    const [reactionLoading, setReactionLoading] = useState(false)
    const [reactionError, setReactionError] = useState("")
    const [isReacting, setIsReacting] = useState(false)
    const [showReactions, setShowReactions] = useState(false)

    const videoRef = useRef<HTMLVideoElement>(null);
    const imageElapsedRef = useRef(0);
    const lastTickRef = useRef<number | null>(null);

    const currentStory = group?.stories[currentIndex];

    const isOwnStory = group?.user_id === currentUserId;

    const goNext = useCallback(() => {
        if (!group) return;

        if (currentIndex < group.stories.length - 1) {
            setCurrentIndex((previous) => previous + 1);
        } else {
            onClose();
        }

        setProgress(0);
        imageElapsedRef.current = 0;
        lastTickRef.current = null;
        setShowViewers(false)
        setViewers([])
    }, [group, currentIndex, onClose]);

    const goPrevious = useCallback(() => {
        if (currentIndex > 0) {
            setCurrentIndex((previous) => previous - 1);
            setProgress(0);
            imageElapsedRef.current = 0;
            lastTickRef.current = null;
            setShowViewers(false)
            setViewers([])
        }
    }, [currentIndex]);

    useEffect(() => {
        if(!currentStory) return;

        let cancelled = false;

        const loadReactions = async () => {
            setReactionLoading(true)
            setReactionError("")
            setReactionSummary(null)

            try {
                const data = await storyService.getReactions(
                    currentStory.id
                )

                if (!cancelled) {
                    setReactionSummary(data)
                }
            } catch {
                if (!cancelled) {
                    setReactionError("Could not lead story reactions")
                }
            } finally {
                if (!cancelled) {
                    setReactionLoading(false)
                }
            }
        }

        loadReactions()
        setShowReactions(false)
    }, [currentStory?.id])

    // Reset viewer when another story group is opened.
    useEffect(() => {
        setCurrentIndex(initialStoryIndex);
        setProgress(0);
        setIsPaused(false);
        setIsMuted(true);

        setShowViewers(false)
        setViewers([])

        imageElapsedRef.current = 0;
        lastTickRef.current = null;
    }, [group, initialStoryIndex]);

    // Record views for stories being watched.
    useEffect(() => {
        if (!currentStory) return;

        storyService.recordView(currentStory.id).catch(() => {
        
            // View tracking failures should not interrupt playback.
        });
    }, [currentStory?.id, isOwnStory]);

    // Automatically advance image stories after five seconds.
    useEffect(() => {
        if (!currentStory || currentStory.media_type !== "IMAGE") {
            return;
        }

        if (isPaused) {
            lastTickRef.current = null;
            return;
        }

        const interval = window.setInterval(() => {
            const now = Date.now();

            if (lastTickRef.current === null) {
                lastTickRef.current = now;
                return;
            }

            const elapsedSinceLastTick = now - lastTickRef.current;

            lastTickRef.current = now;
            imageElapsedRef.current += elapsedSinceLastTick;

            const percentage = Math.min(
                (imageElapsedRef.current / IMAGE_DURATION) * 100,
                100
            );

            setProgress(percentage);

            if (imageElapsedRef.current >= IMAGE_DURATION) {
                window.clearInterval(interval);
                goNext();
            }
        }, 50);

        return () => window.clearInterval(interval);
    }, [currentStory?.id, currentStory?.media_type, isPaused, goNext]);

    // Pause or resume video playback.
    useEffect(() => {
        const video = videoRef.current;

        if (!video) return;

        if (isPaused) {
            video.pause();
        } else {
            video.play().catch(() => {
                // Browser may restrict autoplay.
            });
        }
    }, [isPaused, currentStory?.id]);

    const handleReact = async (reaction: StoryReactionType) => {
        if(!currentStory || isOwnStory || isReacting) return;

        setIsReacting(true);
        setReactionError("")

        try {
            if (reactionSummary?.my_reaction === reaction) {
                await storyService.removeStoryReaction(
                    currentStory.id
                )
            } else {
                await storyService.reactToStory(currentStory.id, reaction)
            }

            const updated = await storyService.getReactions(currentStory.id)

            setReactionSummary(updated)
        } catch {
            setReactionError("Could not update your reaction. Try again")
        } finally {
            setIsReacting(false)
        }
    }

    const handleSendReply = async (event: React.FormEvent<HTMLFormElement>) => {
        event.preventDefault()

        const content = replyText.trim()

        if (!content || !group || !currentStory || isSendingReply) {
            return
        }

        setIsSendingReply(true)
        setReplyError("")

        try {
            // Find an existing private conversation with the story owner

            let conversation = conversations.find((item) => {
                const participants = item.participants;

                return (
                    participants.length === 2 && participants.includes(currentUserId!)
                    && participants.includes(group.user_id)
                )
            })

            // Create one only when no matching conversation exists

            if (!conversation) {
                conversation = await conversationService.createConversation(
                    "",
                    [group.user_id]
                )
            }

            await messageService.sendMessage(
                conversation.id,
                content,
                null,
                currentStory.id
            ) 

            setReplyText("")
            onReplySent(conversation.id)
        } catch {
            setReplyError(
                "Unable to send your reply. Please try again."
            )
        } finally {
            setIsSendingReply(false);
        }
    }

    if (!group || !currentStory) return null;

    const handleVideoProgress = () => {
        const video = videoRef.current;

        if (!video || !video.duration) return;

        setProgress((video.currentTime / video.duration) * 100);
    };

    const handleVideoEnded = () => {
        goNext();
    };

    const handlePointerDown = () => {
        setIsPaused(true);
    };

    const handlePointerUp = () => {
        setIsPaused(false);
    };

    const formattedTime = (date: string) => {
        return new Date(date).toLocaleTimeString([], {
            hour: "2-digit",
            minute: "2-digit",
        });
    };

    const handleOpenViewers = async () => {
        if (!currentStory || !isOwnStory) return;

        if (showViewers) {
            setShowViewers(false)
            setIsPaused(false)
            return
        }

        setShowViewers(true)
        setIsPaused(true)
        setViewersLoading(true)
        setViewersError("")

        try {
            const response = await storyService.getViewers(currentStory.id)

            setViewers(response.viewers)

            setTotalViews(response.total_views)

        } catch {
            setViewersError("Unable to load Story viewers. Please try again.");
        } finally {
            setViewersLoading(false)
        }
    }

    const handleDeleteStory = async () => {
        if (!currentStory || !isOwnStory || isDeleting) return;

        const confirmed = window.confirm(
            "Are you sure you want to delete this story? This action cannot be undone."
        );

        if (!confirmed) return;

        setIsDeleting(true)
        setDeleteError("")

        try {
            await storyService.deleteStory(currentStory.id)

            // Close viewer and refresh the Stories Stories Tray

            onDeleted()
        } catch {
            setDeleteError(
                "Unable to delete this story. Please try again."
            )
        } finally {
            setIsDeleting(false)
        }
    }

    return (
        <div
            className="fixed inset-0 z-[120] flex items-center justify-center bg-black"
            onContextMenu={(event) => event.preventDefault()}
        >
            {/* Story container */}
            <div
                className="relative flex h-full w-full max-w-lg flex-col overflow-hidden bg-slate-950 md:h-[92vh] md:rounded-2xl"
                onPointerDown={handlePointerDown}
                onPointerUp={handlePointerUp}
                onPointerCancel={handlePointerUp}
                onPointerLeave={handlePointerUp}
            >
                {/* Media background */}
                <div className="absolute inset-0 flex items-center justify-center bg-black">
                    {currentStory.media_type === "IMAGE" ? (
                        <img
                            key={currentStory.id}
                            src={currentStory.media_url}
                            alt="Story"
                            className="h-full w-full object-contain"
                            draggable={false}
                        />
                    ) : (
                        <video
                            key={currentStory.id}
                            ref={videoRef}
                            src={currentStory.media_url}
                            autoPlay
                            muted={isMuted}
                            playsInline
                            onTimeUpdate={handleVideoProgress}
                            onEnded={handleVideoEnded}
                            className="h-full w-full object-contain"
                        />
                    )}
                </div>

                {/* Story navigation controls */}
                <div className="absolute inset-0 z-10 flex">
                    {/* Previous */}
                    <button
                        type="button"
                        aria-label="Previous story"
                        onPointerDown={(event) => event.stopPropagation()}
                        onClick={(event) => {
                            event.stopPropagation();
                            goPrevious();
                        }}
                        className="h-full w-1/3"
                    />

                    {/* Pause / Resume */}
                    <button
                        type="button"
                        aria-label={isPaused ? "Resume story" : "Pause story"}
                        onPointerDown={(event) => event.stopPropagation()}
                        onClick={(event) => {
                            event.stopPropagation();
                            setIsPaused((previous) => !previous);
                        }}
                        className="flex h-full w-1/3 items-center justify-center"
                    >
                        {isPaused && (
                            <div className="rounded-full bg-black/50 p-4 text-white">
                                <Play size={32} />
                            </div>
                        )}
                    </button>

                    {/* Next */}
                    <button
                        type="button"
                        aria-label="Next story"
                        onPointerDown={(event) => event.stopPropagation()}
                        onClick={(event) => {
                            event.stopPropagation();
                            goNext();
                        }}
                        className="h-full w-1/3"
                    />
                </div>

                {/* Dark overlay */}
                <div className="pointer-events-none absolute inset-0 z-10 bg-gradient-to-b from-black/60 via-transparent to-black/70" />

                {/* Progress bars */}
                <div className="absolute left-0 right-0 top-0 z-20 flex gap-1 px-3 pt-3">
                    {group.stories.map((story, index) => (
                        <div
                            key={story.id}
                            className="h-1 flex-1 overflow-hidden rounded-full bg-white/30"
                        >
                            <div
                                className="h-full rounded-full bg-white transition-none"
                                style={{
                                    width:
                                        index < currentIndex
                                            ? "100%"
                                            : index === currentIndex
                                              ? `${progress}%`
                                              : "0%",
                                }}
                            />
                        </div>
                    ))}
                </div>

                {/* Header */}
                <div className="absolute left-0 right-0 top-5 z-30 flex items-center justify-between px-4 pt-2">
                    <div className="flex min-w-0 items-center gap-3">
                        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full border border-white/40 bg-slate-800 font-semibold text-white">
                            {group.username.slice(0, 2).toUpperCase()}
                        </div>

                        <div className="min-w-0">
                            <p className="truncate text-sm font-semibold text-white">
                                {group.username}
                            </p>

                            <p className="text-xs text-slate-300">
                                {formattedTime(currentStory.created_at)}
                            </p>
                        </div>
                    </div>

                    <div className="flex items-center gap-3">
                        {isOwnStory && (
                            <button
                            type="button"
                            onPointerDown={(event) => event.stopPropagation()}
                            onClick={(event) => {
                                event.stopPropagation()
                                handleDeleteStory()
                            }}

                            disabled={isDeleting}
                            aria-label="Delete story"
                            className="rounded-full bg-red-600/80 p-2 text-white
                            hover:bg-red-700 disabled:cursor-not-allowed disabled:opacity-50"
                            >
                                {isDeleting ? (<Loader2 size={20} className="animate-spin"/>) :
                                (<Trash2 size={20}/>)}
                            </button>
                        )}

                        

                      
                        {isOwnStory && (
                            <>
                            <button
                        type="button"
                        onPointerDown={(event) => event.stopPropagation()}
                        onClick={(event) => {
                            event.stopPropagation();
                            setShowReactions((previous) => !previous)
                            setShowViewers(false)
                        }}
                        className="flex items-center gap-1 rounded-full bg-black/40
                        px-3 py-2"
                        >
                            <Heart size={18} />

                            <span>{reactionSummary?.total_reactions ?? 0}</span>

                        </button>
                            <button
                            type="button"
                            onPointerDown={(event) => event.stopPropagation}
                            onClick={(event) => {
                                event.stopPropagation();
                                handleOpenViewers()
                            }}
                            aria-label="View story viewers"
                            className="flex items-center gap-2 rounded-full
                            bg-black/40 px-3 py-2 text-white hover:bg-black/60"
                            >
                                <Eye size={20} />
                                <span className="text-xs font-medium">
                                    {totalViews}
                                </span>
                            </button>
                            </>
                        )}
                        {isOwnStory && showReactions && (
                            <div  className="absolute left-4 right-4 top-24 z-50
                            max-h-[55vh] overflow-y-auto rounded-xl bg-slate-900/95 p-4 text-white
                            shadow-xl backdrop-blur-md"
                            onPointerDown={(event) => event.stopPropagation()}
                            onClick={(event) => event.stopPropagation()}
                            >
                                <div className="mb-3 flex items-center justify-between">
                                    <h3 className="font-semibold">
                                        Story reactions
                                    </h3>
                                    <button
                                    type="button"
                                    onClick={() => setShowReactions(false)}
                                    className="rounded p-1 hover:bg-white/10"
                                    >
                                        <X size={18} />
                                    </button>
                                </div>

                                {reactionLoading ? (
                                    <div className="flex justify-center py-6">
                                        <Loader2 className="animate-spin" />
                                    </div>

                                    ) : reactionError ? (
                                        <p className="text-sm text-red-300">
                                            {reactionError}
                                        </p>
                                    ) : !reactionSummary?.reactions.length ? (
                                        <p className="py-4 text-center text-sm text-slate-400">
                                            Nobody has reacted to this story yet
                                        </p>
                                    ) : (
                                        <div className="space-y-3">
                                            {reactionSummary.reactions.map((item) => (
                                                <div
                                                key={item.user_id}
                                                className="flex items-center justify-between"
                                                >
                                                    <span className="text-sm">{item.username}</span>
                                                    <span className="text-xl">{item.rection}</span>
                                                </div>
                                            ))}
                                        </div>

                                    )}
                            </div>
                        )}
                        {currentStory.media_type === "VIDEO" && (

                            <button
                                type="button"
                                onPointerDown={(event) => event.stopPropagation()}
                                onClick={() => setIsMuted((previous) => !previous)}
                                className="rounded-full bg-black/40 p-2 text-white hover:bg-black/60"
                                aria-label={isMuted ? "Unmute video" : "Mute video"}
                            >
                                {isMuted ? (
                                    <VolumeX size={20} />
                                ) : (
                                    <Volume2 size={20} />
                                )}
                            </button>
                        )}

                        <button
                            type="button"
                            onPointerDown={(event) => event.stopPropagation()}
                            onClick={onClose}
                            className="rounded-full bg-black/40 p-2 text-white hover:bg-black/60"
                            aria-label="Close story"
                        >
                            <X size={22} />
                        </button>
                    </div>
                </div>

                {/* Story viewers panel */}

                {showViewers && (
                    <div
                    className="absolute bottom-0 left-0 right-0 z-40 max-h-[55%]
                    overflow-hidden rounded-t-2xl border-t border-slate-700 bg-slate-700 bg-slate-900 shadow-2xl"
                    onPointerDown={(event) => event.stopPropagation()}
                    onPointerUp={(event) => event.stopPropagation()}
                    >
                        <div className="flex items-center justify-between border-b
                        border-slate-700 px-5 py-4">
                            <div>
                                <h3 className="font-semibold text-white">
                                    Story viewers
                                </h3>
                                <p className="text-xs text-slate-400">
                                    {totalViews}
                                    {totalViews === 1 ? "view" : "views"}
                                </p>
                            </div>
                            <button
                            type="button"
                            onClick={() => {
                                setShowViewers(false)
                                setIsPaused(false)
                            }}
                            aria-label="Close viewers panel"
                            className="rounded-full p-2 text-slate-300 hover:bg-slate-800
                            hover:text-white"
                            >
                                <X size={20} />
                            </button>
                        </div>

                        <div className="max-h-64 overflow-y-auto p-4">
                            {viewersLoading ? (
                                <div className="flex items-center justify-center justify-center
                                gap-2 py-8 text-slate-300">
                                    
                                    <Loader2 size={20} className="animate-spin" />
                                    <span className="text-sm">
                                        Loading Viewers...
                                    </span>
                                </div>): viewersError ? (
                                    <div className="flex items-center justify-center
                                    gap-2 py-8 text-red-400">
                                        <AlertCircle size={18} />
                                        <span className="text-sm">
                                            {viewersError}
                                        </span>
                                    </div>
                                ) : viewers.length === 0 ? (
                                    <p className="py-8 text-center text-sm text-slate-400">
                                        Nobody has viewed this story yet
                                    </p>
                                ): (
                                    <div className="space-y-3">
                                        {viewers.map((viewer) => (
                                            <div 
                                            key={viewer.user_id}
                                            className="flex items-center justify-between
                                            gap-3"
                                            >
                                                <div className="flex min-w-0 items-center gap-3">
                                                    <div className="flex h-10 w-10 items-center justify-center
                                                    rounded-full bg-blue-600 font-semibold text-white">
                                                        {viewer.username.slice(0, 2).toUpperCase()}
                                                    </div>
                                                    <span className="truncate text-sm font-medium text-white">
                                                        {viewer.username}
                                                    </span>
                                                </div>
                                                <span className="shrink-0 text-xs text-slate-400">
                                                    {formattedTime(viewer.viewed_at)}
                                                </span>
                                            </div>
                                        ))}
                                    </div>
                                )}
                        </div>
                    </div>
                )}

                {deleteError && (
                    <div className="absolute bottom-20 left-4 z-50 rounded-lg
                    bg-red-600/90 px-4 py-3 text-center text-sm text-white shadow-lg">
                        {deleteError}
                    </div>
                )}

                {/* Caption */}
                {currentStory.caption && (
                    <div className="absolute bottom-8 left-0 right-0 z-30 px-6 text-center">
                        <p className="text-sm font-medium text-white drop-shadow-lg">
                            {currentStory.caption}
                        </p>
                    </div>
                )}

                {!isOwnStory && (
                    <div
                    className="absolute bottom-20 left-4 right-0 z-40
                    flex flex-col items-center gap-2"
                    onPointerDown={(event) => event.stopPropagation()}
                    onClick={(event) => event.stopPropagation()}
                    >
                        <div className="flex items-center gap-2 rounded-full
                        bg-black/50 px-3 py-2 backdrop-blur-md">
                            {STORY_REACTIONS.map((reaction) => (
                             <button
                             key={reaction}
                             type="button"
                             disabled={isReacting}
                             onClick={() => handleReact(reaction)}
                             className={`rounded-full p-1 text-2xl transition hover:scale-125
                                disabled:opacity-50 ${reactionSummary?.my_reaction === reaction ? "bg-white/30 scale-110" : ""}`}
                                aria-label={`React with ${reaction}`}
                             >
                                {reaction}
                             </button>
                            ))}
                        </div>
                        {
                            reactionSummary && reactionSummary.total_reactions > 0 && (
                                <div className="flex items-center gap-2 rounded-full bg-black/50 px-3
                                py-1 text-sm text-white backdrop-blur-md">
                                    <Heart size={14} />

                                    <span>{reactionSummary.total_reactions}</span>

                                    {Object.entries(reactionSummary.counts).map(
                                        ([emoji, count]) => (
                                            <span key={emoji}>
                                                {emoji} {count}
                                            </span>
                                        )
                                    )}
                                </div>
                            )
                        }
                        {
                            reactionError && (
                                <p className="rounded bg-black/70 px-1 py-1 text-xs text-red-300">
                                    {reactionError}
                                </p>
                            )
                        }
                    </div>
                )}

                {/* Pause indicator */}
                {isPaused && (
                    <div className="pointer-events-none absolute inset-0 z-20 flex items-center justify-center">
                        <div className="rounded-full bg-black/40 p-4 text-white">
                            <Pause size={32} />
                        </div>
                    </div>
                )}
            </div>
              {/* Story reply input */}
                        {!isOwnStory && (
                            <form
                            onSubmit={handleSendReply}
                            onPointerDownCapture={(event) => event.stopPropagation()}
                            onPointerUp={(event) => event.stopPropagation()}
                            className="absolute bottom-4 left-4 right-4 z-40"
                            
                            >
                                {
                                    replyError && (
                                        <p className="mb-2 text-center text-sm text-red-400">
                                            {replyError}
                                        </p>
                                    )
                                }

                                <div
                                className="flex items-center gap-2 rounded-full border border-white/20
                                bg-black/70 px-4 py-2"
                                >
                                    <input
                                    type="text"
                                    value={replyText}
                                    onChange={(event) => setReplyText(event.target.value)}
                                    placeholder="Reply to story..."
                                    maxLength={5000}
                                    disabled={isSendingReply}
                                    className="min-w-0 flex-1 bg-transparent text-sm text-white outline-none
                                    placeholder:text-slate-300"
                                     />
                                     <button
                                     type="submit"
                                     disabled={!replyText.trim() || isSendingReply}
                                     aria-label="Send story reply"
                                     className="rounded-full p-2 text-white hover:bg-white/10 disabled:opacity-40"

                                      >
                                        {isSendingReply ? (
                                            <Loader2 className="animate-spin" size={20} />): (<Send size={20} />)}
                                      </button>
                                </div>

                            </form>
                        )}
        </div>
    );
}