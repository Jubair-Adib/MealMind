"use client";

import { useEffect } from "react";
import { useToast } from "@/components/ui/toast";

/**
 * Registers the service worker in production builds only (development never serves stale
 * assets), announces when a new version is ready, and tells students when they go offline
 * or come back. See public/sw.js and docs/PWA.md.
 */
export function ServiceWorkerRegistrar() {
  const toast = useToast();

  useEffect(() => {
    let offlineToast = 0;
    const onOffline = () => {
      offlineToast = toast.show({
        tone: "info",
        persistent: true,
        message:
          "You are offline. Places, prices and recommendations need a connection and are not updating.",
      });
    };
    const onOnline = () => {
      if (offlineToast) toast.dismiss(offlineToast);
      toast.show({ tone: "success", message: "Back online." });
    };
    window.addEventListener("offline", onOffline);
    window.addEventListener("online", onOnline);
    if (!navigator.onLine) onOffline();

    if (process.env.NODE_ENV !== "production" || !("serviceWorker" in navigator)) {
      return () => {
        window.removeEventListener("offline", onOffline);
        window.removeEventListener("online", onOnline);
      };
    }
    // Reload only when the student asked for the new version. The first install also fires
    // controllerchange (clients.claim) and must never interrupt what they are doing.
    let updateRequested = false;
    let reloading = false;
    const onControllerChange = () => {
      if (!updateRequested || reloading) return;
      reloading = true;
      window.location.reload();
    };
    navigator.serviceWorker.addEventListener("controllerchange", onControllerChange);
    const announce = (worker: ServiceWorker) =>
      toast.show({
        tone: "info",
        persistent: true,
        message: "A new version of MealMind is ready.",
        action: {
          label: "Reload",
          onClick: () => {
            updateRequested = true;
            worker.postMessage({ type: "SKIP_WAITING" });
          },
        },
      });
    navigator.serviceWorker
      .register("/sw.js", { scope: "/", updateViaCache: "none" })
      .then((registration) => {
        if (registration.waiting && navigator.serviceWorker.controller) {
          announce(registration.waiting);
        }
        registration.addEventListener("updatefound", () => {
          const installing = registration.installing;
          installing?.addEventListener("statechange", () => {
            if (installing.state === "installed" && navigator.serviceWorker.controller) {
              announce(installing);
            }
          });
        });
      })
      .catch(() => {
        /* Registration failure must never break the app. */
      });
    return () => {
      window.removeEventListener("offline", onOffline);
      window.removeEventListener("online", onOnline);
      navigator.serviceWorker.removeEventListener("controllerchange", onControllerChange);
    };
  }, [toast]);
  return null;
}
