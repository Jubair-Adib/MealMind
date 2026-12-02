# Maps, location and walking distance

Delivery Phase 4 (MVP item 3: "nearby options with estimated walking suitability; manual area
selection so geolocation is optional"). Decisions are recorded in
[`adr/0007-maps-location-and-routing.md`](adr/0007-maps-location-and-routing.md).

> **Two different numbers, never mixed.**
> *Straight-line distance* is measured between two coordinates. A walking time derived from it
> is an **estimate** and is always labelled "straight-line estimate". *Routed distance* comes
> from a pedestrian routing provider and is the only thing shown as a "walking route" or drawn
> as a line on the map.

## 1. Overview

```text
Browser (Next.js, client only)                 FastAPI                         External
──────────────────────────────                 ───────                         ────────
Location selector ── origin (memory only) ──►  GET /places?near_*            ─ PostGIS ST_DWithin /
  • Use my location (after click)               (rounded to 4 dp)                ST_Distance (meters)
  • Pick on map                                                                
  • Choose an area (surveyed centroid)  ──►    GET /places/{slug}/walking-route
                                                 ├ cache (TTL)                
                                                 ├ quota budgets (DB)  ──────► openrouteservice
                                                 └ fallback: haversine          foot-walking (optional,
                                                   estimate, no geometry        server-side key)
Leaflet map  ─────────── tiles (after "Show map") ──────────────────────────► tile.openstreetmap.org
```

- Leaflet 1.9.4 renders only in the browser (dynamic `import("leaflet")` in an effect; no SSR).
- Every location-dependent number is computed by the API; the client only formats it.
- The default configuration (`ROUTING_PROVIDER=none`) makes **no external routing calls**.

## 2. Choosing where distances are measured from

| Method | How | Notes |
| --- | --- | --- |
| **Use my location** | `navigator.geolocation.getCurrentPosition` **only after the button is pressed**; `maximumAge: 0`, 15 s timeout; no `watchPosition` | Rounded to 4 decimals (≈ 11 m) before use; accuracy shown (± m); > 100 m triggers an "approximate" warning |
| **Pick on map** | Tap the map in pin mode | Rejected client- and server-side if outside the service box |
| **Choose an area** | Areas with a surveyed centroid; unsurveyed areas are listed but disabled ("location not surveyed yet") | Sent as `near_area=<slug>`; the API resolves the centroid |

Handled problems (each with a message offering the manual alternatives): insecure page,
unsupported browser, permission denied, position unavailable, timeout, outside the service
area, poor accuracy. Areas without coordinates return `422 area_without_coordinates`.

**Privacy.** The chosen origin lives in React state (`LocationProvider`) for the current tab
only — never in `localStorage`, cookies, the URL or the database. Only the view (`view=map`),
walking-time chip (`walk=10`) and sort are in the URL. The API receives rounded coordinates,
does not store them, and never logs them (request logs contain the path only; a test asserts
coordinates do not appear in log output). No movement history exists.

### HTTPS is required for phone geolocation

Browsers expose geolocation only in a *secure context*: `https://…`, `http://localhost` or
`http://127.0.0.1`. Opening the dev server from an Android phone over the LAN
(`http://192.168.x.x:3000`) is **not** secure, so "Use my location" shows the
`insecure_context` message and the area selector / map pin must be used. To test GPS on a phone,
serve the app over HTTPS (e.g. a deployment with TLS, or Chrome remote debugging with port
forwarding so the phone uses `localhost`). Production must be HTTPS anyway (Secure cookies).

## 3. Distance formulas

| Quantity | Formula | Where |
| --- | --- | --- |
| Straight-line distance (lists, filters, sort) | PostGIS `ST_Distance(a::geography, b::geography)` — WGS84 spheroid, meters | `catalog/service.py` |
| Radius filter | `ST_DWithin(location, origin, radius_m)` on `geography` (GiST-indexed) | `catalog/service.py` |
| Straight-line distance (route fallback) | Haversine, mean Earth radius 6 371 008.8 m (≤ 0.5 % from spheroid; 881 m vs 883 m measured) | `geo/distance.py` |
| Estimated walking distance | `estimated_walk_m = straight_line_m × WALK_DETOUR_FACTOR` (default 1.3) | `geo/distance.py` |
| Estimated walking time | `minutes = estimated_walk_m ÷ WALKING_SPEED_MPS ÷ 60` (default 1.25 m/s = 4.5 km/h); displayed rounded **up**, minimum 1 | `geo/distance.py`, `lib/location.ts` |
| Walking-time filter `max_walk_minutes = t` | converted to a straight-line radius `t × 60 × speed ÷ detour` (5 → 288 m, 10 → 577 m, 15 → 865 m, 20 → 1 154 m); the effective radius is `min(radius_m, that)` | `catalog/router.py` |

The 1.3 detour factor and 1.25 m/s speed are **engineering assumptions**, not measurements
from campus; they are returned in every response (`estimation` / `assumptions`) and shown in
the UI. Replace them only with measured values (e.g. timed walks between surveyed points).

**Walking-time filters use estimates.** "≤ 10 min" means "estimated straight-line walk of at
most 10 minutes". A place just inside the radius may take longer in reality (a wall, a gate, a
road crossing); a place just outside may be quicker. Pre-filtering by routed time would need a
routing call per candidate and is deliberately not done.

## 4. Nearby queries (`GET /places`)

- Origin: `near_lat` + `near_lon` (both required, inside the service box) **or** `near_area`.
- `radius_m` (50–`NEARBY_MAX_RADIUS_M`, default `NEARBY_DEFAULT_RADIUS_M` = 1 500) and
  `max_walk_minutes` (1–60). Any of these, or `sort=nearest`, without an origin → 422.
- With an origin the list is limited to places **with coordinates inside the radius**;
  `location.places_without_location` counts matching places that could not be placed (the UI
  says so). Without an origin nothing changes from Phase 3.
- `sort=nearest`: `distance_m ASC NULLS LAST, lower(name), id` → deterministic ties and pages.
- Existing filters (search, area, type, status, budget) combine with the location filters.
  Drafts, archived and (by default) permanently closed places stay excluded.
- Each item carries `distance = {straight_line_m, estimated_walk_m, estimated_walk_minutes}`;
  the response has `location = {origin_source, area, latitude, longitude, requested_radius_m,
  effective_radius_m, max_walk_minutes, places_without_location, estimation}`.

## 5. Walking routes (`GET /places/{slug}/walking-route`)

Order of operations (`routing/service.py`):

1. Resolve origin (`from_lat`/`from_lon` or `from_area`), round to 4 dp, validate; the place
   must be published and have coordinates (`422 destination_without_location`).
2. Per-IP limit `ROUTE_REQUESTS_PER_IP` per rate-limit window → `429 rate_limited`.
3. Provider `none` → estimate (`fallback_reason: not_configured`).
4. Straight line > `ROUTING_MAX_STRAIGHT_LINE_M` (5 km) → estimate (`too_far`) — a cheap
   shortlist step so the provider is never asked for far-away pairs.
5. In-memory cache hit (key: provider, rounded origin, destination) → routed (`cached: true`).
6. Provider budgets (`ROUTING_CALLS_PER_MINUTE`, `ROUTING_CALLS_PER_DAY`, DB-backed, shared by
   all API workers) exhausted → estimate (`quota_protection`).
7. Provider call. Errors map to `timeout`, `provider_error`, `quota_exceeded` (HTTP 429, never
   retried), `no_route` (ORS codes 2009/2010) or `invalid_response` → estimate.

A routed response has `method: "routed"`, provider distance/duration, `geometry` (GeoJSON
LineString, `[lon, lat]`) and `attribution`. An estimate has `method:
"straight_line_estimate"`, `geometry: null`, the `fallback_reason` and the `assumptions`.
**The map draws a line only for routed results**; estimates are text only ("This is not a
route: no path is drawn").

`GET /routing/status` reports the provider, whether routing is available, the profile,
attribution, speed/detour assumptions, cache TTL and maximum route distance (no secrets).

## 6. Routing provider: openrouteservice

| Setting | Default | Meaning |
| --- | --- | --- |
| `ROUTING_PROVIDER` | `none` | `none` · `openrouteservice` · `test_fixture` (only with `ENVIRONMENT=test`) |
| `ROUTING_API_KEY` | – | Server-side secret (`SecretStr`, never logged, never sent to the browser) |
| `ROUTING_BASE_URL` | `https://api.heigit.org/openrouteservice` | Must be `https`, host in `ROUTING_ALLOWED_HOSTS`, no credentials/query/fragment |
| `ROUTING_ALLOWED_HOSTS` | `api.heigit.org,api.openrouteservice.org` | SSRF allowlist |
| `ROUTING_TIMEOUT_SECONDS` / `ROUTING_MAX_RETRIES` | 5 / 1 | One retry on timeout or 5xx only |
| `ROUTING_CALLS_PER_MINUTE` / `_PER_DAY` | 20 / 1 500 | Conservative quota protection |
| `ROUTE_REQUESTS_PER_IP` | 60 | Per-client abuse limit (per rate-limit window) |
| `ROUTE_CACHE_TTL_SECONDS` / `ROUTE_CACHE_MAX_ENTRIES` | 3 600 / 1 000 | In-process TTL + LRU cache |

Request: `POST {base}/v2/directions/foot-walking/geojson`, header `Authorization: <key>`,
body `{"coordinates": [[lon, lat], [lon, lat]], "instructions": false}`. The request shape was
taken from the official `openrouteservice-py` client. Python's `urllib` is used (no new Python
dependency) with redirects disabled and a 2 MB response cap.

**What the provider receives:** the rounded start point, the place's coordinates, MealMind's
server IP and a generic `User-Agent`. Never the student's account, email, session or IP.

**Setup.** Create a free account at openrouteservice.org (HeiGIT), create an API key, then in
`.env`: `ROUTING_PROVIDER=openrouteservice` and `ROUTING_API_KEY=<key>`; restart the API and
check `GET /api/v1/routing/status` shows `routing_available: true`.

**Unverified.** The plan limits and terms of use pages could not be read during
implementation (JavaScript-only pages). Before enabling it for real users, a team member must
read the current openrouteservice terms (attribution, rate limits, permitted use), adjust the
budgets, and record the result in ADR 0007. **Real routing was not exercised in Phase 4** (no
credentials): all routed behaviour is verified with a deterministic fake transport and the
`test_fixture` provider; real responses were never fabricated or recorded.

## 7. Map tiles

- Default tiles: `https://tile.openstreetmap.org/{z}/{x}/{y}.png`, attribution
  "© OpenStreetMap contributors" (visible in the map corner, linked to the copyright page).
- OSM tile usage policy compliance: tiles load only after the user presses **Show map**
  (third-party disclosure); no prefetching, no offline caching (the service worker does not
  cache tiles), no bulk download, a valid `Referer` (`strict-origin-when-cross-origin`), no
  personal data in tile URLs. OSM's servers are donated and heavy use is discouraged: for a
  real launch with significant traffic, switch to a provider with a suitable plan.
- Configure another provider with `NEXT_PUBLIC_MAP_TILE_URL` (https, `{z}/{x}/{y}`) and
  `NEXT_PUBLIC_MAP_ATTRIBUTION`; invalid URLs fall back to OSM. These are public build-time
  values (no keys in tile URLs).
- Tile failures show "Map background unavailable"; markers, distances and the list keep
  working. If Leaflet itself fails, the map says so and the list view remains.
- Markers: teal = place with surveyed coordinates; grey dashed = synthetic development data;
  blue = your chosen start (with an accuracy circle for GPS). Names are set as text, never HTML.

## 8. Geographic data and provenance

Migration `0006` adds `location_method` (`gps_phone`, `gps_device`, `surveyed_other`,
`synthetic`, `unspecified`), `location_accuracy_m` (1–500) and `location_observed_at` to
`campus_areas` and `food_places`, with CHECKs: coordinates require a method; `synthetic` only
on synthetic rows. Collection procedure, accuracy targets and CSV columns
(`coordinate_method`, `coordinate_accuracy_m`) are in
[`DATA_COLLECTION.md` §2a](DATA_COLLECTION.md).

**No real coordinates exist yet.** All coordinates in the repository are synthetic fixtures
(`data/synthetic/`, `[DEV]` names, `location_method = synthetic`), including the two synthetic
areas `dev-area-north` / `dev-area-south`. Real areas (TSC, Nilkhet, …) show "location not
surveyed yet" until the team measures them.

## 9. Testing

- `tests/test_geo_routing.py`: haversine/estimate formulas and inverse, rounding, service box,
  ORS request shape, retries, failure mapping, geometry validation, no redirects, URL/SSRF
  settings, cache expiry/LRU.
- `tests/integration/test_nearby_routing.py` (PostgreSQL): nearest sort and ties, radius
  boundary against PostGIS, 5/10-minute filters, combined filters, hidden drafts/archived,
  invalid locations, area origin, routed + cache, every fallback reason, quota protection,
  per-IP 429, destination rules, coordinates absent from logs.
- `tests/unit/location.test.tsx`: geolocation errors, rounding, labels, tile config,
  selector, explorer location flow, route summary labels.
- `tests/e2e/maps.spec.ts` (desktop + Pixel 7): area selection, nearest sort, walk chips,
  consent before tiles, tile failure (all tile requests intercepted), marker preview,
  geolocation granted/denied, map pin, routed line with test fixture, no storage/URL leakage.

## 10. Limitations

- Estimates ignore walls, gates, one-way campus access and crossings; treat them as rough.
- Detour factor and speed are assumptions until measured on campus.
- openrouteservice terms/limits unverified; real routing untested.
- Route cache is per API process (not shared between workers); quota budgets are shared (DB).
- The map shows the current page of results (20), not every place.
- OSM standard tiles are fine for development and a small pilot only.
