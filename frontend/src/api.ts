import type { GraphResult } from "./types";
import { visitHeaders } from "./visit";

// "" (same-origin, relative /api/... paths) in production — vercel.json
// proxies /api/* to the Render backend server-side, so the browser only
// ever talks to this same origin. That's not just tidiness: the session
// cookie is otherwise a cross-site ("third-party") cookie between the
// *.vercel.app and *.onrender.com domains, which Chrome blocks outright
// regardless of SameSite/Secure settings — proxying makes it first-party.
// Local dev has no such proxy, so it still talks to localhost:8000 directly.
const API_URL = import.meta.env.VITE_API_URL ?? (import.meta.env.DEV ? "http://localhost:8000" : "");

// Carries the HTTP status so callers can tell "signed out" (401) from "the
// server is asleep or unreachable". Status 0 means no usable response at all.
export class ApiError extends Error {
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

const NO_RESPONSE = "The server did not respond. It may still be waking up, or your connection may be down.";

// credentials: "include" on every call: the backend authenticates via the
// httpOnly session_id cookie set by /api/auth/github/callback, not a header.
async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, { credentials: "include", ...options });
  } catch {
    throw new ApiError(NO_RESPONSE, 0);
  }
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    // FastAPI sends a string for HTTPException and a list for validation errors.
    const detail = typeof body?.detail === "string" ? body.detail : null;
    throw new ApiError(detail ?? `The server returned an error (${res.status}).`, res.status);
  }
  try {
    return await res.json();
  } catch {
    // A 200 that is not JSON is a proxy or host holding page, not our API.
    throw new ApiError(NO_RESPONSE, 0);
  }
}

function post<T>(path: string, body: unknown): Promise<T> {
  return request<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function analyze(issueUrl: string): Promise<GraphResult> {
  return post<GraphResult>("/api/analyze", { issue_url: issueUrl });
}

export function resume(threadId: string, approved: boolean): Promise<GraphResult> {
  return post<GraphResult>(`/api/resume/${threadId}`, { approved });
}

export interface CurrentUser {
  login: string;
}

// Login/logout are plain navigations, not fetch() calls: GitHub's OAuth
// consent screen needs a real top-level redirect, which login() triggers
// via <a href>, not this module.
export const GITHUB_LOGIN_URL = `${API_URL}/api/auth/github/login`;

// Longer than Render's worst cold start, so only a real outage hits it.
const WAKE_TIMEOUT_MS = 90_000;

/** Resolves to null only when the server says "not signed in"; any other failure throws. */
export async function getCurrentUser(): Promise<CurrentUser | null> {
  try {
    return await request<CurrentUser>("/api/auth/me", {
      headers: visitHeaders(),
      signal: AbortSignal.timeout(WAKE_TIMEOUT_MS),
    });
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) return null;
    throw err;
  }
}

export function logout(): Promise<{ status: string }> {
  return post<{ status: string }>("/api/auth/logout", {});
}
