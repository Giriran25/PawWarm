import { useCallback, useEffect, useMemo, useState } from "react";
import { ArrowUpRight, Camera, CheckCircle2, Clock3, HeartHandshake, RefreshCw, ShieldCheck, UploadCloud } from "lucide-react";
import { claimTask, completeTask, confirmTask, getMyTasks, getTasks, getApiError, isApiConfigured, isDemoMode, releaseTask, startTask, uploadEvidence } from "../services/api.js";
import PriorityBadge from "../components/PriorityBadge.jsx";
import Notice from "../components/Notice.jsx";
import EmptyState from "../components/EmptyState.jsx";

const filters = [{ id: "OPEN", label: "Open missions" }, { id: "MINE", label: "My claimed" }, { id: "ALL", label: "Available + my claims" }];
function MissionCard({ task, onActionComplete }) {
  const [busy, setBusy] = useState(false); const [message, setMessage] = useState(""); const [photo, setPhoto] = useState(null); const [uploadKey, setUploadKey] = useState(""); const [uploadProgress, setUploadProgress] = useState(0);
  const status = String(task.status).toUpperCase(); const open = status === "OPEN"; const claimed = status === "CLAIMED"; const inProgress = status === "IN_PROGRESS"; const awaiting = status === "AWAITING_CONFIRMATION";
  async function act(action) {
    setBusy(true); setMessage("");
    try {
      let updated;
      if (action === "claim") updated = await claimTask(task.id);
      if (action === "start") updated = await startTask(task.id);
      if (action === "release") updated = await releaseTask(task.id);
      if (action === "confirm") updated = await confirmTask(task.id);
      if (action === "complete") {
        const evidenceKeys = [];
        if (!isDemoMode) {
          let key = uploadKey;
          if (!key) {
            key = await uploadEvidence(task.id, photo, setUploadProgress);
            setUploadKey(key);
          }
          evidenceKeys.push(key);
        }
        updated = await completeTask(task.id, evidenceKeys);
      }
      await onActionComplete(task, updated);
      setPhoto(null); setUploadKey(""); setUploadProgress(0);
      setMessage(action === "complete" ? "Evidence uploaded. Waiting for maintainer confirmation." : action === "confirm" ? "Completion confirmed." : "Mission updated successfully.");
    }
    catch (e) { setMessage(getApiError(e)); } finally { setBusy(false); }
  }
  return <article className="mission-card"><div className="mission-card-head"><span className="mission-type">{task.category || "COMMUNITY CARE"}</span><PriorityBadge priority={task.priority} /></div><h3>{task.title}</h3><p className="mission-location"><span className="tiny-location" />{task.location}</p><p className="mission-description">{task.description}</p><div className="mission-meta"><span><Clock3 size={13} />{task.expiresAt ? `Until ${new Date(task.expiresAt).toLocaleString()}` : "Time-sensitive care"}</span><span className={`task-state state-${status.toLowerCase()}`}>{status.replaceAll("_", " ")}</span></div>
    {open && <button className="button button-dark button-full" disabled={busy} onClick={() => act("claim")}>{busy ? "Claiming…" : "Claim this mission"}<ArrowUpRight size={15} /></button>}
    {claimed && <div className="mission-actions"><button className="button button-dark" disabled={busy} onClick={() => act("start")}>{busy ? "Updating…" : "Start mission"}<ArrowUpRight size={15} /></button><button className="button button-soft" disabled={busy} onClick={() => act("release")}>Release</button></div>}
    {inProgress && <div className="evidence-upload"><label className="evidence-picker"><UploadCloud size={16} /><span>{photo ? photo.name : "Attach a JPEG completion photo"}</span><input type="file" accept="image/jpeg,.jpg,.jpeg" onChange={(e) => {
      const file = e.target.files?.[0] || null;
      if (file && file.type !== "image/jpeg") { setPhoto(null); setMessage("Use a JPEG evidence photo."); e.target.value = ""; return; }
      if (file && file.size > 2 * 1024 * 1024) { setPhoto(null); setMessage("Evidence photos must be 2 MB or smaller."); e.target.value = ""; return; }
      setMessage(""); setPhoto(file); setUploadKey(""); setUploadProgress(0);
    }} /></label>{busy && uploadProgress > 0 && <div className="upload-progress" role="progressbar" aria-valuenow={uploadProgress} aria-valuemin="0" aria-valuemax="100"><span style={{ width: `${uploadProgress}%` }} /></div>}<button className="button button-dark button-full" disabled={(!photo && !uploadKey) || busy} onClick={() => act("complete")}>{busy ? uploadKey ? "Submitting completion…" : "Uploading evidence…" : uploadKey ? "Retry completion" : "Submit completion"}<ArrowUpRight size={15} /></button><small>{uploadKey ? "Evidence is uploaded; retry submits the same object key without uploading again." : "Evidence is uploaded privately and linked to this mission."}</small></div>}
    {awaiting && <div className="awaiting-banner"><CheckCircle2 size={16} /><span>Evidence submitted · awaiting maintainer confirmation</span><button className="button button-soft" disabled={busy} onClick={() => act("confirm")}>Confirm completion</button></div>}
    {message && <p className="mission-message" role="status">{message}</p>}
  </article>;
}
export default function VolunteerTasks() {
  const [items, setItems] = useState([]); const [loading, setLoading] = useState(true); const [error, setError] = useState(""); const [filter, setFilter] = useState("OPEN");
  const refresh = useCallback(async () => { setError(""); try { const [available, mine] = await Promise.all([getTasks(), getMyTasks()]); const byId = new Map([...available, ...mine].map((task) => [task.id, task])); setItems([...byId.values()]); } catch (e) { setError(getApiError(e)); } finally { setLoading(false); } }, []);
  useEffect(() => { refresh(); }, [refresh]);
  async function onActionComplete(task, updated) {
    setItems((current) => current.map((item) => item.id === task.id ? updated : item));
  }
  const visible = useMemo(() => items.filter((task) => filter === "ALL" || (filter === "OPEN" ? task.status === "OPEN" : ["CLAIMED", "IN_PROGRESS", "AWAITING_CONFIRMATION", "COMPLETED"].includes(task.status))), [items, filter]);
  return <div className="page-stack"><section className="missions-hero"><div className="mission-hero-copy"><div className="eyebrow eyebrow-light">THE WARMTH CREW</div><h2>Make a little<br /><em>warmth happen.</em></h2><p>Choose a practical task, claim it, and close the loop with proof of care.</p></div><div className="mission-hero-art"><div className="mission-ring ring-one" /><div className="mission-ring ring-two" /><div className="mission-heart"><HeartHandshake size={42} /></div><span className="mission-hero-tag">ACTION → IMPACT</span></div></section>
    {isDemoMode && <Notice tone="warning">Preview missions are fictional and stored in this browser. Live task claims, expiry checks and evidence uploads are enforced by the backend when configured.</Notice>}{isApiConfigured && <Notice tone="info">Your claimed, in-progress, and completed missions are restored from your authenticated account. Completed history is available only while its task record is retained.</Notice>}{error && <Notice tone="error">{error}</Notice>}
    <div className="mission-toolbar"><div className="segmented-tabs">{filters.map((f) => <button className={filter === f.id ? "active" : ""} key={f.id} onClick={() => setFilter(f.id)}>{f.label}</button>)}</div><button className="button button-soft button-refresh" onClick={refresh}><RefreshCw size={14} /> Refresh</button></div>
    {loading ? <div className="mission-grid"><div className="mission-skeleton" /><div className="mission-skeleton" /></div> : error ? null : visible.length ? <div className="mission-grid">{visible.map((task) => <MissionCard key={task.id} task={task} onActionComplete={onActionComplete} />)}</div> : <EmptyState title="No missions in this view" description="When a community needs a little help, a new mission will appear here." />}
    <div className="missions-footnote"><ShieldCheck size={15} /><span>Task ownership, expiry and completion are verified by PAWWARM's backend. A photo is stored privately as evidence.</span></div>
  </div>;
}
