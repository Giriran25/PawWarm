import { useEffect, useState } from "react";
import { CircleHelp, LocateFixed, MapPin, Navigation, SlidersHorizontal } from "lucide-react";
import { MapContainer, Marker, Popup, TileLayer, useMap } from "react-leaflet";
import L from "leaflet";
import { getCommunities, getApiError, isDemoMode } from "../services/api.js";
import PriorityBadge from "../components/PriorityBadge.jsx";
import Notice from "../components/Notice.jsx";
import "leaflet/dist/leaflet.css";

const pin = new L.DivIcon({ className: "paw-map-marker", html: '<span class="map-marker-core"><i></i></span>', iconSize: [30, 38], iconAnchor: [15, 35] });
function FitMarkers({ points }) { const map = useMap(); useEffect(() => { if (points.length) { const valid = points.map((p) => p.position).filter(Boolean); if (valid.length > 1) map.fitBounds(valid, { padding: [40, 40], maxZoom: 13 }); else if (valid.length === 1) map.setView(valid[0], 13); } }, [map, points]); return null; }
export default function MapPage() {
  const [items, setItems] = useState([]); const [selected, setSelected] = useState(null); const [loading, setLoading] = useState(true); const [error, setError] = useState(""); const [showAll, setShowAll] = useState(true);
  useEffect(() => { let alive = true; getCommunities().then((data) => { if (alive) { const positioned = data.filter((c) => c.position); setItems(positioned); setSelected(positioned[0] || null); } }).catch((e) => setError(getApiError(e))).finally(() => setLoading(false)); return () => { alive = false; }; }, []);
  const visible = showAll ? items : items.filter((c) => c.priority === "HIGH");
  const center = items[0]?.position;
  return <div className="page-stack"><section className="page-intro-row"><div><div className="eyebrow">GEOGRAPHIC VIEW</div><h2>Care, <em>on the map.</em></h2><p>Explore community locations and use attention signals to guide the next check-in.</p></div><button className="button button-soft" onClick={() => setShowAll(!showAll)}><SlidersHorizontal size={16} />{showAll ? "High priority only" : "Show all"}</button></section>
    {isDemoMode && <Notice tone="warning">Map locations are fictional preview data, not real animal-community locations.</Notice>}{error && <Notice tone="error">{error}</Notice>}
    <div className="map-layout"><div className="map-frame">
      {loading ? <div className="map-no-data" style={{ minHeight: 420, display: "grid", placeContent: "center", justifyItems: "center", gap: 10 }}>Loading rounded community locations…</div> : error ? <div className="map-no-data" style={{ minHeight: 420, display: "grid", placeContent: "center", justifyItems: "center", gap: 10 }}>Community locations could not be loaded.</div> : items.length === 0 ? <div className="map-no-data" style={{ minHeight: 420, display: "grid", placeContent: "center", justifyItems: "center", gap: 10 }}><CircleHelp size={20} /><b>No mapped communities</b><span>The backend has not returned rounded public coordinates for this city.</span></div> : <>
        <div className="map-top-overlay"><span className="map-label"><span /> COMMUNITY LOCATIONS</span><span className="map-count">{visible.length} visible</span></div>
        <MapContainer center={center} zoom={12} scrollWheelZoom className="leaflet-map"><TileLayer attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" /><FitMarkers points={visible} />{visible.map((community) => <Marker key={community.id} position={community.position} icon={pin} eventHandlers={{ click: () => setSelected(community) }}><Popup><b>{community.name}</b><br />{community.city || community.location}</Popup></Marker>)}</MapContainer><div className="map-legend"><span><i className="legend-high" />High attention</span><span><i className="legend-mid" />Monitor</span><span><i className="legend-low" />Low attention</span></div>
      </>}
    </div>
      <aside className="map-side-panel"><div className="map-side-head"><div><div className="eyebrow">LOCATION INDEX</div><h3>Care points</h3></div><span className="map-side-number">{items.length.toString().padStart(2, "0")}</span></div><div className="map-point-list">{loading ? <div className="skeleton-list"><i /><i /><i /></div> : visible.length ? visible.map((community) => <button className={`map-point ${selected?.id === community.id ? "selected" : ""}`} key={community.id} onClick={() => setSelected(community)}><span className="map-point-icon"><MapPin size={16} /></span><span className="map-point-copy"><b>{community.name}</b><small>{community.city || community.location}</small><PriorityBadge priority={community.priority} /></span></button>) : <div className="map-empty"><CircleHelp size={20} /><b>No mapped communities</b><small>Communities appear here when their public location is available.</small></div>}</div>{selected && <div className="selected-point-card"><div className="eyebrow">SELECTED COMMUNITY</div><h4>{selected.name}</h4><p><MapPin size={13} />{selected.location || selected.city}</p><div className="selected-point-bottom"><PriorityBadge priority={selected.priority} /><span>{selected.animals} animals reported</span></div></div>}<div className="map-privacy"><LocateFixed size={15} /><span>Map uses rounded public coordinates. Exact shelter locations remain restricted.</span></div></aside></div>
  </div>;
}
