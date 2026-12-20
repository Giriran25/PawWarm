import { AlertCircle, CheckCircle2, Info, ShieldAlert } from "lucide-react";
const icons = { info: Info, warning: ShieldAlert, error: AlertCircle, success: CheckCircle2 };
export default function Notice({ children, tone = "info", className = "" }) {
  const Icon = icons[tone] || Info;
  return <div role="status" className={`notice notice-${tone} ${className}`}><Icon size={17} /><div>{children}</div></div>;
}
