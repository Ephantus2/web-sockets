import { useEffect, useState } from "react"
import {Link, Navigate,  useLocation, useNavigate, useParams} from "react-router-dom"
import { CheckCircle2, Loader2, Users, XCircle } from "lucide-react"
import { useAuth } from "../../context/AuthContext"
import { invitationService } from "./invitationService"

type InvitationStatus = 
| "loading"
| "success"
| "error"


const InvitationAcceptPage = () => {
    const {token} = useParams<{token: string}>();

    const {isAuthenticated, loading} = useAuth();

    const location = useLocation();
    const navigate = useNavigate();

    const [status, setStatus] = useState<InvitationStatus>("loading");

    const [error, setError] = useState("")
    const [groupName, setGroupName] = useState("");

    const [conversationId, setConversationId] = useState<number | null>(null);

    useEffect(() => {
        if (loading || !isAuthenticated || !token) {
            return
        }

        let active = true;

        const acceptInvitation = async () => {
            try {
                setStatus("loading");

                const result = await invitationService.accept(token)

                if (!active) return

                setGroupName(result.conversation_name)

                setConversationId(result.conversation_id)

                setStatus("success")
            } catch (err: unknown) {
                if (!active) return;

                console.error("Invitation acceptance failed:", err)

                const message = (
                    err as {
                        response?: {
                            data?: {
                                detail?: string;
                                message?: string
                            }
                        }
                    }
                ).response?.data?.detail ?? (
                    err as {
                        response?: {
                            data?: {
                                message?: string;
                            }
                        }
                    }
                ).response?.data?.message ?? "This invitation is invalid or can no longer be used.";

                setError(message)
                setStatus("error")
            }
        } 
        void acceptInvitation();

        return () => {
            active = false;
        }
    }, [token, isAuthenticated, loading])

    if (loading) {
        return (
            <main className="flex min-h-screen items-center justify-center
            bg-slate-950 text-white">
                Cheking your session...
            </main>
        )
    }

    if (!isAuthenticated) {
        return (
            <Navigate
            to="/login"
            replace
            state={{
                from: location.pathname
            }}
             />
        )
    }

    /*if (!token) {
        return <Navigate to="/dashboard" replace />
    }*/

  return (
    <main className="flex min-h-screen items-center justify-center px-4 bg-slate-950">
        <div className="w-full max-w-md rounded-2xl border border-slate-800
        bg-slate-900 p-8 text-center shadow-2xl">
            {status === "loading" && (
                <>
                <Loader2 className="mx-auto mb-5 h-12 w-12 animate-spin text-blue-400"/>
                <h1 className="text-xs font-semibold text-white">
                    Accepting  invitation
                </h1>
                <p className="mt-2 text-sm text-slate-400">Please wait while we add you to the group.</p>


                </>
            )
        }
        {status === "success" && (
            <>
                <CheckCircle2 className="mx-auto mb-5 h-14 w-14 text-green-400" />
                <h1 className="text-xl font-semibold text-white">
                    You're in!
                </h1>
                <p className="text-xl font-semibold text-slate-400">
                    You successfully joined{" "}
                    <span className="font-semibold text-white">
                        {groupName}
                    </span>
                </p>
                <button
                type="button"
                onClick={() => navigate("/dashboard", {
                    replace: true,
                    state: {joinedConversationId: conversationId}
                })}

                className="mt-7 flex w-full items-center justify-center gap-2
                rounded-lg bg-blue-600 px-4 py-3 font-semibold text-white hover:bg-blue-500"
                >
                    <Users size={18} />
                    Open group
                </button>
            </>
        )}

        {status === "error" && (
            <>
            <XCircle className="mx-auto mb-5 h-14 w-14 text-red-400" />

            <h1 className="text-xl font-semibold text-white">
                Invitation unavailable
            </h1>

            <p className="mt-3 text-sm text-red-300">
                {error}
            </p>
            <Link
            to="/dashboard"
            className="mt-7 inline-block rounded-lg bg-slate-800
            px-5 py-3 text-sm font-medium text-white hover:bg-slate-700"
            >
                Return to chat
            </Link>
            </>
        )}
        </div>
    </main>
  )
}

export default InvitationAcceptPage