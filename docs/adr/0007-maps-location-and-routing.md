# ADR 0007 — Maps, location handling and walking-distance estimation

- Status: Accepted (Phase 4, 2026-12-01). New dependencies: `leaflet@1.9.4`,
  `@types/leaflet@1.9.22` (dev). No new Python dependency; no new service.

## Context

MVP item 3 asks for nearby options with *estimated* walking suitability and manual area
selection so geolocation stays optional. CLAUDE.md requires Leaflet + OSM-compatible tiles with
attribution, consent before geolocation, no stored movement history, and never presenting
straight-line distance as a verified route. No real campus coordinates have been collected yet.

## Decisions

1. **Leaflet 1.9.4 directly, client-only.** Loaded with a dynamic `import()` inside an effect
   (Leaflet needs `window`). No React wrapper library (fewer dependencies). `@types/leaflet`
   pinned to 1.9.22 because 1.9.23 was younger than the 7-day cooldown.
2. **Two distinct distance kinds.** Straight-line (PostGIS geography / haversine) with a
   labelled estimate (`× 1.3` detour at 1.25 m/s) versus provider-routed walking distance.
   Only routed results get geometry or a drawn line. Assumptions are returned by the API and
   shown in the UI.
3. **PostGIS does the nearby work.** `ST_DWithin` + `ST_Distance` on `geography` inside the
   existing discovery query, so filters, sorting and pagination stay a single SQL statement.
   Walking-time filters convert to a straight-line radius (documented as estimate-based).
4. **Location stays in memory.** A React context holds the origin for the tab; nothing is
   written to storage, cookies, URL, database or logs. Coordinates are rounded to 4 dp before
   leaving the browser and again on the server.
5. **Routing is optional and server-side.** Provider abstraction with `none` (default),
   `openrouteservice` (foot-walking) and `test_fixture` (test environment only). Credentials
   are a server `SecretStr`; the base URL is https + host allowlist; redirects disabled;
   response size capped; bounded retry; TTL cache; DB-backed per-minute/per-day budgets plus a
   per-IP limit. Every failure falls back to a labelled estimate with a reason — routes are
   never fabricated. The standard library `urllib` avoids adding an HTTP client dependency.
6. **Tiles only after consent.** The map is off until the user presses "Show map" (OSM sees
   the IP and viewed area). Configurable tile URL (validated https template) with mandatory
   attribution fallback.
7. **Coordinate provenance in the schema** (migration 0006): method, accuracy, observed date;
   CHECKs require a method with coordinates and restrict `synthetic` to synthetic rows.

## Consequences

- Distances work today with synthetic fixtures; real numbers need field-collected
  coordinates (DATA_COLLECTION.md §2a).
- openrouteservice terms/plan limits were not readable during implementation and real routing
  was not tested (no credentials). **Before enabling it, the team must review the terms and
  record the outcome here.**
- OSM standard tiles suit development and a small pilot; a larger launch needs a tile provider
  with an appropriate plan.

## Alternatives considered

- *react-leaflet*: extra dependency and React-version coupling for little benefit.
- *OSRM / GraphHopper self-hosted*: an additional service (needs approval) and an OSM extract
  to maintain — reconsider if routing becomes central.
- *Routed-time filtering*: one provider call per candidate place; quota-prohibitive.
- *Client-side distance maths*: would duplicate business logic outside FastAPI.
