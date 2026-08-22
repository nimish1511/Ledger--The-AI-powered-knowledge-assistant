"use client";

import { createContext, useContext, useEffect, useState, ReactNode } from "react";
import { useRouter } from "next/navigation";
import { api, User, getRefreshToken, setAccessToken } from "./api-client";

interface AuthContextValue {
  user: User | null;
  isLoading: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string, fullName?: string) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const router = useRouter();

  useEffect(() => {
    // On mount, if a refresh token exists, try to establish a session by
    // hitting /auth/me — the api-client transparently exchanges the refresh
    // token for a new access token on the first 401.
    async function restoreSession() {
      if (!getRefreshToken()) {
        setIsLoading(false);
        return;
      }
      try {
        setAccessToken(null); // force the 401 -> refresh path
        const me = await api.auth.me();
        setUser(me);
      } catch {
        setUser(null);
      } finally {
        setIsLoading(false);
      }
    }
    restoreSession();
  }, []);

  async function login(email: string, password: string) {
    await api.auth.login(email, password);
    const me = await api.auth.me();
    setUser(me);
    router.push("/chat");
  }

  async function register(email: string, password: string, fullName?: string) {
    await api.auth.register(email, password, fullName);
    await login(email, password);
  }

  async function logout() {
    await api.auth.logout();
    setUser(null);
    router.push("/login");
  }

  return (
    <AuthContext.Provider value={{ user, isLoading, login, register, logout }}>{children}</AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within an AuthProvider");
  return ctx;
}
