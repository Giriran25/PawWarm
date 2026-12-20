import { Navigate, useLocation } from "react-router-dom";
import { useAuth } from "../context/AuthContext.jsx";
import { isAuthConfigured } from "../services/auth.js";
import { isDemoMode } from "../services/api.js";

export default function ProtectedRoute({ children }) {
  const { user, authReady } = useAuth();
  const location = useLocation();
  const isDemoUser = user?.id === "demo-maintainer";
  if (!authReady) return <div className="page-loader">Checking your secure session…</div>;
  if (!user || (isDemoUser && !isDemoMode) || (!isDemoUser && !isAuthConfigured)) {
    return <Navigate to="/login" replace state={{ from: location }} />;
  }
  return children;
}
