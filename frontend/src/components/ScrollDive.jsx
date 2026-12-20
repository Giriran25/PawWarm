import { useEffect, useRef, useState } from "react";
import { ArrowDown, ArrowRight, PawPrint, ShieldCheck } from "lucide-react";
import { Link } from "react-router-dom";
import Lenis from "lenis";

const KEY_B = 0.42;
const LAYERS = [
  { id: "sky", y: [0, 0, -0.08], scale: [1, 1, 1.08], opacity: [1, 0, 0] },
  { id: "distant-settlement", y: [0, -0.04, -0.28], scale: [1, 1, 1.12], opacity: [1, 0, 0] },
  { id: "side-shelters", y: [0, -0.08, -0.38], scale: [1, 1, 1.14], opacity: [1, 0, 0] },
  { id: "snow-path", y: [0, -0.1, -0.48], scale: [1, 1.02, 1.18], opacity: [1, 0, 0] },
  { id: "main-shelter", y: [0, -0.11, -0.58], scale: [1, 1.06, 1.34], opacity: [1, 0, 0] },
  { id: "snow-bands", y: [0, -0.17, -0.66], scale: [1, 1.08, 1.3], opacity: [1, 0, 0] },
  { id: "mid-pines", y: [0, -0.21, -0.82], scale: [1, 1.04, 1.22], opacity: [1, 0, 0] },
  { id: "community-dogs", y: [0, -0.16, -0.46], scale: [1, 1.05, 1.38], opacity: [1, 0, 0] },
  { id: "left-pine", y: [0, -0.23, -0.92], x: [0, -0.04, -0.14], scale: [1, 1.05, 1.3], opacity: [1, 0, 0] },
  { id: "right-pine", y: [0, -0.23, -0.92], x: [0, 0.04, 0.14], scale: [1, 1.05, 1.3], opacity: [1, 0, 0] },
  { id: "warm-interior", y: [0, 0, -0.1], scale: [0.8, 0.86, 1.18], opacity: [0, 0.65, 1] },
  { id: "entrance-arch", y: [1, 0, 0], scale: [1, 1, 1.75] },
  { id: "hanging-lights", y: [0, 0.08, 0.03], scale: [1, 1, 1.12], opacity: [0, 0.85, 1] },
];

const clamp = (value, min, max) => Math.min(max, Math.max(min, value));

function monotoneHermite(keys, progress) {
  const [a, b, c] = keys;
  const spanA = KEY_B;
  const spanB = 1 - KEY_B;
  const slopeA = (b - a) / spanA;
  const slopeB = (c - b) / spanB;
  const middleTangent = slopeA * slopeB > 0
    ? (spanA + spanB) / (spanA / slopeA + spanB / slopeB)
    : 0;
  const firstSegment = progress <= KEY_B;
  const start = firstSegment ? a : b;
  const end = firstSegment ? b : c;
  const startTangent = firstSegment ? 0 : middleTangent;
  const endTangent = firstSegment ? middleTangent : 0;
  const span = firstSegment ? spanA : spanB;
  const t = firstSegment ? progress / spanA : (progress - KEY_B) / spanB;
  const t2 = t * t;
  const t3 = t2 * t;
  return (2 * t3 - 3 * t2 + 1) * start
    + (t3 - 2 * t2 + t) * span * startTangent
    + (-2 * t3 + 3 * t2) * end
    + (t3 - t2) * span * endTangent;
}

function SceneLayer({ id }) {
  return (
    <div className={`dive-layer dive-layer-${id}`} data-dive-layer={id} aria-hidden="true">
      <svg viewBox="0 0 1600 900" preserveAspectRatio="xMidYMid slice">
        {id === "sky" && (
          <>
            <rect width="1600" height="900" fill="#cbdcda" />
            <circle cx="1195" cy="158" r="67" fill="#f3d9a8" />
            <circle cx="1195" cy="158" r="116" fill="#f3d9a8" opacity=".17" />
            <path d="M0 424 190 260l170 139 222-252 206 248 228-213 213 222 170-139 201 156v479H0Z" fill="#9aafa7" />
            <path d="M0 487 225 351l196 127 203-146 206 147 202-122 210 153 197-112 161 107v395H0Z" fill="#bdcec4" />
            <g fill="#f6f7ee" opacity=".85">
              <circle cx="189" cy="144" r="4" /><circle cx="373" cy="222" r="3" /><circle cx="901" cy="112" r="4" />
              <circle cx="1412" cy="253" r="3" /><circle cx="691" cy="182" r="3" /><circle cx="1080" cy="301" r="4" />
            </g>
          </>
        )}
        {id === "distant-settlement" && (
          <g>
            <path d="M0 588q260-77 478-6t422-3 700-34v355H0Z" fill="#dce5dc" />
            <g fill="#6a7c70">
              <path d="m141 519 89-79 91 79v101H141z" /><path d="m117 523 113-105 116 105Z" fill="#f1f0e5" />
              <path d="m1060 516 103-91 104 91v112h-207z" /><path d="m1035 520 128-112 130 112Z" fill="#f4f1e7" />
              <path d="m1290 548 72-67 75 67v84h-147z" /><path d="m1270 551 92-82 94 82Z" fill="#e9ede4" />
            </g>
            <g fill="#f0cd91">
              <rect x="177" y="544" width="27" height="36" rx="4" /><rect x="258" y="548" width="25" height="34" rx="4" />
              <rect x="1101" y="543" width="29" height="37" rx="4" /><rect x="1191" y="545" width="27" height="36" rx="4" />
              <rect x="1324" y="562" width="23" height="30" rx="4" />
            </g>
            <path d="M0 610q210-45 393 8t394-12 813 10v284H0Z" fill="#e9eee5" />
          </g>
        )}
        {id === "side-shelters" && (
          <g>
            <g transform="translate(74 505)">
              <path d="m0 72 97-82 104 82v147H0z" fill="#806c56" />
              <path d="M-17 74 97-23 218 74l-10 15L97 5 9 89Z" fill="#f2f1e8" />
              <path d="M38 129h49v90H38zM125 117h38v38h-38z" fill="#e8c486" />
              <path d="M-3 218h214v14H-3z" fill="#655545" />
            </g>
            <g transform="translate(1310 492)">
              <path d="m0 86 104-90 110 90v153H0z" fill="#89745d" />
              <path d="M-21 88 104-24 237 88l-11 16L104 3 0 103Z" fill="#f5f2e7" />
              <rect x="35" y="137" width="47" height="44" rx="5" fill="#e9ca91" />
              <path d="M105 150h48v89h-48z" fill="#51483e" />
              <path d="M-4 239h218v15H-4z" fill="#6d5b48" />
            </g>
          </g>
        )}
        {id === "snow-path" && (
          <>
            <path d="M0 625q196-40 402 21 272 79 447 18 257-90 751 4v232H0Z" fill="#eef1e8" />
            <path d="M737 518q-23 142-150 382h484q-161-260-181-382Z" fill="#f8f6ec" />
            <path d="M0 778q329-68 620 17t980-9v114H0Z" fill="#fffdf5" />
            <path d="M668 900q73-160 140-285m117 285q-79-175-143-294" fill="none" stroke="#d7e1d8" strokeWidth="8" opacity=".8" />
          </>
        )}
        {id === "main-shelter" && (
          <g>
            <path d="m495 568 300-236 324 236v263H495z" fill="#8d704f" />
            <path d="m453 582 342-274 368 274-24 28-344-254-314 254Z" fill="#f7f3e8" />
            <path d="M534 579h533v252H534z" fill="#b78e61" />
            <path d="M730 690q0-110 100-110t100 110v141H730z" fill="#2d3934" />
            <rect x="572" y="633" width="77" height="70" rx="8" fill="#f0ca83" />
            <rect x="557" y="619" width="107" height="101" rx="8" fill="none" stroke="#7b5d3e" strokeWidth="12" />
            <path d="M514 818h579v31H514z" fill="#725941" />
            <path d="M704 847q128-97 263 0" fill="#d3c09d" />
            <path d="M455 580q335-22 711 0" fill="none" stroke="#fffdf7" strokeWidth="12" />
          </g>
        )}
        {id === "snow-bands" && (
          <>
            <path d="M0 727q205-82 426-10t423-5 751 13v175H0Z" fill="#fbfaf2" />
            <path d="M0 800q220-64 489 8t444-4 667 9v87H0Z" fill="#edf1e9" />
            <path d="M0 854q260-40 478 12t585-6 537 10v30H0Z" fill="#fffef8" />
          </>
        )}
        {id === "mid-pines" && (
          <g fill="#456653">
            <path d="m247 679 73-184 75 184h-45l57 85H233l57-85Z" />
            <path d="m1182 668 69-174 72 174h-44l54 82h-193l55-82Z" />
            <path d="m362 704 54-129 55 129h-34l41 62H354l42-62Z" />
            <path d="m1071 706 55-133 57 133h-36l42 61h-165l42-61Z" />
            <path d="M320 747v88m927-98v105" stroke="#735d45" strokeWidth="18" />
          </g>
        )}
        {id === "community-dogs" && (
          <g>
            <g transform="translate(555 710)">
              <ellipse cx="0" cy="0" rx="73" ry="38" fill="#855f42" />
              <path d="M41-20q28-50 58-19l13 39-31 31-49-9Z" fill="#855f42" />
              <ellipse cx="104" cy="-38" rx="31" ry="30" fill="#a67952" />
              <path d="m91-61-13-36 33 21m22 13 19-30 4 41" fill="#855f42" />
              <path d="M-43 23v48m39-39v39m61-49v49m34-43v43" stroke="#624a37" strokeWidth="17" strokeLinecap="round" />
              <path d="M-65-9q-35-32-53 4" fill="none" stroke="#855f42" strokeWidth="15" strokeLinecap="round" />
              <circle cx="110" cy="-42" r="4" fill="#242a26" />
              <path d="M122-23q13 4 22-4" fill="none" stroke="#342e29" strokeWidth="4" strokeLinecap="round" />
              <path d="M67-16q35 10 69-7" fill="none" stroke="#d4b26d" strokeWidth="8" />
            </g>
            <g transform="translate(1031 752) scale(.8)">
              <ellipse cx="0" cy="0" rx="59" ry="32" fill="#d8c8a9" />
              <path d="M34-14q21-41 47-17l10 34-26 24-37-8Z" fill="#d8c8a9" />
              <ellipse cx="83" cy="-31" rx="26" ry="25" fill="#d8c8a9" />
              <path d="m72-49-10-28 27 17m19 12 16-23 3 32" fill="#a98a65" />
              <path d="M-35 18v41m31-31v31m49-41v41m27-37v37" stroke="#8f7759" strokeWidth="14" strokeLinecap="round" />
              <circle cx="88" cy="-34" r="3.5" fill="#282d29" />
              <path d="M101-19q10 3 17-3" fill="none" stroke="#584c3e" strokeWidth="3" strokeLinecap="round" />
            </g>
            <g transform="translate(827 789) scale(.52)">
              <ellipse cx="0" cy="0" rx="45" ry="28" fill="#f0e2c7" />
              <circle cx="42" cy="-21" r="23" fill="#f0e2c7" />
              <path d="m31-39-8-27 27 16m12 6 16-18 2 31" fill="#bd9b73" />
              <path d="M-26 17v38m31-29v29m41-40v40m28-37v37" stroke="#ad8e6d" strokeWidth="12" strokeLinecap="round" />
              <circle cx="47" cy="-24" r="3" fill="#282d29" />
            </g>
            <path d="M463 798q97-35 188 3m248-2q75-30 144 2" fill="none" stroke="#e4e6dc" strokeWidth="7" />
          </g>
        )}
        {id === "left-pine" && (
          <g fill="#294a3a">
            <path d="m-24 581 133-328 134 328h-82l102 145H-143l101-145Z" />
            <path d="M107 393 215 127l111 266h-66l84 121H89l84-121Z" fill="#355b45" />
            <path d="M36 586v300m177-458v380" fill="none" stroke="#69543d" strokeWidth="26" />
            <path d="M0 519q140-31 284 15" fill="none" stroke="#f7f5eb" strokeWidth="12" />
          </g>
        )}
        {id === "right-pine" && (
          <g fill="#294a3a">
            <path d="m1624 579-135-327-132 327h81l-101 146h407l-101-146Z" />
            <path d="m1486 394-109-267-109 267h66l-84 121h244l-84-121Z" fill="#355b45" />
            <path d="M1568 587v300m-180-464v380" fill="none" stroke="#69543d" strokeWidth="26" />
            <path d="M1319 528q138-34 282 9" fill="none" stroke="#f7f5eb" strokeWidth="12" />
          </g>
        )}
        {id === "warm-interior" && (
          <g>
            <rect width="1600" height="900" fill="#a98257" />
            <path d="M0 0h1600v675H0z" fill="#bd9869" />
            <path d="M0 675h1600v225H0z" fill="#594b39" />
            <path d="M0 695q390-18 800 0t800 0" fill="none" stroke="#88704f" strokeWidth="12" />
            <g transform="translate(635 144)">
              <rect width="330" height="285" rx="14" fill="#594936" />
              <rect x="17" y="17" width="296" height="251" rx="8" fill="#c8d6ca" />
              <path d="M17 190q70-49 140-3t156-2v83H17Z" fill="#f4f2e7" />
              <path d="M165 17v251M17 143h296" fill="none" stroke="#594936" strokeWidth="13" />
            </g>
            <ellipse cx="806" cy="704" rx="203" ry="70" fill="#8f7658" />
            <ellipse cx="806" cy="684" rx="163" ry="49" fill="#d5bb8c" />
            <g transform="translate(795 612)">
              <ellipse cx="0" cy="24" rx="91" ry="43" fill="#855f42" />
              <circle cx="70" cy="-8" r="33" fill="#a67952" />
              <path d="m51-32-14-36 34 22m27 11 19-30 4 41" fill="#855f42" />
              <path d="M-50 47v29m41-23v23m61-34v34" stroke="#624a37" strokeWidth="13" strokeLinecap="round" />
              <circle cx="80" cy="-12" r="4" fill="#242a26" />
            </g>
            <ellipse cx="1176" cy="744" rx="51" ry="14" fill="#382f25" />
            <path d="M1138 728h76l-8 18h-60Z" fill="#c58e50" />
          </g>
        )}
        {id === "entrance-arch" && (
          <>
            <path
              d="M0 0H1600V900H0Z M460 900V520C460 300 600 190 800 190S1140 300 1140 520V900Z"
              fill="#26352e"
              fillRule="evenodd"
            />
            <path d="M0 0h410v900H0zM1190 0h410v900h-410z" fill="#34453b" />
            <path d="M426 900V514c0-246 151-357 374-357s374 111 374 357v386" fill="none" stroke="#d6e0d4" strokeWidth="18" opacity=".82" />
            <path d="M0 765q186-48 406 4v131H0zm1194 2q214-50 406-5v133h-406z" fill="#f3f1e6" />
          </>
        )}
        {id === "hanging-lights" && (
          <g>
            <path d="M255 208q545 180 1090-7" fill="none" stroke="#645c48" strokeWidth="5" />
            {[340, 480, 620, 760, 900, 1040, 1180, 1320].map((x, index) => (
              <g key={x}>
                <path d={`M${x} ${225 + Math.sin(index / 7 * Math.PI) * 47}v25`} stroke="#695b41" strokeWidth="3" />
                <circle cx={x} cy={254 + Math.sin(index / 7 * Math.PI) * 47} r="11" fill="#f3cf86" />
                <circle cx={x} cy={254 + Math.sin(index / 7 * Math.PI) * 47} r="27" fill="#f3cf86" opacity=".15" />
              </g>
            ))}
          </g>
        )}
      </svg>
    </div>
  );
}

export default function ScrollDive() {
  const trackRef = useRef(null);
  const stageRef = useRef(null);
  const [ready, setReady] = useState(false);
  const [reducedMotion, setReducedMotion] = useState(() => window.matchMedia("(prefers-reduced-motion: reduce)").matches);

  useEffect(() => {
    const motionPreference = window.matchMedia("(prefers-reduced-motion: reduce)");
    const updatePreference = (event) => setReducedMotion(event.matches);
    motionPreference.addEventListener("change", updatePreference);
    return () => motionPreference.removeEventListener("change", updatePreference);
  }, []);

  useEffect(() => {
    const track = trackRef.current;
    const stage = stageRef.current;
    if (!track || !stage) return undefined;

    let frameId = 0;
    let lenis = null;
    let lastProgress = -1;
    const clampProgress = (progress) => clamp(progress, 0, 1);

    const render = (progress) => {
      const p = clampProgress(progress);
      stage.style.setProperty("--scene-progress", p.toFixed(5));
      stage.querySelectorAll("[data-dive-layer]").forEach((node) => {
        const layer = LAYERS.find((item) => item.id === node.dataset.diveLayer);
        if (!layer) return;
        const x = layer.x ? monotoneHermite(layer.x, p) : 0;
        const y = monotoneHermite(layer.y, p);
        const scale = monotoneHermite(layer.scale, p);
        const opacity = layer.opacity ? monotoneHermite(layer.opacity, p) : 1;
        node.style.transform = `translate3d(${(x * 100).toFixed(3)}%, ${(y * 100).toFixed(3)}%, 0) scale(${scale.toFixed(4)})`;
        node.style.opacity = opacity.toFixed(3);
      });
      lastProgress = p;
    };

    const readProgress = () => {
      const start = window.scrollY + track.getBoundingClientRect().top;
      const scrollable = track.offsetHeight - window.innerHeight;
      return scrollable > 0 ? (window.scrollY - start) / scrollable : 0;
    };

    const revealFallback = () => {
      setReady(true);
      if (reducedMotion) render(KEY_B);
    };

    const timeoutId = window.setTimeout(revealFallback, 5000);
    const imagePromises = [...stage.querySelectorAll("img")].map((image) => (
      image.decode ? image.decode().catch(() => undefined) : Promise.resolve()
    ));
    Promise.all(imagePromises).then(() => {
      window.requestAnimationFrame(() => setReady(true));
    });

    if (reducedMotion) {
      render(KEY_B);
      window.clearTimeout(timeoutId);
      return () => window.clearTimeout(timeoutId);
    }

    lenis = new Lenis({ autoRaf: false, lerp: 0.085, wheelMultiplier: 0.9, smoothWheel: true });

    const loop = (time) => {
      lenis.raf(time);
      const progress = clampProgress(readProgress());
      if (Math.abs(progress - lastProgress) > 0.00001) render(progress);
      frameId = window.requestAnimationFrame(loop);
    };

    const resize = () => {
      lastProgress = -1;
      render(readProgress());
    };
    window.addEventListener("resize", resize, { passive: true });
    render(readProgress());
    frameId = window.requestAnimationFrame(loop);

    return () => {
      window.clearTimeout(timeoutId);
      window.cancelAnimationFrame(frameId);
      window.removeEventListener("resize", resize);
      lenis?.destroy();
    };
  }, [reducedMotion]);

  return (
    <section
      className={`winter-dive${ready ? " is-ready" : ""}${reducedMotion ? " is-reduced-motion" : ""}`}
      ref={trackRef}
      aria-label="PAWWARM winter shelter story"
    >
      <div className="winter-dive-stage" ref={stageRef}>
        <div className="winter-dive-frame" aria-hidden="true">
          {LAYERS.map(({ id }) => <SceneLayer key={id} id={id} />)}
        </div>
        <div className="winter-dive-heading">
          <span className="winter-dive-eyebrow"><span /> THE CARE NETWORK</span>
          <h1>Warmth starts<br /><em>close to home.</em></h1>
          <p>One shared view. One practical next step.</p>
        </div>
        <Link to="/overview" className="winter-dive-mark" aria-label="PAWWARM overview">
          <span><PawPrint size={17} /></span> PAWWARM
        </Link>
        <nav className="winter-dive-nav" aria-label="Workspace navigation">
          <Link to="/overview" className="winter-dive-logo"><PawPrint size={19} /><span>PAWWARM</span></Link>
          <Link to="/communities">Communities</Link>
          <Link to="/tasks">Missions</Link>
          <Link to="/scan">Check in</Link>
        </nav>
        <a className="winter-dive-skip" href="#priority-board">Skip to care workspace <ArrowRight size={14} /></a>
        <div className="winter-dive-scroll-cue"><ArrowDown size={14} /><span>SCROLL TO STEP INSIDE</span></div>
        <div className="winter-dive-footnote"><ShieldCheck size={12} /> Illustrated fallback · licensed photo layers pending</div>
      </div>
    </section>
  );
}
