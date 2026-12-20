// Same-origin API client. Mutations carry the CSRF double-submit header and an Idempotency-Key, which
// is kept for retries of the same user action so a repeated tap never applies twice.
import createClient from "openapi-fetch";
import type { paths } from "../api/schema";
import type { ApiErrorBody } from "./types";

let csrfToken = "";
export function setCsrf(token: string): void {
  csrfToken = token;
}

export const typed = createClient<paths>({ baseUrl: "", credentials: "same-origin" });

export interface Result<T> { ok: boolean; status: number; data?: T; error?: ApiErrorBody; replayed?: boolean }

export function newKey(): string {
  return typeof crypto !== "undefined" && "randomUUID" in crypto ? crypto.randomUUID() : `${Date.now()}-${Math.random()}`;
}

export async function call<T>(method: string, path: string, body?: unknown, key?: string): Promise<Result<T>> {
  const headers: Record<string, string> = { Accept: "application/json" };
  const unsafe = method !== "GET";
  if (unsafe) {
    headers["Content-Type"] = "application/json";
    headers["X-CSRF-Token"] = csrfToken;
    headers["Idempotency-Key"] = key ?? newKey();
  }
  let res: Response;
  try {
    res = await fetch(`/api/v1${path}`, {
      method, headers, credentials: "same-origin", body: unsafe ? JSON.stringify(body ?? {}) : undefined,
    });
  } catch {
    return { ok: false, status: 0, error: { code: "NETWORK", message: "Network unavailable", fields: {}, correlationId: "" } };
  }
  if (res.status === 204) return { ok: true, status: 204 };
  const text = await res.text();
  let data: unknown = undefined;
  try { data = text ? JSON.parse(text) : undefined; } catch { data = text; }
  if (!res.ok) return { ok: false, status: res.status, error: data as ApiErrorBody };
  return { ok: true, status: res.status, data: data as T, replayed: res.headers.get("Idempotent-Replayed") === "true" };
}

export const get = <T,>(path: string) => call<T>("GET", path);
export const post = <T,>(path: string, body?: unknown, key?: string) => call<T>("POST", path, body, key);
export const put = <T,>(path: string, body?: unknown, key?: string) => call<T>("PUT", path, body, key);
