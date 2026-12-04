# MealMind Progress Log

Dates are Asia/Dhaka. Only verified outcomes are recorded here.

## 2026-12-01 — Phase 1: Project foundation ✅ (MVP infrastructure)

### Delivered

- Git repository (branch `main`, no commits made), pnpm workspace (`apps/*`), uv workspace
  (`services/api`, `ml`) with `pnpm-lock.yaml` and `uv.lock`.
- Repo-local tooling: `scripts/bootstrap-tools.sh` (pnpm 12.25.1, uv 0.13.10 into `.tools/`),
  `scripts/env.sh` (all caches inside the repo), root `Makefile` command interface.
- `apps/web`: Next.js 16.4.6 App Router, strict TypeScript, Tailwind CSS 4, shadcn/ui
  (base-nova), Lucide; layout/components/services/hooks/types/lib structure; responsive
  placeholder page with live API/DB status; PWA manifest, icons, minimal service worker;
  `/api/v1/*` same-origin rewrite to FastAPI.
- `services/api`: FastAPI app factory, pydantic-settings config, logging with request IDs,
  CORS, centralized error envelope, SQLAlchemy 2 engine/session, `/api/v1/health` (readiness,
  200/503) and `/api/v1/health/live`, OpenAPI docs, Alembic with baseline migration `0001`
  (PostGIS extension only — no product tables).
- `infra`: Docker Compose PostgreSQL 18 + PostGIS 3 (custom multi-arch image from the official
  postgres image), health check, `.data/postgres` persistence, separate `mealmind_test` DB.
- `ml`: `mealmind_ml` package skeleton (data, preprocessing, features, training, evaluation),
  repo-local paths, seeded RNG helper; `data/{raw,processed,synthetic}`, `artifacts/{models,reports}`.
- Quality: ESLint, Prettier, Ruff, mypy (strict), Vitest + RTL, Playwright, pytest.
- Docs: README, ARCHITECTURE, ROADMAP, PROGRESS, ADR 0001.

### Verification (run on macOS arm64, Node 26.10.0, Python 3.13.0, Docker 29.6.1)

| Check | Command | Result |
| --- | --- | --- |
| Lint | `make lint` | ESLint 0 warnings, Prettier clean, Ruff clean |
| Types | `make typecheck` | tsc strict: pass · mypy strict: 37 files, no issues |
| API unit tests | `make test-api` | 18 passed, 4 DB tests skipped (by design) |
| ML tests | `make test-ml` | 4 passed |
| Web unit tests | `make test-web` | 7 passed (3 files) |
| DB smoke tests | `make test-db` | 4 passed (connect, PostGIS, meters distance, migrations, health vs real DB) |
| Migrations | `make migrate`, `make migrate-test`, `alembic check` | `0001 (head)` on both DBs; no drift |
| Build | `make build` | Next.js production build succeeded |
| E2E | `make e2e` (API + DB running) | 8 passed (desktop + Pixel 7), incl. browser → Next rewrite → FastAPI → PostGIS |
| Manual | `curl /api/v1/health` with DB stopped / restarted | 503 `degraded` → 200 `ok`; data persisted across container removal |

### Known limitations / follow-ups

- Feasibility report PDF is not in the repository; scope taken from `CLAUDE.md`/`AGENTS.md`.
- PWA uses SVG icons only and a no-op service worker; PNG icons, install prompts and an offline
  strategy are Phase 7 work.
- PostGIS minor version follows the PGDG apt repository (3.7.0 when built); rebuilding the image
  later may pick up a newer 3.x.
- `eslint@9.39.5` is flagged deprecated upstream; kept because it is the version
  `create-next-app` 16.4.6 pairs with `eslint-config-next`. Upgrade to ESLint 10 only with
  approval and a compatibility check.
- TypeScript 5.9.3 kept (TypeScript 7 is available but not yet validated with Next.js here).

## 2026-12-01 — Phase 1.1: Security & reproducibility audit ✅ (MVP infrastructure)

Scope: supply chain, lockfiles, install scripts, bootstrap integrity, filesystem boundary, Git
hygiene, Docker exposure/reproducibility. No dependency was upgraded or downgraded, no
force-fix command was used, and no commits were made. Decisions: ADR 0002. Policy: "Dependency
security policy" in `CLAUDE.md` and `AGENTS.md`.

### Findings and resolutions

| # | Severity | Finding | Resolution |
| --- | --- | --- | --- |
| F1 | High | No release cooldown, trust policy, exotic-source block or build-script allow-list for npm deps | `pnpm-workspace.yaml`: `minimumReleaseAge: 10080` (strict), `trustPolicy: no-downgrade`, `blockExoticSubdeps`, `trustLockfile: false`, `strictDepBuilds` + explicit `allowBuilds`. Verified effective; a typo key fails with `ERR_PNPM_UNRECOGNIZED_WORKSPACE_SETTINGS` |
| F2 | Medium | 100 locked npm entries (99 packages) were published < 7 days before the audit | Versions kept unchanged; exact `name@version` `minimumReleaseAgeExclude` entries, all expiring **2026-12-07** (newest publish 2026-11-29T22:53Z) |
| F3 | Medium | Trust policy flags `eslint-import-resolver-typescript@3.10.1` as a "high-risk trust downgrade" | Reviewed: `release-v3` backport, 2025-04-21, same maintainer (`jounqin`) as surrounding releases, no provenance (manual maintenance publish). Dev-only, required by `eslint-config-next@16.4.6`. Exact-version `trustPolicyExclude` with written justification |
| F4 | Medium | `apps/web/package.json` used `^` ranges | Set to the exact already-locked versions; `savePrefix: ""`. Lockfile: 21 specifier lines changed; all 707 resolved packages/snapshots identical |
| F5 | Medium | Lockfiles could be rewritten implicitly (`pnpm install`, `uv run` auto-lock) | `frozenLockfile: true`, `verifyDepsBeforeRun: error`, `UV_LOCKED=1` (verified: `pnpm add` without `--no-frozen-lockfile` fails; stale deps block `pnpm run`) |
| F6 | Medium | Bootstrap installed uv (pip) and pnpm (npm) without pinned hashes; pnpm's npm package has pre/postinstall scripts | `scripts/tool-locks/`: uv via `pip --require-hashes --only-binary=:all: --no-deps` (18 wheel sha256s); pnpm via `npm ci --ignore-scripts` from a committed `package-lock.json` (17/17 integrities match `pnpm-lock.yaml`). Tampered-hash negative test rejected |
| F7 | Medium | `pnpm dlx`/`create` ignore the workspace policy and fell back to home-directory store/cache/state (cause of Phase 1's stray `~/Library/pnpm`, `~/.local/state/pnpm`) | `scripts/env.sh` now sets `PNPM_HOME` and pnpm store/cache/state/global dirs inside the repo plus policy env vars. dlx still does **not** enforce the cooldown (see R1), so the policy forbids ad-hoc executors |
| F8 | Medium | Makefile `export`ed every `.env` variable (DB password/URLs) to all tools (pnpm, Next.js, Playwright) | Only `WEB_PORT`, `API_PORT`, `API_INTERNAL_URL` exported (verified: 0 secret vars in recipe env); `TEST_DATABASE_URL` passed explicitly to DB tests |
| F9 | Medium | `.gitignore` did not cover keys/certs, credential JSON, `.npmrc`, DB dumps/backups | Added; `scripts/check-git-hygiene.sh` (`make audit-git`) checks 37 must-ignore paths, must-track files, forbidden file types, files > 2 MB, `.env` secret values in committable files (without printing them) and generic token patterns. Negative test detected a planted password |
| F10 | Low | `.env` created world-readable (0644) | Now 0600; `make env` uses `umask 077` |
| F11 | Low | Docker base image and PostGIS packages unpinned (tag + latest apt) | Base pinned by index digest `sha256:64c8b0d3…`; PostGIS/GEOS/PROJ/GDAL pinned to exact PGDG versions; rebuild reproduced PG 18.7 / PostGIS 3.7.0 / GEOS 3.15.1 / PROJ 9.9.0; `no-new-privileges`; image tag `mealmind-postgis:18.7-postgis3.7.0` |
| F12 | Low | `CORS_ORIGINS=*` would, with credentials enabled, reflect any origin | Settings validation rejects wildcard origins (+3 tests) |

Verified as already correct:
- All 707 npm lockfile entries resolve from `registry.npmjs.org` with sha512 integrity, with no git, tarball or path sources.
- All 56 PyPI packages come from `pypi.org/simple` with sha256 hashes and wheels (no source builds).
- No installed npm package runs pre/post/install scripts; `sharp` and `unrs-resolver` stay explicitly denied.
- `httpx2`/`httpcore2` are published by PyPI Trusted Publishing from `pydantic/httpx2`.
- The DB port is bound to `127.0.0.1:5433`.
- The API and web dev servers bind to `127.0.0.1`.
- PostgreSQL uses `scram-sha-256`.
- No secrets in committed files.
- Recipes don't echo commands.

### Vulnerability scans (2026-12-01)

| Tool | Scope | Result |
| --- | --- | --- |
| `pnpm audit` | all npm deps (prod + dev) | No known vulnerabilities |
| `uv audit --locked` (OSV) | 56 Python packages | No known vulnerabilities, no adverse project statuses |
| Docker image scan | — | **Not performed** (no scanner available without an account; see R6) |

### Verification rerun after the audit

| Check | Result |
| --- | --- |
| `make install` | lockfile passes supply-chain policies; `uv sync --locked` OK |
| `make lint` | ESLint 0 warnings, Prettier clean, Ruff clean (51 files formatted) |
| `make typecheck` | tsc strict pass; mypy strict: 37 files, no issues |
| `make test` | API 21 passed (4 DB tests skipped by design), ML 4 passed, Vitest 7 passed |
| `make test-db` | 4 passed against `mealmind_test` |
| `make migrate` / `alembic` | at `0001 (head)`; data persisted across the image rebuild |
| `make build` | Next.js production build succeeded |
| `make e2e` | 8 passed (desktop + Pixel 7), incl. browser → Next rewrite → FastAPI → PostGIS |
| `make audit` | all steps passed; git hygiene OK (113 committable files) |
| Clean bootstrap | `.tools/` reinstalled from hash-pinned locks; idempotent second run |

### Unresolved risks / follow-ups

- **R1 — `pnpm dlx` ignores the cooldown.** pnpm 12.25.1 `dlx` installed a 5-day-old version even
  with workspace, environment and CLI cooldown settings and a fresh cache/store. Mitigated by
  policy only (no ad-hoc executors).
- **R2 — Python cooldown not enforced by tooling.** `uv` supports `exclude-newer = "7 days"`, but
  enabling it changes `uv.lock` metadata, so it's deferred pending approval. Six locked packages
  are < 7 days old: coverage 7.18.0, httpcore2 2.17.0, httpx2 2.17.0, narwhals 2.30.0,
  pandas 3.1.2, uvicorn 0.55.0. All are ≥ 7 days old by 2026-12-07.
- **R3 — Temporary exceptions.** Delete the `minimumReleaseAgeExclude` list after 2026-12-07,
  then run `make audit-deps`. The pinned tools are young too: uv 0.13.10 (published
  2026-11-24T21:00Z) and pnpm 12.25.1 (2026-11-29T22:38Z). Both clear the cooldown by
  2026-12-07.
- **R4 — Trust exception** for `eslint-import-resolver-typescript@3.10.1` (reviewed, dev-only).
  Re-review whenever `eslint-config-next` changes.
- **R5 — `eslint@9.39.5` is deprecated upstream** (no known vulnerability). Upgrading needs approval.
- **R6 — Docker image:** only the main geospatial packages are version-pinned. Other Debian
  transitive packages follow the pinned base image's apt state at build time, and there's no
  Debian snapshot pinning. PGDG may remove pinned versions; the build then fails loudly. The
  image hasn't been vulnerability-scanned.
- **R7 — Docker-managed storage outside the repo** (images ~737 MB each, build cache, container
  layer, network, `~/.docker/buildx/activity`). This is unavoidable and documented in
  `docs/ARCHITECTURE.md` §4. The superseded local image `mealmind-postgis:18-3` remains in
  Docker storage. The user can remove it with `docker image rm mealmind-postgis:18-3`.
- **R8 — Phase 1 leftovers outside the repo**, not deleted per instructions:
  `~/Library/pnpm/` (2.5 MB), `~/.local/state/pnpm/pnpm-state.json`,
  `~/Library/Preferences/create-next-app-nodejs/`. No new writes were observed outside the repo
  during this audit, apart from Docker's own files.
- **R9 — Minor:** `make migrate-test` passes the test DB URL on the command line (visible to local
  `ps`). API docs are enabled by default, and `/api/v1/health` reveals version/environment.
  Revisit both before any deployment. `make audit-git` isn't wired to a pre-commit hook
  (no commits exist yet). `uv audit` is marked experimental.

## 2026-12-01 — Phase 2: Database schema, authentication & user management ✅ (MVP)

Covers roadmap rows 2–3 (admin place/menu CRUD moved to row 4). Not started: food-place CRUD,
reviews, maps, recommendations, ML (as instructed). Design: `docs/DATABASE.md`,
`docs/AUTHENTICATION.md`, `docs/API.md`, ADRs 0003–0005.

### Delivered

- **Schema:** 26 normalised tables in migrations `0002` (identity, organisation, DU verification,
  audit), `0003` (catalogue: areas, categories, places with `geography(Point,4326)` + GiST,
  rating summaries, menu items, BDT price history) and `0004` (reviews, reports, moderation,
  preferences, favourites, visits, recommendation runs/items/interactions). 84 CHECK, 44 FK,
  19 UNIQUE constraints; tested downgrades; `alembic check` clean. Migration `0001` unchanged.
- **Auth backend:** Argon2id; DB-backed opaque sessions with idle/absolute expiry, rotation on
  login/password change, revocation (logout, logout-all, per-device, password change, role
  change, suspension); HttpOnly/SameSite cookies with automatic `Secure` + `__Host-` outside
  dev/test; signed, session-bound double-submit CSRF plus Origin/Fetch-Metadata checks;
  PostgreSQL-backed rate limits; RBAC (student/moderator/admin); email-verification
  architecture (hashed single-use tokens, dev outbox); DU-student verification with admin
  approval; audit log.
- **API (`/api/v1`):** 21 new endpoints under `/auth`, `/profile`, `/reference`,
  `/verification`, `/admin/verification-requests`, `/admin/users` with strict request schemas,
  the shared error envelope (documented per endpoint in OpenAPI) and offset pagination.
- **Frontend:** `/login`, `/register`, `/profile/setup`, `/account`, `/account/verification`,
  `/verify-email`, `/admin/verifications`; `AuthProvider` (memory only), `RequireAuth` guard,
  optimistic `proxy.ts` redirects, CSRF-aware API client, accessible form components,
  responsive at 412 px (screenshots checked). shadcn `input/label/card/alert/badge/textarea`
  added via the locked local CLI (`pnpm exec shadcn add`), no new npm packages.
- **Dev data:** `make seed` / `make seed-test` — idempotent, `[DEV]`-labelled synthetic
  departments (4), halls (3) and accounts `dev-{student,moderator,admin}@mealmind.test`
  (`is_synthetic`, password from `.env`, never email- or DU-verified; refuses non-dev envs).
  `make env` now also generates `AUTH_SECRET_KEY` and `SEED_ACCOUNT_PASSWORD`
  (`scripts/ensure_env.py`, values never printed).
- **E2E isolation:** `make e2e` runs against `mealmind_test` with its own API (8100) and
  `.next-e2e` build (3100).

### Dependency and lockfile changes

| File | Change |
| --- | --- |
| `pyproject.toml` | `[tool.uv] exclude-newer = "7 days"` (Python cooldown now enforced) + dated exceptions for 6 Phase-1 versions (remove after 2026-12-08); Ruff: E501 ignored in generated migrations, PT018 in tests |
| `services/api/pyproject.toml` | `argon2-cffi==25.1.0` |
| `uv.lock` | +92 lines: `[options]` (exclude-newer span `P7D` + 6 package dates) and 4 new packages: argon2-cffi 25.1.0, argon2-cffi-bindings 26.2.0, cffi 2.1.1, pycparser 3.12 (all ≥ 7 days old, Trusted-Publishing provenance, wheels only). **No existing version changed or removed.** |
| `pnpm-lock.yaml`, `apps/web/package.json` | **Unchanged** (byte-identical) |

### Verification (2026-12-01)

| Check | Command | Result |
| --- | --- | --- |
| Install | `make install` | lockfile passes supply-chain policies; `uv sync --locked` OK |
| Lint | `make lint` | ESLint 0 warnings, Prettier clean, Ruff clean (93 files) |
| Types | `make typecheck` | tsc strict pass; mypy strict: 75 files, no issues |
| Unit | `make test` | API 47 passed (60 DB tests skipped by design), ML 4 passed, Vitest 31 passed |
| DB integration | `make test-db` | **60 passed** on real PostgreSQL: migration cycle, auth, sessions, CSRF, rate limits, RBAC, verification, constraints, spatial, secret leakage |
| Migrations | `make migrate`, `alembic check` | dev DB at `0004 (head)`; no drift; downgrade to `0001` and back verified |
| Seed | `make seed` (twice) | 10 created, then 10 unchanged |
| Build | `make build` | 10 routes + proxy built |
| E2E | `make e2e` | **20 passed** (10 desktop Chrome + 10 Pixel 7) |
| Security | `make audit` | 0 npm / 0 Python vulnerabilities (60 packages); git hygiene OK (197 files) |

Bugs found and fixed during Phase 2: missing model registration at app/seed entry points, sign-out on a protected page
redirected to `/login?next=…` (new `signed_out` auth state), an orphaned Phase-1 `next-server`
holding port 3100 (stopped).

### Remaining risks / follow-ups

- **No real email provider** (dev outbox only) → no password reset; required before deployment.
- **DU verification needs an offline process** (where/when admins check evidence); the software
  only records decisions.
- Duplicate registration returns `409 email_taken` (account enumeration trade-off, rate-limited).
- Rate limiting is fixed-window per IP/account; no CAPTCHA or MFA. `TRUSTED_PROXY_IPS` must be
  set correctly in any deployment.
- Placeholder default preference weights exist in the schema (labelled); not survey-derived.
- Temporary cooldown exceptions: pnpm list expires 2026-12-07, uv package dates 2026-12-08.
- Outstanding from Phase 1.1: `pnpm dlx` cooldown gap, ESLint 9 deprecation, unscanned Docker
  image, home-directory leftovers for the user to remove.

## 2026-12-01 — Phase 3: Food places, menus & data management ✅ (MVP)

Roadmap row 4a. Not implemented (as instructed): maps, distances/walking routes, student
review submission, recommendation scoring, ML training. Design: ADR 0006, `docs/API.md`,
`docs/DATABASE.md`, `docs/DATA_COLLECTION.md`.

### Delivered

- **Migration `0005`** (reversible): `pg_trgm`; place publication/archival, contact phone,
  `external_ref`, verifier, import provenance; menu dietary info with mandatory source,
  archival, `external_ref`; price-observation natural key; coordinate CHECKs (Bangladesh);
  trigram, public-visibility and confirmed-price partial indexes; new `field_observations` and
  `import_batches` (28 tables total); reference taxonomy (canteen, hall dining, restaurant, café,
  tong shop, street food; 6 meal categories; areas TSC, Nilkhet, Palashi, Shahbagh — names
  only, coordinates to be collected). Migrations `0001`–`0004` untouched.
- **Admin catalogue API** (admin role, CSRF, audit-logged): place CRUD with draft → published →
  archived/restore lifecycle and dated verification; menu-item CRUD/archival; append-only price
  observations (latest becomes current; backdated ones only add history; "mark unknown" keeps
  history); field observations; campus-area management. Coordinates validated against a
  configurable Dhaka box (API) and Bangladesh bounds (DB).
- **Public discovery API:** `/places` (search on place or dish name, area/type/status filters,
  budget/price range on confirmed prices only, deterministic sorts, pagination), place details,
  menus, areas, categories. Drafts/archived places are never exposed (404).
- **Dataset pipeline:** CSV templates (`data/templates/`), single column spec, offline validator
  (`make data-validate`), admin preview/commit with row-level errors, duplicate detection
  (in-file keys/names, name+area vs existing places), all-or-nothing transactions, whole-file
  (SHA-256) and row (`*_ref`) idempotency, original files stored verbatim and downloadable.
  Field guide and data dictionary: `docs/DATA_COLLECTION.md`.
- **Frontend:** `/places` (search, mobile filter toggle, budget presets, skeletons, empty/error
  states, pagination), `/places/[slug]` (dated prices with verified/reported/unknown labels,
  dietary info with source, team-observation summary with disclaimer), `/admin`,
  `/admin/places`, `/admin/places/new`, `/admin/places/[id]` (lifecycle, verification, details,
  menu/price manager with history, observations), `/admin/imports`. Header **Explore** and
  **Manage** links; home search. Checked at 412 px width.
- **Synthetic fixtures:** `data/synthetic/synthetic_{food_places,menu_items}.csv` — 8 `[DEV]`
  places (all 6 types, 4 areas, temporarily/permanently closed, one draft) and 21 items (boundary
  prices, unknown prices, unavailable items, dietary info with source), imported by `make seed`
  through the real pipeline (idempotent). No synthetic hygiene observations.
- **Security:** request-body limit middleware (413), control-character rejection on all text,
  escaped search wildcards, verbatim storage + React escaping (stored-XSS test), raw import
  downloads served as `text/csv` attachments with `nosniff`, synthetic source not offered in the
  admin UI.

### Dependency and lockfile changes

None. `uv.lock`, `pnpm-lock.yaml`, `apps/web/package.json` and `services/api/pyproject.toml` are
unchanged; `shadcn add skeleton` (local locked CLI) added component source only. Root
`pyproject.toml`: Ruff `S608` ignored for migrations (SQL built from constants).

### Verification (2026-12-01)

| Check | Result |
| --- | --- |
| `make install` | lockfile passes supply-chain policies; `uv sync --locked` OK |
| `make lint` | ESLint 0 warnings, Prettier clean, Ruff clean (116 files) |
| `make typecheck` | tsc strict pass; mypy strict: 90 files, no issues |
| `make test` | API 90 passed (93 DB tests skipped by design), ML 4, Vitest 37 |
| `make test-db` | **93 passed** (catalogue CRUD/permissions/lifecycle, discovery filters/budget boundaries/sorting/pagination/search, price history, coordinates, XSS, imports: preview/commit/idempotency/duplicates/row errors/rollback/limits, plus all Phase 2 tests) |
| Migrations | dev + test at `0005 (head)`; `alembic check` no drift; full downgrade/upgrade cycle each DB run |
| `make seed` | catalogue fixtures imported once, then "already imported" |
| `make build` | 18 routes + proxy (two partially prerendered dynamic routes) |
| `make e2e` | **30 passed** (15 desktop + 15 Pixel 7): discovery, budget, search, menus, drafts hidden, admin create→price→publish→re-price→archive, import errors/commit, student 403, all Phase 2 flows |
| `make audit` | 0 npm / 0 Python vulnerabilities; git hygiene OK (252 files) |

Issues found and fixed during Phase 3: closure late-binding bug in the menu import planner
(would have applied the last row's price to every row) — fixed before any test ran; inverted
query-error locations; area counts included permanently closed places; mobile filters hid all
results below the fold (now a toggle); DB tests could not run after E2E seeding (harness now
truncates the test DB first; migration guard kept); several ambiguous E2E selectors and a
navigation race in the admin E2E test; Playwright assertion timeout raised to 10 s after
measuring API latency (~60 ms, ~200 ms at 6 concurrent) versus cold-start contention.

### Remaining risks / follow-ups

- **No real data yet**: area centroids, places, menus and prices must be collected with the
  field guide; discovery currently shows only `[DEV]` fixtures.
- Archive-only model: deletion requests (e.g. an owner asks to be removed) need an admin
  procedure; archived rows remain in the database.
- Imports are capped at 1 MB / 5 000 rows per file and processed synchronously.
- `external_ref` linking of manually created places is manual (admin edit page).
- Hygiene/environment rubric scores depend on collector consistency; inter-rater checks are
  recommended in the guide but not enforced by software.
- Open items from earlier phases remain (email provider, `pnpm dlx` cooldown gap, ESLint 9
  deprecation, unscanned Docker image, home-directory leftovers for the user).

## 2026-12-01 — Phase 4: Maps, location & walking distance ✅ (MVP)

Roadmap row 4b. Not implemented (as instructed): reviews, recommendation scoring, ML training.
Design: `docs/MAPPING.md`, ADR 0007, `docs/API.md`, `docs/DATABASE.md`, `docs/DATA_COLLECTION.md` §2a.

### Delivered

- **Migration `0006`** (reversible): `location_method`, `location_accuracy_m`,
  `location_observed_at` on `campus_areas` and `food_places`; CHECKs (coordinates need a method;
  `synthetic` only on synthetic rows; accuracy 1–500 m); backfill. Earlier migrations untouched.
- **Nearby search** in `GET /places`: `near_lat`/`near_lon` or `near_area`, `radius_m`,
  `max_walk_minutes`, `sort=nearest` (PostGIS `ST_DWithin`/`ST_Distance` on geography, meters,
  deterministic ties); per-item straight-line distance + labelled walking estimate; count of
  places without coordinates; origins rounded to 4 dp, validated against the service box.
- **Walking routes:** `GET /places/{slug}/walking-route`, `GET /routing/status`; provider
  abstraction (`none` default, `openrouteservice` foot-walking, `test_fixture` in tests only);
  https + host allowlist (SSRF), no redirects, 2 MB cap, 5 s timeout, one retry, TTL/LRU cache,
  DB-backed per-minute/per-day provider budgets, per-IP limit; every failure → haversine
  estimate with `fallback_reason` and no geometry.
- **Frontend:** `LocationProvider` (memory only), location selector (GPS after click / map
  pin / surveyed area; denial, insecure page, timeout, outside-area and poor-accuracy messages),
  `/places` list/map toggle, walking chips 5/10/15/20 (estimates), nearest-first default with a
  location, distance rows, map marker preview; place page **Getting there** with provenance,
  routed line only for routed results, estimate text otherwise; admin form requires the
  measurement method with coordinates. Leaflet client-only; tiles only after **Show map**;
  OSM attribution; tile-failure and load-failure states; synthetic markers grey/dashed.
- **Data:** CSV columns `coordinate_method`, `coordinate_accuracy_m` (templates, parser,
  importer, docs); synthetic areas `dev-area-north`/`dev-area-south`; synthetic places marked
  `coordinate_method=synthetic`. No real coordinates were added.
- **Config/docs:** `.env.example` routing/map variables; Makefile passes only
  `NEXT_PUBLIC_MAP_TILE_URL`/`NEXT_PUBLIC_MAP_ATTRIBUTION` to Next.js; `docs/MAPPING.md` (new),
  ADR 0007, README, API, DATABASE, DATA_COLLECTION, ARCHITECTURE, ROADMAP updated.

### Dependency and lockfile changes

- `apps/web`: `leaflet@1.9.4` (dependency), `@types/leaflet@1.9.22` (dev; 1.9.23 was inside
  the 7-day cooldown). Added with `pnpm add … --no-frozen-lockfile`; `pnpm-lock.yaml` +23 lines,
  additions only, passes the supply-chain policy check. No install scripts. No Python changes
  (`uv.lock` unchanged; routing uses the standard library).

### Verification (2026-12-01)

| Command | Result |
| --- | --- |
| `make lint` | ESLint, Prettier, Ruff check/format — clean |
| `make typecheck` | `tsc --noEmit` strict and mypy strict — clean |
| `make test` | API 115 passed (122 DB tests skipped), ML 4 passed, web 52 passed (9 files) |
| `make test-db` | 122 passed (incl. downgrade → upgrade → `alembic check` cycle) |
| `make migrate` + `alembic check` | at head `0006`; no drift |
| `make build` | Next.js production build succeeded |
| `make e2e` | 44 passed (22 tests × desktop Chrome + Pixel 7), incl. 7 new map/location tests; all tile requests intercepted |
| `make audit` | lockfile policy OK; pnpm audit and uv audit: no known vulnerabilities; git hygiene OK |

### Remaining risks / follow-ups

- **Real routing not verified**: no openrouteservice key was available; routed behaviour is
  tested with a fake transport and the test fixture only. ORS terms/plan limits unverified.
- Walking speed (1.25 m/s) and detour factor (1.3) are assumptions, not campus measurements.
- All coordinates are synthetic; real centroids/entrances must be surveyed (DATA_COLLECTION §2a).
- Route cache is per process; OSM standard tiles are for development/pilot use only.
- Custom `NEXT_PUBLIC_MAP_ATTRIBUTION` is rendered as HTML by Leaflet (operator-controlled
  build value, never user data).
- Geolocation on phones needs HTTPS (LAN `http://` is not a secure context).

## 2026-12-02 — Phase 5: Reviews, moderation, institutions & synthetic demo data ✅ (MVP)

Roadmap row 5. Not implemented (as instructed): recommendation scoring, ML training,
interaction generation. Design: ADR 0008 (institutions), ADR 0009 (reviews/moderation/demo
data), `docs/REVIEWS.md`, `docs/SYNTHETIC_DATA.md`.

### Delivered

- **Migrations (all reversible; earlier ones untouched):** `0007` institutions (DU = id 1),
  institution scoping with composite FKs; `0008` synthetic-dataset provenance
  (`dev_fixture`/`demo`) with consistency CHECKs, `synthetic_dataset_runs`, review fields
  (taste, `withdrawn`, simulated-verification flag, synthetic-never-verified CHECKs), taste
  aggregates, `dismiss_report`, `external_reference` location method; `0009` real DU reference
  geography from OpenStreetMap (13 neighbourhood/landmark areas, 17 halls — 14 with points,
  46 departments/institutes).
- **Reviews API:** create/edit (PUT upsert), withdraw, list with sorting/pagination, rating
  summary (mean + count per dimension, distribution, verified/synthetic counts), history,
  reporting; eligibility (confirmed email; synthetic accounts never on real places), rate
  limits, link/repetition/duplicate-comment spam filters; per-place aggregate recalculation.
- **Moderation:** queue (open/held and hidden), hide/restore/dismiss with mandatory reasons,
  immutable moderation actions + audit log, auto-hold at 3 reports, institution-scoped staff,
  no self-moderation.
- **Institutions:** registration, profiles, verification requests/queues, catalogue
  (public and admin), imports and reference lists scoped by institution; `GET /deployment`.
- **Demo dataset:** deterministic generator (seed 20261201, version 1.0.0): 80 fictional places
  over 12 real hubs, 600 menu items, 1,011 price observations, 44 field observations, 250
  students + preference profiles, 2,000 reviews, 28 reports; `make seed-demo` (idempotent,
  transactional), `make demo-reset` (demo rows only; refuses if real data depends on them),
  `make demo-stats`; `DEMO_MODE` (rejected in staging/production); production never shows
  synthetic rows.
- **Frontend:** design tokens (forest green / warm ivory / charcoal, light + dark), demo banner,
  phone bottom navigation, redesigned home page, rating chips in lists, place-page reviews
  section (summary, distribution, category scores, list, 30-second form, reporting, empty/
  loading/error states), `/account/reviews`, `/admin/moderation`, `/about/data`; demo places
  show a "Demo" badge instead of `[DEV]`; walking-time chips appear once a location is chosen.
- **Docs:** CLAUDE.md and AGENTS.md (synthetic-data strategy, dataset separation, reference
  geography, institutions), new `docs/REVIEWS.md`, `docs/SYNTHETIC_DATA.md`, ADR 0008/0009;
  README, API, DATABASE, ARCHITECTURE, ROADMAP, DATA_COLLECTION updated; `.env.example` and
  Makefile (`seed-demo`, `demo-reset`, `demo-stats`).

### Dependency and lockfile changes

None. `pnpm-lock.yaml`, `uv.lock` and both package manifests are unchanged (generator uses the
Python standard library).

### Verification (2026-12-02)

| Command | Result |
| --- | --- |
| `make lint` | clean |
| `make typecheck` | tsc strict + mypy strict clean |
| `make test` | API 122 passed (151 DB tests skipped), ML 4 passed, web 59 passed (10 files) |
| `make test-db` | 151 passed (incl. downgrade → upgrade → `alembic check`) |
| `make migrate` + `alembic check` | head `0009`, no drift; dev DB round-trip 0009 → 0006 → 0009 OK |
| `make build` | succeeded |
| `make e2e` | 53 passed (desktop Chrome + Pixel 7), incl. new review/moderation/bottom-nav tests |
| `make audit` | lockfile policy OK, no known vulnerabilities, git hygiene OK |
| Screenshots | desktop 1280 px and Pixel 7 in demo mode inspected (home, places, place, reviews, data page) |

### Remaining risks / follow-ups

- OSM points are approximate feature locations, not entrances; three halls have no point and
  recently renamed halls are not yet listed.
- Demo ratings are slightly optimistic and comments templated (see SYNTHETIC_DATA §6).
- Auto-hold after 3 reports could be abused by coordinated accounts (mitigated by email
  confirmation and rate limits; moderators can restore).
- Student data-correction requests and ~10,000 recommendation interactions are still to do.
- The DATABASE.md column dictionary was not regenerated; Phase 5 columns are listed in its
  summary section.

## 2026-12-02 — Phase 6: Explainable weighted recommendation engine ✅ (MVP)

Roadmap row 6. Not implemented (as instructed): ML training, learned weights, interaction
generation. Design: `docs/RECOMMENDATIONS.md`, ADR 0010.

### Delivered

- **Engine** (`modules/recommendations/scoring.py`, pure): `S = Σ w·component` with P, D, Q, H,
  E, R in [0, 1]; Bayesian averaging (k = 5) toward a midpoint-shrunk institution prior; team
  checklist visits count as 2 ratings in H/E and are reported separately; missing ratings use
  the typical value (never zero); unknown prices excluded unless requested; no starting point
  → distance weight redistributed; confidence from rating evidence only; deterministic ties.
- **Hard filters** (counted per reason): closed, unknown prices, budget, vegetarian, explicit
  walking limit, mode rules (exclusions need ≥ 3 ratings).
- **Six modes** with documented emphasis blends and rules: best overall, cheapest acceptable,
  best value (adds value-for-money ratings), closest acceptable (needs origin), best quality
  within budget (no flexibility, stronger shrinkage), hygiene-focused.
- **Preferences**: cohort default weights (distance:hygiene from the pilot survey's 4.10:4.00,
  quality above distance, rest engineering assumptions); 0–5 importance sliders normalized to
  weights summing to 1; budget, flexibility, comfortable walk, usual area, vegetarian.
- **Explanations** from stored numbers only (price, distance "estimate, not a walking route",
  quality/hygiene/environment/reviews with counts, "not an official inspection", missing data).
- **API**: recommendations, modes, single-place score/eligibility, stored runs and
  explanations, feedback, preferences, recommendation-history consent; institution-scoped,
  dataset-aware; runs and feedback stored only with the `interaction_logging` consent and never
  with precise coordinates; snapshot cache invalidated by a change token (moderation, edits,
  prices); `private, no-store` for personalised responses.
- **Migration `0010`**: preference budget flexibility, cohort-default server defaults, run
  institution/mode/origin kind.
- **Frontend**: `/recommendations` (mode chips, situation panel collapsible on phones,
  importance sliders, ranked cards with match score, confidence label, expandable factor
  breakdown, feedback), `/account/preferences`, home "Recommended for you", place-page "How it
  matches you"; "For you" in header and phone navigation.
- **Evaluation** (`make rec-eval`, synthetic, leave-one-student-out): NDCG@10 0.979 (own
  weights, optimistic upper bound), 0.931 (cohort defaults) vs highest-rated 0.853, nearest
  0.757, cheapest 0.461, random 0.401 — labelled synthetic, not real-world accuracy.
- Also fixed: moderation actions stamped with wall-clock time (stable history order within one
  transaction); rating-summary `updated_at` uses `clock_timestamp()`.

### Dependency and lockfile changes

None (manifests and lockfiles unchanged).

### Verification (2026-12-02)

| Command | Result |
| --- | --- |
| `make lint` / `make typecheck` | clean / tsc strict + mypy strict clean |
| `make test` | API 147 passed (161 DB tests skipped), ML 4, web 65 (11 files) |
| `make test-db` | 161 passed (incl. migration cycle to `0010` + `alembic check`) |
| `make migrate` | head `0010`, no drift |
| `make build` | succeeded |
| `make e2e` | 61 passed (desktop + Pixel 7), incl. 4 new recommendation tests |
| `make audit` | no known vulnerabilities; git hygiene OK |
| `make rec-eval` | deterministic report written to `artifacts/reports/` |
| Screenshots | demo mode, desktop 1280 px and Pixel 7: recommendations, expanded breakdown, home teaser |

### Remaining risks / follow-ups

- Synthetic evaluation only; the own-weights row is optimistic by construction.
- Price suitability counts drinks/snacks, which can make places look cheaper than their meals.
- Mode parameters (α, thresholds, k) are documented assumptions, not fitted.
- Snapshot cache is per API process; each process rebuilds after changes (cheap at this scale).

## 2026-12-03 — Phase 7: ML personalisation and learned recommendation ranking ✅ (synthetic data)

Roadmap row 7. All results come from **synthetic** data and are not evidence of real-world
accuracy. Design: `docs/ML_ARCHITECTURE.md`; results: `docs/ML_EVALUATION.md`.

### Delivered

- **Interactions.** `demo/interactions.py` (v1.0.0, seeded):
  - 1,000 sessions / 10,000 impressions by all 250 demo students, logged by the Phase 6 engine
    with 3/10 random exploration slots and position bias;
  - events: 1,761 clicks, 840 visit intentions, 244 saves (favourites), 271 helpful, 145 not
    helpful, 104 too far, 9 too expensive, 167 dismissals;
  - hidden traits (revealed weights with a documented stated-vs-revealed tilt, category affinity,
    non-linear price/distance sensitivity, habit);
  - stored by `make seed-demo` as `demo` rows; hidden traits are never stored.
- **Migration `0011`.**
  - `ml_model_activations` (institution-scoped, pinned SHA-256, append-only);
  - `recommendation_runs.ranker` / `model_version`;
  - `is_synthetic` / `synthetic_dataset` on runs, interactions and favourites (backfilled);
  - interaction type `visit_intent`.
  - Earlier migrations untouched; downgrade tested.
- **Features.** 60 columns in 13 explanation groups plus preferences, one function shared by
  training and serving, with documented normalisation, missing data and monotone direction.
  Leakage controls: prefix-only history, leave-one-student-out reviews and popularity,
  user-grouped splits, warm-start candidates exclude previously shown places.
- **Models.**
  - Families: Random Forest, Gradient Boosting, HistGradientBoosting (pointwise) and a pairwise
    logistic (RankNet-style) ranker.
  - Monotonic domain constraints (L-BFGS-B sign bounds / `monotonic_cst`); GB is unconstrained
    and comparison-only.
  - Selection on validation students; refit on train + validation; single test evaluation plus
    5-fold user-grouped CV.
  - Position propensity estimated from the exploration slots, used for IPS-corrected logged
    metrics.
  - **Selected: monotone pairwise logistic (C = 0.1).**
- **Model management.**
  - `artifacts/models/<version>/` (model, manifest with provenance/config/seed/metrics/timestamp/
    hash, evaluation JSON/markdown);
  - `make ml-train / ml-models / ml-activate / ml-deactivate / ml-rollback / ml-real-check`;
  - trusted loading (path confinement + hash = manifest = database pin), rollback, kill switch
    `ML_RANKING_ENABLED`;
  - synthetic models are refused in staging/production.
- **API.**
  - `ranker=auto|ml|weighted` on `/recommendations` (best overall only) with `ranker` info and
    per-item `ml` output: ML match, confidence, measured occlusion factor effects with stored
    facts, formula rank;
  - `GET /recommendations/model`, `/admin/ml/models[/{version}]`, `POST /admin/ml/activation`,
    `POST /admin/ml/rollback`;
  - feedback `visit_intent`; `save` creates a favourite;
  - consented history only; 14 explicit fallback reasons.
- **Frontend.**
  - For You: ML indicator with a synthetic notice, Personalised/Formula switch, clear fallback
    notice;
  - cards: ML match, "Why it matches you", factor-effect panel plus the unchanged formula table,
    *I'll go here* / *Save*;
  - admin `/admin/ml` research dashboard: versions, serving status, CV comparison with CIs, all
    methods per protocol, feature importance, per-student results, selection trials, history,
    activate/turn off/roll back with a required reason; all labelled synthetic.

### Results (synthetic, 5-fold user-grouped CV, 250 students; NDCG@10, ML vs. weighted baseline)

| Protocol | ML | Baseline | Difference [95 % CI] |
| --- | --- | --- | --- |
| Cold start | 0.902 | 0.903 | −0.001 [−0.008, +0.008] (no difference) |
| Warm start | 0.831 | 0.811 | **+0.020 [+0.009, +0.031]** |
| Logged slates judged by hidden utility | 0.911 | 0.895 | **+0.016 [+0.011, +0.021]** |
| Logged clicks, IPS-corrected | 0.682 | 0.690 | −0.008 [−0.021, +0.004] (no difference) |

On the single test split, the trees (HGB 0.821, RF 0.751, GB 0.710 cold-start NDCG@10) are worse
than both the baseline (0.892) and the pairwise model (0.894). Rejected variants:
- position as a feature;
- IPS-weighted training;
- the unconstrained linear model (wrong-signed hygiene/distance/value weights).

### Dependency and lockfile changes

None. `uv.lock`, `pnpm-lock.yaml` and all package manifests are unchanged; scikit-learn 1.9.1,
SciPy, NumPy and joblib were already locked. Root `pyproject.toml`: Ruff naming ignores for
scikit-learn-style `X` matrices in ML code and tests; mypy `scipy.*` without stubs.

### Verification (2026-12-03)

| Command | Result |
| --- | --- |
| `make lint` | ESLint, Prettier, Ruff check/format clean |
| `make typecheck` | tsc strict + mypy strict (144 files) clean |
| `make test` | API 168 passed (171 DB tests skipped), ML 27 passed, Vitest 73 passed (12 files) |
| `make test-db` | 171 passed (incl. migration cycle to `0011` + `alembic check`) |
| `make migrate` / `alembic check` | head `0011`, no drift |
| `make seed-demo` (twice) | generated, then unchanged (idempotent) |
| `make ml-train` | `ranker-20261203-104057-pairlr`, gate passed, about 85 s |
| `make build` | succeeded (`/admin/ml` included) |
| `make e2e` | 67 passed, 1 skipped (phone-only test on desktop, by design), desktop Chrome + Pixel 7, incl. 6 new ML tests |
| `make audit` | lockfile policy OK; 0 npm / 0 Python vulnerabilities (60 packages); git hygiene OK (369 files) |
| `make ml-real-check` | not enough real consented data (expected; never trains) |
| Screenshots | desktop 1280 px + Pixel 7: For You, expanded card, formula switch, admin dashboard (`.tmp/screenshots/phase7/`) |

### Remaining risks / follow-ups

- **The gain is a synthetic result** and depends on the simulator's assumed stated-vs-revealed
  gap. Real gains could be smaller, absent or different.
- **Logged-click offline metrics favour the incumbent policy**; IPS reduces this but needs more
  exploration data. Promoting a real-data model needs an online test.
- **Little personal history** (about 4 sessions per student): history features contribute
  almost nothing. Cold start shows no improvement over the formula.
- **Popularity on dev/E2E data**: features sit at their priors there (no logs).
- **One incident**: during screenshot capture, a URL-encoding bug wrote 8 PNGs to a stray
  directory outside the repository (`/Users/farhanaalam/Code/IP%20Project/`). It was fixed and the
  screenshots were regenerated inside `.tmp/`. The stray directory was left for the user to
  remove.

## 2026-12-04 — Phase 8: Product redesign and Android PWA ✅

Design docs:
- `docs/DESIGN_DIRECTION.md` — three directions compared; "Tong Stall" selected;
- `docs/DESIGN_SYSTEM.md`, `docs/UI_UX.md`, `docs/UI_REVIEW.md` (visual review log);
- `docs/PWA.md`;
- ADR 0011 (design skill provenance).

### Delivered

- **Design skill.** Anthropic `frontend-design` vendored to `.claude/skills/frontend-design/`:
  - source `github.com/anthropics/skills`, commit `6e83444f…` (GitHub-verified signature,
    verified anthropic.com organisation), Apache-2.0;
  - two plain-text files with no scripts, network instructions or credential access;
  - its plan → review → build → critique process was followed.
- **Design system.**
  - Tokens: ink indigo, white/canvas, turmeric, teal, leaf, rickshaw red.
  - Type: self-hosted Bangla + Latin Baloo Da 2 and Hind Siliguri (OFL).
  - The price ticket.
  - Restyled shadcn primitives (6 px radius, 40 px controls, AA borders).
  - New components: category marks, logo mark, licensed photo component, toasts.
- **Student experience.**
  - Home: task beside the real TSC tea-stall photo, dish search rail, live top-3 with tickets,
    honest rules.
  - Explore: sticky filter panel, scannable rows.
  - Place details:
    - identity band;
    - decision aids in a side column, first on phones;
    - per-item **price history** (new public API);
    - **Save place**.
  - For You: featured top pick plus compact ranked rows, ranker switch, fallback notice.
  - Account: tabs and the new **Saved places** page (new favourites API).
  - `/about/credits`.
- **Admin experience.** Separate dark staff header and side navigation (student footer and
  bottom bar hidden); role-aware; live overview from real paged totals; existing workflows at
  full width.
- **Imagery.** Eleven licensed Wikimedia Commons photos of Bangladeshi dishes and campus tea
  stalls (CC BY / BY-SA), resized locally with `sips`, alt text, per-photo credits, never used
  as a specific place's photo.
- **PWA.**
  - Manifest: id, `start_url`, standalone + `minimal-ui`, colours, shortcuts.
  - Icons: PNG 192/512, maskable 512, Apple touch icon, favicon.
  - Safe areas and `viewport-fit=cover`.
  - Service worker: versioned, static-only caching, `/api/*` and HTML never cached;
    self-contained `offline.html`.
  - Update toast with user-initiated reload; offline/online toasts.
- **Accessibility.** Skip link; AA text contrast (lowest 5.0:1); control borders 3.4:1;
  reflow at 360–1440 px; reduced motion.

### API additions (no migration)

- `GET /places/{slug}/menu/{item_id}/prices` — public price history, no internal notes.
- `GET/PUT/DELETE /me/favorites[/{slug}]` — saved places; private, CSRF, provenance.

### Dependency and lockfile changes

None. `pnpm-lock.yaml`, `uv.lock` and all package manifests are unchanged; no `npx`/`dlx`.

New committed binary assets:
- fonts (384 KB, OFL licences included);
- photos (4.6 MB, each < 600 KB);
- icons.

### Verification (2026-12-04)

| Command | Result |
| --- | --- |
| `make lint` / `make typecheck` | clean / tsc strict + mypy strict (145 files) clean |
| `make test` | API 168 passed (174 DB tests skipped), ML 27, Vitest 82 (13 files; +9 Phase 8: service-worker rules, manifest, ticket, toasts, admin nav roles, saved places, credits) |
| `make test-db` | 174 passed (+3: price history scope and privacy, favourites flow, favourites privacy) |
| `make migrate` / `alembic check` | head `0011`, no drift |
| `make build` | succeeded |
| `make e2e` | 74 passed, 2 skipped by design, twice in a row; +4 new (PWA manifest/icons, service-worker control and safe offline caching, skip link, overflow sweep at 6 widths); all Phase 1–7 E2E unchanged and passing |
| `make audit` | lockfile policy OK, 0 npm / 0 Python vulnerabilities, git hygiene OK (439 files) |
| Visual QA | 54 final screenshots (1440, 1280, 768, 412, 390, 360 px) in `.tmp/screenshots/phase8/`; 14 iterations logged in `UI_REVIEW.md` |

### Remaining issues

- **No physical-device test.** PWA installation was verified by automated checks in desktop
  Chrome and Pixel 7 emulation only.
- **Admin tables on phones.** They scroll horizontally rather than stacking.
- **Dark mode.** Tokens exist; no toggle.
- **Photos.** Each is illustrative and CC BY-SA. Any redistribution of resized copies must
  keep the attribution.
- **Real data.** Real place names and real data may reveal wrapping or density issues not seen
  with synthetic names.
