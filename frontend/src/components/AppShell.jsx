import { Outlet, useLocation } from "react-router-dom";
import Sidebar from "./Sidebar.jsx";
import Navbar from "./Navbar.jsx";

const titles = {
  "/overview": ["Command center", "A clear view of care, tonight."],
  "/communities": ["Communities", "Every community, seen and supported."],
  "/map": ["Care map", "Find the places that need warmth."],
  "/scan": ["QR check-in", "Turn a quick scan into a useful signal."],
  "/tasks": ["Volunteer missions", "Small actions. Real-world warmth."],
  "/verification": ["Trust & verification", "Keep community information fresh."],
};
export default function AppShell({ children }) {
  const { pathname } = useLocation();
  const [title, subtitle] = pathname.startsWith("/communities/")
    ? ["Community details", "Shelter records for your community."]
    : titles[pathname] || titles["/overview"];
  return (
    <div className="app-shell">
      <Sidebar />
      <div className="main-column">
        <Navbar title={title} subtitle={subtitle} />
        <main className="content-area"><div className="content-frame">{children || <Outlet />}</div></main>
        <footer className="app-footer"><span>PAWWARM · Cold night. Right shelter. Right help.</span><span>Built for community-powered animal care</span></footer>
      </div>
    </div>
  );
}
