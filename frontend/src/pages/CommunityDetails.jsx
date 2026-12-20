import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, Building2, MapPin } from "lucide-react";
import EmptyState from "../components/EmptyState.jsx";
import Notice from "../components/Notice.jsx";
import { getApiError, getCommunityDetails, getCommunityShelters } from "../services/api.js";

export default function CommunityDetails() {
  const { communityId } = useParams();
  const [community, setCommunity] = useState(null);
  const [shelters, setShelters] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    Promise.all([
      getCommunityDetails(communityId),
      getCommunityShelters(communityId),
    ])
      .then(([details, items]) => {
        if (!active) return;
        setCommunity(details);
        setShelters(items);
      })
      .catch((requestError) => {
        if (active) setError(getApiError(requestError));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, [communityId]);

  return (
    <div className="page-stack">
      <section className="page-intro-row">
        <div>
          <div className="eyebrow">MAINTAINER WORKSPACE</div>
          <h2>{community?.name || "Community shelters"}</h2>
          {community && <p><MapPin size={14} /> {community.city}</p>}
        </div>
        <Link className="button button-soft" to="/communities"><ArrowLeft size={15} /> Communities</Link>
      </section>
      {error && <Notice tone="error">{error}</Notice>}
      {loading ? <p>Loading community shelters…</p> : error ? null : shelters.length === 0 ? (
        <EmptyState
          title="No shelters listed"
          description="Shelters registered to this community will appear here."
        />
      ) : (
        <section className="community-grid" aria-label="Community shelters">
          {shelters.map((shelter) => (
            <article className="community-card" key={shelter.shelterId}>
              <span className="community-emblem"><Building2 size={18} /></span>
              <h3>{String(shelter.type || "Shelter").replaceAll("_", " ")}</h3>
              <p>{shelter.notes || "No maintainer notes."}</p>
              <div className="community-facts">
                <div><b>{shelter.shelterCondition || "Not verified"}</b><small>shelter condition</small></div>
                <div><b>{shelter.beddingCondition || "Not verified"}</b><small>bedding</small></div>
              </div>
              <small>{shelter.lastVerifiedAt ? `Last verified ${new Date(shelter.lastVerifiedAt).toLocaleString()}` : "No verified inspection yet"}</small>
            </article>
          ))}
        </section>
      )}
    </div>
  );
}
