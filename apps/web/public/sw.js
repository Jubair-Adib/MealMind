/*
 * MealMind service worker (Phase 8, docs/PWA.md).
 *
 * Safety rules:
 *  - Only public static resources are cached: build assets (/_next/static, content-hashed),
 *    fonts, icons, licensed photos and the offline page. Nothing from /api/ is ever cached,
 *    and other HTML pages are never stored, so prices, ratings, recommendations, accounts and
 *    admin data are always live or clearly unavailable — never silently stale.
 *  - Navigation requests go to the network; only when the network fails is the static offline
 *    page shown, which says plainly that live information needs a connection.
 *  - A new version waits until the page asks it to take over (update notification), so a
 *    page never mixes assets from two builds.
 */
const VERSION = "mealmind-v8.0.0";
const STATIC_CACHE = `${VERSION}-static`;
const OFFLINE_URL = "/offline.html";
const PRECACHE = [
  OFFLINE_URL,
  "/icons/icon-192.png",
  "/icons/icon-512.png",
  "/icons/icon.svg",
  "/fonts/baloo-da-2-latin-500-800.woff2",
  "/fonts/hind-siliguri-latin-400.woff2",
  "/fonts/hind-siliguri-latin-600.woff2",
];

/** Decide how a request is handled: "network-only" | "cache-first" | "navigate" | "ignore". */
function strategyFor(request) {
  const url = new URL(request.url);
  if (request.method !== "GET" || url.origin !== self.location.origin) return "ignore";
  if (url.pathname.startsWith("/api/")) return "network-only";
  if (request.mode === "navigate") return "navigate";
  if (
    url.pathname.startsWith("/_next/static/") ||
    url.pathname.startsWith("/fonts/") ||
    url.pathname.startsWith("/icons/") ||
    url.pathname.startsWith("/images/")
  ) {
    return "cache-first";
  }
  return "network-only";
}

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(STATIC_CACHE).then((cache) => cache.addAll(PRECACHE)));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(
          keys
            .filter((k) => k.startsWith("mealmind-") && k !== STATIC_CACHE)
            .map((k) => caches.delete(k)),
        ),
      )
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("message", (event) => {
  if (event.data && event.data.type === "SKIP_WAITING") self.skipWaiting();
});

self.addEventListener("fetch", (event) => {
  const strategy = strategyFor(event.request);
  if (strategy === "ignore" || strategy === "network-only") return; // browser default: network
  if (strategy === "navigate") {
    event.respondWith(
      fetch(event.request).catch(async () => {
        const cache = await caches.open(STATIC_CACHE);
        return (await cache.match(OFFLINE_URL)) || Response.error();
      }),
    );
    return;
  }
  event.respondWith(
    caches.open(STATIC_CACHE).then(async (cache) => {
      const hit = await cache.match(event.request);
      if (hit) return hit;
      const response = await fetch(event.request);
      if (response.ok && response.type === "basic") cache.put(event.request, response.clone());
      return response;
    }),
  );
});

// Exposed for unit tests (tests/unit/service-worker.test.ts); harmless in the browser.
self.__mealmindStrategyFor = strategyFor;
