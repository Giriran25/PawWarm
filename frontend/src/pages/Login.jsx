import { useState } from "react";
import { ArrowRight, Eye, EyeOff, HeartHandshake, ShieldCheck, Snowflake } from "lucide-react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { isAuthConfigured, login } from "../services/auth.js";
import { isDemoMode } from "../services/api.js";
import { useAuth } from "../context/AuthContext.jsx";
import CommunityAnimals from "../components/CommunityAnimals.jsx";
import Notice from "../components/Notice.jsx";

export default function Login() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const { demoSignIn } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const destination = location.state?.from?.pathname || "/overview";

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const result = await login(email, password);
      if (result?.challenge) {
        throw new Error(`Cognito requires an additional step: ${result.challenge}. Ask the administrator to complete account setup.`);
      }
      navigate(destination, { replace: true });
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  function demo() {
    demoSignIn?.();
    navigate("/overview", { replace: true });
  }

  return (
    <div className="auth-page">
      <div className="auth-visual">
        <Link to="/" className="public-brand"><span className="brand-symbol"><HeartHandshake size={21} /></span><b>PAWWARM</b></Link>
        <div className="auth-visual-copy">
          <div className="eyebrow eyebrow-light"><span className="eyebrow-dot" /> CARE STARTS HERE</div>
          <h1>One network.<br /><em>Many warmer</em><br />nights.</h1>
          <p>Bring community feeders, maintainers and volunteers together around the shelters that need attention tonight.</p>
          <div className="auth-visual-metric"><span className="auth-metric-icon"><Snowflake size={19} /></span><div><b>Built for the coldest nights</b><small>Clear signals. Trusted care. Human action.</small></div></div>
        </div>
        <div className="auth-local-media">
          <CommunityAnimals className="auth-community-art" />
          <span className="auth-media-caption">ILLUSTRATED COMMUNITY SCENE</span>
        </div>
        <div className="auth-bottom"><ShieldCheck size={14} /> Privacy-first by design</div>
      </div>
      <main className="auth-content">
        <div className="auth-card">
          <div className="eyebrow">WELCOME BACK</div>
          <h2>Good to see you.</h2>
          <p className="auth-lead">Sign in to your PAWWARM workspace and pick up where care needs you.</p>
          {location.state?.signupComplete && <div className="auth-state-notice"><Notice tone="success">Your email is verified. You can now sign in.</Notice></div>}
          {location.state?.passwordReset && <div className="auth-state-notice"><Notice tone="success">Your password was updated. Sign in with the new password.</Notice></div>}
          {error && <Notice tone="error">{error}</Notice>}
          <form onSubmit={submit} className="auth-form">
            <label className="field">Email address<input type="email" autoComplete="email" required value={email} onChange={(event) => setEmail(event.target.value)} placeholder="you@example.com" /></label>
            <label className="field">Password<span className="password-input"><input type={showPassword ? "text" : "password"} autoComplete="current-password" required minLength="8" value={password} onChange={(event) => setPassword(event.target.value)} placeholder="Enter your password" /><button type="button" onClick={() => setShowPassword(!showPassword)} aria-label={showPassword ? "Hide password" : "Show password"}>{showPassword ? <EyeOff size={16} /> : <Eye size={16} />}</button></span></label>
            <Link to="/forgot-password" className="auth-forgot-link">Forgot password?</Link>
            <button className="button button-dark button-full" disabled={busy || !isAuthConfigured}>{busy ? "Signing in…" : "Sign in to workspace"}<ArrowRight size={16} /></button>
          </form>
          {!isAuthConfigured && <Notice tone="warning">Cognito is not configured yet. Add the User Pool region and public app client ID to <code>.env.local</code>.</Notice>}
          {isDemoMode && <><div className="auth-divider"><span />OR<span /></div><button className="button button-demo button-full" onClick={demo}>Explore interactive preview <ArrowRight size={15} /></button></>}
          <p className="auth-switch">New to the network? <Link to="/signup">Create an account</Link></p>
          <div className="auth-footnote"><ShieldCheck size={14} /> Your role and permissions are determined by Cognito and the backend, never by this form.</div>
        </div>
      </main>
    </div>
  );
}
