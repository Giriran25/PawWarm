const REGION = import.meta.env.VITE_COGNITO_REGION?.trim();
const USER_POOL_ID = import.meta.env.VITE_COGNITO_USER_POOL_ID?.trim();
const CLIENT_ID = (
  import.meta.env.VITE_COGNITO_CLIENT_ID
  || import.meta.env.VITE_COGNITO_USER_POOL_CLIENT_ID
)?.trim();
const STORAGE_KEY = "pawwarm.auth.v1";

export const isAuthConfigured = Boolean(REGION && USER_POOL_ID && CLIENT_ID);
const endpoint = () => `https://cognito-idp.${REGION}.amazonaws.com/`;

function decodeTokenPayload(token) {
  try {
    const encoded = token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
    const padded = encoded.padEnd(Math.ceil(encoded.length / 4) * 4, "=");
    const binary = atob(padded);
    const bytes = Uint8Array.from(binary, (character) => character.charCodeAt(0));
    return JSON.parse(new TextDecoder().decode(bytes));
  } catch {
    return null;
  }
}

function isValidIdTokenPayload(payload) {
  if (
    !payload
    || payload.token_use !== "id"
    || payload.aud !== CLIENT_ID
    || typeof payload.sub !== "string"
    || !Number.isFinite(payload.exp)
    || payload.exp * 1000 <= Date.now()
  ) return false;
  if (USER_POOL_ID) {
    return payload.iss === `https://cognito-idp.${REGION}.amazonaws.com/${USER_POOL_ID}`;
  }
  return true;
}

function saveSession(result, profile = {}) {
  const claims = decodeTokenPayload(result.IdToken || "");
  if (!result.AccessToken || !isValidIdTokenPayload(claims)) {
    throw new Error("Cognito returned an invalid or expired ID token. Sign in again.");
  }
  const tokenExpiry = claims.exp * 1000;
  const session = {
    idToken: result.IdToken,
    accessToken: result.AccessToken,
    refreshToken: result.RefreshToken || readSession()?.refreshToken,
    expiresAt: Math.min(Date.now() + Number(result.ExpiresIn || 3600) * 1000, tokenExpiry),
    profile,
  };
  sessionStorage.setItem(STORAGE_KEY, JSON.stringify(session));
  window.dispatchEvent(new Event("pawwarm:auth"));
  return session;
}

export function readSession() {
  const current = sessionStorage.getItem(STORAGE_KEY);
  if (current) {
    try { return JSON.parse(current); }
    catch { sessionStorage.removeItem(STORAGE_KEY); return null; }
  }
  const legacy = localStorage.getItem(STORAGE_KEY);
  if (!legacy) return null;
  try {
    const session = JSON.parse(legacy);
    sessionStorage.setItem(STORAGE_KEY, JSON.stringify(session));
    localStorage.removeItem(STORAGE_KEY);
    return session;
  } catch {
    localStorage.removeItem(STORAGE_KEY);
    return null;
  }
}

export function getIdToken() {
  const session = readSession();
  return session?.idToken || null;
}

export function getCurrentUser() {
  const session = readSession();
  if (!session?.idToken) return null;
  const payload = decodeTokenPayload(session.idToken);
  if (!isValidIdTokenPayload(payload)) return null;
  return {
    id: payload.sub,
    email: payload.email,
    name: payload.name || payload.email?.split("@")[0] || "PAWWARM member",
    roles: payload["cognito:groups"] || [],
  };
}

async function cognito(target, payload, includeClientId = true) {
  const response = await fetch(endpoint(), {
    method: "POST",
    headers: { "Content-Type": "application/x-amz-json-1.1", "X-Amz-Target": `AWSCognitoIdentityProviderService.${target}` },
    body: JSON.stringify(includeClientId ? { ClientId: CLIENT_ID, ...payload } : payload),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.message || data.Message || "Cognito request failed. Check your details and try again.");
  return data;
}

export async function login(email, password) {
  if (!isAuthConfigured) throw new Error("Cognito is not configured. Use preview mode or add the Cognito environment variables.");
  const data = await cognito("InitiateAuth", { AuthFlow: "USER_PASSWORD_AUTH", AuthParameters: { USERNAME: email, PASSWORD: password } });
  if (data.ChallengeName) return { challenge: data.ChallengeName, session: data.Session, challengeParameters: data.ChallengeParameters };
  if (!data.AuthenticationResult?.IdToken) throw new Error("Cognito did not return an ID token.");
  return saveSession(data.AuthenticationResult, { email });
}

export async function signup({ name, email, password }) {
  if (!isAuthConfigured) throw new Error("Cognito is not configured. Add the Cognito region and User Pool Client ID first.");
  return cognito("SignUp", { Username: email, Password: password, UserAttributes: [{ Name: "email", Value: email }, { Name: "name", Value: name }] });
}

export async function confirmSignup(email, code) {
  if (!isAuthConfigured) throw new Error("Cognito is not configured.");
  return cognito("ConfirmSignUp", { Username: email, ConfirmationCode: code });
}

export async function resendSignupCode(email) {
  if (!isAuthConfigured) throw new Error("Cognito is not configured.");
  return cognito("ResendConfirmationCode", { Username: email });
}

export async function forgotPassword(email) {
  if (!isAuthConfigured) throw new Error("Cognito is not configured.");
  return cognito("ForgotPassword", { Username: email });
}

export async function confirmForgotPassword(email, code, newPassword) {
  if (!isAuthConfigured) throw new Error("Cognito is not configured.");
  return cognito("ConfirmForgotPassword", {
    Username: email,
    ConfirmationCode: code,
    Password: newPassword,
  });
}

export async function refreshSession() {
  const current = readSession();
  if (!current?.refreshToken || !isAuthConfigured) return null;
  const data = await cognito("InitiateAuth", { AuthFlow: "REFRESH_TOKEN_AUTH", AuthParameters: { REFRESH_TOKEN: current.refreshToken } });
  if (!data.AuthenticationResult?.IdToken) return null;
  return saveSession({ ...data.AuthenticationResult, RefreshToken: current.refreshToken }, current.profile || {});
}

export async function logout() {
  const session = readSession();
  sessionStorage.removeItem(STORAGE_KEY);
  localStorage.removeItem(STORAGE_KEY);
  localStorage.removeItem("pawwarm.demo.user");
  window.dispatchEvent(new Event("pawwarm:auth"));
  if (session?.accessToken && isAuthConfigured) {
    try { await cognito("GlobalSignOut", { AccessToken: session.accessToken }, false); }
    catch { console.warn("Cognito global sign-out failed; the local session was cleared."); }
  }
}

export function enterDemo() {
  const user = { id: "demo-maintainer", email: "preview@pawwarm.local", name: "Demo Maintainer", roles: ["maintainer", "volunteer"] };
  localStorage.setItem("pawwarm.demo.user", JSON.stringify(user));
  window.dispatchEvent(new Event("pawwarm:auth"));
  return user;
}
