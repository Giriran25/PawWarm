import { lazy, Suspense } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider } from "./context/AuthContext.jsx";
import AppShell from "./components/AppShell.jsx";
import ProtectedRoute from "./components/ProtectedRoute.jsx";

const Landing = lazy(() => import("./pages/Landing.jsx"));
const Overview = lazy(() => import("./pages/Overview.jsx"));
const Communities = lazy(() => import("./pages/Communities.jsx"));
const CommunityDetails = lazy(() => import("./pages/CommunityDetails.jsx"));
const MapPage = lazy(() => import("./pages/MapPage.jsx"));
const PublicReport = lazy(() => import("./pages/PublicReport.jsx"));
const QRScanner = lazy(() => import("./pages/QRScanner.jsx"));
const VolunteerTasks = lazy(() => import("./pages/VolunteerTasks.jsx"));
const Verification = lazy(() => import("./pages/Verification.jsx"));
const Login = lazy(() => import("./pages/Login.jsx"));
const Signup = lazy(() => import("./pages/Signup.jsx"));
const ForgotPassword = lazy(() => import("./pages/ForgotPassword.jsx"));

function Guard({ children }) { return <ProtectedRoute>{children}</ProtectedRoute>; }
function PageLoader() { return <div className="page-loader"><span className="loader-mark">P</span><span>Preparing your care workspace…</span></div>; }

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Suspense fallback={<PageLoader />}>
          <Routes>
            <Route path="/" element={<Landing />} />
            <Route path="/login" element={<Login />} />
            <Route path="/signup" element={<Signup />} />
            <Route path="/forgot-password" element={<ForgotPassword />} />
            <Route path="/report/:token" element={<PublicReport />} />
            <Route path="/overview" element={<Guard><Overview /></Guard>} />
            <Route element={<Guard><AppShell /></Guard>}>
              <Route path="/communities" element={<Communities />} />
              <Route path="/communities/:communityId" element={<CommunityDetails />} />
              <Route path="/map" element={<MapPage />} />
              <Route path="/scan" element={<QRScanner />} />
              <Route path="/tasks" element={<VolunteerTasks />} />
              <Route path="/verification" element={<Verification />} />
            </Route>
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </Suspense>
      </BrowserRouter>
    </AuthProvider>
  );
}
