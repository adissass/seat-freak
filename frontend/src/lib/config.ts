export type AppConfig =
  | { mode: "demo" }
  | { mode: "api"; apiBaseUrl: string }
  | { mode: "invalid"; problem: string };

type Env = { VITE_DATA_MODE?: string; VITE_API_BASE_URL?: string };

export function readConfig(env: Env, origin = window.location.origin): AppConfig {
  const mode = env.VITE_DATA_MODE?.trim() || "demo";
  if (mode === "demo") return { mode };
  if (mode !== "api") return { mode: "invalid", problem: `VITE_DATA_MODE must be "demo" or "api", not "${mode}".` };
  const base = env.VITE_API_BASE_URL?.trim();
  if (!base) return { mode: "invalid", problem: "API mode needs VITE_API_BASE_URL, for example http://127.0.0.1:8000/api." };
  let url: URL;
  try {
    url = new URL(base, origin);
  } catch {
    return { mode: "invalid", problem: "VITE_API_BASE_URL is not a valid URL." };
  }
  if (url.protocol !== "http:" && url.protocol !== "https:")
    return { mode: "invalid", problem: "VITE_API_BASE_URL must use http or https." };
  const path = url.pathname.replace(/\/+$/, "");
  return { mode: "api", apiBaseUrl: `${url.origin}${path.endsWith("/api") ? path : `${path}/api`}` };
}

export const config = readConfig(import.meta.env as Env);
export const isApiMode = config.mode === "api";
