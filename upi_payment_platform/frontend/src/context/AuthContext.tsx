import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, readCookie, registerSessionInvalidatedCallback, setAccessToken } from "../api/client";
import { TokenResponse, User } from "../types";

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<User>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<void>;
  setAuthenticatedSession: (tokenResp: TokenResponse) => void;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  const clearSession = useCallback(() => {
    setAccessToken(null);
    setUser(null);
  }, []);

  useEffect(() => {
    registerSessionInvalidatedCallback(clearSession);
  }, [clearSession]);

  useEffect(() => {
    let active = true;
    async function restoreSession() {
      // Only attempt silent refresh when a CSRF cookie from an existing session is present.
      const csrf = readCookie("upi_csrf_token");
      if (!csrf) {
        if (active) setLoading(false);
        return;
      }
      try {
        const res = await api.post<TokenResponse>("/auth/refresh");
        if (active) {
          setAccessToken(res.data.access_token);
          setUser(res.data.user);
        }
      } catch {
        if (active) {
          setAccessToken(null);
          setUser(null);
        }
      } finally {
        if (active) setLoading(false);
      }
    }
    restoreSession();
    return () => {
      active = false;
    };
  }, []);

  const setAuthenticatedSession = useCallback((tokenResp: TokenResponse) => {
    setAccessToken(tokenResp.access_token);
    setUser(tokenResp.user);
  }, []);

  const login = useCallback(async (email: string, password: string): Promise<User> => {
    const res = await api.post<TokenResponse>("/auth/login", { email, password });
    setAccessToken(res.data.access_token);
    setUser(res.data.user);
    return res.data.user;
  }, []);

  const logout = useCallback(async () => {
    try {
      await api.post("/auth/logout");
    } finally {
      clearSession();
    }
  }, [clearSession]);

  const refreshUser = useCallback(async () => {
    const res = await api.get<User>("/users/me");
    setUser(res.data);
  }, []);

  return (
    <AuthContext.Provider value={{ user, loading, login, logout, refreshUser, setAuthenticatedSession }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
