/** Typed fetch client: attaches JWT, refreshes on 401 once, normalises the backend error envelope. */
const BASE = (import.meta.env.VITE_API_URL as string | undefined) ?? "/api/v1";
const ACCESS = "lexora.access";
const REFRESH = "lexora.refresh";

export class ApiError extends Error {
  status: number;
  code: string;
  details: unknown;
  constructor(status: number, code: string, message: string, details?: unknown) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export const tokens = {
  get access() { return localStorage.getItem(ACCESS); },
  get refresh() { return localStorage.getItem(REFRESH); },
  set(access: string, refresh: string) { localStorage.setItem(ACCESS, access); localStorage.setItem(REFRESH, refresh); },
  clear() { localStorage.removeItem(ACCESS); localStorage.removeItem(REFRESH); },
};

let refreshing: Promise<boolean> | null = null;
let onAuthLost: () => void = () => {};
export function setAuthLostHandler(fn: () => void) { onAuthLost = fn; }

async function tryRefresh(): Promise<boolean> {
  const rt = tokens.refresh;
  if (!rt) return false;
  refreshing ??= fetch(`${BASE}/auth/refresh`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ refresh_token: rt }),
  }).then(async (r) => {
    if (!r.ok) return false;
    const b = await r.json();
    tokens.set(b.access_token, b.refresh_token);
    return true;
  }).catch(() => false).finally(() => { setTimeout(() => (refreshing = null), 0); });
  return refreshing;
}

type Opts = { method?: string; body?: unknown; form?: FormData; raw?: boolean; signal?: AbortSignal };

export async function request<T = unknown>(path: string, opts: Opts = {}, retry = true): Promise<T> {
  const headers: Record<string, string> = {};
  if (tokens.access) headers.Authorization = `Bearer ${tokens.access}`;
  let body: BodyInit | undefined;
  if (opts.form) body = opts.form;
  else if (opts.body !== undefined) { headers["Content-Type"] = "application/json"; body = JSON.stringify(opts.body); }
  const res = await fetch(`${BASE}${path}`, { method: opts.method ?? (body ? "POST" : "GET"), headers, body, signal: opts.signal });
  if (res.status === 401 && retry && path !== "/auth/login" && path !== "/auth/refresh") {
    if (await tryRefresh()) return request<T>(path, opts, false);
    tokens.clear();
    onAuthLost();
  }
  if (!res.ok) {
    let code = "http_error", message = res.statusText, details: unknown;
    try {
      const j = await res.json();
      code = j.error?.code ?? code; message = j.error?.message ?? message; details = j.error?.details;
    } catch { /* non-JSON */ }
    throw new ApiError(res.status, code, message, details);
  }
  if (opts.raw) return res as unknown as T;
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export const api = {
  get: <T>(p: string, signal?: AbortSignal) => request<T>(p, { signal }),
  post: <T>(p: string, body?: unknown) => request<T>(p, { method: "POST", body: body ?? {} }),
  put: <T>(p: string, body?: unknown) => request<T>(p, { method: "PUT", body }),
  patch: <T>(p: string, body?: unknown) => request<T>(p, { method: "PATCH", body }),
  del: <T>(p: string) => request<T>(p, { method: "DELETE" }),
  upload: <T>(p: string, form: FormData) => request<T>(p, { method: "POST", form }),
};

/** Download a file from an authenticated endpoint (PDF/XLSX exports). */
export async function downloadFile(path: string, fallbackName: string) {
  const res = await request<Response>(path, { raw: true });
  const blob = await res.blob();
  const cd = res.headers.get("Content-Disposition") ?? "";
  const name = /filename="([^"]+)"/.exec(cd)?.[1] ?? fallbackName;
  const url = URL.createObjectURL(blob);
  const a = Object.assign(document.createElement("a"), { href: url, download: name });
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}

/** Fetch a binary resource (e.g. PDF for preview) as an ArrayBuffer. */
export async function fetchBinary(path: string): Promise<ArrayBuffer> {
  const res = await request<Response>(path, { raw: true });
  return res.arrayBuffer();
}

/** POST returning a server-sent event stream; calls onEvent per `data:` JSON payload. */
export async function streamPost(path: string, body: unknown, onEvent: (e: any) => void, signal?: AbortSignal) {
  const doFetch = () => fetch(`${BASE}${path}`, {
    method: "POST", signal,
    headers: { "Content-Type": "application/json", ...(tokens.access ? { Authorization: `Bearer ${tokens.access}` } : {}) },
    body: JSON.stringify(body),
  });
  let res = await doFetch();
  if (res.status === 401 && (await tryRefresh())) res = await doFetch();
  if (!res.ok || !res.body) {
    let msg = res.statusText;
    try { msg = (await res.json()).error?.message ?? msg; } catch { /* ignore */ }
    throw new ApiError(res.status, "stream_error", msg);
  }
  const reader = res.body.getReader();
  const dec = new TextDecoder();
  let buf = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    let idx;
    while ((idx = buf.indexOf("\n\n")) >= 0) {
      const chunk = buf.slice(0, idx); buf = buf.slice(idx + 2);
      for (const line of chunk.split("\n")) if (line.startsWith("data:")) onEvent(JSON.parse(line.slice(5)));
    }
  }
}
