import { useEffect, useState } from "react";
import { Plus, Loader2, AlertCircle } from "lucide-react";

import { storyService } from "../services/storyService";
import type { StoryGroup } from "../types";

interface StoriesTrayProps {
    onCreateStory: () => void;
    onOpenStory: (group: StoryGroup, initialStoryIndex: number) => void;
    refreshKey?: number;
    requestedStoryId?: number | null;
    onRequestedStoryHandled: () => void;
}

export default function StoriesTray({
    onCreateStory,
    onOpenStory,
    refreshKey = 0,
    requestedStoryId = null,
    onRequestedStoryHandled,
}: StoriesTrayProps) {
    const [groups, setGroups] = useState<StoryGroup[]>([]);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState("");

    useEffect(() => {
        let cancelled = false;

        const fetchStories = async () => {
            try {
                setLoading(true);
                setError("");

                const response = await storyService.getFeed();

                if (!cancelled) {
                    setGroups(response.results);
                }
            } catch {
                if (!cancelled) {
                    setError("Unable to load stories.");
                }
            } finally {
                if (!cancelled) {
                    setLoading(false);
                }
            }
        };

        fetchStories();

        return () => {
            cancelled = true;
        };
    }, [refreshKey, requestedStoryId]);

    useEffect(() => {
        if (requestedStoryId  === null) {
            return
        }

        for (const group of groups){
            const storyIndex = group.stories.findIndex(
                (story) => story.id === requestedStoryId
            )

            if (storyIndex !== -1) {
                onOpenStory(group, storyIndex)
                onRequestedStoryHandled();
                return
            }
        }

        // The story may have expired or been deleted

        onRequestedStoryHandled()
    }, [
        requestedStoryId,
        groups,
        loading,
        onOpenStory,
        onRequestedStoryHandled,
    ])

    const handleOpenStory = (group: StoryGroup) => {
        const unseenIndex = group.stories.findIndex(
            (story) => !story.is_viewed
        );

        onOpenStory(group, unseenIndex === -1 ? 0 : unseenIndex);
    };

    return (
        <section className="border-b border-slate-800 bg-slate-950 px-4 py-4">
            <div className="mb-3 flex items-center justify-between">
                <h2 className="text-sm font-semibold text-white">
                    Stories
                </h2>

                <span className="text-xs text-slate-500">
                    {groups.length} {groups.length === 1 ? "user" : "users"}
                </span>
            </div>

            {loading ? (
                <div className="flex items-center gap-2 py-4 text-sm text-slate-400">
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Loading stories...
                </div>
            ) : error ? (
                <div className="flex items-center gap-2 py-3 text-sm text-red-400">
                    <AlertCircle className="h-4 w-4" />
                    {error}
                </div>
            ) : (
                <div className="flex gap-5 overflow-x-auto pb-2 scrollbar-thin scrollbar-thumb-slate-700">
                    <button
                        type="button"
                        onClick={onCreateStory}
                        className="flex min-w-[64px] flex-col items-center gap-2"
                    >
                        <div className="relative flex h-14 w-14 items-center justify-center rounded-full border-2 border-dashed border-slate-600 bg-slate-900 transition hover:border-cyan-400">
                            <Plus className="h-6 w-6 text-cyan-400" />
                        </div>

                        <span className="max-w-16 truncate text-xs text-slate-400">
                            Your story
                        </span>
                    </button>

                    {groups.map((group) => (
                        <button
                            key={group.user_id}
                            type="button"
                            onClick={() => handleOpenStory(group)}
                            className="flex min-w-[64px] flex-col items-center gap-2"
                        >
                            <div
                                className={`flex h-14 w-14 items-center justify-center rounded-full p-[3px] ${
                                    group.has_unseen
                                        ? "bg-gradient-to-tr from-cyan-400 via-blue-500 to-purple-500"
                                        : "bg-slate-600"
                                }`}
                            >
                                <div className="flex h-full w-full items-center justify-center rounded-full border-2 border-slate-950 bg-slate-800 text-sm font-semibold text-white">
                                    {group.username.slice(0, 2).toUpperCase()}
                                </div>
                            </div>

                            <span className="max-w-16 truncate text-xs text-slate-300">
                                {group.username}
                            </span>
                        </button>
                    ))}

                    {groups.length === 0 && (
                        <p className="self-center py-3 text-xs text-slate-500">
                            No stories yet. Be the first to share one!
                        </p>
                    )}
                </div>
            )}
        </section>
    );
}