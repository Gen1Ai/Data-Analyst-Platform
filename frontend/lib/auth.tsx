"use client";
import * as React from "react";
import { api, getToken, setToken, ApiError } from "./api";

type AuthState = {
  user: { id: number; email: string } | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
};

const Ctx = React.createContext<AuthState>(null as unknown as AuthState);
export const useAuth = () => React.useContext(Ctx);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = React.useState<{ id: number; email: string } | null>(null);
  const [loading, setLoading] = React.useState(true);

  React.useEffect(() => {
    if (!getToken()) { setLoading(false); return; }
    api.me()
      .then((u) => setUser(u))
      .catch(() => setToken(null))
      .finally(() => setLoading(false));
  }, []);

  const login = async (email: string, password: string) => {
    const r = await api.login(email, password);
    setToken(r.access_token);
    setUser({ id: r.user_id, email: r.email });
  };
  const register = async (email: string, password: string) => {
    await api.register(email, password);
    return login(email, password);
  };
  const logout = async () => {
    try { await api.logout(); } catch { /* */ }
    setToken(null); setUser(null);
  };

  return <Ctx.Provider value={{ user, loading, login, register, logout }}>{children}</Ctx.Provider>;
}
