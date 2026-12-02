/**
 * Public, browser-safe configuration. Never place secrets here:
 * anything prefixed NEXT_PUBLIC_ is inlined into the client bundle.
 */
export const publicConfig = {
  appName: "MealMind",
  /**
   * Base path for API calls from the browser. Defaults to the same-origin
   * `/api/v1` path, which Next.js rewrites to FastAPI (see next.config.ts).
   * Same-origin requests keep future HttpOnly session cookies first-party.
   */
  apiBasePath: process.env.NEXT_PUBLIC_API_BASE_PATH ?? "/api/v1",
} as const;
