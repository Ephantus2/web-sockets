import { useEffect, useState, useCallback } from "react"
import {
     Users,
     Crown,
     Shield,
     UserPlus,
     UserMinus,
     Search,
     Pencil,
     LogOut,
     ArrowRightLeft,
     Loader2,
     X,
     Copy,
     Link2,
     Ticket,
     Trash2,
     } from "lucide-react"

import type { Conversation } from "./types"
import type { UserSearchResult } from "./conversationService"
import { conversationService } from "./conversationService"
import { invitationService, type GroupInvitation } from "./invitationService"

interface GroupDetailsPanelProps {
    conversation: Conversation;
    currentUserId: number;
    onClose: () => void;
    onUpdated: () => void | Promise<void>;
    onLeft: () => void;
}

const GroupDetailsPanel = ({
    conversation,
    currentUserId,
    onClose,
    onUpdated,
    onLeft
}: GroupDetailsPanelProps) => {
    const [searchQuery, setSearchQuery] = useState("");
    const [searchResults, setSearchResults] = useState<UserSearchResult[]>([])
    const [isSearching, setIsSearching] = useState(false)
    const [newGroupName, setNewGroupName] = useState(conversation.name ?? "")
    const [isUpdating, setIsUpdating] = useState(false)

    // Group invitation state

    const [invitations, setInvitations] = useState<GroupInvitation[]>([])
    const [isLoadingInvitations, setIsLoadingInvitations] = useState(false);
    const [isCreatingInvitation, setIsCreatingInvitation] = useState(false)
    const [invitationError, setInvitationError] = useState("")
    const [invitationSuccess, setInvitationSuccess] = useState("")
    const [maxUses, setMaxUses] = useState("")
    const [expiresInHours, setExpiresInHours] = useState("")


    const isOwner = conversation.owner === currentUserId;

    const isAdmin = isOwner || conversation.admin_ids.includes(currentUserId)

    const loadInvitations = useCallback(async () => {
        if (!isAdmin) return

        try {
            setIsLoadingInvitations(true)

            setInvitationError("")

            const results = await invitationService.list(conversation.id);

            setInvitations(results)
        } catch (error) {
            console.error("Failed to load group invitations:", error);
            setInvitationError("Unable to load group invitations.")
        } finally {
            setIsLoadingInvitations(false)
        }
    }, [conversation.id, isAdmin])

    useEffect(() => {
        void loadInvitations()
    }, [loadInvitations])

    const handleCreateInvitation = async () => {
        setInvitationError("")
        setInvitationSuccess("")

        const data: {
            max_uses?: number;
            expires_in_hours?: number;
        } = {}

        if (maxUses.trim()) {
            const parsedMaxUses = Number(maxUses)

            if (
                !Number.isInteger(parsedMaxUses) || parsedMaxUses <= 0
            ) {
                setInvitationError("Maximum uses must be a positive integer.")

                return
            }
            data.max_uses = parsedMaxUses;
        }

        if (
           expiresInHours.trim()
        ) {
            const parsedExpiry = Number(expiresInHours)

            if (
                !Number.isInteger(parsedExpiry) || parsedExpiry <= 0
            ) {
                setInvitationError(
                    "Expiry must be a positive number of hours."
    
                )
                return;
            }

            data.expires_in_hours = parsedExpiry
        }

        try {
            setIsCreatingInvitation(true)

            const created = await invitationService.create(
                conversation.id,
                data
            )

            await loadInvitations()

            setMaxUses("")
            setExpiresInHours("")

            setInvitationSuccess("Invitation link created successfully.")

            // Automatically copy the newly created link.

            const invitationUrl = `${window.location.origin}/invitations/${created.token}`;

            try {
                await navigator.clipboard.writeText(invitationUrl)

                setInvitationSuccess("Invitation created and link copied to clipboard.")
            } catch {
                setInvitationSuccess(
                    "Invitation created. Copy its link from the list below."
                )
            }
        } catch (error) {
            console.error("Failed to create invitation:", error)
            setInvitationError("Unable to create invitation link.")
        } finally {
            setIsCreatingInvitation(false)
        }
    }

    const handleCopyInvitation = async (token: string) => {
        const invitationUrl = `${window.location.origin}/invittions/${token}`;

        try {
            await navigator.clipboard.writeText(invitationUrl)

            setInvitationSuccess("Invitation link copied.");
            setInvitationError("")
        } catch (error) {
            console.error("Failed to copy invitation:", error);
            setInvitationError("Unable to copy link. Check browser clipboard permissions.")
        }
    }

    const handleRevokeInvitation = async (invitation: GroupInvitation) => {
        if (!window.confirm("Are you sure you want to revoke this invitation?")) {
            return
        }

        try {
            setInvitationError("")
            setInvitationSuccess("")

            await invitationService.revoke(
                conversation.id,
                invitation.id
            )

            await loadInvitations()

            setInvitationSuccess("Invitation revoked successfully.");

        } catch (error) {
            console.error("Failed to revoke invitation:", error)
            setInvitationError("Unable to revoke this invitation.")
        }
    }

    useEffect(() => {
        setNewGroupName(conversation.name ?? "");
    }, [conversation.name])

    const handleSearch = async () => {
        if (searchQuery.trim().length < 2) {
            setSearchResults([])
            return
        }

        try {
            setIsSearching(true)

            const results = await conversationService.searchUsers(
                searchQuery.trim()
            )
            const existingMemberIds = new Set(conversation.participants);

            setSearchResults(
                results.filter(
                    (result) => !existingMemberIds.has(result.id)
                )
            )
        } catch (error) {
            console.error("Failed to search users:", error);

            window.alert("Unable to search users.")
        } finally {
            setIsSearching(false)
        }
    }

    const handleAddMember = async (user: UserSearchResult) => {
        try {
            setIsUpdating(true)

            await conversationService.addMember(
                conversation.id,
                user.id
            )

            setSearchResults((previous) => previous.filter((result) => result.id !== user.id))

            await onUpdated()

            window.alert(`${user.display_name} was added to the group.`)
        } catch (error) {
            console.error("Failed to add member:", error);
            window.alert("Unable to add this member.")
        } finally {
            setIsUpdating(false)
        }
    }

    const handleRemoveMember = async (
        userId: number,
        displayName: string
    ) => {
        if (!window.confirm(`Remove ${displayName} from this group?`)){
            return
        }

        try {
            setIsUpdating(true)

            await conversationService.removeMember(
                conversation.id,
                userId
            )

            await onUpdated()
        } catch (error) {
            console.error("Failed to remove member:", error);

            window.alert("Unable to remove this member.")
        } finally {
            setIsUpdating(false)
        }
    }

    const handlePromoteAdmin = async (userId: number) => {
        if (!window.confirm("Promote this member to administrator?")){
            return
        }

        try {
            setIsUpdating(true)

            await conversationService.promoteAdmin(
                conversation.id,
                userId
            )

            await onUpdated();
        } catch (error) {
            console.error("Failed to promote administrator:", error);
            window.alert("Unable to promote this member.")
        } finally {
            setIsUpdating(false)
        }
    }

    const handleDemoteAdmin = async (userId: number) => {
        if (!window.confirm("Remove administrator priviledges?")){
            return
        }

        try {
            setIsUpdating(true)

            await conversationService.demoteAdmin(
                conversation.id,
                userId
            )

            await onUpdated()
        } catch (error) {
            console.error("Failed to demote administrator:", error);
            window.alert("Unable to demote this administrator.")
        } finally {
            setIsUpdating(false)
        }
    }

    const handleRenameGroup = async () => {
        const name = newGroupName.trim();

        if (!name) {
            window.alert("Group name cannot be empty.")
            return
        }

        try {
            setIsUpdating(true)

            await conversationService.renameGroup(
                conversation.id,
                name
            )

            await onUpdated()

            window.alert("Group name updated.")
        } catch (error) {
            console.error("Failed to rename group:", error);

            window.alert("Unable to rename this group.")
        } finally {
            setIsUpdating(false)
        }
    }

    const handleTransferOwnership = async (userId: number) => {
        if (
            !window.confirm(
                "Transfer group ownership to this member? You will no longer be the owner."
            )

        ){
            return
        }
        try {
            setIsUpdating(true)

            await conversationService.transferOwnership(
                conversation.id,
                userId
            )

            await onUpdated()

            window.alert("Group ownership transferred.")
        } catch (error) {
            console.error("Failed to transfer ownership:", error);
            window.alert("Unable to transfer ownership.")
        } finally {
            setIsUpdating(false)
        }
    }
  
    const handleLeaveGroup = async () => {
        if (!window.confirm(
            "Are you sure you want to leave this group?"
        )){
            return
        }

        try {
            setIsUpdating(true)

            await conversationService.leaveGroup(conversation.id)

            onLeft();
        } catch (error) {
            console.error("Failed to leave group:", error);

            window.alert(
                "Unable to leave the group. The owner may need to transfer ownership first."
            )
        } finally {setIsUpdating(false)}
    }


  return (
    <div className="absolute inset-o z-40 flex justify-end bg-black/50">
        <div className="flex h-full w-full max-w-md flex-col overflow-y-auto border-l border-slate-800
        bg-slate-950 shadow-xl">
            {/* Header */}
            <div className="flex items-center justify-between border-b border-slate-800 p-5">
                <div>
                    <h2 className="text-lg font-semibold text-white">
                        Group Details
                    </h2>
                    <p className="text-xs text-slate-400">
                        {conversation.participants.length} members
                    </p>
                </div>

                <button
                type="button"
                onClick={onClose}
                className="rounded-lg p-2 text-slate-400 hover:bg-slate-800 hover:text-white"

                >
                    <X size={20} />
                </button>
            </div>

            {/* Group name */}
            <section>
                <label className="mb-2 block text-sm font-medium text-slate-300">
                    Group  name
                </label>
                <div className="flex gap-2">
                    <input
                    value={newGroupName}
                    onChange={(event) => setNewGroupName(event.target.value)}
                    disabled={!isAdmin || isUpdating}
                    className="border border-slate-700 bg-slate-900 min-w-0 flex-1 rounded-lg
                    px-3 py-2 text-sm text-white outline-none focus:border-blue-500 disabled:opacity-60
                    "
                     />

                     {isAdmin && (
                        <button
                        type="button"
                        onClick={handleRenameGroup}
                        disabled={isUpdating}
                        title="Rename group"
                        className="text-white rounded-lg bg-blue-600 px-3 
                        hover:bg-blue-500 disabled:opacity-50"
                        >
                            <Pencil size={17} />
                        </button>
                     )}
                </div>
            </section>

            { /* Add members */}

            {isAdmin && (
                <section>
                    <h3
                    className="mb-3 flex text-white items-center gap-2 text-sm font-semibold"
                    >
                        <UserPlus size={17} />
                        Add member
                    </h3>
                    <div className="flex gap-2">
                        <input
                        value={searchQuery}
                        onChange={(event) => setSearchQuery(event.target.value)}
                        onKeyDown={(event) => {
                           if (event.key === "Enter") {
                            void handleSearch();
                           }
                        }}

                        placeholder="Search username..."
                        className="border border-slate-700 bg-slate-900 text-sm text-white
                        min-w-0 flex-1 rounded-lg px-3 py-2 outline-none focus:border-blue-500"
                        />
                        <button
                        type="button"
                        onClick={handleSearch}
                        disabled={isSearching || searchQuery.trim().length < 2}
                        className="rounded-lg bg-blue-600 px-3 text-white
                        hover:bg-blue-500 disabled:opacity-50"
                        >
                            {isSearching ? (
                                <Loader2 size={18} className="animate-spin"/>
                            ) : (
                                <Search size={18} />
                            )}
                        </button>
                    </div>
                    <div className="mt-3 space-y-2">
                        {searchResults.map((result) => (
                            <div
                            key={result.id}
                            className="flex items-center justify-between rounded-lg bg-slate-900 p-3"
                            >
                                <div>
                                    <p className="text-sm text-white">
                                        {result.display_name}
                                    </p>
                                    <p className="text-sm text-slate-500">
                                        @{result.username}
                                    </p>
                                </div>
                                <button
                                type="button"
                                onClick={() => handleAddMember(result)}
                                disabled={isUpdating}
                                className="rounded-lg bg-blue-600 px-3 py-1.5 text-xs text-white
                                hover:bg-blue-500 disabled:opacity-50"
                                >
                                    Add
                                </button>
                            </div>
                        ))}
                    </div>
                </section>
                
            )}

            {/* Group Invitations */}
            {isAdmin && (
                <section className="border-t border-slate-800 pt-5">
                    <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-white">
                        <Ticket size={17} />
                        Group Invitations
                    </h3>
                    <p className="mb-4 text-xs text-slate-400">
                        Create shareable links thet allow
                        people to join this group.
                    </p>

                    {/* Create invitation */}

                    <div className="space-y-3 rounded-xl border border-slate-800
                    bg-slate-900 p-3">
                        <div>
                            <label className="mb-1 block text-xs font-medium
                            text-slate-300">
                                Maximum uses
                            </label>
                            <input
                            type="number"
                            min="1"
                            value={maxUses}
                            onChange={(event) => setMaxUses(event.target.value)}
                            placeholder="Unlimited"
                            disabled={isCreatingInvitation}
                            className="w-full border border-slate-700 bg-slate-950 rounded-lg px-3
                            py-2 text-sm text-white outline-none focus:border-blue-500 disabled:opacity-50"
                             />
                             <p className="mt-1 text-xs text-slate-500">
                                Leave empty to allow unlimited uses
                             </p>
                        </div>

                        <div>
                            <label className="mb-1 block text-xs font-medium text-slate-300">
                                Expiry (hours)
                            </label>
                            <input
                            type="number"
                            min="1"
                            value={expiresInHours}
                            onChange={(event) => setExpiresInHours(event.target.value)}
                            placeholder="Never expires"
                            disabled={isCreatingInvitation}
                            className="w-full rounded-lg border border-slate-700
                            bg-slate-950 px-3 py-2 text-sm text-white outline-none focus:border-blue-500
                            disabled:opacity-50"
                             />

                             <p className="mt-1 text-xs text-slate-500">
                                Leave empty for no expiry.
                             </p>
                        </div>
                        <button
                        type="button"
                        onClick={() => void handleCreateInvitation()}

                        disabled={isCreatingInvitation}
                        className="flex w-full items-center justify-center gap-2
                        rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white
                        transition hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-50"
                        >
                            {isCreatingInvitation ? (
                                <Loader2 size={17} className="animate-spin"/>
                            ) : (
                                <Link2 size={17} />
                            )
                        }
                        {isCreatingInvitation ? "Creating invitation..." : "Generate invitation link"}

                        </button>
                    </div>

                    {/* Feedback */}
                    {invitationError && (
                        <p className="mt-3 rounded-lg bg-red-500/10 p-3 
                        text-xs text-red-400">
                            {invitationError}
                        </p>
                    )}

                    {invitationSuccess && (
                        <p className="mt-3 rounded-lg bg-green-500/10 p-3
                        text-xs text-green-400">
                            {invitationSuccess}
                        </p>
                    )}

                    {/* Existing invitations */}


                    <div className="mt-5">
                        <div className="mb-3 flex items-center justify-between">
                            <h4 className="text-xs font-semibold text-slate-300">
                                Existing invitations
                            </h4>
                            <button
                            type="button"
                            onClick={() => void loadInvitations()}
                            disabled={isLoadingInvitations}
                            className="text-xs text-blue-400 hover:text-blue-300 disabled:opacity-50"
                            >
                                Refresh
                            </button>
                        </div>

                        {isLoadingInvitations ? (
                            <div className="flex items-center justify-center gap-2
                            py-5 text-sm text-slate-400">
                                <Loader2 className="animate-spin" />
                                Loading invitations...
                            </div>) : invitations.length === 0 ? (
                                <p className="rounded-lg bg-slate-900 p-4 text-center
                                text-xs text-slate-500">
                                    No invitations created yet
                                </p>
                                ) : (
                                    <div className="space-y-3">
                                        {invitations.map((invitation) => {
                                            const exhausted = invitation.max_uses !== null && invitation.uses >= invitation.max_uses;

                                            const expired = invitation.expires_at !== null && new Date(invitation.expires_at).getTime() <= Date.now();

                                            const revoked = invitation.revoked_at !==  null;

                                            const active = invitation.is_valid && !revoked && !expired && !exhausted;

                                            const status = revoked ? "Revoked" : expired ? "Expired" : exhausted ? "Usage limit reached" : active ? "Active" : "Unavailable";

                                            return (
                                                <div
                                                key={invitation.id}
                                                className="rounded-xl border border-slate-800 bg-slate-900 p-3"
                                                >
                                                    <div className="flex items-start justify-between gap-3">
                                                        <div className="min-w-0">
                                                            <span
                                                            className={`inline-flex rounded-full px-2 py-1 text-xs font-medium
                                                                ${active ? "bg-green-500/10 text-green-400" : "bg-slate-800 text-slate-400"}`}
                                                            >
                                                                {status}
                                                            </span>
                                                            <p
                                                            className="mt-2 text-xs text-slate-400"
                                                            >
                                                                Uses: {invitation.uses}
                                                                {" / "}
                                                                {invitation.max_uses ?? "Unlimited"}
                                                            </p>

                                                            <p className="mt-1 text-xs text-slate-500">
                                                                {invitation.expires_at ? `Expires: ${new Date(invitation.expires_at).toLocaleString()}` : "No expiry"}
                                                            </p>
                                                        </div>
                                                        <div
                                                        className="flex shrink-0 items-center gap-1"
                                                        >
                                                            <button
                                                            type="button"
                                                            onClick={() => void handleCopyInvitation(invitation.token)}
                                                            title="Copy invitation link"
                                                            className="rounded-lg p-2 text-blue-400 hover:bg-slate-800"
                                                            >
                                                                <Copy size={17} />
                                                            </button>
                                                            {active && (
                                                                <button
                                                                type="button"
                                                                onClick={() => void handleRevokeInvitation(invitation)}
                                                                title="Revoke invitation"
                                                                className="rounded-lg p-2 text-red-400 hover:bg-slate-800"
                                                                >
                                                                    <Trash2 size={17} />
                                                                </button>
                                                            )}
                                                        </div>
                                                    </div>

                                                </div>
                                            )
                                        })}
                                    </div>
                                )}
                    </div>


                </section>
            )}

            {/* Members */}
            <section>
                <h3 className="text-white mb-3 flex items-center gap-2 text-sm font-semibold">
                    <Users size={17} />
                    Members
                </h3>
                <div className="space-y-2">
                {conversation.participant_details.map((member) => {
                    const memberIsOwner = conversation.owner === member.id;
                    const memberIsAdmin = conversation.admin_ids.includes(member.id)
                    const isCurrentUser = member.id === currentUserId
                    const canManageMember = isOwner || (isAdmin && !memberIsAdmin && !memberIsOwner)
                    
                    return (
                        <div
                        key={member.id}
                         className="flex items-center justify-between gap-3 rounded-lg
                         bg-slate-900 p-3">
                            <div>
                                <p className="text-white truncate text-sm font-medium">
                                    {member.display_name}
                                    {isCurrentUser && (
                                        <span className="ml-2 text-xs text-slate-500">(You)</span>
                                    )}
                                </p>
                                <div className="mt-1 flex items-center gap-2">
                                    {memberIsOwner && (
                                        <span className="flex items-center gap-1 text-xs text-yellow-400">
                                            <Crown size={12} />
                                            Owner
                                        </span>
                                    )}

                                    {!memberIsOwner && memberIsAdmin && (
                                        <span className="flex items-center gap-1 text-xs text-blue-400">
                                            <Shield size={12}  />
                                            Admin
                                        </span>
                                    )}

                                    {!memberIsOwner && !memberIsAdmin && (
                                        <span className="text-xs text-slate-500">
                                            Member
                                        </span>
                                    )}
                                </div>

                            </div>

                            {!isCurrentUser && !memberIsOwner && (
                                <div className="flex shrink-0 items-center gap-1">
                                    {isOwner && (
                                        <button
                                        type="button"
                                        disabled={isUpdating}
                                        onClick={() => void handleTransferOwnership(member.id)}
                                        title="transfer ownership"
                                        className="rounded-lg p-2 text-yellow-400
                                        hover:bg-slate-800 disabled:opacity-50"
                                        >
                                            <ArrowRightLeft size={16} />
                                        </button>
                                    )}
                                    {
                                        isOwner && (
                                            memberIsAdmin ? (
                                                <button
                                                type="button"
                                                disabled={isUpdating}
                                                onClick={() => void handleDemoteAdmin(member.id)}
                                                title="Demote administrator"
                                                className="rounded-lg p-2 text-blue-400
                                                hover:bg-slate-800 disabled:opacity-50"
                                                >
                                                    <Shield size={16}/>
                                                </button>
                                        ) : (
                                            <button
                                            type="button"
                                            disabled={isUpdating}
                                            onClick={() => void handlePromoteAdmin(member.id)}
                                            title="Promote to administrator"
                                            className="rounded-lg p-2 text-blue-400 hover:bg-slate-800 disabled:opacity-50"
                                            >
                                                <Shield size={16} />
                                            </button>
                                        )
                                    )
                                    } 
                                    {
                                        canManageMember && (
                                            <button
                                            type="button"
                                            disabled={isUpdating}
                                            onClick={() => void handleRemoveMember(
                                                member.id,
                                                member.display_name
                                            )}
                                            title="Remove member"
                                            className="rounded-lg p-2 text-red-400 
                                            hover:bg-slate-800 disabled:opacity-50"
                                            >
                                                <UserMinus size={16} />
                                            </button>
                                        )
                                    }
                                    
                                </div>
                            )}
                        </div>
                    )
                })}
                </div>
            </section>

            { /* leave group */}
            <section className="border-t border-slate-800 pt-5 ">
                <button
                type="button"
                onClick={handleLeaveGroup}
                disabled={isUpdating||isOwner}
                className="flex w-full items-center justify-center gap-2
                rounded-lg border border-slate-500/30 px-4 py-3 text-sm text-medium text-red-400
                hover:bg-red-500/10 disabled:cursor-not-allowed disabled:opacity-40"
                >
                    <LogOut size={17} />
                    Leave group
                </button>
                {isOwner && (
                    <p className="mt-2 text-center text-xs text-slate-500">
                        Transfer ownership before leaving this group.
                    </p>
                )}
            </section>
        </div>
    </div>
  )
}

export default GroupDetailsPanel