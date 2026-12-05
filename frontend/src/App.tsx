import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom"
import LoginPage from "./features/auth/LoginPage"
import ProtectedRoute from "./components/ProtectedRoute"
import { useAuth } from "./context/AuthContext"
import ChatPage from "./pages/ChatPage"
import ScheduledMessagesPanel from "./features/chat/ScheduledMessagesPanel"
function AppRoutes() {

  const {isAuthenticated} = useAuth()

  return (
     <Routes>
        <Route path="/login" element={isAuthenticated ? <Navigate to="/dashboard" replace/> : <LoginPage />} />
        <Route element={<ProtectedRoute />}>
          <Route path="/dashboard" element={<ChatPage />} />
        </Route>
        <Route element={<ProtectedRoute />}>
          <Route path="/panel" element={<ScheduledMessagesPanel conversationId={1} refreshKey={1} onClose={() => null} />} />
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
      <AppRoutes />
    </BrowserRouter>
  );
}

export default App