import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { api, setAuthLostHandler, tokens } from "./api";
import type { User } from "@/types";

interface AuthCtx {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<User>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<void>;
  can: (perm: string) => boolean;
  hasRole: (...roles: string[]) => boolean;
}

const Ctx = createContext<AuthCtx | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const qc = useQueryClient();

  const refreshUser = useCallback(async () => {
    if (!tokens.access) { setUser(null); return; }
    try { setUser(await api.get<User>("/auth/me")); } catch { setUser(null); }
  }, []);

  useEffect(() => {
    setAuthLostHandler(() => { setUser(null); qc.clear(); });
    refreshUser().finally(() => setLoading(false));
  }, [refreshUser, qc]);

  const login = useCallback(async (email: string, password: string) => {
    const r = await api.post<{ access_token: string; refresh_token: string; user: User }>("/auth/login", { email, password });
    tokens.set(r.access_token, r.refresh_token);
    setUser(r.user);
    return r.user;
  }, []);

  const logout = useCallback(async () => {
    const rt = tokens.refresh;
    try { if (rt) await api.post("/auth/logout", { refresh_token: rt }); } catch { /* already invalid */ }
    tokens.clear();
    setUser(null);
    qc.clear();
  }, [qc]);

  const value = useMemo<AuthCtx>(() => ({
    user, loading, login, logout, refreshUser,
    can: (p) => !!user?.permissions?.includes(p),
    hasRole: (...roles) => !!user && roles.some((r) => user.roles.includes(r)),
  }), [user, loading, login, logout, refreshUser]);

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useAuth() {
  const c = useContext(Ctx);
  if (!c) throw new Error("useAuth outside AuthProvider");
  return c;
}
