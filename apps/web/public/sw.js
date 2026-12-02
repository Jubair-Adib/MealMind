/*
 * MealMind service worker — Phase 1 foundation.
 * Intentionally does NOT cache API responses or pages yet: stale prices,
 * hygiene signals or recommendations must never be served silently.
 * Offline/caching strategy is a later, explicitly scoped task.
 */
self.addEventListener("install", () => {
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(self.clients.claim());
});
