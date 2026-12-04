import { useState } from "react";
import type { Poll } from "./pollTypes";

interface PollCardProps {
    poll: Poll;
    currentUserId: number | null;
    onVote: (pollId: number, optionId: number) => Promise<void>;
    onClose: (pollId: number) => Promise<void>;
}

export default function PollCard({
    poll,
    currentUserId,
    onVote,
    onClose,
}: PollCardProps) {
    const [isVoting, setIsVoting] = useState(false);
    const [isClosing, setIsClosing] = useState(false);

    const isCreator = poll.created_by === currentUserId;

    const handleVote = async (optionId: number) => {
        if (poll.is_closed || isVoting) return;

        setIsVoting(true);

        try {
            await onVote(poll.id, optionId);
        } finally {
            setIsVoting(false);
        }
    };

    const handleClose = async () => {
        if (!isCreator || poll.is_closed || isClosing) return;

        setIsClosing(true);

        try {
            await onClose(poll.id);
        } finally {
            setIsClosing(false);
        }
    };

    return (
        <div className="mb-3 rounded-xl border border-gray-200 bg-white p-4 shadow-sm dark:border-gray-700 dark:bg-gray-900">
            <div className="mb-3 flex items-start justify-between gap-3">
                <div>
                    <h3 className="font-semibold text-gray-900 dark:text-gray-100">
                        {poll.question}
                    </h3>

                    <p className="mt-1 text-xs text-gray-500">
                        {poll.total_votes}{" "}
                        {poll.total_votes === 1 ? "vote" : "votes"}
                    </p>
                </div>

                {poll.is_closed && (
                    <span className="rounded-full bg-gray-100 px-2 py-1 text-xs text-gray-600 dark:bg-gray-800 dark:text-gray-300">
                        Closed
                    </span>
                )}
            </div>

            <div className="space-y-2">
                {poll.options.map((option) => {
                    const percentage =
                        poll.total_votes === 0
                            ? 0
                            : Math.round(
                                  (option.vote_count / poll.total_votes) * 100
                              );

                    const isSelected =
                        poll.current_user_vote === option.id;

                    return (
                        <button
                            key={option.id}
                            type="button"
                            disabled={poll.is_closed || isVoting}
                            onClick={() => handleVote(option.id)}
                            className={`relative w-full overflow-hidden rounded-lg border px-3 py-3 text-left transition ${
                                isSelected
                                    ? "border-teal-500 bg-teal-50 dark:bg-teal-950/30"
                                    : "border-gray-200 hover:border-teal-400 dark:border-gray-700"
                            } ${
                                poll.is_closed
                                    ? "cursor-default"
                                    : "cursor-pointer"
                            }`}
                        >
                            <div
                                className="absolute inset-y-0 left-0 bg-teal-100/70 dark:bg-teal-900/30"
                                style={{ width: `${percentage}%` }}
                            />

                            <div className="relative flex items-center justify-between gap-3">
                                <span className="text-sm text-gray-800 dark:text-gray-200">
                                    {isSelected && (
                                        <span className="mr-2 text-teal-600">
                                            ✓
                                        </span>
                                    )}
                                    {option.text}
                                </span>

                                <span className="shrink-0 text-xs text-gray-600 dark:text-gray-400">
                                    {percentage}% ({option.vote_count})
                                </span>
                            </div>
                        </button>
                    );
                })}
            </div>

            <div className="mt-3 flex items-center justify-between gap-3">
                <p className="text-xs text-gray-500">
                    {poll.is_closed
                        ? "Voting has ended"
                        : poll.current_user_vote
                          ? "You can change your vote"
                          : "Select an option to vote"}
                </p>

                {isCreator && !poll.is_closed && (
                    <button
                        type="button"
                        disabled={isClosing}
                        onClick={handleClose}
                        className="text-xs font-medium text-red-600 hover:text-red-700 disabled:opacity-50"
                    >
                        {isClosing ? "Closing..." : "Close poll"}
                    </button>
                )}
            </div>
        </div>
    );
}