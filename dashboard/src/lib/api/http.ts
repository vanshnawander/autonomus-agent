// Fetch wrapper, base URL and error handling shared by every API module.

// Base URL for the orchestrator API. Empty string means "same origin" which
// works when the dashboard is served by FastAPI (prod) or via the Vite proxy
// (dev). Allow an explicit override via Vite env or window.__API_BASE__ for
// pointing the dashboard at a remote orchestrator.
export const BASE: string =
  (import.meta as unknown as { env?: Record<string, string> }).env?.VITE_API_BASE ??
  (globalThis as unknown as { __API_BASE__?: string }).__API_BASE__ ??
  "";

/** Error thrown for non-2xx responses. `message` is the human-readable
 * FastAPI `detail` when the server sent one. */
export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

function detailFrom(text: string): string {
  try {
    const body = JSON.parse(text) as { detail?: unknown };
    if (typeof body.detail === "string") return body.detail;
    if (Array.isArray(body.detail)) {
      return body.detail
        .map((item: { msg?: string; loc?: unknown[] }) =>
          item?.msg ? `${(item.loc ?? []).slice(1).join(".")}: ${item.msg}` : JSON.stringify(item),
        )
        .join("; ");
    }
  } catch {
    /* not JSON */
  }
  return text;
}

/** Human-readable message for any thrown value. */
export function errorMessage(e: unknown): string {
  if (e instanceof ApiError) return e.message || `Request failed (${e.status})`;
  if (e instanceof Error) return e.message;
  return String(e);
}

export function isNotFound(e: unknown): boolean {
  return e instanceof ApiError && e.status === 404;
}

export async function api<T>(path: string, opts: RequestInit = {}): Promise<T> {
  const res = await fetch(BASE + path, {
    headers: { "Content-Type": "application/json" },
    ...opts,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new ApiError(res.status, detailFrom(text) || res.statusText);
  }
  return res.status === 204 ? (null as T) : ((await res.json()) as T);
}

export const seg = encodeURIComponent;

export function send(method: "POST" | "PUT", body?: unknown): RequestInit {
  return body === undefined ? { method } : { method, body: JSON.stringify(body) };
}

/** "?a=1&b=2" from the defined values, or "" when there are none. */
export function query(params: Record<string, string | number | undefined>): string {
  const q = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== "") q.set(key, String(value));
  }
  return q.size ? `?${q}` : "";
}
