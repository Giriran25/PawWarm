export default function PriorityBadge({ priority, pendingLabel = "Priority pending" }) {
  const value = String(priority || "").toUpperCase();
  if (!["HIGH", "CRITICAL", "MEDIUM", "LOW"].includes(value)) {
    return <span className="priority-badge priority-medium"><i />{pendingLabel}</span>;
  }
  const tone = value === "HIGH" || value === "CRITICAL" ? "high" : value === "LOW" ? "low" : "medium";
  return <span className={`priority-badge priority-${tone}`}><i />{tone === "high" ? "High attention" : tone === "low" ? "Low attention" : "Monitor"}</span>;
}
