"use client";

import { useEffect } from "react";

/**
 * Registers the minimal service worker in production builds only, so
 * development never serves stale assets. See public/sw.js.
 */
export function ServiceWorkerRegistrar() {
  useEffect(() => {
    if (process.env.NODE_ENV !== "production" || !("serviceWorker" in navigator)) return;
    navigator.serviceWorker.register("/sw.js", { scope: "/", updateViaCache: "none" }).catch(() => {
      /* Registration failure must never break the app. */
    });
  }, []);
  return null;
}
