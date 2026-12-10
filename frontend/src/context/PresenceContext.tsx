import {
    createContext,
    useContext,
    useEffect,
    useRef,
    useState,
    useCallback,
    type ReactNode
} from "react"

import { useAuth } from "./AuthContext"
import { createPresenceWebSocket } from "../features/presence/presenceWebSocketService"
import { presenceService } from "../features/presence/presenceService"

interface PresenceStatus {
    online: boolean | null;
    last_seen: string | null;
}

interface PresenceContextType {
    presence: Record<number, PresenceStatus>;
    connected: boolean;
    loadPresence: (userIds: number[]) => Promise<void>
}

interface PresenceProviderProps {
    children: ReactNode
}

const PresenceContext = createContext<PresenceContextType | undefined>(undefined)

export function PresenceProvider({ children }: PresenceProviderProps) {
    const { isAuthenticated, loading} = useAuth();

    const [presence, setPresence] = useState<Record<number, PresenceStatus>>({})

    const [connected, setConnected] = useState(false)

    const socketRef = useRef<WebSocket | null>(null)

    const loadPresence = useCallback(async (userIds: number[]) => {
        try {
            const results = await presenceService.getPresence(userIds)

            setPresence((previous) => {
                const updated = {...previous};

                results.forEach((item) => {
                    updated[item.user_id] = {

                        online: item.online,
                        last_seen: item.last_seen
                    }
                })
                return updated
            })
        } catch (error) {
            console.error("Failed to load user presence:", error)
        }
    }, [])

    useEffect(() => {
        if (loading || !isAuthenticated) {
            setConnected(false);
            setPresence({});
            return;
        }

        let socket: WebSocket | null = null;

        let heartbeatTimer: ReturnType<typeof setInterval> | null = null;

        let reconnectTimer: ReturnType<typeof setTimeout> | null = null;

        let reconnectAttempts = 0;
        let shouldReconnect = true;

        const clearHeartbeat = () => {
            if (heartbeatTimer) {
                clearInterval(heartbeatTimer);

                heartbeatTimer = null;
            }
        }

        const connect = () => {
            if (!shouldReconnect) {
                return;
            }

            try {
                socket = createPresenceWebSocket();

                socketRef.current = socket;

                socket.onopen = () => {
                    reconnectAttempts = 0
                }

                socket.onmessage = (event: MessageEvent) => {
                    let data: {
                        type: string;
                        user_id?: number;
                        online?: boolean;
                        heartbeat_interval?: number;
                        last_seen?: string | null
                    }

                    try {
                        data = JSON.parse(event.data);
                    } catch {
                        return
                    }

                    if (data.type === "presence_connected") {
                        setConnected(true)
                        const interval = data.heartbeat_interval ?? 15;

                        clearHeartbeat();

                        heartbeatTimer = setInterval(() => {
                            if (socket?.readyState === WebSocket.OPEN) {
                                socket.send(
                                    JSON.stringify({
                                        type: "heartbeat",
                                    })
                                )
                            }
                        }, interval * 1000)
                    }

                    if (data.type === "presence_update" && typeof data.user_id === "number" && typeof data.online === "boolean") {
                        const userId = data.user_id
                        setPresence((previous) => ({
                            ...previous,
                            [userId]: {
                                online: data.online!,
                                last_seen: data.last_seen ?? previous[userId]?.last_seen ?? null,
                            },
                        }))
                    }
            
                }

                socket.onclose = (event) => {
                    clearHeartbeat();

                    setConnected(false)

                    if (!shouldReconnect) {
                        return
                    }

                    // Do not repeatedly reconnect if authentication fails

                    if (event.code === 4401) {
                        return
                    }

                    const delay = Math.min(
                        1000 * 2 ** reconnectAttempts, 30000
                    );
                    reconnectAttempts += 1

                    reconnectTimer = setTimeout(connect, delay);
                }

                socket.onerror = () => {
                    socket?.close()
                }
            } catch (error) {
                console.error(
                    "Failed to create presence connection:",
                    error
                );

                const delay = Math.min(
                    1000 * 2 ** reconnectAttempts, 30000
                );

                reconnectAttempts += 1

                reconnectTimer = setTimeout(connect, delay)
            }
        }

        connect();

        return () => {
            shouldReconnect = false;

            clearHeartbeat()

            if (reconnectTimer) {
                clearTimeout(reconnectTimer)
            }

            socket?.close(1000, "Presence connection cleanup");

            socketRef.current = null;

            setConnected(false)
        };
    }, [isAuthenticated, loading])

    return (
        <PresenceContext.Provider value={{
            presence,
            connected,
            loadPresence
        }}>
            {children}
        </PresenceContext.Provider>
    )
}

export function usePresence() {
    const context = useContext(PresenceContext)

    if (!context) {
        throw new Error(
            "usePresence must be used inside a PresenceProvider"
        );
    }

    return context
}
