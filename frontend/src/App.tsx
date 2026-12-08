import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom"
import LoginPage from "./features/auth/LoginPage"
import ProtectedRoute from "./components/ProtectedRoute"
import { useAuth } from "./context/AuthContext"
import ChatPage from "./pages/ChatPage"
import ModerationPage from "./features/chat/ModerationPage"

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