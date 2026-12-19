import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowLeft, ShieldCheck, UserX, Bell } from "lucide-react";

import { presenceSettingsService, type  PresenceSettings, type PresenceVisibility } from "./presenceSettingsService";
import { blockingService, type BlockedUser } from "./blockingService";

import { notificationPreferencesService, type NotificationPreferences } from "../notifications/notificationPreferencesService";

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

    // Notification preferences

    const [notificationPreferences, setNotificationPreferences] = useState<NotificationPreferences | null>(null)
    const [loadingNotifications, setLoadingNotifications] = useState(true)
    const [savingNotifications, setSavingNotifications] = useState(false)
    const [notificationError, setNotificationError] = useState("");
    const [notificationSuccess, setNotificationSuccess] = useState("");

    const [loading, setLoading] = useState(true)
    const [saving, setSaving] = useState(false)
    const [error, setError] = useState("")
    const [success, setSuccess] = useState("")

    const [blockedUsers, setBlockedUsers] = useState<BlockedUser[]>([])
    const [loadingBlockedUsers, setLoadingBlockedUsers] = useState(true)
    const [unbloackingUserId, setUnblockingUserId] = useState<number | null>(null)
    const [blockError, setBlockError] = useState("")
    const [blockSuccess, setBlockSuccess] = useState("")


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

    useEffect(() => {
        const loadNotificationPreferences = async () => {
            try {
                const data = await notificationPreferencesService.getPreferences();

                setNotificationPreferences(data)
            } catch {
                setNotificationError(
                    "Unable to loadnotification preferences."
                )
            } finally {
                setLoadingNotifications(false)
            }
        }

        loadNotificationPreferences()
    }, [])

    useEffect(() => {
        const loadBlockedUsers = async () => {
            try {
                const users = await blockingService.getBlockedUsers();
                setBlockedUsers(users)
            } catch {
                setBlockError("Unable to load blocked users.")
            } finally {
                setLoadingBlockedUsers(false)
            }
        }
        loadBlockedUsers()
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

    const updateNotificationPreference = (
        field: keyof NotificationPreferences,
        value: boolean
    ) => {
        if (!notificationPreferences) return;

        setNotificationPreferences({
            ...notificationPreferences,
            [field]: value
        });

        setNotificationError("")
        setNotificationSuccess("")
    }

    const handleSaveNotificationPreferences = async () => {
        if (!notificationPreferences) return;

        setSavingNotifications(true)
        setNotificationError("")
        setNotificationSuccess("")

        try {
            const updated = await notificationPreferencesService.updatePreferences({
                message_notifications: notificationPreferences.message_notifications,
                mention_notifications: notificationPreferences.mention_notifications,
                story_reply_notifications: notificationPreferences.story_reply_notifications,
                story_reaction_notifications: notificationPreferences.story_reaction_notifications
            })

            setNotificationPreferences(updated);

            setNotificationSuccess("Notofication preferences saved successfuly")
        } catch {
            setNotificationError(
                "Failed to save notification preferences."
            )
        } finally {
            setSavingNotifications(false)
        }
    }

    const handleUnblock = async (userId: number) => {
        setUnblockingUserId(userId);
        setBlockError("");
        setBlockSuccess("");

        try {
            await blockingService.unblockUser(userId);

            setBlockedUsers((currentUsers) => currentUsers.filter(
                (user) => user.user_id !== userId
            ))

            setBlockSuccess("User unblocked successfully.")
        } catch {
            setBlockError("Failed to unblock this user. Please try again.")
        } finally {
            setUnblockingUserId(null)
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

                {/* Notification preferences */}

                <section className="mb-6 rounded-xl border border-slate-800 bg-slate-900 p-6">
                    <div className="flex items-center gap-3">
                        <Bell className="text-blue-400" size={22}/>
                        <div>
                            <h2 className="text-lg font-semibold">
                                Notification preferences
                            </h2>
                            <p className="mt-1 text-sm text-slate-400">
                                Choose which notifications you want to receive.
                            </p>
                        </div>
                    </div>

                    {loadingNotifications ? 
                    (
                        <p className="mt-5 text-sm text-slate-400">
                            Loading notification preferences
                        </p>
                    ) : notificationPreferences ? (<div>
                        {/* message notifications */}
                        <label className="flex cursor-pointer items-center justify-between 
                        gap-4 rounded-lg border border-slate-800 p-4">
                            <div>
                                <p className="font-medium">
                                    Message
                                </p>
                                <p className="mt-1 text-sm text-slate-400">Receive notifications when someone sends a message </p>

                            </div>
                            <input
                            type="checkbox"
                            checked={notificationPreferences.message_notifications}
                            onChange={(event) => updateNotificationPreference(
                                "message_notifications",
                                event.target.checked
                            )}
                            className="h-5 w-5 shrink-0 accent-blue-500"
                             />
                        </label>

                        {/* Mention notifications */}
                        <label className="flex cursor-pointer items-center justify-between
                        gap-4 rounded-lg border border-slate-800 p-4">
                            <div>
                                <p className="font-medium">
                                    Mention Notifications
                                </p>
                                <p className="mt-1 text-sm text-slate-400">
                                    Get notified when someone mentions you in a conversation.
                                </p>
                            </div>

                            <input
                            type="checkbox"
                            checked={notificationPreferences.mention_notifications}
                            onChange={(event) => updateNotificationPreference(
                                "mention_notifications",
                                event.target.checked
                            )}
                            className="h-5 w-5 shrink-0 accent-blue-500"
                             />
                        </label>

                        {/* story reply notifications */}
                        <label className="flex  cursor-pointer items-center justify-between gap-4
                        rounded-lg border border-slate-800 p-4">
                            <div>
                                <p className="font-medium">
                                    Story Reply Notifications
                                </p>
                                <p className="mt-1 text-sm text-slate-400">
                                    Receive notifications when someone replies to your story.
                                </p>
                            </div>
                            <input
                            type="checkbox"
                            checked={notificationPreferences.story_reply_notifications}
                            onChange={(event) => updateNotificationPreference(
                                "story_reply_notifications",
                                event.target.checked
                            )}
                            className="h-5 w-5 shrink-0 accent-blue-500"
                             />
                        </label>
                        {/* Story reaction notification */}
                        <label className="flex cursor-pointer items-center justify-between gap-4 rounded-lg
                        border border-slate-800 p-4">
                            <div>
                                <p className="fon-medium">
                                    Story Reaction Notifications
                                </p>

                                <p  className="mt-1 text-sm text-slate-400">
                                    Get notified when someone reacts to your story.
                                </p>

                            </div>

                            <input 
                            type="checkbox"
                            checked={notificationPreferences.story_reaction_notifications}
                            onChange={(event) => updateNotificationPreference(
                                "story_reaction_notifications",
                                event.target.checked
                            )}
                            className="h-5 w-5 shrink-0 accent-blue-500"
                            />
                        </label>
                        {notificationError && (
                            <p className="text-sm text-red-400">
                                {notificationError}
                            </p>
                        )}

                        {notificationSuccess && (
                            <p className="text-sm text-green-400">
                                {notificationSuccess}
                            </p>
                        )}

                        <button
                        onClick={handleSaveNotificationPreferences}
                        disabled={savingNotifications}
                         className="rounded-lg bg-blue-600 px-5 py-2.5 font-medium 
                        text-white transition  hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-50">
                            {savingNotifications ? "Saving..." : "Save Notification Preferences"}
                        </button>
                    </div>) : (<p className="mt-5 text-sm text-red-400">
                        {notificationError || "Unable to load notification preferences."}
                    </p>)}
                </section>

                {/* Blocked users */}

                <section className="mb-6 rounded-xl border border-slate-800 bg-slate-900 p-6">
                    <div className="flex items-center gap-3">
                        <UserX size={22}  className="text-red-400"/>
                        <div>
                            <h2 className="text-lg font-semibold">
                                Blocked Users
                            </h2>
                            <p className="mt-1 text-sm text-slate-400">Manage people you have blocked. </p>

                        </div>
                    </div>

                    {
                        blockError && (
                            <p className="mt-4 text-sm text-red-400">
                                {blockError}
                            </p>
                        )
                    }

                    {blockSuccess && (
                        <p className="mt-4 text-sm text-green-400">{blockSuccess}</p>

                    )}

                    {loadingBlockedUsers ? (
                        <p className="mt-5 text-sm text-slate-400">
                            Loading blocked users...
                        </p>
                        ): blockedUsers.length === 0 ? (
                            <p className="mt-5 text-sm text-slate-400">
                                You haven't blocked anyone.
                            </p>
                        ) : (
                            <div className="mt-5 text-sm text-slate-400">
                                {blockedUsers.map((user) => (
                                    <div
                                    key={user.user_id}
                                    className="flex items-center justify-between gap-4
                                    rounded-lg border border-slate-800 p-4"
                                    >
                                        <div className="min-w-0">
                                            <p className="truncate font-medium">
                                                {user.display_name}
                                            </p>
                                            <p className="text-sm text-slate-400">
                                                @{user.username}
                                            </p>

                                            <p className="mt-1 text-xs text-slate-500">
                                                Blocked on{" "}
                                                {new Date(user.blocked_at).toLocaleDateString()}
                                            </p>

                                        </div>
                                        <button
                                        onClick={() => handleUnblock(user.user_id)}
                                        disabled = {unbloackingUserId === user.user_id}
                                        className="shrink-0 rounded-lg border border-red-500/10 px-4 py-2
                                        font-medium text-red-400 transition hover:bg-red-500/10 disabled:cursor-not-allowed
                                        disabled:opacity-50"
                                        >
                                            {unbloackingUserId === user.user_id ? "Unblocking..." : "Unblock"}
                                        </button>

                                    </div>
                                ))}
                            </div>
                        )}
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