import { Bell, ChevronDown, LogIn, Search, Sparkles } from "lucide-react";
import { Link } from "react-router-dom";
import { useAuth } from "../context/AuthContext.jsx";
import { isApiConfigured, isDemoMode } from "../services/api.js";

export default function Navbar({ title, subtitle }) {
  const { user, isDemo, signOut } = useAuth();
  return <header className="topbar">
    <div className="topbar-title"><div className="mobile-brand"><span className="brand-symbol"><Sparkles size={18} /></span><b>PAWWARM</b></div><div><h1>{title}</h1><p>{subtitle}</p></div></div>
    <div className="topbar-actions">
      <div className={`connection-chip ${isApiConfigured ? "connected" : "preview"}`}><span />{isApiConfigured ? "API configured" : isDemoMode ? "Demo preview" : "API not configured"}</div>
      <button className="icon-button" aria-label="Search is coming soon" title="Search"><Search size={17} /></button>
      <button className="icon-button notification-button" aria-label="Notifications"><Bell size={17} /><i /></button>
      {user ? <button type="button" onClick={() => signOut()} className="profile-chip" title="Sign out"><span className="avatar">{(user.name || "P").slice(0, 1).toUpperCase()}</span><span className="profile-name">{user.name || "Care member"}<small>{isDemo ? "DEMO · SIGN OUT" : "SIGNED IN · SIGN OUT"}</small></span><ChevronDown size={14} /></button> : <Link to="/login" className="top-login"><LogIn size={15} /> Sign in</Link>}
    </div>
  </header>;
}
