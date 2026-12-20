export default function StatCard({ label, value, detail, icon: Icon, accent = "green", trend }) {
  return <article className={`stat-card stat-${accent}`}><div className="stat-top"><span className="stat-icon"><Icon size={18} strokeWidth={1.8} /></span>{trend && <span className="stat-trend">{trend}</span>}</div><div className="stat-value">{value}</div><div className="stat-label">{label}</div><p className="stat-detail">{detail}</p></article>;
}
