import { Activity, ClipboardCheck, ClipboardList, Compass, Grid2X2, MapPinned, PawPrint, QrCode, ShieldCheck } from "lucide-react";
import { NavLink } from "react-router-dom";

const primary = [
  { to: "/overview", label: "Overview", icon: Grid2X2, end: true },
  { to: "/communities", label: "Communities", icon: PawPrint },
  { to: "/map", label: "Care map", icon: MapPinned },
];
const actions = [
  { to: "/tasks", label: "Volunteer missions", icon: ClipboardList },
  { to: "/scan", label: "Scan a shelter", icon: QrCode },
  { to: "/verification", label: "Review reports", icon: ClipboardCheck },
];
function LinkGroup({ label, links }) {
  return <div className="nav-group"><p className="nav-label">{label}</p>{links.map(({ to, label: text, icon: Icon, end }) => <NavLink key={to} to={to} end={end} className={({ isActive }) => `nav-item ${isActive ? "active" : ""}`}><span className="nav-icon"><Icon size={17} strokeWidth={1.8} /></span><span>{text}</span>{to === "/tasks" && <span className="nav-dot" />}</NavLink>)}</div>;
}
export default function Sidebar() {
  return <aside className="sidebar">
    <NavLink to="/overview" className="brand-lockup">
      <span className="brand-symbol"><PawPrint size={23} strokeWidth={2.1} /></span>
      <span className="brand-name">PAW<span>WARM</span><small>WINTER CARE NETWORK</small></span>
    </NavLink>
    <div className="workspace-pill"><span className="pulse-dot" /> COMMUNITY OPERATIONS</div>
    <nav className="sidebar-nav" aria-label="Primary navigation">
      <LinkGroup label="Workspace" links={primary} />
      <LinkGroup label="Take action" links={actions} />
    </nav>
    <div className="sidebar-bottom">
      <div className="cold-card"><div className="cold-card-top"><span className="cold-icon"><Activity size={16} /></span><span className="live-label">TONIGHT'S FOCUS</span></div><p>Care begins with noticing.</p><span className="cold-copy">A verified check-in can help a volunteer choose where to go next.</span><div className="cold-lines"><i /><i /><i /><i /><i /><i /><i /><i /></div></div>
      <div className="sidebar-meta"><ShieldCheck size={14} /><span>Privacy-first community care</span></div>
    </div>
  </aside>;
}
