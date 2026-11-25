import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
} from "react";
import type { ReactNode } from "react";
import { api, ApiError, dataMode } from "./api";
import type { RequestOptions, User } from "./api";

const storageKey = "seatfreak.accessToken";
type Session = {
  token: string | null;
  user: User | null;
  checking: boolean;
  notice: string;
};
type Auth = Session & {
  canRetry: boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: () => void;
  recheck: () => void;
  request: <T>(path: string, options?: RequestOptions) => Promise<T>;
};
const AuthContext = createContext<Auth | null>(null);
export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session>({
    token: null,
    user: null,
    checking: dataMode === "api",
    notice: "",
  });
  const tokenRef = useRef<string | null>(null);
  const generation = useRef(0);
  const [retry, setRetry] = useState(0);
  const persist = (token: string | null) => {
    try {
      if (token) sessionStorage.setItem(storageKey, token);
      else sessionStorage.removeItem(storageKey);
      return "";
    } catch {
      return "Browser storage is unavailable. Refreshing this page will sign you out.";
    }
  };
  const clearSession = useCallback((reason = "") => {
    generation.current++;
    tokenRef.current = null;
    const storageNotice = persist(null);
    const notice = reason || storageNotice;
    setSession({ token: null, user: null, checking: false, notice });
  }, []);
  const logout = useCallback(() => clearSession(), [clearSession]);
  useEffect(() => {
    if (dataMode !== "api") return;
    const controller = new AbortController();
    const current = ++generation.current;
    let token: string | null = null;
    try {
      token = sessionStorage.getItem(storageKey);
    } catch {
      /* Memory-only login remains available. */
    }
    tokenRef.current = token;
    setSession({
      token: null,
      user: null,
      checking: Boolean(token),
      notice: "",
    });
    if (!token) return;
    api<User>("/auth/me", { token, signal: controller.signal })
      .then((user) => {
        if (generation.current === current && !controller.signal.aborted)
          setSession({ token, user, checking: false, notice: "" });
      })
      .catch((error) => {
        if (generation.current !== current || controller.signal.aborted) return;
        if (error instanceof ApiError && error.status === 401) {
          clearSession("Your session expired. Sign in again to continue.");
          return;
        }
        setSession({
          token: null,
          user: null,
          checking: false,
          notice:
            "Couldn’t restore your account. Retry the connection or sign in again.",
        });
      });
    return () => controller.abort();
  }, [clearSession, retry]);
  useEffect(() => {
    if (!session.token) return;
    try {
      const expiry = JSON.parse(
        atob(session.token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/")),
      ).exp;
      if (typeof expiry !== "number") return;
      let timer: ReturnType<typeof setTimeout>;
      const checkExpiry = () => {
        const remaining = expiry * 1000 - Date.now();
        if (remaining <= 0)
          clearSession("Your session expired. Sign in again to continue.");
        else timer = setTimeout(checkExpiry, Math.min(remaining, 2147483647));
      };
      checkExpiry();
      return () => clearTimeout(timer);
    } catch {
      /* /auth/me and protected 401 responses remain authoritative. */
    }
  }, [session.token, clearSession]);
  async function login(email: string, password: string) {
    const current = ++generation.current;
    tokenRef.current = null;
    persist(null);
    setSession({ token: null, user: null, checking: true, notice: "" });
    try {
      const result = await api<{ access_token: string }>("/auth/login", {
        method: "POST",
        body: { email, password },
      });
      const user = await api<User>("/auth/me", { token: result.access_token });
      if (generation.current !== current) return;
      tokenRef.current = result.access_token;
      const notice = persist(result.access_token);
      setSession({ token: result.access_token, user, checking: false, notice });
    } catch (error) {
      if (generation.current === current)
        setSession({ token: null, user: null, checking: false, notice: "" });
      throw error;
    }
  }
  async function request<T>(
    path: string,
    options: RequestOptions = {},
  ): Promise<T> {
    const token = tokenRef.current,
      current = generation.current;
    if (!token || !session.user)
      throw new ApiError("Please sign in to continue.", 401);
    try {
      const result = await api<T>(path, { ...options, token });
      if (generation.current !== current)
        throw new ApiError("Your account changed. Please try again.");
      return result;
    } catch (error) {
      if (
        generation.current === current &&
        error instanceof ApiError &&
        error.status === 401
      )
        clearSession("Your session expired. Sign in again to continue.");
      throw error;
    }
  }
  return (
    <AuthContext.Provider
      value={{
        ...session,
        canRetry: !session.user && Boolean(tokenRef.current),
        login,
        logout,
        request,
        recheck: () => setRetry((v) => v + 1),
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}
export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth requires AuthProvider");
  return context;
}
