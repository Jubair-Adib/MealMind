"use client";

import { createContext, useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import * as authService from "@/services/auth";
import { ApiError } from "@/services/api-client";
import type { Me } from "@/types/api";

/** `signed_out` = the user just signed out on purpose (guards send them home, not to login). */
export type AuthStatus = "loading" | "authenticated" | "anonymous" | "signed_out";

export interface AuthContextValue {
  status: AuthStatus;
  me: Me | null;
  /** Re-read the current user from the API (e.g. after profile changes). */
  refresh: () => Promise<Me | null>;
  setMe: (me: Me | null) => void;
  signIn: (email: string, password: string) => Promise<Me>;
  signUp: (email: string, password: string, displayName: string) => Promise<Me>;
  signOut: () => Promise<void>;
}

export const AuthContext = createContext<AuthContextValue | null>(null);

/**
 * Holds the signed-in user in memory only. The session itself lives in an HttpOnly cookie
 * managed by the API; nothing is written to localStorage or sessionStorage.
 */
export function AuthProvider({ children }: { children: ReactNode }) {
  const [me, setMeState] = useState<Me | null>(null);
  const [status, setStatus] = useState<AuthStatus>("loading");

  const setMe = useCallback((next: Me | null) => {
    setMeState(next);
    setStatus(next ? "authenticated" : "anonymous");
  }, []);

  const refresh = useCallback(async () => {
    try {
      const current = await authService.getMe();
      setMe(current);
      return current;
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        setMe(null);
        return null;
      }
      setMe(null);
      throw error;
    }
  }, [setMe]);

  useEffect(() => {
    // Initial session check; state is set from promise callbacks.
    const controller = new AbortController();
    authService
      .getMe(controller.signal)
      .then((current) => setMe(current))
      .catch((error: unknown) => {
        if (!controller.signal.aborted) setMe(null);
        if (!(error instanceof ApiError) && !controller.signal.aborted) {
          console.warn("Could not load the current session");
        }
      });
    return () => controller.abort();
  }, [setMe]);

  const signIn = useCallback(
    async (email: string, password: string) => {
      const result = await authService.login(email, password);
      setMe(result);
      return result;
    },
    [setMe],
  );

  const signUp = useCallback(
    async (email: string, password: string, displayName: string) => {
      const result = await authService.register(email, password, displayName);
      setMe(result);
      return result;
    },
    [setMe],
  );

  const signOut = useCallback(async () => {
    try {
      await authService.logout();
    } finally {
      setMeState(null);
      setStatus("signed_out");
    }
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({ status, me, refresh, setMe, signIn, signUp, signOut }),
    [status, me, refresh, setMe, signIn, signUp, signOut],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
