// Shared request layer for API mode. Auth, movies and watchlist requests go through apiRequest too.
import { config } from "@/lib/config";

export type ApiErrorKind = "network" | "http" | "parse" | "disabled";

export class ApiError extends Error {
  constructor(
    readonly kind: ApiErrorKind,
    readonly status: number | null,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export type QueryValue = string | number | boolean | null | undefined;

export type RequestOptions = {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  query?: Record<string, QueryValue>;
  body?: unknown;
  token?: string | null;
  headers?: Record<string, string>;
  signal?: AbortSignal;
};

const STATUS_MESSAGES: Record<number, string> = {
  401: "Please sign in to continue.",
  403: "You don’t have permission to do that.",
  404: "We couldn’t find that.",
  409: "That changed since you last looked. Refresh and try again.",
  422: "Some of those details aren’t valid.",
  429: "Too many requests. Wait a moment and try again.",
};

export function apiUrl(path: string, query: Record<string, QueryValue> = {}) {
  if (config.mode !== "api") throw new ApiError("disabled", null, "The app is in demo mode and doesn’t call the API.");
  const url = new URL(`${config.apiBaseUrl}${path}`);
  for (const [key, value] of Object.entries(query))
    if (value !== undefined && value !== null && value !== "") url.searchParams.set(key, String(value));
  return url;
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const url = apiUrl(path, options.query);
  const headers = new Headers(options.headers);
  headers.set("Accept", "application/json");
  if (options.body !== undefined) headers.set("Content-Type", "application/json");
  if (options.token) headers.set("Authorization", `Bearer ${options.token}`);
  let response: Response;
  try {
    response = await fetch(url, {
      method: options.method ?? "GET",
      headers,
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
      signal: options.signal,
    });
  } catch (error) {
    if (options.signal?.aborted) throw error;
    throw new ApiError("network", null, "Couldn’t reach the Seat Freak API. Check that it’s running and try again.");
  }
  if (response.status === 204) return undefined as T;
  const text = await response.text();
  let data: unknown;
  try {
    data = text ? JSON.parse(text) : undefined;
  } catch {
    if (response.ok) throw new ApiError("parse", response.status, "The API sent a response we couldn’t read.");
  }
  if (!response.ok) throw new ApiError("http", response.status, errorMessage(response.status, data));
  return data as T;
}

function errorMessage(status: number, data: unknown) {
  if (status >= 500) return "The API had a problem. Try again in a moment.";
  const detail = (data as { detail?: unknown } | undefined)?.detail;
  if (typeof detail === "string" && detail) return detail;
  if (Array.isArray(detail)) {
    const messages = [...new Set(detail.map((d) => (d as { msg?: unknown })?.msg).filter((m) => typeof m === "string"))];
    if (messages.length) return `${STATUS_MESSAGES[422]} ${messages.join(". ")}.`;
  }
  return STATUS_MESSAGES[status] ?? `The request failed (HTTP ${status}).`;
}

export function errorText(error: unknown) {
  return error instanceof ApiError ? error.message : "Something went wrong. Try again.";
}

/** Canonical API ids are positive integers; reject anything that would round. */
export function parseApiId(value: string | undefined | null) {
  if (!value || !/^[1-9]\d*$/.test(value)) return null;
  const id = Number(value);
  return Number.isSafeInteger(id) ? id : null;
}

export function checkedId(value: unknown) {
  if (typeof value !== "number" || !Number.isSafeInteger(value) || value < 1)
    throw new ApiError("parse", null, "The API returned an id this app can’t use safely.");
  return value;
}
