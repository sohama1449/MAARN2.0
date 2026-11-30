import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { Navigate, useLocation } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { api, loadSession } from "../lib/api";
import type { Role, User } from "../lib/types";
import { FullPageSpinner } from "../components/ui";

interface AuthState {
  user: User | null;
  loading: boolean;
  setUser: (u: User | null) => void;
  refreshUser: () => Promise<void>;
  logout: () => Promise<void>;
}

const AuthCtx = createContext<AuthState>({
  user: null,
  loading: true,
  setUser: () => {},
  refreshUser: async () => {},
  logout: async () => {},
});

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const qc = useQueryClient();

  const refreshUser = useCallback(async () => {
    setUser(await loadSession());
  }, []);

  useEffect(() => {
    loadSession()
      .then(setUser)
      .finally(() => setLoading(false));
    const onExpired = () => {
      setUser(null);
      qc.clear();
    };
    window.addEventListener("agrimind:session-expired", onExpired);
    return () => window.removeEventListener("agrimind:session-expired", onExpired);
  }, [qc]);

  const logout = useCallback(async () => {
    try {
      await api.post("/auth/logout");
    } finally {
      setUser(null);
      qc.clear();
    }
  }, [qc]);

  return <AuthCtx.Provider value={{ user, loading, setUser, refreshUser, logout }}>{children}</AuthCtx.Provider>;
}

export const useAuth = () => useContext(AuthCtx);

export function homeFor(role: Role): string {
  return role === "farmer" ? "/farmer" : role === "buyer" ? "/buyer" : "/admin";
}

/** Client-side guard for UX only; every API endpoint enforces roles on the server. */
export function RequireRole({ role, children }: { role: Role; children: ReactNode }) {
  const { user, loading } = useAuth();
  const loc = useLocation();
  if (loading) return <FullPageSpinner />;
  if (!user) return <Navigate to="/login" state={{ from: loc.pathname }} replace />;
  if (user.role !== role) return <Navigate to={homeFor(user.role)} replace />;
  return <>{children}</>;
}

export function RequireAuth({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  const loc = useLocation();
  if (loading) return <FullPageSpinner />;
  if (!user) return <Navigate to="/login" state={{ from: loc.pathname }} replace />;
  return <>{children}</>;
}
