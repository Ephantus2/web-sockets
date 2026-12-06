import {useEffect, useState} from "react";
import {
    X,
    Plus,
    Search,
    Pencil,
    Trash2,
    MessageSquareText,
    Check
} from "lucide-react"

import {messageTemplateService} from "./messageTemplateService"
import type { MessageTemplate } from "./types";

interface MessageTemplatesPanelProps {
    onClose: () => void;
    onUseTemplate: (content: string) => void
}

function MessageTemplatesPanel({
    onClose,
    onUseTemplate,
}: MessageTemplatesPanelProps) {
    const [templates, setTemplates] = useState<MessageTemplate[]>([])
    const [search, setSearch] = useState("");
    const [loading, setLoading] = useState(true)
    const [saving, setSaving] = useState(false)
    const [error, setError] = useState<string | null>(null)
    const [title, setTitle] = useState("")
    const [content, setContent] = useState("")
    const [editingId, setEditingId] = useState<number | null>(null)
    const [showForm, setShowForm] = useState(false)

    const loadTemplates = async (query = search) => {
        try {
            setLoading(true)
            setError(null)

            const data = await messageTemplateService.getTemplates(query)
            setTemplates(data)
        } catch (err) {
            console.error("Failed to load message templates:", err)
            setError("Unable to load templates. Please try again.")
        } finally {
            setLoading(false)
        }
    }

    useEffect(() => {
        const timer = setTimeout(() => {
            void loadTemplates(search), 250
        });

        return () => clearTimeout(timer)
    }, [search]);

    const resetForm = () => {
        setTitle("");
        setContent("")
        setEditingId(null);
        setShowForm(false)
    }

    const handleEdit = (template: MessageTemplate) => {
        setEditingId(template.id);
        setTitle(template.title);
        setContent(template.content)
        setShowForm(true)
        setError(null)
    }

    const handleSave = async () => {
        const trimmedTitle = title.trim()
        const trimmedContent = content.trim()

        if (!trimmedTitle || !trimmedContent) {
            setError("Both title and message content are required.");
            return
        }

        try {
            setSaving(true)
            setError(null)

            const payload = {
                title: trimmedTitle,
                content: trimmedContent
            }

            if (editingId !== null) {
                await messageTemplateService.updateTemplate(editingId, payload)
            } else {
                await messageTemplateService.createTemplate(payload)
            }

            resetForm()
            await loadTemplates()
        } catch (err) {
            console.error("Failed to save message template:", err);
            setError("Unable to save the template. Please try again.");
        } finally {
            setSaving(false)
        }
    }

    const handleDelete = async (template: MessageTemplate) => {
        const confirmed = window.confirm(
            `Delete the template "${template.title}"?`,
        )

        if (!confirmed) return

        try {
            setError(null);

            await messageTemplateService.deleteTemplate(template.id)

            setTemplates((previous) => previous.filter((item) => item.id !== template.id))

            if (editingId === template.id) {
                resetForm()
            }
        } catch (err) {
            console.error("Failed to delete message template:", err);
            setError("Unable to delete this template. Please try again.");
        }
    }

    return (
        <section className="border-b border-slate-800 bg-slate-950 p-4">
            <div className="mb-4 flex items-center justify-between">
                <div className="flex items-center gap-2">
                    <MessageSquareText size={19} className="text-blue-400" />
                    <h3 className="font-semibold text-white">
                        Message Templates
                    </h3>
                </div>

                <button
                type="button"
                onClick={onClose}
                title="Close templates"
                className="rounded-lg p-2 text-slate-400  hover:bg-slate-800
                hover:text-white"
                >
                    <X size={18} />
                </button>
            </div>

            <div className="mb-4 flex flex-wrap items-center gap-2">
                <div className="flex min-w-0 flex-1 items-center
                gap-2 rounded-lg border border-slate-700 bg-slate-900 px-3">
                    <Search size={17} className="shrink-0 text-slate-500" />
                    <input
                    type="text"
                    value={search}
                    onChange={(event) => setSearch(event.target.value)}
                    placeholder="Search templates..."
                    className="min-w-0 flex-1 bg-transparent py-2.5 text-sm text-white
                    outlone-none placeholder:text-slate-500"
                     />
                </div>

                <button
                type="button"
                onClick={() => {
                    resetForm();
                    setShowForm(true)
                    setError(null)
                }}

                className="flex items-center gap-2 reunded-lg bg-blue-600 px-3 py-2.5 text-sm
                font-medium text-white transition hover:bg-blue-500"
                >
                    <Plus size={16} />
                    New template
                </button>
            </div>
            {showForm && (
                <div className="mb-4 rounded-xl border border-slate-700 bg-slate-900 p-4" >
                    <h4 className="mb-3 text-sm font-semibold text-white">{editingId ! == null ? "Edit template" : "Create template"}</h4>
                    <input
                    type="text"
                    value={title}
                    onChange={(event) => setTitle(event.target.value)}
                    maxLength={100}
                    placeholder="Template title"
                    className="w-full resize-y rounded-lg border border-slate-700 bg-slate-950 px-3
                    py-2.5 text-sm text-white outline-none
                    placeholder:text-slate-500 focus:border-blue-500
                    "
                     />
                    <textarea
                    value={content}
                    onChange={(event) => setContent(event.target.value)}
                    maxLength={5000}
                    rows={4}
                    placeholder="Write your reusable message..."
                    className="w-full resize-y rounded-lg border border-slate-700 bg-slate-950 px-3
                    py-2.5 text-sm text-white outline-none placeholder:text-slate-500
                    focus:border-blue-500"
                     />
                     <div className="mt-3 flex items-center justify-between">
                        <span className="text-xs text-slate-500">
                            {content.length}/5000 characters
                        </span>
                        <div className="flex gap-2">
                            <button
                            type="button"
                            onClick={resetForm}
                            disabled={saving}
                            className="rounded-lg px-3 py-2 text-sm text-slate-400
                            hover:bg-slate-800 hover:text-white"
                            >
                                Cancel
                            </button>
                            <button
                            type="button"
                            onClick={handleSave}
                            disabled={saving}
                            className="flex items-center gap-2 rounded-lg bg-blue-600
                            px-3 py-2 text-sm font-medium text-white hover:bg-blue-500
                            disabled:opacity-50"
                            >
                                <Check size={15} />
                                {saving ? "Saving..." : "Save template"}
                            </button>
                        </div>

                     </div>
                </div>
            )}

            {error && (
                <p className="mb-3 rounded-lg border border-red-900/60 bg-red-950/40 p-3 text-sm
                text-red-400">
                    {error}
                </p>
            )}

            {loading ? (
                <p className="py-5 text-center text-xs text-slate-500">
                    Loading templates...
                </p>
            ): templates.length === 0 ? (
                <div className="py-6 text-center">
                    <MessageSquareText size={28} className="mx-auto mb-2 text-slate-600" />
                    <p className="text-sm text-slate-400">
                        {search ? "No matching templates found." : "You haven't created any templates yet."}
                    </p>
                </div>) : (
                    <div className="max-h-80 space-y-2 overflow-y-auto">
                        {templates.map((template) => (
                            <div
                            key={template.id}
                            className="rounded-xl border border-slate-800 bg-slate-900 p-3"
                            >
                                <div className="mb-2 flex items-start justify-between gap-3">
                                    <h4 className="text-sm font-semibold text-white">
                                        {template.title}
                                    </h4>
                                    <div className="flex shrink-0 items-center gap-1">
                                        <button
                                        type="button"
                                        onClick={() => handleEdit(template)}
                                        title="Edit message"
                                        className="rounded-lg p-2 text-slate-400 hover:bg-slate-800 hover:text-white"
                                        >
                                            <Pencil size={15} />
                                        </button>
                                        <button
                                        type="button"
                                        onClick={() => void handleDelete(template)}
                                        title="Delete template"
                                        className="rounded-lg p-2 text-slate-400 hover:bg-red-950 hover:text-red-400"
                                        >
                                            <Trash2 size={15} />
                                        </button>
                                    </div>
                                </div>

                                <p className="mb-3 whitespace-pre-wrap break-words text-sm text-slate-400">
                                    {template.content.length > 180 ? `${template.content.slice(0, 180)}...` : template.content}
                                </p>

                                <button
                                type="button"
                                onClick={() => onUseTemplate(template.content)}
                                className="rounded-lg bg-blue-600/15 px-3 py-2 text-xs
                                font-medium text-blue-400 transition hover:bg-blue-600 hover:text-white"
                                >
                                    Use template
                                </button>
                            </div>
                        ))}
                    </div>
                )}


        </section>
    )
}

export default MessageTemplatesPanel;