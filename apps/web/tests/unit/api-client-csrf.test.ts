import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, apiFetch } from "@/services/api-client";

function clearCookies() {
  for (const part of document.cookie.split(";")) {
    const name = part.split("=")[0]?.trim();
    if (name) document.cookie = `${name}=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/`;
  }
}

afterEach(clearCookies);

const json = (body: unknown, status = 200) => Response.json(body, { status });

describe("apiFetch CSRF handling", () => {
  it("does not send a CSRF header on GET", async () => {
    const fetchMock = vi.fn().mockResolvedValue(json({ ok: true }));
    vi.stubGlobal("fetch", fetchMock);
    await apiFetch("/auth/me");
    const headers = fetchMock.mock.calls[0]?.[1]?.headers as Headers;
    expect(headers.get("X-CSRF-Token")).toBeNull();
  });

  it("sends the cookie token as X-CSRF-Token on unsafe methods", async () => {
    document.cookie = "mm_csrf=nonce.sig; path=/";
    const fetchMock = vi.fn().mockResolvedValue(new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchMock);
    await expect(apiFetch("/auth/logout", { method: "POST" })).resolves.toBeUndefined();
    const init = fetchMock.mock.calls[0]?.[1] as RequestInit;
    expect((init.headers as Headers).get("X-CSRF-Token")).toBe("nonce.sig");
    expect(init.credentials).toBe("include");
  });

  it("fetches a token first when the cookie is missing", async () => {
    const fetchMock = vi.fn().mockImplementation(async (url: string) => {
      if (url.endsWith("/auth/csrf")) {
        document.cookie = "mm_csrf=fresh.token; path=/";
        return json({ csrf_token: "fresh.token" });
      }
      return json({ ok: true });
    });
    vi.stubGlobal("fetch", fetchMock);
    await apiFetch("/auth/login", { method: "POST", json: { email: "a@b.co", password: "x" } });
    expect(fetchMock.mock.calls[0]?.[0]).toBe("/api/v1/auth/csrf");
    const loginInit = fetchMock.mock.calls[1]?.[1] as RequestInit;
    expect((loginInit.headers as Headers).get("X-CSRF-Token")).toBe("fresh.token");
    expect(loginInit.body).toBe(JSON.stringify({ email: "a@b.co", password: "x" }));
  });

  it("refreshes the token and retries exactly once on csrf_failed", async () => {
    document.cookie = "mm_csrf=stale.token; path=/";
    const csrfFailed = { error: { code: "csrf_failed", message: "bad token" } };
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(json(csrfFailed, 403))
      .mockImplementationOnce(async () => {
        document.cookie = "mm_csrf=new.token; path=/";
        return json({ csrf_token: "new.token" });
      })
      .mockResolvedValueOnce(json(csrfFailed, 403));
    vi.stubGlobal("fetch", fetchMock);
    const error = await apiFetch("/profile", { method: "PUT", json: {} }).catch((e: unknown) => e);
    expect(fetchMock).toHaveBeenCalledTimes(3);
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).code).toBe("csrf_failed");
  });

  it("exposes field errors from validation responses", async () => {
    document.cookie = "mm_csrf=t.s; path=/";
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        json(
          {
            error: {
              code: "validation_error",
              message: "Request validation failed.",
              details: [{ loc: ["body", "password"], msg: "Password too short", type: "x" }],
            },
          },
          422,
        ),
      ),
    );
    const error = (await apiFetch("/auth/register", { method: "POST", json: {} }).catch(
      (e: unknown) => e,
    )) as ApiError;
    expect(error.fieldErrors()).toEqual({ password: "Password too short" });
  });
});
