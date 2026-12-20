import { useState } from "react";
import { ArrowLeft, ArrowRight, CheckCircle2, KeyRound, ShieldCheck } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { confirmForgotPassword, forgotPassword, isAuthConfigured } from "../services/auth.js";
import CommunityAnimals from "../components/CommunityAnimals.jsx";
import Notice from "../components/Notice.jsx";

export default function ForgotPassword() {
  const [step, setStep] = useState("email");
  const [email, setEmail] = useState("");
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const navigate = useNavigate();

  async function requestCode(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await forgotPassword(email);
      setStep("reset");
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  async function resetPassword(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await confirmForgotPassword(email, code, password);
      navigate("/login", { replace: true, state: { passwordReset: true } });
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="auth-page recovery-page">
      <div className="auth-visual">
        <Link to="/" className="public-brand"><span className="brand-symbol"><KeyRound size={20} /></span><b>PAWWARM</b></Link>
        <div className="auth-visual-copy">
          <div className="eyebrow eyebrow-light"><span className="eyebrow-dot" /> SECURE ACCOUNT RECOVERY</div>
          <h1>Care has a way<br /><em>back in.</em></h1>
          <p>Use the verification code sent to your account email to choose a new password.</p>
          <div className="auth-visual-metric"><span className="auth-metric-icon"><ShieldCheck size={19} /></span><div><b>Your account stays yours</b><small>Password recovery is handled by Cognito.</small></div></div>
        </div>
        <CommunityAnimals className="auth-community-art recovery-art" />
        <div className="auth-bottom"><ShieldCheck size={14} /> No password is sent or stored by PAWWARM</div>
      </div>
      <main className="auth-content">
        <div className="auth-card">
          <Link to="/login" className="back-link"><ArrowLeft size={14} /> Back to sign in</Link>
          <div className="eyebrow">{step === "email" ? "RESET YOUR PASSWORD" : "VERIFY YOUR EMAIL"}</div>
          <h2>{step === "email" ? "Get back to care." : "Choose a new password."}</h2>
          <p className="auth-lead">{step === "email" ? "We will ask Cognito to send a verification code to your account email." : `Enter the code sent to ${email}, then set a new password.`}</p>
          {error && <Notice tone="error">{error}</Notice>}
          {step === "email" ? (
            <form onSubmit={requestCode} className="auth-form">
              <label className="field">Email address<input type="email" autoComplete="email" required value={email} onChange={(event) => setEmail(event.target.value)} placeholder="you@example.com" /></label>
              <button className="button button-dark button-full" disabled={busy || !isAuthConfigured}>{busy ? "Requesting code…" : "Send verification code"}<ArrowRight size={16} /></button>
            </form>
          ) : (
            <form onSubmit={resetPassword} className="auth-form">
              <label className="field">Verification code<input inputMode="numeric" autoComplete="one-time-code" required value={code} onChange={(event) => setCode(event.target.value)} placeholder="Code from your email" /></label>
              <label className="field">New password<input type="password" autoComplete="new-password" minLength={8} required value={password} onChange={(event) => setPassword(event.target.value)} placeholder="At least 8 characters" /></label>
              <button className="button button-dark button-full" disabled={busy}>{busy ? "Updating password…" : "Reset password"}<CheckCircle2 size={16} /></button>
            </form>
          )}
          {!isAuthConfigured && <Notice tone="warning">Cognito is not configured. Add the User Pool region and public app client ID to enable account recovery.</Notice>}
          <p className="auth-switch">Remembered your password? <Link to="/login">Sign in</Link></p>
        </div>
      </main>
    </div>
  );
}
