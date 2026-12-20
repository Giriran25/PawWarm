import { useEffect, useMemo, useState } from "react";
import { ArrowRight, ArrowUpRight, CloudSnow, Compass, HeartHandshake, MapPinned, PawPrint, QrCode, ShieldCheck, Sparkles, ThermometerSun, Wind } from "lucide-react";
import { Link } from "react-router-dom";
import { getCommunities, getTasks, isDemoMode, getApiError } from "../services/api.js";
import StatCard from "../components/StatCard.jsx";
import PriorityBadge from "../components/PriorityBadge.jsx";
import Notice from "../components/Notice.jsx";

function scoreText(community) { return community.score == null ? "Score pending" : `${community.score}/100`; }
function scoreDetails(community) {
  if (!community.scoreAt) return null;
  const components = Array.isArray(community.components)
    ? community.components
    : Object.entries(community.components || {}).map(([name, points]) => ({ name, points }));
  const computedAt = new Date(community.scoreAt);
  return (
    <details className="score-detail-disclosure">
      <summary>Score breakdown{community.lowConfidence ? " · LOW CONFIDENCE" : ""}</summary>
      <div className="score-detail-content">
        <small>Calculated {Number.isNaN(computedAt.getTime()) ? community.scoreAt : computedAt.toLocaleString("en-IN")}</small>
        <ul>
          {components.map((component, index) => (
            <li key={`${component.name || "component"}-${index}`}>
              <span>{component.name || "Score component"}</span>
              <b>{component.points}{component.max != null ? ` / ${component.max}` : ""}</b>
              {component.reason && <small>{component.reason}</small>}
            </li>
          ))}
        </ul>
        {community.reasons?.length > 0 && (
          <p>{community.reasons.join(" · ")}</p>
        )}
      </div>
    </details>
  );
}
export default function Dashboard() {
  const [communities, setCommunities] = useState([]);
  const [tasks, setTasks] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  useEffect(() => {
    let alive = true;
    Promise.all([getCommunities(), getTasks()]).then(([c, t]) => { if (alive) { setCommunities(c); setTasks(t); } }).catch((e) => { if (alive) setError(getApiError(e)); }).finally(() => { if (alive) setLoading(false); });
    return () => { alive = false; };
  }, []);
  const high = communities.filter((c) => c.priority === "HIGH").length;
  const open = tasks.filter((t) => t.status === "OPEN").length;
  const claimed = isDemoMode ? tasks.filter((t) => ["CLAIMED", "IN_PROGRESS"].includes(t.status)).length : null;
  const sorted = useMemo(() => [...communities].sort((a, b) => ({ HIGH: 0, MEDIUM: 1, LOW: 2 }[a.priority] ?? 3) - ({ HIGH: 0, MEDIUM: 1, LOW: 2 }[b.priority] ?? 3)), [communities]);
  const scored = communities.filter((community) => community.score != null && community.scoreAt);
  const latestScored = [...scored].sort((a, b) => Date.parse(b.scoreAt) - Date.parse(a.scoreAt))[0];
  const weather = latestScored?.weather;
  const weatherFetchedAt = weather?.fetched_at || weather?.fetchedAt;
  const weatherAge = weatherFetchedAt ? Date.now() - Date.parse(weatherFetchedAt) : Number.POSITIVE_INFINITY;
  const weatherFetchedDate = Number.isFinite(Date.parse(weatherFetchedAt)) ? new Date(weatherFetchedAt) : null;
  const weatherFresh = Number.isFinite(weatherAge) && weatherAge >= 0 && weatherAge <= 6 * 60 * 60 * 1000;
  const overnightTemperature = weather?.overnight_min_c ?? weather?.temperatureMin;
  const precipitation = weather?.precipitation_probability ?? weather?.overnight_max_precip_probability ?? weather?.rainProbability;
  const now = new Date();
  const dateLabel = now.toLocaleDateString("en-IN", { weekday: "long", day: "numeric", month: "long" });
  return <div className="page-stack">
    {isDemoMode && <Notice tone="warning">You are viewing the explicitly enabled interactive preview. Sample communities and missions are fictional; connect the API and Cognito settings to use live records and protected actions.</Notice>}
    {error && <Notice tone="error">The dashboard could not refresh from the backend: {error}</Notice>}
    <section className="hero-panel">
      <div className="hero-orbit hero-orbit-one" /><div className="hero-orbit hero-orbit-two" /><div className="hero-glow" />
      <div className="hero-copy"><div className="eyebrow eyebrow-light"><span className="eyebrow-dot" /> COMMUNITY CARE · {dateLabel.toUpperCase()}</div><h2>Cold night.<br /><em>Right shelter.</em><br />Right help.</h2><p>See where winter conditions need attention, understand why, and help the right volunteer take action.</p><div className="hero-actions"><Link to="/tasks" className="button button-amber">Explore missions <ArrowRight size={16} /></Link><Link to="/map" className="button button-ghost">Open care map <MapPinned size={16} /></Link></div></div>
      <div className="hero-art" aria-hidden="true"><div className="moon-halo" /><div className="moon" /><div className="snow-dot snow-a" /><div className="snow-dot snow-b" /><div className="snow-dot snow-c" /><div className="hill hill-back" /><div className="hill hill-front" /><div className="shelter-illustration"><div className="roof" /><div className="house"><div className="door"><span className="sleeping-paw">✦</span></div></div><div className="warm-window" /></div><div className="hero-art-note"><span><HeartHandshake size={15} /></span><div><b>Care, coordinated</b><small>One clear next step at a time</small></div></div></div>
      <div className="hero-footnote"><span><ShieldCheck size={13} /> Trust-led observations</span><span>01 / TONIGHT'S BRIEF</span></div>
    </section>

    <section className="stats-grid" aria-label="Workspace summary">
      <StatCard label="Communities" value={loading || error ? "—" : communities.length} detail="In the care network" icon={PawPrint} accent="green" />
      <StatCard label="Need attention" value={loading || error ? "—" : high} detail="High-priority communities" icon={ThermometerSun} accent="orange" />
      <StatCard label="Open missions" value={loading || error ? "—" : open} detail="Ready for a volunteer" icon={Compass} accent="blue" />
      <StatCard label="My claimed" value={loading || claimed == null ? "—" : claimed} detail={claimed == null ? "Not in the open-task feed" : "In this fictional preview"} icon={HeartHandshake} accent="violet" />
    </section>

    <section className="dashboard-grid">
      <div className="panel priority-panel">
        <div className="panel-heading"><div><div className="eyebrow">LIVE CARE PICTURE</div><h3>Communities to watch</h3><p>Start with the places showing the strongest attention signals.</p></div><Link to="/communities" className="text-link">All communities <ArrowUpRight size={15} /></Link></div>
        {loading ? <div className="skeleton-list"><i /><i /><i /></div> : error ? <div className="empty-inline"><b>Care data is unavailable.</b><span>Check the API connection and try again.</span></div> : sorted.length ? <div className="priority-list">{sorted.slice(0, 4).map((community, index) => <article className="priority-row" key={community.id}><span className={`rank-number rank-${index + 1}`}>0{index + 1}</span><div className="priority-main"><div className="priority-title-line"><b>{community.name}</b><PriorityBadge priority={community.priority} pendingLabel="Score pending" /></div><p>{community.location || community.city} <span>·</span> {community.animals} animals reported</p><div className="priority-track">{community.score != null && <i style={{ width: `${community.score}%` }} />}</div>{scoreDetails(community)}</div><div className="priority-score"><b>{scoreText(community)}</b><small>{community.score == null ? "Score not synced" : "Attention score"}</small></div></article>)}</div> : <div className="empty-inline"><PawPrint size={20} /><b>No communities yet</b><span>Add a community to begin your care network.</span><Link to="/communities" className="text-link">Register a community <ArrowRight size={14} /></Link></div>}
        <div className="panel-bottom-note"><ShieldCheck size={15} /><span>Priorities are decision-support signals. Check verified observations and local conditions before acting.</span></div>
      </div>
      <div className="right-rail">
        <article className="weather-card">
          <div className="weather-card-head"><span className="weather-icon"><CloudSnow size={18} /></span><span className="weather-label">WINTER WATCH</span><span className="weather-live"><i /> {weatherFresh ? "FRESH FORECAST" : "NOT LIVE"}</span></div>
          <h3>Cold-weather<br /><em>readiness</em></h3>
          <p>The Winter Attention Score combines weather, shelter condition, bedding, freshness and vulnerability signals.</p>
          <div className="weather-metrics"><span><Wind size={14} /> Overnight forecast</span><b>{weatherFresh && overnightTemperature != null ? `${overnightTemperature}°C${precipitation != null ? ` · ${precipitation}% precipitation` : ""}` : "Forecast unavailable or stale"}</b></div>
          <div className="weather-metrics"><span><ThermometerSun size={14} /> Attention score</span><b>{scored.length ? `${scored.length} timestamped community score${scored.length === 1 ? "" : "s"}` : "Winter Attention Score feed pending integration."}</b></div>
          <div className="weather-bottom"><span>{weatherFetchedDate ? `Forecast fetched ${weatherFetchedDate.toLocaleString("en-IN")}${weatherFresh ? "" : " (stale)"}` : "Forecast timestamp unavailable"}</span><span>Learn how it works <ArrowUpRight size={13} /></span></div>
        </article>
        <article className="quick-card"><div className="quick-card-icon"><QrCode size={19} /></div><div><b>At the shelter?</b><p>Scan its QR and share a quick condition check.</p><Link to="/scan">Open scanner <ArrowRight size={14} /></Link></div><span className="quick-spark"><Sparkles size={28} /></span></article>
      </div>
    </section>

    <section className="bottom-grid">
      <article className="panel mission-panel"><div className="panel-heading"><div><div className="eyebrow">COMMUNITY-POWERED RESPONSE</div><h3>Ready for a helping hand?</h3><p>Pick up a nearby mission and make a practical difference.</p></div><Link to="/tasks" className="round-arrow"><ArrowUpRight size={18} /></Link></div><div className="mission-preview-row"><span className="mission-avatar"><PawPrint size={18} /></span><div><b>{error ? "Mission feed unavailable" : `${open} open missions available`}</b><small>Browse, claim, and record verified completion.</small></div><Link to="/tasks" className="button button-dark button-small">View missions</Link></div></article>
      <article className="trust-panel"><div className="trust-shield"><ShieldCheck size={21} /></div><div><b>Trust is part of the design.</b><p>Anonymous reports stay pending until a maintainer verifies them. A fresh, trusted signal matters more than volume.</p></div></article>
    </section>
  </div>;
}
