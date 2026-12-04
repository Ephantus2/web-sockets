import { useState } from "react";
import type { CreatePollPayload } from "./pollTypes";

interface PollComposerProps {
    onCreate: (payload: CreatePollPayload) => Promise<void>;
    onCancel: () => void;
}

export default function PollComposer({
    onCreate,
    onCancel,
}: PollComposerProps) {
    const [question, setQuestion] = useState("");
    const [options, setOptions] = useState(["", ""]);
    const [closesAt, setClosesAt] = useState("");
    const [isSubmitting, setIsSubmitting] = useState(false);
    const [error, setError] = useState<string | null>(null);

    const updateOption = (index: number, value: string) => {
        setOptions((previous) =>
            previous.map((option, i) => (i === index ? value : option))
        );
    };

    const addOption = () => {
        if (options.length >= 10) return;
        setOptions((previous) => [...previous, ""]);
    };

    const removeOption = (index: number) => {
        if (options.length <= 2) return;

        setOptions((previous) =>
            previous.filter((_, i) => i !== index)
        );
    };

    const handleSubmit = async (event: React.FormEvent<HTMLFormElement>) => {
        event.preventDefault();
        setError(null);

        const cleanedQuestion = question.trim();
        const cleanedOptions = options.map((option) => option.trim());

        if (!cleanedQuestion) {
            setError("Enter a poll question.");
            return;
        }

        if (cleanedQuestion.length > 300) {
            setError("The question cannot exceed 300 characters.");
            return;
        }

        if (cleanedOptions.some((option) => !option)) {
            setError("Fill in every option.");
            return;
        }

        const normalizedOptions = cleanedOptions.map((option) =>
            option.toLowerCase()
        );

        if (new Set(normalizedOptions).size !== cleanedOptions.length) {
            setError("Poll options must be unique.");
            return;
        }

        if (cleanedOptions.some((option) => option.length > 100)) {
            setError("Each option cannot exceed 100 characters.");
            return;
        }

        let closingDate: string | null = null;

        if (closesAt) {
            const parsedDate = new Date(closesAt);

            if (Number.isNaN(parsedDate.getTime())) {
                setError("Enter a valid closing date.");
                return;
            }

            if (parsedDate.getTime() <= Date.now()) {
                setError("The closing date must be in the future.");
                return;
            }

            closingDate = parsedDate.toISOString();
        }

        setIsSubmitting(true);

        try {
            const payload: CreatePollPayload = {
                question: cleanedQuestion,
                options: cleanedOptions,
                closes_at: closingDate,
            };

            await onCreate(payload);
            onCancel();
        } catch {
            setError("Could not create the poll. Please try again.");
        } finally {
            setIsSubmitting(false);
        }
    };

    return (
        <form
            onSubmit={handleSubmit}
            className="mb-4 rounded-xl border border-gray-200 bg-white p-4 dark:border-gray-700 dark:bg-gray-900"
        >
            <h3 className="mb-3 font-semibold text-gray-900 dark:text-gray-100">
                Create a poll
            </h3>

            <label className="mb-1 block text-sm font-medium text-gray-700 dark:text-gray-300">
                Question
            </label>

            <input
                type="text"
                maxLength={300}
                value={question}
                onChange={(event) => setQuestion(event.target.value)}
                placeholder="Ask your question..."
                className="mb-4 w-full rounded-lg border border-gray-300 bg-transparent px-3 py-2 text-sm outline-none focus:border-teal-500 dark:border-gray-700"
            />

            <div className="mb-2 flex items-center justify-between">
                <label className="text-sm font-medium text-gray-700 dark:text-gray-300">
                    Options
                </label>

                <span className="text-xs text-gray-500">
                    {options.length}/10
                </span>
            </div>

            <div className="space-y-2">
                {options.map((option, index) => (
                    <div key={index} className="flex gap-2">
                        <input
                            type="text"
                            maxLength={100}
                            value={option}
                            onChange={(event) =>
                                updateOption(index, event.target.value)
                            }
                            placeholder={`Option ${index + 1}`}
                            className="min-w-0 flex-1 rounded-lg border border-gray-300 bg-transparent px-3 py-2 text-sm outline-none focus:border-teal-500 dark:border-gray-700"
                        />

                        {options.length > 2 && (
                            <button
                                type="button"
                                onClick={() => removeOption(index)}
                                className="px-2 text-sm text-red-600"
                                aria-label={`Remove option ${index + 1}`}
                            >
                                Remove
                            </button>
                        )}
                    </div>
                ))}
            </div>

            {options.length < 10 && (
                <button
                    type="button"
                    onClick={addOption}
                    className="mt-3 text-sm font-medium text-teal-600 hover:text-teal-700"
                >
                    + Add option
                </button>
            )}

            <label className="mb-1 mt-4 block text-sm font-medium text-gray-700 dark:text-gray-300">
                Closing date (optional)
            </label>

            <input
                type="datetime-local"
                value={closesAt}
                onChange={(event) => setClosesAt(event.target.value)}
                className="w-full rounded-lg border border-gray-300 bg-transparent px-3 py-2 text-sm outline-none focus:border-teal-500 dark:border-gray-700"
            />

            {error && (
                <p className="mt-3 text-sm text-red-600">{error}</p>
            )}

            <div className="mt-4 flex justify-end gap-2">
                <button
                    type="button"
                    onClick={onCancel}
                    disabled={isSubmitting}
                    className="rounded-lg px-3 py-2 text-sm text-gray-600 hover:bg-gray-100 dark:text-gray-300 dark:hover:bg-gray-800"
                >
                    Cancel
                </button>

                <button
                    type="submit"
                    disabled={isSubmitting}
                    className="rounded-lg bg-teal-600 px-4 py-2 text-sm font-medium text-white hover:bg-teal-700 disabled:opacity-50"
                >
                    {isSubmitting ? "Creating..." : "Create poll"}
                </button>
            </div>
        </form>
    );
}