import { readCsrfToken } from "@/lib/csrf";
import { publicConfig } from "@/lib/config";
import type { ApiErrorBody, ApiErrorDetail } from "@/types/api";

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly requestId: string | null;
  readonly details: ApiErrorDetail[];

  constructor(
    status: number,
    code: string,
    message: string,
    requestId: string | null = null,
    details: ApiErrorDetail[] = [],
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.requestId = requestId;
    this.details = details;
  }

  /** Field-level messages keyed by the last element of each error location. */
  fieldErrors(): Record<string, string> {
    const out: Record<string, string> = {};
    for (const detail of this.details) {
      const field = detail.loc?.[detail.loc.length - 1];
      if (typeof field === "string" && detail.msg && !(field in out)) {
        out[field] = detail.msg.replace(/^Value error, /, "");
      }
    }
    return out;
  }
}

function isApiErrorBody(value: unknown): value is ApiErrorBody {
  if (typeof value !== "object" || value === null || !("error" in value)) return false;
  const error = (value as { error: unknown }).error;
  return (
    typeof error === "object" &&
    error !== null &&
    typeof (error as { code?: unknown }).code === "string" &&
    typeof (error as { message?: unknown }).message === "string"
  );
}

const SAFE_METHODS = new Set(["GET", "HEAD", "OPTIONS"]);

export interface ApiFetchOptions extends Omit<RequestInit, "body"> {
  /** Non-2xx statuses whose JSON body is a valid result (e.g. 503 from /health). */
  acceptStatuses?: readonly number[];
  /** JSON-serialisable request body. */
  json?: unknown;
}

function url(path: string): string {
  return `${publicConfig.apiBasePath}${path.startsWith("/") ? path : `/${path}`}`;
}

/** Obtain a CSRF token (signed, cookie-bound) when none is present yet. */
export async function ensureCsrfToken(): Promise<string> {
  const existing = readCsrfToken();
  if (existing) return existing;
  await fetch(url("/auth/csrf"), { credentials: "include", cache: "no-store" });
  return readCsrfToken() ?? "";
}

async function send(path: string, options: ApiFetchOptions): Promise<Response> {
  const { acceptStatuses, json, headers, method = "GET", ...init } = options;
  const finalHeaders = new Headers(headers);
  finalHeaders.set("Accept", "application/json");
  if (json !== undefined) finalHeaders.set("Content-Type", "application/json");
  if (!SAFE_METHODS.has(method.toUpperCase())) {
    finalHeaders.set("X-CSRF-Token", await ensureCsrfToken());
  }
  return fetch(url(path), {
    credentials: "include",
    cache: "no-store",
    ...init,
    method,
    headers: finalHeaders,
    body: json !== undefined ? JSON.stringify(json) : undefined,
  });
}

/**
 * Typed fetch wrapper for the FastAPI backend (same-origin via the Next.js rewrite).
 * Session cookies are HttpOnly; only the readable CSRF cookie is touched by JavaScript.
 * Nothing is ever stored in localStorage/sessionStorage.
 */
export async function apiFetch<T>(path: string, options: ApiFetchOptions = {}): Promise<T> {
  const { acceptStatuses = [] } = options;
  let response: Response;
  try {
    response = await send(path, options);
    if (response.status === 403 && !SAFE_METHODS.has((options.method ?? "GET").toUpperCase())) {
      const peek: unknown = await response
        .clone()
        .json()
        .catch(() => null);
      if (isApiErrorBody(peek) && peek.error.code === "csrf_failed") {
        // Token missing/rotated: fetch a fresh one and retry exactly once.
        await fetch(url("/auth/csrf"), { credentials: "include", cache: "no-store" });
        response = await send(path, options);
      }
    }
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new ApiError(0, "network_error", "Could not reach MealMind. Check your connection.");
  }

  if (response.status === 204) return undefined as T;
  const body: unknown = await response.json().catch(() => null);
  if (!response.ok && !acceptStatuses.includes(response.status)) {
    if (isApiErrorBody(body)) {
      throw new ApiError(
        response.status,
        body.error.code,
        body.error.message,
        body.error.request_id ?? null,
        Array.isArray(body.error.details) ? (body.error.details as ApiErrorDetail[]) : [],
      );
    }
    throw new ApiError(response.status, "http_error", `Request failed with ${response.status}.`);
  }
  return body as T;
}
