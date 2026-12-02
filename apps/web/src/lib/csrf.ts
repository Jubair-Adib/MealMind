/**
 * The API issues the CSRF token in a readable, SameSite=Strict cookie. In production the
 * cookie uses the `__Host-` prefix (Secure). The session cookie itself is HttpOnly and never
 * readable from JavaScript.
 */
export const CSRF_COOKIE_NAMES = ["__Host-mm_csrf", "mm_csrf"] as const;
export const SESSION_COOKIE_NAMES = ["__Host-mm_session", "mm_session"] as const;

export function readCookie(name: string, cookieString?: string): string | null {
  const source = cookieString ?? (typeof document === "undefined" ? "" : document.cookie);
  for (const part of source.split(";")) {
    const [rawKey, ...rest] = part.trim().split("=");
    if (rawKey === name) return decodeURIComponent(rest.join("="));
  }
  return null;
}

export function readCsrfToken(cookieString?: string): string | null {
  for (const name of CSRF_COOKIE_NAMES) {
    const value = readCookie(name, cookieString);
    if (value) return value;
  }
  return null;
}
