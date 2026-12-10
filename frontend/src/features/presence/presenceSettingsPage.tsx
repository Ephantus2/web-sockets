import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowLeft, ShieldCheck } from "lucide-react";

import { presenceSettingsService, type  PresenceSettings, type PresenceVisibility } from "./presenceSettingsService";

const visibilityOptions: {
    value: PresenceVisibility;
    label: string;
    description: string;
}[] = [
    {
        value: "EVERYONE",
        label: "Everyone",
        description: "All users can see your activity.",
    },
    {
        value: "CONVERSATIONS",
        label: "My conversations",
        description: "Only people sharing conversations with you."
    },
    {
        value: "NOBODY",
        label: "Nobody",
        description: "Your activity is hidden from other users.",
    },
]

const PresenceSettingsPage = () => {
    const [settings, setSettings] = useState<PresenceSettings | null>(null)

    const [loading, setLoading] = useState(true)
    const [saving, setSaving] = useState(false)
    const [error, setError] = useState("")
    const [success, setSuccess] = useState("")

    useEffect(() => {
        const loadSettings = async () => {
            try {
                const data = await presenceSettingsService.getSettings()

                setSettings(data)
            } catch {
                setError("Unable to load your privacy settings.")
            } finally {
                setLoading(false)
            }
        };

        loadSettings()
    }, [])

    const updateField = (
        field: keyof PresenceSettings,
        value: PresenceVisibility
    ) => {
        if (!settings) return

        setSettings({
            ...settings,
            [field]: value,
        })

        setSuccess("")
        setError("")
    }

    const handleSave = async () => {
        if (!settings) return;

        setSaving(true);
        setError("")
        setSuccess("")

        try {
            const updated = await presenceSettingsService.updateSettings(settings)

            setSettings(updated)
            setSuccess("Privacy settings saved successfully.")
    
        } catch {
            setError("Failed to save your privacy settings.")
        } finally {
            setSaving(false)
        }
    }

    if (loading) {
        return(
            <div className="flex min-h-screen items-center
            justify-center bg-slate-950 text-slate-300">
                Loading privacy settings...
            </div>
        )
    }

    if (!settings){
        return(
            <div className="flex min-h-screen flex-col items-center
            justify-center gap-4 bg-slate-950 text-white">
                <p>
                    {error || "Unable to load sttings."}
                </p>

                <Link
                to="/dashboard"
                className="text-blue-400 hover:text-blue-300"
                >
                Return to dashboard
                </Link>
            </div>
        )
    }

    return (
        <main className="min-h-screen bg-slate-950 px-4 py-8 text-white">
            <div className="mx-auto max-w-3xl">
                <Link
                to="/dashboard"
                className="mb-8 inline-flex items-center gap-2 text-sm
                text-slate-400 hover:text-white"
                >
                    <ArrowLeft size={17} />
                    Back to chat
                </Link>
                <div className="mb-8 flex items-center gap-3">
                    <ShieldCheck size={30} className="text-blue-400" />
                    <div>
                        <h1 className="text-2xl font-bold">
                            Privacy & Presence
                        </h1>
                        <p className="mt-1 text-sm text-slate-400">
                            Control who can see your activity.
                        </p>
                    </div>
                </div>

                {/* Online visibility */}

                <section className="mb-6 rounded-xl border border-slate-800
                bg-slate-800 bg-slate-900 p-6">
                    <h2 className="text-lg font-semibold">
                        Who can see you're online?
                    </h2>

                    <p className="mt-1 text-sm text-slate-400">
                        Choose who can see your current online status.
                    </p>
                    <div className="mt-5 space-y-3">
                        {visibilityOptions.map((option) => (
                            <label 
                            key={option.value}
                            className="flex cursor-pointer items-start gap-3 rounded-lg border border-slate-800 p-4 
                            transition hover:border-blue-500"
                            >
                                <input
                                type="radio"
                                name="online_visibility"
                                value={option.value}
                                checked={
                                    settings.online_visibility === option.value
                                }
                                onChange = {() => updateField(
                                    "online_visibility",
                                    option.value
                                )}
                                className="mt-1 accent-blue-500"
                                 />
                                 <div>
                                    <p className="font-medium">
                                        {option.label}
                                    </p>
                                    <p className="mt-1 text-sm text-slate-400">
                                        {option.description}
                                    </p>
                                 </div>
                            </label>
                        ))}
                    </div>
                </section>

                {/* Last seen visibility */}

                <section className="mb-6 rounded-xl border border-slate-800 bg-slate-900 p-6">
                    <h2 className="text-lg font-semibold">
                        Who can see your last seen?
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Choose who can see when you were last active.
                    </p>

                    <div className="mt-5 space-y-3">
                        {visibilityOptions.map((option) => (
                            <label 
                            key={option.value}

                            className="flex cursor-pointer items-start gap-3 rounded-lg border 
                            border-slate-800 p-4 transition  hover:border-blue-500"
                            >
                                <input
                                type="radio"
                                name="last_seen_visibility"
                                value={option.value}
                                checked = {
                                    settings.last_seen_visibility === option.value
                                }

                                onChange = {() => updateField(
                                    "last_seen_visibility",
                                    option.value
                                )}
                                className="mt-1 accent-blue-500"
                                 />
                                 <div>
                                    <p className="font-medium">
                                        {option.label}
                                    </p>
                                    <p className="mt-1 text-sm text-slate-400">
                                        {option.description}
                                    </p>
                                 </div>

                            </label>
                        ))}
                    </div>
                </section>

                {/* feed back */}

                {error && (
                    <p className="mb-4 text-sm text-red-400">
                        {error}
                    </p>
                )}

                {success && (
                    <p className="mb-4 text-sm text-green-400">
                        {success}
                    </p>
                )}

                <button
                onClick={handleSave}
                disabled={saving}
                className="rounded=lg bg-blue-600 px-6 py-3 font-medium text-white
                transition hover:bg-blue-500
                disabled:cursor-not-allowed
                disabled:opacity-50"
                >
                    {saving ? "Saving..." : "Save Changes"}
                </button>

            </div>
        </main>
    )
}

export default PresenceSettingsPage