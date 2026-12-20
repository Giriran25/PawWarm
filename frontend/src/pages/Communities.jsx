import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowUpRight, Building2, MapPin, Plus, QrCode, Search, X, Users, ThermometerSun } from "lucide-react";
import { QRCodeSVG } from "qrcode.react";
import { createCommunity, createShelter, getCommunityQrCodes, getCommunities, getApiError, isApiConfigured, isDemoMode, revokeQrToken } from "../services/api.js";
import Notice from "../components/Notice.jsx";
import PriorityBadge from "../components/PriorityBadge.jsx";
import EmptyState from "../components/EmptyState.jsx";

function CommunityCard({ community }) {
  const [qrOpen, setQrOpen] = useState(false);
  const [qrCodes, setQrCodes] = useState(community.qrToken ? [{
    qrToken: community.qrToken,
    shelterId: community.shelterId || "preview-shelter",
    active: true,
  }] : []);
  const [qrLoading, setQrLoading] = useState(false);
  const [showShelterForm, setShowShelterForm] = useState(false);
  const [hasShelter, setHasShelter] = useState(community.shelter);
  const [busy, setBusy] = useState(false);
  const [revoking, setRevoking] = useState("");
  const [qrRevoked, setQrRevoked] = useState(false);
  const [error, setError] = useState("");

  async function toggleQrManager() {
    if (qrOpen) {
      setQrOpen(false);
      return;
    }
    setQrOpen(true);
    setQrLoading(true);
    setError("");
    try {
      setQrCodes(await getCommunityQrCodes(community.id));
    } catch (e) {
      setError(getApiError(e));
    } finally {
      setQrLoading(false);
    }
  }

  async function submitShelter(event) {
    event.preventDefault(); setBusy(true); setError("");
    const form = new FormData(event.currentTarget);
    try {
      const result = await createShelter(community.id, {
        type: form.get("type"),
        notes: String(form.get("notes") || "").trim(),
      });
      setQrCodes((current) => [{
        qrToken: result.qrToken,
        shelterId: result.shelter?.shelterId || "preview-shelter",
        active: true,
        createdAt: result.shelter?.createdAt || null,
      }, ...current]);
      setHasShelter(true);
      setQrRevoked(false);
      setQrOpen(true);
      setShowShelterForm(false);
    }
    catch (e) { setError(getApiError(e)); }
    finally { setBusy(false); }
  }

  async function revoke(qr) {
    if (!window.confirm("Revoke this shelter QR code? Public scans will stop working.")) return;
    setRevoking(qr.qrToken); setError("");
    try {
      await revokeQrToken(community.id, qr.qrToken);
      setQrCodes((current) => current.filter((item) => item.qrToken !== qr.qrToken));
      setQrRevoked(true);
    }
    catch (e) { setError(getApiError(e)); }
    finally { setRevoking(""); }
  }
  return (
    <article className="community-card">
      <div className="community-card-top">
        <span className="community-emblem"><PawPrintIcon /></span>
        <PriorityBadge priority={community.priority} pendingLabel="Score pending" />
      </div>
      <h3>{community.name}</h3>
      <p className="community-location"><MapPin size={14} />{community.location || community.city}</p>
      <div className="community-facts">
        <div><Users size={14} /><b>{community.animals}</b><small>animals</small></div>
        <div><Building2 size={14} /><b>{hasShelter == null ? "Unknown" : hasShelter ? "Listed" : "None"}</b><small>shelter</small></div>
        <div><ThermometerSun size={14} /><b>{community.score == null ? "—" : community.score}</b><small>attention</small></div>
      </div>
      <div className="community-card-footer">
        <span className="freshness-dot" />
        {community.score == null ? "Waiting for verified signals" : "Score available"}
        <Link to={`/communities/${encodeURIComponent(community.id)}`} className="qr-link">Shelters</Link>
        <button type="button" onClick={toggleQrManager} className="qr-link" disabled={qrLoading}>
          <QrCode size={15} />{qrOpen ? "Hide QR codes" : "Manage QR codes"}
        </button>
        <button type="button" onClick={() => setShowShelterForm(!showShelterForm)} className="qr-link">
          <Plus size={15} />Add shelter
        </button>
      </div>
      {qrRevoked && <Notice tone="success">Shelter QR code revoked.</Notice>}
      {error && <Notice tone="error">{error}</Notice>}
      {showShelterForm && (
        <form className="form-grid shelter-form" onSubmit={submitShelter}>
          <label className="field field-wide">Shelter type
            <select name="type" defaultValue="outdoor_shelter">
              <option value="outdoor_shelter">Outdoor shelter</option>
              <option value="covered_shelter">Covered shelter</option>
              <option value="community_shelter">Community shelter</option>
            </select>
          </label>
          <label className="field field-wide">Notes
            <textarea name="notes" maxLength="500" rows="2" placeholder="Optional shelter details" />
          </label>
          <div className="field-wide modal-actions">
            <button type="button" className="button button-soft" onClick={() => setShowShelterForm(false)}>Cancel</button>
            <button className="button button-dark" disabled={busy}>{busy ? "Creating…" : "Create shelter QR"}</button>
          </div>
        </form>
      )}
      {qrOpen && (
        <div className="qr-display">
          {qrLoading ? <small>Loading active shelter QR codes…</small> : qrCodes.length === 0 ? (
            <small>No active QR codes. Create a shelter to generate one.</small>
          ) : qrCodes.map((qr) => (
            <div className="qr-record" key={qr.qrToken}>
              <QRCodeSVG
                value={`${window.location.origin}/report/${encodeURIComponent(qr.qrToken)}`}
                size={144}
                includeMargin
              />
              <small>Shelter {qr.shelterId}</small>
              <button
                type="button"
                className="button button-soft"
                onClick={() => revoke(qr)}
                disabled={Boolean(revoking)}
              >
                {revoking === qr.qrToken ? "Revoking…" : "Revoke QR code"}
              </button>
            </div>
          ))}
        </div>
      )}
    </article>
  );
}
function PawPrintIcon() { return <span className="paw-glyph">✦</span>; }
export default function Communities() {
  const [items, setItems] = useState([]); const [loading, setLoading] = useState(true); const [error, setError] = useState(""); const [search, setSearch] = useState(""); const [showForm, setShowForm] = useState(false); const [saving, setSaving] = useState(false); const [success, setSuccess] = useState("");
  async function load() { setError(""); try { setItems(await getCommunities()); } catch (e) { setError(getApiError(e)); } finally { setLoading(false); } }
  useEffect(() => { load(); }, []);
  const filtered = useMemo(() => items.filter((item) => `${item.name} ${item.city} ${item.location}`.toLowerCase().includes(search.toLowerCase())), [items, search]);
  async function submit(event) {
    event.preventDefault(); setSaving(true); setError(""); setSuccess(""); const formElement = event.currentTarget; const f = new FormData(formElement);
    const payload = { name: String(f.get("name")).trim(), city: String(f.get("city")).trim(), species: [f.get("species")], estimatedCount: Number(f.get("estimatedCount")), latitude: Number(f.get("latitude")), longitude: Number(f.get("longitude")) };
    try { await createCommunity(payload); setSuccess("Community registered. Add a shelter to create its public QR check-in."); setShowForm(false); formElement.reset(); await load(); }
    catch (e) { setError(getApiError(e)); } finally { setSaving(false); }
  }
  return <div className="page-stack">
    <section className="page-intro-row"><div><div className="eyebrow">THE CARE NETWORK</div><h2>Communities, <em>connected.</em></h2><p>Keep an eye on local animal communities and the conditions around their shelters.</p></div><button className="button button-dark" onClick={() => setShowForm(true)}><Plus size={16} /> Register community</button></section>
    {isDemoMode && <Notice tone="warning">These communities are fictional preview records. Changes stay in this browser and are not sent to PAWWARM's backend.</Notice>}
    {success && <Notice tone="success">{success}</Notice>}{error && <Notice tone="error">{error}</Notice>}
    <div className="list-toolbar"><div className="list-count"><b>{items.length}</b><span>communities in view</span></div><label className="search-field"><Search size={16} /><input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search communities or city…" /></label></div>
    {!loading && !error && filtered.length === 0 ? <EmptyState title="No community found" description="Try another search, or register the first community in this care network." /> : <div className="community-grid">{(loading ? [1, 2, 3] : filtered).map((community, i) => loading ? <div className="community-skeleton" key={i} /> : <CommunityCard key={community.id} community={community} />)}</div>}
    {showForm && <div className="modal-backdrop" onMouseDown={(e) => e.target === e.currentTarget && setShowForm(false)}><div className="modal-card"><div className="modal-heading"><div><div className="eyebrow">ADD TO THE NETWORK</div><h3>Register a community</h3><p>Start with location and a basic animal estimate. Exact coordinates are sent only to the protected API.</p></div><button className="icon-button" onClick={() => setShowForm(false)} aria-label="Close"><X size={18} /></button></div><form onSubmit={submit} className="form-grid"><label className="field field-wide">Community name<input name="name" required maxLength="100" placeholder="e.g. Riverside feeder group" /></label><label className="field">City / area<input name="city" required maxLength="80" placeholder="City, neighbourhood" /></label><label className="field">Species<select name="species" required defaultValue="dog"><option value="dog">Dogs</option><option value="cat">Cats</option><option value="other">Other</option></select></label><label className="field">Estimated animals<input name="estimatedCount" type="number" min="0" max="50" required defaultValue="1" /></label><div className="field-hint field-wide">Use a map pin or GPS reading for the community location. Coordinates are not shown in public listings.</div><label className="field">Latitude<input name="latitude" type="number" step="any" min="6" max="38" required placeholder="12.9716" /></label><label className="field">Longitude<input name="longitude" type="number" step="any" min="68" max="98" required placeholder="77.5946" /></label><div className="field-wide modal-actions"><button type="button" className="button button-soft" onClick={() => setShowForm(false)}>Cancel</button><button className="button button-dark" disabled={saving}>{saving ? "Registering…" : "Register community"}<ArrowUpRight size={15} /></button></div></form><div className="modal-footnote">{isApiConfigured ? "Protected by Cognito · Maintainer ownership is assigned by the backend." : isDemoMode ? "Explicit preview mode · Changes are stored locally in this browser." : "Configure API and Cognito credentials to register communities."}</div></div></div>}
  </div>;
}
