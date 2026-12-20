import { useState } from "react";
import { ArrowLeft, ArrowRight, CheckCircle2, PawPrint, ShieldCheck } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { confirmSignup, isAuthConfigured, resendSignupCode, signup } from "../services/auth.js";
import CommunityAnimals from "../components/CommunityAnimals.jsx";
import Notice from "../components/Notice.jsx";

export default function Signup() {
  const [step, setStep] = useState("form");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [roleIntent, setRoleIntent] = useState("volunteer");
  const [busy, setBusy] = useState(false);
  const [resending, setResending] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const navigate = useNavigate();

  async function create(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await signup({ name, email, password });
      setStep("confirm");
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  async function confirm(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await confirmSignup(email, code);
      navigate("/login", { state: { signupComplete: true } });
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  async function resendCode() {
    setResending(true);
    setError("");
    setNotice("");
    try {
      await resendSignupCode(email);
      setNotice("A new verification code was sent to your email.");
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setResending(false);
    }
  }

  return (
    <div className="auth-page signup-page">
      <div className="auth-visual">
        <Link to="/" className="public-brand"><span className="brand-symbol"><PawPrint size={21} /></span><b>PAWWARM</b></Link>
        <div className="auth-visual-copy">
          <div className="eyebrow eyebrow-light">JOIN THE CARE NETWORK</div>
          <h1>Good care<br /><em>travels</em><br />together.</h1>
          <p>Make it easier for the people around you to notice a need, coordinate a response and keep the trusted picture fresh.</p>
          <div className="auth-visual-metric"><span className="auth-metric-icon"><CheckCircle2 size={19} /></span><div><b>One small step can help</b><small>Join a community-led winter care network.</small></div></div>
        </div>
        <div className="auth-local-media">
          <CommunityAnimals className="auth-community-art" />
          <span className="auth-media-caption">ILLUSTRATED COMMUNITY SCENE</span>
        </div>
        <div className="auth-bottom"><ShieldCheck size={14} /> Account permissions are managed securely</div>
      </div>
      <main className="auth-content">
        <div className="auth-card">
          <Link to="/login" className="back-link"><ArrowLeft size={14} /> Back to sign in</Link>
          <div className="eyebrow">{step === "form" ? "CREATE YOUR ACCOUNT" : "VERIFY YOUR EMAIL"}</div>
          <h2>{step === "form" ? "Join the network." : "Check your inbox."}</h2>
          <p className="auth-lead">
            {step === "form"
              ? "Set up your account to take part in community care."
              : `We sent a verification code to ${email}. Your selected interest is ${roleIntent}; it does not grant access.`}
          </p>
          {error && <Notice tone="error">{error}</Notice>}
          {notice && <Notice tone="success">{notice}</Notice>}
          {step === "form" ? (
            <form onSubmit={create} className="auth-form">
              <label className="field">Your name<input required maxLength="80" value={name} onChange={(event) => setName(event.target.value)} autoComplete="name" placeholder="Full name" /></label>
              <label className="field">Email address<input type="email" required value={email} onChange={(event) => setEmail(event.target.value)} autoComplete="email" placeholder="you@example.com" /></label>
              <label className="field">Password<input type="password" required minLength="8" value={password} onChange={(event) => setPassword(event.target.value)} autoComplete="new-password" placeholder="At least 8 characters" /></label>
              <fieldset className="role-intent-group">
                <legend className="role-intent-label">How would you like to help?</legend>
                <div className="role-intent-options">
                  <label className="role-intent-option"><input type="radio" name="role-intent" value="maintainer" checked={roleIntent === "maintainer"} onChange={(event) => setRoleIntent(event.target.value)} />Maintain a community</label>
                  <label className="role-intent-option"><input type="radio" name="role-intent" value="volunteer" checked={roleIntent === "volunteer"} onChange={(event) => setRoleIntent(event.target.value)} />Volunteer nearby</label>
                </div>
                <small className="role-intent-help">This is an onboarding preference only. Cognito and the backend control every permission.</small>
              </fieldset>
              <button className="button button-dark button-full" disabled={busy || !isAuthConfigured}>{busy ? "Creating account…" : "Create account"}<ArrowRight size={16} /></button>
            </form>
          ) : (
            <form onSubmit={confirm} className="auth-form">
              <label className="field">Email verification code<input inputMode="numeric" autoComplete="one-time-code" required value={code} onChange={(event) => setCode(event.target.value)} placeholder="Enter the code from email" /></label>
              <button className="button button-dark button-full" disabled={busy}>{busy ? "Verifying…" : "Verify email"}<CheckCircle2 size={16} /></button>
              <button type="button" className="auth-resend-link" disabled={resending || busy} onClick={resendCode}>{resending ? "Sending new code…" : "Resend verification code"}</button>
            </form>
          )}
          {!isAuthConfigured && <Notice tone="warning">Cognito is not configured. The signup flow becomes active after setting the User Pool region and app client ID.</Notice>}
          <p className="auth-switch">Already have an account? <Link to="/login">Sign in</Link></p>
          <div className="auth-footnote"><ShieldCheck size={14} /> Choosing a role in the UI never grants permissions. The backend controls access.</div>
        </div>
      </main>
    </div>
  );
}
