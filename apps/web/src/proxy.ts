import { NextResponse, type NextRequest } from "next/server";

const SESSION_COOKIES = ["__Host-mm_session", "mm_session"];

/**
 * Optimistic route protection: visitors without a session cookie are sent to sign in before
 * the page renders. This is NOT an authorization check — the cookie may be expired — the
 * FastAPI backend validates the session and role on every API request.
 */
export function proxy(request: NextRequest) {
  const hasSession = SESSION_COOKIES.some((name) => request.cookies.has(name));
  if (hasSession) return NextResponse.next();
  const login = new URL("/login", request.url);
  login.searchParams.set("next", request.nextUrl.pathname);
  return NextResponse.redirect(login);
}

export const config = {
  matcher: ["/account/:path*", "/profile/:path*", "/admin/:path*"],
};
