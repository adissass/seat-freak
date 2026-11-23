// Account state for API mode, following the #20 contract: Bearer token in sessionStorage
// (seatfreak.accessToken), verified with /auth/me, cleared on logout, expiry or any protected 401.
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import type { ReactNode } from "react";
import { ApiError, apiRequest, type RequestOptions } from "@/lib/api";
import { isApiMode } from "@/lib/config";

export const TOKEN_KEY = "seatfreak.accessToken";

export type Account = {
  id: number;
  email: string;
  display_name: string;
  home_city: string | null;
  is_admin: boolean;
  created_at: string;
};

export type Registration = { email: string; password: string; display_name: string; home_city?: string };

type AuthStatus = "checking" | "signed-out" | "signed-in" | "unverified";

type AuthState = {
  status: AuthStatus;
  account: Account | null;
  notice: string | null;
  persistent: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (details: Registration) => Promise<void>;
  logout: () => void;
  retry: () => void;
  clearNotice: () => void;
  /** Re-reads /auth/me through the protected request path. */
  refresh: () => Promise<void>;
  /** Authenticated request. A 401 signs the user out and asks them to sign in again. */
  request: <T>(path: string, options?: Omit<RequestOptions, "token">) => Promise<T>;
};

const AuthContext = createContext<AuthState | null>(null);

const storage = {
  available() {
    try {
      return Boolean(window.sessionStorage);
    } catch {
      return false;
    }
  },
  read() {
    try {
      return window.sessionStorage.getItem(TOKEN_KEY);
    } catch {
      return null;
    }
  },
  write(token: string | null) {
    try {
      if (token) window.sessionStorage.setItem(TOKEN_KEY, token);
      else window.sessionStorage.removeItem(TOKEN_KEY);
      return true;
    } catch {
      return false;
    }
  },
};

/** Reads `exp` as a scheduling hint only; the server stays authoritative. */
export function tokenExpiry(token: string) {
  try {
    const payload = token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
    const { exp } = JSON.parse(atob(payload.padEnd(Math.ceil(payload.length / 4) * 4, "=")));
    return typeof exp === "number" ? exp * 1000 : null;
  } catch {
    return null;
  }
}

const EXPIRED = "Your session expired. Sign in again to continue.";
const MAX_TIMER = 2 ** 31 - 1;

export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<AuthStatus>(() => (isApiMode && storage.read() ? "checking" : "signed-out"));
  const [account, setAccount] = useState<Account | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [persistent, setPersistent] = useState(storage.available);
  const token = useRef<string | null>(isApiMode ? storage.read() : null);
  const generation = useRef(0);
  const [verifyAttempt, setVerifyAttempt] = useState(0);

  const signOut = useCallback((message: string | null) => {
    generation.current += 1;
    token.current = null;
    storage.write(null);
    setAccount(null);
    setStatus("signed-out");
    setNotice(message);
  }, []);

  const verify = useCallback(
    async (candidate: string) => {
      const mine = ++generation.current;
      try {
        const me = await apiRequest<Account>("/auth/me", { token: candidate });
        if (mine !== generation.current) return;
        token.current = candidate;
        setAccount(me);
        setStatus("signed-in");
      } catch (error) {
        if (mine !== generation.current) return;
        if (error instanceof ApiError && error.status === 401) signOut(EXPIRED);
        else setStatus("unverified");
      }
    },
    [signOut],
  );

  useEffect(() => {
    const saved = token.current;
    if (!isApiMode || !saved) return;
    setStatus("checking");
    verify(saved);
  }, [verify, verifyAttempt]);

  useEffect(() => {
    if (status !== "signed-in" || !token.current) return;
    const expiry = tokenExpiry(token.current);
    if (expiry === null) return;
    const timer = window.setTimeout(() => signOut(EXPIRED), Math.min(Math.max(expiry - Date.now(), 0), MAX_TIMER));
    return () => window.clearTimeout(timer);
  }, [status, signOut]);

  const login = useCallback(
    async (email: string, password: string) => {
      const mine = ++generation.current;
      const { access_token } = await apiRequest<{ access_token: string }>("/auth/login", {
        method: "POST",
        body: { email, password },
      });
      if (mine !== generation.current) return;
      const me = await apiRequest<Account>("/auth/me", { token: access_token });
      if (mine !== generation.current) return;
      token.current = access_token;
      setPersistent(storage.write(access_token));
      setAccount(me);
      setNotice(null);
      setStatus("signed-in");
    },
    [],
  );

  const register = useCallback(
    async (details: Registration) => {
      await apiRequest<Account>("/auth/register", { method: "POST", body: details });
      await login(details.email, details.password);
    },
    [login],
  );

  const request = useCallback(
    async <T,>(path: string, options: Omit<RequestOptions, "token"> = {}) => {
      const mine = generation.current;
      try {
        return await apiRequest<T>(path, { ...options, token: token.current });
      } catch (error) {
        if (error instanceof ApiError && error.status === 401 && mine === generation.current) signOut(EXPIRED);
        throw error;
      }
    },
    [signOut],
  );

  const refresh = useCallback(async () => {
    const mine = generation.current;
    const me = await request<Account>("/auth/me");
    if (mine === generation.current) setAccount(me);
  }, [request]);

  const value = useMemo<AuthState>(
    () => ({
      status,
      account,
      notice,
      persistent,
      login,
      register,
      logout: () => signOut(null),
      retry: () => setVerifyAttempt((n) => n + 1),
      clearNotice: () => setNotice(null),
      request,
      refresh,
    }),
    [status, account, notice, persistent, login, register, signOut, request, refresh],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const state = useContext(AuthContext);
  if (!state) throw new Error("useAuth must be used inside AuthProvider");
  return state;
}

const AUTH_PAGES = ["/login", "/register"];

/** Only same-app paths are allowed as return targets; anything else falls back to the home page. */
export function safeNext(value: string | null | undefined) {
  if (!value || !value.startsWith("/") || value.startsWith("//") || value.includes("\\")) return "/";
  try {
    const url = new URL(value, window.location.origin);
    if (url.origin !== window.location.origin || AUTH_PAGES.includes(url.pathname)) return "/";
    return `${url.pathname}${url.search}${url.hash}`;
  } catch {
    return "/";
  }
}

export function signInPath(next: string) {
  return `/login?next=${encodeURIComponent(safeNext(next))}`;
}
