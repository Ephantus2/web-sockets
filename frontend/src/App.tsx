import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom"
import LoginPage from "./features/auth/LoginPage"
import ProtectedRoute from "./components/ProtectedRoute"
import { useAuth } from "./context/AuthContext"
import ChatPage from "./pages/ChatPage"
import ModerationPage from "./features/chat/ModerationPage"
import { PresenceProvider } from "./context/PresenceContext"
import PresenceSettingsPage from "./features/presence/presenceSettingsPage"
import GroupDetailsPanel from "./features/conversations/GroupDetailsPanel"

function AppRoutes() {

  const {isAuthenticated, user} = useAuth()



  return (
     <Routes>
        <Route path="/login" element={isAuthenticated ? <Navigate to="/dashboard" replace/> : <LoginPage />} />
        <Route element={<ProtectedRoute />}>
          <Route path="/dashboard" element={<ChatPage />} />
          <Route path="/moderation" element={
            user?.is_staff ?
            <ModerationPage />
            : <Navigate to="dashboard" replace />
          } />
          <Route path="/settings/privacy"
          element={<PresenceSettingsPage />} />
            

        <Route
          path="/group"
          element={
            <GroupDetailsPanel
              conversation={{
                id: 2,
                name: "Test Group",
                is_group: true,
                participants: [1, 2],
                participant_details: [
                  { id: 1, display_name: "Current User" },
                  { id: 2, display_name: "John" }
                ],
                owner: user?.id ?? 1,
                admin_ids: [],
                created_at: new Date().toISOString(),
                updated_at: new Date().toISOString()
              }}
              currentUserId={user?.id ?? 1}
              onClose={() => window.history.back()}
              onUpdated={() => {}}
              onLeft={() => window.location.href = "/dashboard"}
            />
          }
        />
          

        </Route>

        <Route path="/" element={
          <Navigate to={isAuthenticated ? "/dashboard" : "/login"}/>
        }/>

         <Route path="*" element={<Navigate to="/login" replace />} />

     </Routes>
  )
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

export default App