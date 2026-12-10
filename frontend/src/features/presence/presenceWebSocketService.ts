import { tokenStorage } from "../../utils/tokenStorage";

const WS_BASE_URL = (
    import.meta.env.VITE_WS_BASE_URL
    || "ws://127.0.0.1:8000"
).replace(/\/$/, "");

export function createPresenceWebSocket(): WebSocket {
    const accessToken = tokenStorage.getAccessToken();

    if (!accessToken) {
        throw new Error(
            "Cannot establish presence connection without authentication."
        );
    }

    const url = `${WS_BASE_URL}/ws/presence/?token=${encodeURIComponent(accessToken)}`;

    return new WebSocket(url)
}