import {
    BrowserRouter,
    Routes,
    Route,
    Navigate,
    useLocation,
} from "react-router-dom";

import LoginPage from "./features/auth/LoginPage";
import ProtectedRoute from "./components/ProtectedRoute";
import { useAuth } from "./context/AuthContext";

import ChatPage from "./pages/ChatPage";
import ModerationPage from "./features/chat/ModerationPage";
import { PresenceProvider } from "./context/PresenceContext";
import PresenceSettingsPage from "./features/presence/presenceSettingsPage";

import InvitationAcceptPage from "./features/conversations/InvitationAcceptPage";
import RegisterPage from "./features/auth/RegisterPage";
function AppRoutes() {
    const { isAuthenticated, user } = useAuth();
    const location = useLocation();

    const returnTo =
        (location.state as { from?: string } | null)?.from ?? "/dashboard";

    return (
        <Routes>
            <Route
                path="/login"
                element={
                    isAuthenticated
                        ? <Navigate to={returnTo} replace />
                        : <LoginPage />
                }
            />

            {/* Public route: handles its own authentication check */}
            <Route
                path="/invitations/:token"
                element={<InvitationAcceptPage />}
            />

            <Route element={<ProtectedRoute />}>
                <Route path="/dashboard" element={<ChatPage />} />

                <Route
                    path="/moderation"
                    element={
                        user?.is_staff
                            ? <ModerationPage />
                            : <Navigate to="/dashboard" replace />
                    }
                />

                <Route
                    path="/settings/privacy"
                    element={<PresenceSettingsPage />}
                />
                
            </Route>

            <Route
                    path="/register"
                    element={ isAuthenticated ? <Navigate to="/dashboard" replace /> : <RegisterPage />}
                />

            <Route
                path="/"
                element={
                    <Navigate
                        to={isAuthenticated ? "/dashboard" : "/login"}
                        replace
                    />
                }
            />

            <Route
                path="*"
                element={<Navigate to="/dashboard" replace />}
            />
        </Routes>
    );
}

function App() {
    return (
        <BrowserRouter>
            <PresenceProvider>
                <AppRoutes />
            </PresenceProvider>
        </BrowserRouter>
    );
}

export default App;