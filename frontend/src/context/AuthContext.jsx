import { createContext, useContext, useEffect, useMemo, useState } from "react";
import { enterDemo, getCurrentUser, logout, readSession, refreshSession } from "../services/auth.js";

const AuthContext = createContext(null);
export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => {
    const live = getCurrentUser();
    if (live) return live;
    try { return JSON.parse(localStorage.getItem("pawwarm.demo.user") || "null"); } catch { return null; }
  });
  const [authReady, setAuthReady] = useState(false);
  useEffect(() => {
    let active = true;
    const sync = async () => {
      const session = readSession();
      if (session?.idToken && session.expiresAt && session.expiresAt < Date.now() + 90_000) {
        try {
          if (!await refreshSession()) await logout();
        } catch {
          await logout();
        }
      }
      if (!active) return;
      const live = getCurrentUser();
      if (live) setUser(live);
      else { try { setUser(JSON.parse(localStorage.getItem("pawwarm.demo.user") || "null")); } catch { setUser(null); } }
      setAuthReady(true);
    };
    const onAuthChange = () => { void sync(); };
    void sync();
    window.addEventListener("pawwarm:auth", onAuthChange);
    window.addEventListener("storage", onAuthChange);
    return () => {
      active = false;
      window.removeEventListener("pawwarm:auth", onAuthChange);
      window.removeEventListener("storage", onAuthChange);
    };
  }, []);
  const value = useMemo(() => ({
    user,
    authReady,
    isDemo: Boolean(user?.id === "demo-maintainer"),
    signOut: logout,
    demoSignIn: enterDemo,
  }), [user, authReady]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
export function useAuth() { return useContext(AuthContext); }
