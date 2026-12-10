# MealMind Architecture

Status: Phase 6 (explainable weighted recommendations), Phase 5 (reviews, moderation,
institutions, synthetic demo data), Phase 4 (maps, location,
walking distance) and Phase 3 (food places, menus, discovery,
data management) complete on top of Phase 2
(schema, authentication, user management) and the Phase 1 foundation. This document describes what exists now and the boundaries future
phases must respect. Requirements come from the feasibility report (Survey-Validated Edition,
1 October 2026) as translated by `CLAUDE.md` / `AGENTS.md`. *(The report PDF is not in the
repository at the time of writing.)*

## 1. System overview

```text
 Browser (PWA, mobile-first)
   │  same-origin requests: /, /api/v1/*
   ▼
 Next.js 16 server (apps/web) ── rewrite /api/v1/* ──►  FastAPI (services/api)
   UI rendering only                                       authoritative backend
                                                           │ SQLAlchemy 2 + psycopg 3
                                                           ▼
                                                   PostgreSQL 18 + PostGIS 3
                                                   (infra/compose.yaml)

 ml/ (offline)  ── reads data/, writes artifacts/ ── (later) versioned artifacts loaded by the API
```

A **modular monolith**: one API process, one database, one web app. No additional services.

## 2. Frontend — `apps/web`

| Path | Responsibility |
| --- | --- |
| `src/app/` | App Router routes: public `/`, `/places`, `/places/[slug]`; auth `/login`, `/register`, `/profile/setup`, `/account`, `/account/verification`, `/verify-email`; admin `/admin`, `/admin/places`, `/admin/places/new`, `/admin/places/[id]`, `/admin/imports`, `/admin/verifications`; root layout, `manifest.ts` |
| `src/components/catalog/`, `src/components/admin/` | Discovery UI pieces (status/visibility/DEV badges, empty/error states) and admin catalogue editors (place form, menu & price manager, observation form) |
| `src/proxy.ts` | Optimistic redirect to `/login` for protected paths when no session cookie exists (not a security boundary) |
| `src/components/auth/` | `AuthProvider` (in-memory auth state), `RequireAuth` (client guard + role check), status badges |
| `src/components/forms/` | Accessible field components (labels, `aria-invalid`, `aria-describedby`, 40px targets) |
| `src/components/ui/` | shadcn/ui primitives (generated; Base UI under the hood) |
| `src/components/layout/` | Header (with `UserNav`), footer, `PageShell` |
| `src/components/system/` | Cross-cutting widgets (currently the API status indicator) |
| `src/components/pwa/` | Service-worker registration |
| `src/services/` | Typed API client (`api-client.ts`: CSRF header, one retry on `csrf_failed`, field errors) and `auth`, `profile`, `verification`, `health`, `catalog`, `admin-catalog`, `imports` services |
| `src/hooks/` | Client hooks (`use-auth.ts`, `use-api-health.ts`) |
| `src/types/` | API contract types mirroring FastAPI's Pydantic schemas |
| `src/lib/` | Browser-safe config, CSRF cookie reader, open-redirect-safe `safeNextPath`, validation mirrors, Asia/Dhaka date formatting |
| `tests/unit/`, `tests/e2e/` | Vitest + RTL tests; Playwright specs |

Key decisions:

- **Same-origin API access.** The browser calls `/api/v1/*` on the web origin; `next.config.ts`
  rewrites to `API_INTERNAL_URL` (server-side env only). This keeps the HttpOnly session
  cookie first-party, avoids exposing backend URLs/secrets, and makes CORS a fallback for
  direct API access only.
- **Authentication state** lives in React context only (from `GET /auth/me`); credentials and
  tokens are never stored in web storage. Auth design: `docs/AUTHENTICATION.md`.
- **No business logic in the client.** Ranking, validation and authorization belong to FastAPI.
  `src/types/api.ts` mirrors API schemas; FastAPI's OpenAPI document is the source of truth
  (client generation from OpenAPI can be added later).
- **Cache Components** and **Partial Prefetching** are enabled (Next.js 16 defaults from
  `create-next-app`). Next 16 ships its own docs in `node_modules/next/dist/docs/` —
  consult them; APIs differ from older Next.js versions.
- **PWA foundation:** `app/manifest.ts`, SVG icons and a minimal `public/sw.js` registered in
  production only. The service worker deliberately caches nothing yet so stale prices or
  ratings can never be served silently. PNG icons and an offline strategy are later work.
- **System font stack** (including Noto Sans Bengali when available) instead of downloaded web
  fonts — lighter on low-end devices and no build-time font fetch.
- Security headers: `X-Content-Type-Options`, `Referrer-Policy`, `X-Frame-Options`;
  `X-Powered-By` disabled. A Content-Security-Policy is still planned (row 7); it must allow the configured tile host for `img-src`.

## 3. Backend — `services/api`

```text
src/mealmind_api/
  main.py               create_app(): settings, logging, CORS, middleware, handlers, routers
  core/config.py        Settings (pydantic-settings): env vars > repo-root .env
  core/logging.py       stdout logging, text or JSON, request id on every line
  core/middleware.py    X-Request-ID propagation + access log (path only, no query/body)
  core/errors.py        AppError hierarchy + consistent error envelope
  core/request_context.py  contextvar for request id
  db/base.py            DeclarativeBase with deterministic constraint naming
  db/session.py         lazy engine, sessionmaker, get_db dependency, check_database()
  db/types.py           GeographyPoint (geography(Point,4326)), str_enum, timestamp mixins
  db/enums.py           domain enums (stored as VARCHAR + CHECK)
  db/models.py          imports every model (Alembic/tests/app see the full metadata)
  api/v1/router.py      versioned router (mounted at /api/v1)
  api/v1/routes/health.py
  schemas/              shared Pydantic models (errors + error_responses(), Page[T], StrictModel)
  seed.py               idempotent SYNTHETIC dev seed: accounts, units, halls, and the
                        data/synthetic catalogue fixtures via the import pipeline
  core/body_limit.py    ASGI middleware: 413 for request bodies over MAX_REQUEST_BODY_BYTES
  modules/
    identity/           users, sessions, tokens, consents, rate limits; security.py (Argon2id,
                        tokens, CSRF), service.py, deps.py (auth/RBAC/CSRF/cookies), router.py
                        (/auth), admin_router.py (/admin/users), email.py, rate_limit.py,
                        student_email.py (student status from institutional email, ADR 0023)
    organization/       academic units, halls, student profiles; /profile, /reference
    verification/       legacy table model only (document review retired, ADR 0023)
    audit/              audit_logs + record_audit()
    catalog/            areas, categories, places, menus, append-only prices, field observations;
                        public discovery (/places, /areas, …) + admin CRUD (/admin/places, …)
    data_import/        CSV spec (spec.py), offline validation (parsing.py, `python -m
                        mealmind_api.modules.data_import validate`), DB planning + transactional
                        idempotent commit (service.py), /admin/imports; import_batches model
    engagement/         reviews, reports, moderation, preferences, favourites, visits (schema only)
    recommendations/    runs, ranked items, interactions (schema only)
migrations/             Alembic env + versions 0001-0004 (see docs/DATABASE.md)
tests/                  unit tests; tests/integration = real-PostgreSQL tests (marker `db`)
```

Conventions:

- **Versioned API** under `/api/v1`. OpenAPI at `/api/v1/openapi.json`, Swagger UI at
  `/api/docs`, ReDoc at `/api/redoc` (disable with `ENABLE_API_DOCS=false`).
- **Error envelope** for every error (404, 405, 422, domain errors, unhandled 500s):
  `{"error": {"code", "message", "request_id", "details"?}}`. Unhandled errors are logged
  server-side and return a generic message — no internals leak.
- **Health:** `GET /api/v1/health` = readiness (DB `SELECT 1` + `postgis_lib_version()`),
  returns 200 `ok` or 503 `degraded` with per-check status; `GET /api/v1/health/live` =
  liveness without dependencies.
- **Settings injection:** `create_app(settings)` stores settings on `app.state`; routes depend
  on `get_app_settings`, so tests can construct isolated apps.
- **Database:** sync SQLAlchemy 2 engine (psycopg 3), created lazily (the app starts without a
  DB), `pool_pre_ping`, connect timeout, session time zone forced to UTC. Sync endpoints run in
  FastAPI's threadpool.
- Route handlers stay thin; domain logic (e.g. ranking) goes in pure, unit-testable modules
  under `modules/<context>/`.

## 3a. Catalogue and data pipeline (Phase 3)

- **Visibility lifecycle:** draft → published → archived (restorable). Public endpoints filter
  on `published_at IS NOT NULL AND archived_at IS NULL`; nothing is hard-deleted.
- **Discovery query:** one SQL statement joins category/area and two grouped sub-queries
  (confirmed price stats, unknown-price counts); price/budget filters join a third grouped
  sub-query over *confirmed* items (available, not archived, known price). Search uses
  `ILIKE` with escaped wildcards on trigram-indexed names (place or menu item). Ordering
  always ends with `lower(name), id`.
- **Prices:** `menu_item_price_history` is append-only; an observation becomes current only if
  it is the latest; clearing marks the price unknown without touching history. Prices seen
  first-hand (`field_survey`, or admin "checked first-hand") are `verified` with a date.
- **Provenance everywhere:** `data_source`, `is_synthetic`, verification status/date/verifier,
  `import_batch_id`; synthetic rows only come from `data/synthetic/` fixtures (the admin UI
  does not offer `synthetic_seed`).
- **Imports:** CSV text is posted as JSON (no multipart dependency). Parsing is pure and shared
  with the CLI; planning resolves references and detects duplicates without writing; commit
  re-plans inside the request transaction and rolls back on any error. Identical files are
  recognised by SHA-256; rows by `external_ref`.
- **Coordinates:** API rejects points outside a configurable Dhaka box
  (`GEO_LAT_MIN/MAX`, `GEO_LON_MIN/MAX`); the database rejects points outside Bangladesh.
  Since Phase 4 coordinates also carry a collection method, accuracy and date (see §3b).

## 3b. Maps, location and walking distance (Phase 4)

Full description: [`MAPPING.md`](MAPPING.md); decisions: ADR 0007.

- **Modules:** `modules/geo/distance.py` (pure formulas: haversine, walk estimate, radius for a
  walking time, rounding, service box); `modules/routing/` (`providers.py` provider protocol +
  openrouteservice adapter + test fixture, `cache.py` TTL/LRU cache, `service.py` route
  orchestration and fallback, `router.py` endpoints). Nearby search lives in the existing
  catalogue query (`ST_DWithin`/`ST_Distance` on geography).
- **App state:** `app.state.routing_provider` and `app.state.route_cache` are created at
  startup from settings (`build_provider`).
- **Frontend:** `LocationProvider` (origin in memory only) wraps the app;
  `LocationSelector` (GPS after click / map pin / area), `MapConsent` + `PlaceMap` (Leaflet,
  client-only dynamic import), `GettingThere` on place pages; `/places` adds list/map toggle,
  walking-time chips and nearest sort (view/walk/sort in the URL, location never).
- **Trust boundaries:** routing key server-only; outbound calls only to allowlisted https
  hosts; provider budgets + per-IP limit; no coordinates in logs; estimates never drawn as
  routes.

## 3c. Institutions, reviews and synthetic data (Phase 5)

- **Institutions** (ADR 0008): `modules/institutions/` (model, `active_institution_id`,
  `dataset_visible`, `GET /deployment`). Public routes get a `PublicScope` (institution +
  visible synthetic datasets) dependency; staff routes scope by the staff member's institution.
- **Reviews** (`modules/engagement/`): `service.py` (eligibility, anti-spam, upsert/withdraw,
  listing, full per-place aggregate recalculation), `moderation.py` (reports, auto-hold,
  queue, hide/restore/dismiss with `moderation_actions` + audit log), `router.py`. Rules:
  `docs/REVIEWS.md`.
- **Synthetic datasets** (`modules/demo/`): `generator.py` (pure, deterministic world model),
  `seeding.py` (transactional idempotent insert, safe reset, refusal in production),
  `__main__.py` CLI behind `make seed-demo`, `demo-reset`, `demo-stats`. Visibility is one rule:
  `Settings.visible_synthetic_datasets`. See `docs/SYNTHETIC_DATA.md`.
- **Frontend**: design tokens in `app/globals.css` (forest green / ivory / charcoal),
  `DemoBanner`, phone `MobileNav`, reviews components (`components/reviews/`: stars,
  rating summary, review form, review item with reporting, reviews section), pages
  `/account/reviews`, `/admin/moderation`, `/about/data`; redesigned home page.

## 3d. Recommendation engine (Phase 6)

Full description: [`RECOMMENDATIONS.md`](RECOMMENDATIONS.md); decisions: ADR 0010.

- `modules/recommendations/scoring.py` — pure: components, Bayesian shrinkage, modes,
  eligibility, ranking, explanations (no I/O; unit-tested; reused by the evaluation).
- `service.py` — builds `PlaceFeatures` per institution + visible datasets from places, menus,
  rating summaries and field observations; in-process snapshot cache with a change token;
  preferences (cohort defaults until saved), consent, run/feedback persistence.
- `router.py` — `/recommendations`, `/recommendation-modes`, `/recommendations/places/{slug}`,
  runs, feedback, `/me/preferences`, `/me/recommendation-consent`. Origins reuse the Phase 4
  `resolve_origin` (rounding, service area, area centroids).
- `evaluation.py` / `evaluate.py` — offline synthetic evaluation vs baselines (`make rec-eval`).
- Frontend: `/recommendations` (mode chips, situation panel, importance sliders, ranked cards
  with expandable breakdown, feedback with consent), `/account/preferences`, home-page teaser,
  "How it matches you" on place pages; components in `components/recommendations/`.

## 3e. Learned ranking (Phase 7)

Full description: [`ML_ARCHITECTURE.md`](ML_ARCHITECTURE.md); results:
[`ML_EVALUATION.md`](ML_EVALUATION.md).

- `modules/demo/interactions.py` — deterministic simulated recommendation logs (10,000
  impressions), seeded as `demo` rows.
- `modules/recommendations/ml/` — `features.py` (60 features shared by training and serving),
  `dataset.py`, `training.py` (comparison, selection, gate, user-grouped CV), `serving.py`
  (verified loading, history/popularity, ranking, occlusion explanations, fallbacks), `admin.py` +
  `router.py` (`/recommendations/model`, `/admin/ml/*`), `cli.py` (`make ml-*`), `models.py`
  (`ml_model_activations`).
- `ml/src/mealmind_ml/` — generic metrics, propensity estimation, rankers (pointwise and monotone
  pairwise), splits, contributions and the integrity-checked artifact registry.
- Migration `0011`: `ml_model_activations`; `recommendation_runs.ranker/model_version`; provenance
  on runs, interactions and favourites; interaction type `visit_intent`.
- Frontend: ML indicator, ranker switch and fallback notice on `/recommendations`
  (`ranker-status.tsx`); measured "why it matches you" and factor effects on cards
  (`ml-factors.tsx`); admin research dashboard `/admin/ml`.

## 3f. Product redesign and PWA (Phase 8)

Design: [`DESIGN_DIRECTION.md`](DESIGN_DIRECTION.md), [`DESIGN_SYSTEM.md`](DESIGN_SYSTEM.md),
[`UI_UX.md`](UI_UX.md), [`UI_REVIEW.md`](UI_REVIEW.md); PWA: [`PWA.md`](PWA.md); skill provenance:
ADR 0011.

- **Tokens and fonts:** `globals.css` defines the "Tong Stall" palette, self-hosted Baloo Da 2 +
  Hind Siliguri (`public/fonts`, OFL), the `.ticket` utility, safe-area and reduced-motion rules.
- **Shell:**
  - route-aware header (dark staff header on `/admin`) and footer, each in Suspense for
    `cacheComponents`;
  - phone bottom bar hidden in admin; skip link;
  - `ToastProvider`.
- **New components:** `brand/logo`, `catalog/price-ticket`, `catalog/category-mark`,
  `media/food-photo` (licensed local photos, `lib/food-images.ts`), `ui/toast`,
  `account/account-nav`, `admin/admin-nav`, `admin/admin-overview`.
- **New routes:** `/account/saved`, `/about/credits`; admin and account layouts.
- **API additions:** public price history and favourites (`docs/API.md`, Phase 8 section).
- **PWA:** `app/manifest.ts`, PNG and maskable icons, `public/sw.js` (static-only caching,
  offline fallback `public/offline.html`, update hand-off), `service-worker-registrar.tsx`
  (update and connectivity toasts).
- **Images:** pre-sized JPEGs served by `next/image` with `images.unoptimized`.
- **Design skill:** `.claude/skills/frontend-design/`, vendored at an audited commit.

## 3g. Approved extended features (2026-12-09)

Ten features beyond the report's MVP, approved by the owners (ADRs 0012–0021, review in
[`SARA_MERGE_REVIEW.md`](SARA_MERGE_REVIEW.md)). They are modules of the same FastAPI
monolith and pages of the same Next.js app; no new service or dependency was added.

| Feature | API module | Web route | Data |
| --- | --- | --- | --- |
| 01 Canteen demand prediction, 02 canteen managers | `modules/canteen_demand/` (+ `mealmind_ml.demand`) | `/admin/canteen-demand` | `0012`, `0014`; role `canteen_manager` |
| 03 Meal intentions | `modules/meal_plans/` | `/plan` | `0013` |
| 04 Meal combos | `modules/meal_combos/` | `/combo` | reads menus |
| 05 Place comparison | `modules/recommendations/compare.py` | `/compare` | reads scores |
| 06 Healthy food | `modules/nutrition/` | `/healthy` | `0015` |
| 07 Live crowd | `modules/crowd/` | `/crowd`, place pages | `0016` |
| 08 Hall/department picks | `modules/recommendations/campus.py`, `cohorts.py` | `/campus` | reads reviews (≥ 3 students) |
| 09 Budget planner | `modules/budget_planner/` | `/budget` | `0017` |
| 10 Food assistant | `modules/assistant/` (local rule parser only) | `/assistant` | none stored |

Demand forecasts train per request on the stored history (quantile gradient boosting,
newsvendor preparation quantity); on synthetic data they are labelled pipeline output.

## 4. Database and infrastructure — `infra/`

- `infra/postgres/Dockerfile`: official multi-arch `postgres:18-trixie` **pinned by digest** +
  PGDG `postgresql-18-postgis-3` with PostGIS/GEOS/PROJ/GDAL **pinned to exact package
  versions**. (The `postgis/postgis` image has no arm64 build; this one runs natively on Apple
  Silicon and x86-64.) Verified: PostgreSQL 18.7, PostGIS 3.7.0, GEOS 3.15.1, PROJ 9.9.0.
- `infra/compose.yaml`: single `db` service (image `mealmind-postgis:18.7-postgis3.7.0`,
  `pull_policy: build`), port bound to `127.0.0.1` only, `no-new-privileges`, credentials from
  `.env`, `pg_isready` + PostGIS health check, data bind-mounted to `.data/postgres` (inside the
  repo, gitignored). Password auth is `scram-sha-256`.
- **Docker-managed storage outside the repository (unavoidable).** Database *data* lives in the
  repo (`.data/postgres`), but Docker Desktop itself stores the following in its Linux VM disk
  image (on macOS under `~/Library/Containers/com.docker.docker/`), not in the repo:
  pulled base-image layers (`postgres:18-trixie@sha256:64c8…`), the built
  `mealmind-postgis:*` image (~737 MB), BuildKit build cache, the container's writable layer
  and logs, and the `mealmind_default` network. Docker Desktop also updates its own files under
  `~/.docker/` (e.g. `buildx/activity`). Docker manages all of these. Project commands never
  write there directly, and they contain no project secrets except the container's environment
  (the local-only DB credentials from `.env`). To reclaim the space (user-run, optional):
  `docker compose --env-file .env -f infra/compose.yaml down --rmi local` and
  `docker builder prune`.
- `infra/postgres/initdb/10-init-postgis.sh`: on first init, enables PostGIS in `mealmind` and
  creates `mealmind_test` (with PostGIS) for automated tests.
- **Migrations:** Alembic reads `DATABASE_URL` from settings (never from `alembic.ini`).
  Revision `0001` ensures the PostGIS extension; there are **no product tables yet**.
  Autogenerate ignores PostGIS-managed `spatial_ref_sys`. `alembic check` reports no drift.
  Never edit an applied migration; add a new one.
- **Spatial conventions (for later phases):** store coordinates as WGS84 / EPSG:4326; compute
  distances in meters (e.g. `geography` or a suitable projected CRS); label straight-line
  walking estimates as estimates.
- Times stored in UTC; displayed in Asia/Dhaka. Prices as integer whole BDT.

## 5. ML — `ml/`

`mealmind_ml` package (uv workspace member): `evaluation/` (ranking metrics, bootstrap CIs,
position propensity), `training/` (rankers, user-grouped splits), `features/contributions.py`
(occlusion, permutation importance), `registry.py` (versioned artifacts, SHA-256 verification
before loading), `paths.py`, `reproducibility.py`. Domain features and the synthetic world live in
the API (§3e). Trained versions go to `artifacts/models/<version>/` (gitignored); the latest
report goes to `artifacts/reports/ml_evaluation_synthetic.*`. Data separation:
`data/raw` (private, ignored), `data/processed` (ignored), `data/synthetic` (tracked, must be
labelled). Artifacts go to `artifacts/models` and `artifacts/reports`.

## 6. Tooling and repository-boundary policy

- `scripts/env.sh` redirects every tool cache, store, state and home directory into the repo
  (`.cache/`, `.pnpm-store/`), puts `.tools/bin` on `PATH`, and applies the dependency policy
  through the environment (`pnpm_config_*`, `UV_LOCKED=1`). The `Makefile` sources it in every
  target and does **not** export `.env` secrets to tool processes.
- `scripts/bootstrap-tools.sh` installs pnpm and uv from hash-pinned locks in
  `scripts/tool-locks/`. uv goes through `pip --require-hashes` (wheels only); pnpm goes through
  `npm ci --ignore-scripts` with a committed `package-lock.json`.
- Supply-chain policy (see `CLAUDE.md` → "Dependency security policy", ADR 0002):
  `pnpm-workspace.yaml` enforces a 7-day release cooldown, `trustPolicy: no-downgrade`, no exotic
  sources, frozen lockfile, exact saved versions, and deny-by-default build scripts.
  `make audit` re-verifies everything and runs `scripts/check-git-hygiene.sh`.
- Lockfiles: `pnpm-lock.yaml` (pnpm workspace `apps/*`) and `uv.lock` (uv workspace
  `services/api` + `ml`, root `pyproject.toml`). Python is pinned to 3.13 (`requires-python`),
  using the system interpreter (`UV_PYTHON_PREFERENCE=only-system`).
- Quality gates: ESLint (`next/core-web-vitals`, `next/typescript`, Prettier-compatible),
  Prettier (+ Tailwind class sorting), Ruff (lint + format), mypy `--strict`, TypeScript
  `strict` + `noUncheckedIndexedAccess`.

## 7. Testing strategy

| Layer | Tool | Location | Needs DB |
| --- | --- | --- | --- |
| API unit | pytest + Starlette TestClient (httpx2) | `services/api/tests/` (incl. `test_security.py`) | No |
| DB integration | pytest marker `db`: auth/sessions/CSRF/rate limits, RBAC + verification, schema constraints, secret leakage, migrations | `services/api/tests/integration/` | Yes (`mealmind_test`) |
| ML | pytest | `ml/tests/` | No |
| Web unit | Vitest + RTL (jsdom): API client CSRF, forms, guards, no web storage | `apps/web/tests/unit/` | No |
| E2E | Playwright (desktop Chrome + Pixel 7) | `apps/web/tests/e2e/` | Yes — self-contained |

- DB tests run each test in a rolled-back transaction (service commits become savepoints) and
  start with a full `downgrade 0001 → upgrade head → alembic check` cycle. They refuse to run
  against a database whose name does not end in `_test`.
- The DB-test session truncates `mealmind_test` before its migration cycle (E2E seeds it), so
  `make test-db` and `make e2e` can run in any order.
- `make e2e` migrates and seeds the **test** database (accounts + synthetic catalogue), builds Next.js into `.next-e2e` with
  `/api/v1` pointed at port 8100, and Playwright starts the API (test DB, dev mail outbox
  `.tmp/e2e-mail`) and `next start` on port 3100. It never touches the dev database or the
  normal `.next` build. Output goes to `.tmp/playwright/`.
- **Proxy keep-alive.** The browser calls `/api/v1` on Next.js, which proxies to FastAPI
  (`next.config.ts` rewrites → httpxy with Node's global agent: keep-alive on, idle sockets
  dropped after 5 s on Node 26). uvicorn's default idle timeout is also 5 s, so the API can
  close a socket just as the proxy reuses it; the proxy does not retry and answers 500
  (`Failed to proxy … ECONNRESET`, seen once on `/budget-plan/options`). `make api`, `make dev`
  and the E2E API therefore run uvicorn with `--timeout-keep-alive 65`, longer than the
  proxy's idle timeout, so the proxy always drops an idle socket first. Limits: the original
  failure could not be reproduced on demand (neither a 48-run E2E repeat nor a direct socket
  probe without the setting triggered it), so the fix rests on the logged error and the timing
  analysis; it covers only servers started by this repository (a production deployment must set
  its own server idle timeout above its proxy's); it depends on Node's agent defaults; and
  resets caused by an API restart or `--reload` still surface as a 500.
