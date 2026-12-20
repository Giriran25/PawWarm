import { useEffect } from "react";
import {
  ArrowDown,
  ArrowRight,
  ArrowUpRight,
  HeartHandshake,
  MapPin,
  PawPrint,
  ShieldCheck,
  Snowflake,
  Thermometer,
} from "lucide-react";
import { Link } from "react-router-dom";
import CommunityAnimals from "../components/CommunityAnimals.jsx";

const STEPS = [
  {
    number: "01",
    icon: PawPrint,
    title: "Make the shelter visible",
    copy: "Community maintainers add a shelter and keep its location and details current.",
  },
  {
    number: "02",
    icon: Thermometer,
    title: "Share what has changed",
    copy: "A quick QR check-in can record cold, bedding, shelter condition, or a fresh need.",
  },
  {
    number: "03",
    icon: HeartHandshake,
    title: "Coordinate a real visit",
    copy: "Verified observations help volunteers choose practical, nearby care tasks.",
  },
];

function useRevealSections() {
  useEffect(() => {
    const items = document.querySelectorAll("[data-reveal]");
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduced || !("IntersectionObserver" in window)) {
      items.forEach((item) => item.classList.add("is-visible"));
      return undefined;
    }

    const observer = new IntersectionObserver(
      (entries) => entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.add("is-visible");
          observer.unobserve(entry.target);
        }
      }),
      { threshold: 0.12 },
    );
    items.forEach((item) => observer.observe(item));
    return () => observer.disconnect();
  }, []);
}

function UnpublishedMetric({ label }) {
  return (
    <div className="landing-metric">
      <span className="landing-metric-value">Not published</span>
      <span className="landing-metric-label">{label}</span>
    </div>
  );
}

export default function Landing() {
  useRevealSections();

  return (
    <div className="landing-page">
      <header className="landing-header">
        <Link to="/" className="landing-brand" aria-label="PAWWARM home">
          <span className="landing-brand-mark"><PawPrint size={21} /></span>
          <span>PAWWARM<small>WINTER CARE NETWORK</small></span>
        </Link>
        <nav className="landing-nav" aria-label="Main navigation">
          <a href="#how-it-works">How it works</a>
          <a href="#care-network">Care network</a>
          <a href="#trust">Trust & privacy</a>
        </nav>
        <div className="landing-header-actions">
          <Link to="/login" className="landing-signin">Sign in</Link>
          <Link to="/signup" className="landing-header-cta">Join the network <ArrowRight size={15} /></Link>
        </div>
      </header>

      <main>
        <section className="landing-hero">
          <div className="landing-hero-copy">
            <div className="landing-eyebrow"><span /> COMMUNITY-LED WINTER CARE</div>
            <h1>Cold nights.<br /><em>Neighborly care.</em></h1>
            <p className="landing-hero-lead">
              A clearer way for local people to notice a shelter need, share trusted updates, and show up for community animals.
            </p>
            <div className="landing-hero-actions">
              <Link to="/signup" className="landing-primary-cta">Be part of the network <ArrowRight size={17} /></Link>
              <a href="#how-it-works" className="landing-text-cta">See how it works <ArrowDown size={15} /></a>
            </div>
            <div className="landing-hero-trust"><ShieldCheck size={16} /><span>Human-verified signals. Community-owned care.</span></div>
          </div>
          <div className="landing-hero-art">
            <CommunityAnimals />
            <div className="landing-art-note"><span className="landing-art-note-icon"><Snowflake size={17} /></span><span><b>Care, coordinated</b><small>One useful next step at a time</small></span></div>
            <span className="landing-art-caption">Illustrated preview · local vector artwork</span>
          </div>
          <a className="landing-scroll-cue" href="#care-network" aria-label="Scroll to the care network section"><span /> SCROLL TO EXPLORE</a>
        </section>

        <section className="landing-network section-shell" id="care-network" data-reveal>
          <div className="landing-section-heading">
            <div className="landing-eyebrow"><span /> A NETWORK BUILT ON LOCAL SIGNALS</div>
            <h2>Make the next caring<br /><em>step easier to see.</em></h2>
            <p>PAWWARM brings shelter details, fresh observations, and volunteer actions into one practical winter-care loop.</p>
          </div>
          <div className="landing-metrics" aria-label="Public network statistics">
            <UnpublishedMetric label="Communities monitored" />
            <UnpublishedMetric label="Verified care actions" />
            <UnpublishedMetric label="Active volunteers" />
          </div>
          <p className="landing-data-note"><ShieldCheck size={15} /> Public aggregate totals are not available from the current API. We do not invent or estimate live numbers.</p>
        </section>

        <section className="landing-how section-shell" id="how-it-works" data-reveal>
          <div className="landing-section-heading landing-section-heading-row">
            <div><div className="landing-eyebrow"><span /> FROM OBSERVATION TO CARE</div><h2>Small signals.<br /><em>Useful follow-through.</em></h2></div>
            <p>Keep the process simple enough to use outside, in the cold, and clear enough to trust later.</p>
          </div>
          <div className="landing-steps">
            {STEPS.map(({ number, icon: Icon, title, copy }) => (
              <article className="landing-step" key={number}>
                <div className="landing-step-top"><span>{number}</span><Icon size={20} strokeWidth={1.7} /></div>
                <h3>{title}</h3>
                <p>{copy}</p>
                <span className="landing-step-line" />
              </article>
            ))}
          </div>
          <div className="landing-qr-callout">
            <span><MapPin size={20} /></span>
            <div><b>Already at a shelter?</b><p>Use its QR code to submit a public check-in. You do not need an account to report what you see.</p></div>
            <a href="#how-it-works" className="landing-inline-link">See how check-ins work <ArrowUpRight size={15} /></a>
          </div>
        </section>

        <section className="landing-roles section-shell" data-reveal>
          <div className="landing-roles-art"><CommunityAnimals className="landing-roles-illustration" /><span className="landing-roles-label">CARE LOOKS DIFFERENT IN EVERY COMMUNITY</span></div>
          <div className="landing-roles-copy">
            <div className="landing-eyebrow"><span /> PEOPLE MAKE THE NETWORK</div>
            <h2>Rooted nearby.<br /><em>Stronger together.</em></h2>
            <p>Maintainers know the shelters and set the trusted picture. Volunteers turn a clear need into a visit, a repair, or a warmer place to rest.</p>
            <div className="landing-role-list"><span><ShieldCheck size={16} /> Maintainers keep community details current</span><span><HeartHandshake size={16} /> Volunteers take on practical missions</span></div>
            <Link to="/signup" className="landing-primary-cta">Find your place in the network <ArrowRight size={17} /></Link>
            <small className="landing-role-note">Role choice is an onboarding preference only; access is controlled by Cognito and the backend.</small>
          </div>
        </section>

        <section className="landing-score section-shell" data-reveal>
          <div className="landing-score-copy">
            <div className="landing-eyebrow"><span /> CLEARER CONTEXT, NOT A BLACK BOX</div>
            <h2>See why a shelter<br /><em>may need attention.</em></h2>
            <p>Winter Attention Scores are intended to explain contributing signals such as weather, shelter condition, bedding, report freshness, and vulnerability.</p>
            <p className="landing-score-unavailable"><Snowflake size={17} /> Live scoring is not available in the public API yet.</p>
          </div>
          <div className="landing-signal-card">
            <div className="landing-signal-head"><span className="landing-signal-icon"><Thermometer size={19} /></span><span><b>Winter readiness</b><small>Explainable signal inputs</small></span><span className="landing-signal-state">AWAITING LIVE FEED</span></div>
            <div className="landing-signal-row"><span>Weather conditions</span><i /></div>
            <div className="landing-signal-row"><span>Shelter condition</span><i /></div>
            <div className="landing-signal-row"><span>Observation freshness</span><i /></div>
            <div className="landing-signal-foot"><ShieldCheck size={14} /> No priority or score is fabricated when the feed is unavailable.</div>
          </div>
        </section>

        <section className="landing-trust section-shell" id="trust" data-reveal>
          <div className="landing-trust-mark"><ShieldCheck size={25} /></div>
          <div><div className="landing-eyebrow">TRUST BEFORE URGENCY</div><h2>Private details stay private.</h2><p>Public check-ins remain pending until a maintainer reviews them. Public pages never need to expose private maintainer details or exact shelter coordinates.</p></div>
          <Link to="/signup" className="landing-trust-link">Join PAWWARM <ArrowRight size={16} /></Link>
        </section>
      </main>

      <footer className="landing-footer">
        <Link to="/" className="landing-brand"><span className="landing-brand-mark"><PawPrint size={19} /></span><span>PAWWARM<small>WINTER CARE NETWORK</small></span></Link>
        <span>Cold night. Right shelter. Right help.</span>
        <div><Link to="/login">Sign in</Link><Link to="/signup">Create an account</Link></div>
      </footer>
    </div>
  );
}
