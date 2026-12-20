import { useEffect, useState } from "react";
import { Html5QrcodeScanner } from "html5-qrcode";
import { Camera, CameraOff, Clipboard, ExternalLink, QrCode, ScanLine, ShieldCheck } from "lucide-react";
import { useNavigate } from "react-router-dom";
import Notice from "../components/Notice.jsx";

export default function QRScanner() {
  const [manual, setManual] = useState(""); const [cameraError, setCameraError] = useState(""); const [cameraReady, setCameraReady] = useState(false); const navigate = useNavigate();
  useEffect(() => {
    const scanner = new Html5QrcodeScanner("pawwarm-qr-reader", { fps: 10, qrbox: { width: 230, height: 230 }, rememberLastUsedCamera: true, aspectRatio: 1 }, false);
    scanner.render((decoded) => {
      try { const url = new URL(decoded); const match = url.pathname.match(/\/report\/([^/]+)/); if (match) navigate(`/report/${encodeURIComponent(match[1])}`); else setCameraError("This QR code is not a PAWWARM shelter link."); }
      catch { setCameraError("The QR code does not contain a valid PAWWARM link."); }
    }, (message) => { if (message && !String(message).includes("NotFoundException")) setCameraError(String(message)); });
    setCameraReady(true);
    return () => { scanner.clear().catch(() => {}); };
  }, [navigate]);
  function openManual(event) { event.preventDefault(); const token = manual.trim().replace(/^.*\/report\//, "").replace(/\/$/, ""); if (!token || token.includes(" ")) { setCameraError("Enter a valid shelter QR token or report link."); return; } navigate(`/report/${encodeURIComponent(token)}`); }
  return <div className="page-stack"><section className="page-intro-row"><div><div className="eyebrow">PUBLIC SHELTER CHECK-IN</div><h2>Scan. Notice. <em>Help.</em></h2><p>Scan the QR code fixed to a shelter to share a fresh, useful observation.</p></div><span className="scan-badge"><QrCode size={17} /> QR CHECK-IN</span></section>
    {cameraError && <Notice tone="warning">{cameraError}</Notice>}
    <div className="scanner-layout"><section className="scanner-card"><div className="scanner-heading"><span><ScanLine size={18} /></span><div><b>Point your camera at the shelter QR</b><small>Hold steady · Keep the full code in frame</small></div><span className="scanner-live"><i /> READY</span></div><div className="scanner-stage"><div id="pawwarm-qr-reader" className="qr-reader" /><div className="scanner-corners" aria-hidden="true"><i /><i /><i /><i /></div></div><div className="scanner-foot"><Camera size={15} /><span>{cameraReady ? "Camera access is requested by your browser." : "Preparing camera scanner…"}</span></div></section>
      <aside className="scanner-side"><div className="scanner-side-icon"><CameraOff size={20} /></div><div className="eyebrow">CAMERA NOT AVAILABLE?</div><h3>Use the shelter link.</h3><p>Enter the token from the printed QR URL and continue to the check-in form.</p><form onSubmit={openManual} className="manual-token-form"><label className="field">QR token or report URL<input value={manual} onChange={(e) => setManual(e.target.value)} placeholder="Paste shelter token or link" /></label><button className="button button-dark button-full">Open check-in <ExternalLink size={15} /></button></form><div className="scanner-privacy"><ShieldCheck size={15} /><span>Anonymous check-ins are marked pending until reviewed by a maintainer.</span></div></aside></div>
  </div>;
}
