"use client";

import { useContext, useSyncExternalStore } from "react";
import { AuthContext, type AuthContextValue } from "@/components/auth/auth-provider";

const noSubscription = () => () => undefined;

/**
 * The signed-in user. While a component is hydrating server HTML it sees `loading`, exactly
 * what the server rendered: the session check can finish before a streamed Suspense boundary
 * (header, bottom navigation) hydrates, and rendering the signed-in UI there would not match
 * the server HTML. The real state follows right after hydration; client-side navigations see
 * it immediately.
 */
export function useAuth(): AuthContextValue {
  const value = useContext(AuthContext);
  const hydrated = useSyncExternalStore(
    noSubscription,
    () => true,
    () => false,
  );
  if (!value) throw new Error("useAuth must be used inside <AuthProvider>");
  return hydrated ? value : { ...value, status: "loading", me: null };
}
