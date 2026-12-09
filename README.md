# MealMind

Student-focused food discovery and recommendation platform for University of Dhaka (DU)
students — Internet Programming Lab, **Team 404 Not Found**.

> **Status: Phase 8 complete** — student accounts and DU verification (Phase 2), food-place
> discovery with budget filters and dated BDT prices, admin catalogue management and CSV
> imports (Phase 3), maps and walking estimates (Phase 4), student reviews with moderation, an
> institutions layer and a synthetic demonstration dataset (Phase 5), **explainable
> weighted recommendations** with six modes, adjustable preferences and factor-level
> breakdowns (Phase 6), a personalised learned ranking feature with weighted fallback
> (Phase 7), and a full product redesign with an installable Android PWA (Phase 8). Ten
> extended features approved on 2026-12-09 are also built: canteen demand prediction and a
> canteen manager dashboard, meal intentions, meal combos, place comparison, healthy food,
> live crowd, hall and department picks, a budget planner and a rule-based food assistant
> (ADRs 0012–0021). All places, students, reviews and interactions in the repository are
> synthetic; survey numbers are aggregates of 51 surveyed DU students (convenience sample).
> See [docs/ROADMAP.md](docs/ROADMAP.md) and [docs/PROGRESS.md](docs/PROGRESS.md).

Project rules live in [`CLAUDE.md`](CLAUDE.md) and [`AGENTS.md`](AGENTS.md). Further docs:
[architecture](docs/ARCHITECTURE.md) · [database schema & ER diagram](docs/DATABASE.md) ·
[authentication & security](docs/AUTHENTICATION.md) · [API contracts](docs/API.md) ·
[field data collection & import guide](docs/DATA_COLLECTION.md) ·
[maps, location & walking distance](docs/MAPPING.md) ·
[reviews & moderation](docs/REVIEWS.md) · [synthetic data](docs/SYNTHETIC_DATA.md) ·
[recommendations](docs/RECOMMENDATIONS.md) ·
[learned ranking](docs/ML_ARCHITECTURE.md) · [ranking evaluation](docs/ML_EVALUATION.md) ·
[design direction](docs/DESIGN_DIRECTION.md) · [design system](docs/DESIGN_SYSTEM.md) ·
[UI/UX](docs/UI_UX.md) · [PWA](docs/PWA.md) · [UI review](docs/UI_REVIEW.md) ·
[ADRs](docs/adr/).

## Fixed technology stack

| Concern | Technology |
| --- | --- |
| Web / PWA | Next.js 16 (App Router), React 19, TypeScript (strict) |
| UI | Tailwind CSS 4, shadcn/ui (base-nova, Base UI primitives), Lucide icons |
| API | Python 3.13, FastAPI, Pydantic v2, pydantic-settings |
| Database | PostgreSQL 18 + PostGIS 3 (Docker Compose) |
| Persistence | SQLAlchemy 2.x (psycopg 3), Alembic |
| ML | scikit-learn, pandas, NumPy, joblib |
| Tests | Vitest + React Testing Library, Playwright, pytest |
| Quality | ESLint, Prettier, Ruff, mypy (strict) |
| Tooling | pnpm (workspace), uv (workspace), Docker Compose, GNU Make |

The stack is locked; see `CLAUDE.md` before changing anything.

## Prerequisites

Only these system tools are required (they are used read-only; nothing is installed globally):

- **Node.js ≥ 22.12** (verified with 26.10.0) and its bundled `npm`
- **Python 3.13** (`python3` on `PATH`)
- **Docker** with Compose v2 (Docker Desktop on macOS; must be running)
- `make`, `git`, `openssl`, `curl` (pre-installed on macOS)

`pnpm` and `uv` do **not** need to be installed: `make bootstrap` installs the pinned versions
into `.tools/` inside the repository, verified against the hash-pinned locks in
`scripts/tool-locks/`. All caches and tool state (npm, pnpm, uv, pip, Playwright browsers, Ruff,
mypy) are redirected into the repository by `scripts/env.sh`.

Docker is the exception: images, build cache and container layers live in Docker Desktop's own
storage outside the repo (see `docs/ARCHITECTURE.md` §4). The database data itself stays in
`.data/postgres`.

**Dependencies are policy-controlled.** Read "Dependency security policy" in `CLAUDE.md` before
adding or updating any package. In short: versions at least 7 days old, exact versions, frozen
lockfiles, reviewed build scripts, no `pnpm dlx`/`npx`, and a passing `make audit`.

## First-time setup

```bash
cd "/Users/farhanaalam/Code/IP Project/MealMind"

make setup         # 1. pnpm + uv into .tools/  2. .env with generated local secrets  3. install deps
make e2e-install   # optional: Playwright Chromium into .cache/ms-playwright (~200 MB)
make db-up         # build/start PostgreSQL + PostGIS, wait until healthy
make migrate       # apply Alembic migrations 0001-0004 (dev database)
make seed          # SYNTHETIC [DEV] departments, halls, 3 test accounts, 8 places + 21 menu items (idempotent)
```

To use `pnpm`/`uv` directly in your shell, run `source scripts/env.sh` first.

## Start and stop

```bash
make dev           # starts DB (if needed), API and web together; Ctrl-C stops API + web
make stop          # stops the database container (data persists in .data/postgres)
```

Or run each part in its own terminal:

```bash
make db-up         # database
make api           # FastAPI with auto-reload
make web           # Next.js dev server
```

### Local URLs

| What | URL |
| --- | --- |
| Web app | http://127.0.0.1:3000 |
| Food discovery | http://127.0.0.1:3000/places · e.g. http://127.0.0.1:3000/places?budget=80 |
| Admin: places & menus / imports | http://127.0.0.1:3000/admin/places · http://127.0.0.1:3000/admin/imports |
| Register / sign in | http://127.0.0.1:3000/register · http://127.0.0.1:3000/login |
| Account settings / verification | http://127.0.0.1:3000/account · http://127.0.0.1:3000/account/verification |
| Admin DU-verification review | http://127.0.0.1:3000/admin/verifications (moderator/admin) |
| API health (readiness, DB + PostGIS) | http://127.0.0.1:8000/api/v1/health |
| API liveness | http://127.0.0.1:8000/api/v1/health/live |
| Swagger UI | http://127.0.0.1:8000/api/docs |
| ReDoc | http://127.0.0.1:8000/api/redoc |
| OpenAPI JSON | http://127.0.0.1:8000/api/v1/openapi.json |
| API via the web origin (rewrite) | http://127.0.0.1:3000/api/v1/health |
| PostgreSQL | `127.0.0.1:5433` (db `mealmind`, test db `mealmind_test`; credentials in `.env`) |

Ports are configurable in `.env` (`WEB_PORT`, `API_PORT`, `POSTGRES_PORT`).

## Command reference

Run `make help` for the full list.

| Command | Purpose |
| --- | --- |
| `make setup` | Bootstrap tools, create `.env`, install dependencies |
| `make install` | Install from lockfiles (`pnpm-lock.yaml`, `uv.lock`) |
| `make dev` / `make api` / `make web` | Run the stack / API only / web only |
| `make db-up` / `make db-down` / `make db-status` / `make db-logs` / `make db-psql` | Database lifecycle |
| `make db-reset CONFIRM=1` | **Destructive**: delete local database data |
| `make migrate` / `make migrate-test` | Apply migrations to dev / test database |
| `make migration m="message"` | Autogenerate a new Alembic revision |
| `make migrate-history` | Show migration history and current revision |
| `make seed` / `make seed-test` | Idempotent `[DEV]` test fixtures into the dev / test database |
| `make rec-eval` | Evaluate the recommendation engine vs baselines on SYNTHETIC data → `artifacts/reports/` |
| `make seed-demo` / `make demo-reset` / `make demo-stats` | Deterministic demo dataset (80 places, 600 items, 250 students, 2,000 reviews, 10,000 simulated recommendation impressions) / remove only demo rows / print its statistics; show it with `DEMO_MODE=true` |
| `make ml-train` | Train and compare learned rankers on SYNTHETIC data → `artifacts/models/<version>/` + `artifacts/reports/ml_evaluation_synthetic.*`; activates it if it passes the gate (`reuse=1` reuses an identical version) |
| `make ml-models` / `make ml-activate version=…` / `make ml-deactivate` / `make ml-rollback` | List versions / activate / turn learned ranking off / re-activate the previous version |
| `make ml-real-check` | Count REAL consented interaction data vs. the minimum for a real-data experiment (never trains) |
| `make data-validate kind=… file=…` | Offline check of a dataset CSV against its template (no DB) |
| `make lint` | ESLint, Prettier check, Ruff lint + format check |
| `make format` | Prettier + Ruff auto-fix/format |
| `make typecheck` | `tsc --noEmit` (strict) + mypy (strict) |
| `make test` | Unit tests: API pytest, ML pytest, Vitest (no DB needed) |
| `make test-db` | Real-PostgreSQL tests on `mealmind_test` incl. migration cycle (needs `make db-up`) |
| `make e2e` | Self-contained Playwright E2E (desktop + Pixel 7) on the test DB, ports 8100/3100 |
| `make build` | Production build of the web app |
| `make check` | lint + typecheck + test + build |
| `make audit` | Lockfile policy verification, `pnpm audit`, `uv audit`, git-hygiene check |
| `make audit-git` | Only the check that secrets/caches/tools/DB files cannot be committed |

### Running the full E2E suite

```bash
make e2e-install   # once
make e2e           # migrates + seeds the TEST database, builds .next-e2e, starts API (8100) and web (3100)
```

`make e2e` does not need `make api`/`make web` and never touches the dev database.

## Manual testing (Phase 2)

Start the stack with `make db-up && make migrate && make seed`, then `make api` and `make web`
in two terminals, and open http://127.0.0.1:3000.

1. **Register** at `/register` with any email address (no DU domain needed). You are signed in
   and sent to `/profile/setup`. Try a short password or mismatched confirmation to see errors.
2. **Profile**: choose a `[DEV] Synthetic Department`, residency, hall and session (`2023-24`).
   You land on `/account/verification`.
3. **Confirm email**: development emails are files in `.tmp/mail/` (newest last). Open the
   `verify-email?token=…` link from the latest file and press *Confirm my email*. The DU status
   stays *Not verified* — the two verifications are independent.
4. **Request DU verification**: choose an evidence type and describe how it can be checked.
   Status becomes *pending*; you can withdraw it.
5. **Approve as admin**: in a private window sign in as `dev-admin@mealmind.test` (password =
   `SEED_ACCOUNT_PASSWORD` in `.env`), open `/admin/verifications`, enter a decision note and
   *Approve*. The student now shows *Verified DU student*. `dev-moderator@mealmind.test` can view
   the queue but not decide; `dev-student@mealmind.test` gets *permission denied*.
6. **Sessions**: sign in from two browsers; on `/account` revoke one device, change your password
   (other sessions end), or *Sign out of all devices*.
7. **Security checks**: in DevTools → Application → Cookies, `mm_session` is HttpOnly/Lax and
   `mm_csrf` is Strict; Local/Session Storage stay empty. Repeated wrong passwords return
   "Too many attempts" (429) after 10 tries per account in 15 minutes.
8. **API docs**: http://127.0.0.1:8000/api/docs lists every endpoint with its error responses.

### Manual testing (Phase 3 — food places & data)

1. **Browse without signing in** at `/places`: 6 `[DEV] Synthetic` places are listed (the draft
   *Theta* and the permanently closed *Eta* are hidden). Tap **≤ Tk 80**: *Restaurant Gamma*
   disappears; *Canteen Alpha* shows "3 items within budget" and "1 with unknown price".
2. **Search a dish**: `fuchka` finds only *Street Food Zeta*. Open it: *Jhalmuri* shows
   "Price unknown" and "Not available now"; prices show "Reported 1 Nov 2026".
3. **Admin**: sign in as `dev-admin@mealmind.test` → **Manage → Food places & menus** → **New
   place** (it starts as a *Draft*). Add a menu item with a price, **Publish place**, open
   **View public page**, then **Record price** again and check **History** (old prices remain).
   **Mark price unknown** keeps history. **Archive place** → the public page says "Place not
   found"; **Restore place** brings it back.
4. **Import**: **Manage → Dataset imports**, download `food_places.csv`, add a row with your own
   `place_ref`, choose a wrong `category` → **Preview** lists the row error and **Import** stays
   disabled. Fix it → **Preview** → **Import**. Importing the same file again reports "Already
   imported". Validate offline with `make data-validate kind=food_places file=<path>`.
5. **Permissions**: as `dev-student@mealmind.test`, `/admin/places` shows "permission denied"
   and the API returns 403.

### Manual testing (Phase 6 — recommendations)

1. With demo data (`make seed-demo`, `DEMO_MODE=true`), open **For you** (`/recommendations`).
   Without a starting point the score line says "distance not used". Choose *TSC* under
   *Distances from*: places get "≈ 180 m · ~4 min (estimate)" and the distance weight appears.
2. Open **Why this place?** on a card: the table lists each factor's 0–100 score, its weight
   and what it adds (the "Adds" column sums to the match); sentences give the stored evidence
   (e.g. "students 4.0/5 from 22 ratings; team checklist 4.0/5 from 2 visits … not an official
   inspection") and any missing data.
3. Switch modes: *Cheapest acceptable* puts tea stalls first; *Closest acceptable* without an
   area shows "Choose a starting point"; *Hygiene-focused* lists how many places were left out
   for poor hygiene evidence.
4. Set a walking limit of ≤ 5 min or a budget of Tk 10: the empty state explains what was
   excluded and why.
5. **Adjust what matters**: move *Price* to 5 and *Distance* to 0 → *Update results* (only
   this view). Signed in, *Save as my preferences* or use **Account → Recommendation
   preferences** (budget, flexibility, comfortable walk, usual area, vegetarian).
6. Signed in, tick *Save my recommendations and feedback*: feedback buttons appear (*Good
   pick*, *Too far*…). Untick to stop storing; feedback is then refused.
7. A place page shows **How it matches you** (or why it is not recommended, e.g. over budget).
8. `make rec-eval` prints the synthetic evaluation table (see `docs/RECOMMENDATIONS.md` §9).

### Manual testing (Phase 8 — redesign and PWA)

1. With `DEMO_MODE=true`, open `/`. The real TSC tea-stall photo sits next to the search. Budget
   tickets and dish photos run real searches.
2. **Explore** (`/places`):
   - desktop: sticky filters on the left, rows with category marks and "from Tk" tickets;
   - phone: search plus a *Filters* toggle.
3. Open a place:
   - the identity band shows rating, ticket and range; *Price history* on a menu item lists the
     dated prices;
   - signed in, *Save place* adds it to **Account → Saved places**;
   - on phones, *How it matches you* and *Getting there* come before the menu.
4. **For you** shows a featured top pick, then compact ranked rows; *Why this place?* expands
   measured factors and feedback.
5. **Manage** (staff) opens a separate layout with side navigation and a live overview.
6. **PWA:** `make build`, then `cd apps/web && pnpm exec next start` (or `make e2e`). In
   Chrome DevTools → Application, the manifest shows installable icons and the service worker
   is active. Go offline and navigate: the offline page appears, and no API response is
   cached. See `docs/PWA.md` for installing on Android.
7. Photo, font and map credits are on `/about/credits`.

### Manual testing (Phase 7 — learned ranking)

1. `make seed-demo && make ml-train` (about 1.5 min). The report prints and the new version is
   activated. `make ml-models` lists versions.
2. With `DEMO_MODE=true`, open **For you**. In *Best overall*, a green notice says *Ranked by a
   learned model* (version, cold start or history, "synthetic demonstration data only"). Cards
   show **ML-ranked**, an *ML match*, *Why it matches you* (measured factors with the stored facts)
   and "#k by the weighted formula". **Why this place?** shows each factor's effect and share,
   followed by the unchanged formula table.
3. Switch to **Weighted formula**: the URL gets `ranker=weighted` and the Phase 6 order returns.
   Rule-based modes (e.g. *Hygiene-focused*) always use their formula.
4. Signed in with *Save my recommendations* ticked, use *I'll go here* / *Save*. After a reload the
   notice says it uses your earlier sessions. Unticking consent returns to preferences only.
5. `make ml-deactivate` (or **Manage → Learned ranking → Turn off**): For you shows *Personalised
   model unavailable — showing the weighted formula instead*. `make ml-rollback` restores the
   previous version.
6. As an admin, open **Manage → Learned ranking (research)**. It shows versions, serving status,
   the cross-validated ML vs. baseline table with intervals, all methods per protocol, feature
   importance, per-student results, model selection and the training/activation history, all
   labelled as synthetic-data experiments.

### Manual testing (Phase 5 — reviews, moderation & demo mode)

1. **Demo mode:** `make seed-demo`, then start with `DEMO_MODE=true make dev` (or set it in
   `.env`). A green banner says "Synthetic demonstration data"; `/places` lists 80 fictional
   places with natural names, a small "Demo" badge and ratings like "★ 3.7 (15)". `[DEV]`
   fixtures are hidden. Run `make seed-demo` again: "unchanged".
2. **Ratings:** open any place → *Student reviews*: overall mean, 1–5 distribution bars and
   per-dimension means with counts; reviewers show "Demo reviewer" or "Demo reviewer · simulated
   verified" — never "Verified DU student". Sort by highest/lowest; *Show more reviews*.
3. **Write a review:** sign in as `dev-student@mealmind.test` (in demo mode it can review
   fictional places). Confirm the email first if asked (`/account`). *Write a review* → two
   required star rows, optional ones below, comment and visit date → *Publish review*. Edit,
   then *Withdraw review*; *My reviews* (`/account/reviews`) shows the history.
4. **Validation/anti-spam:** a link in the comment or a future visit date is rejected; posting
   the same comment on a second place → "You already posted this exact comment…".
5. **Moderation:** as another student, *Report* the review; sign in as
   `dev-moderator@mealmind.test` → **Manage → Review moderation**: the report is listed; *Hide
   review* needs a reason; the review disappears and the ratings update; restore it from
   *Hidden reviews*. The author sees the moderator note under *My reviews*.
6. **Phones:** the bottom bar (Home, Explore, Map, Reviews/Sign in, Account) appears below
   640 px; walking-time chips appear only after choosing a location.
7. **Reset:** `make demo-reset` removes only demo rows; it refuses if a real account reviewed a
   demo place.
8. **Reference data:** `/areas` lists DU neighbourhoods and halls with OpenStreetMap-sourced
   points (`location_source`), and profile setup offers real DU departments and halls.

### Manual testing (Phase 4 — maps, location & walking distance)

1. Open `/places`, open **Filters** on a phone, and under **Distances from** choose
   *[DEV] Synthetic Area North*. The list switches to **Nearest first**; *Canteen Alpha* shows
   "≈ 390 m away · ~7 min walk (straight-line estimate)", and the count says how many places
   have no surveyed location.
2. Tap **≤ 10 min**: *Restaurant Gamma* (~11 min estimate) disappears; **≤ 5 min** shows an
   empty state explaining the estimate.
3. Tap **Map** → the map stays off until **Show map** (OpenStreetMap disclosure). Grey dashed
   markers are synthetic; tap one to preview it. **Pick on map** sets a start point by tapping.
4. **Use my location** works on `http://127.0.0.1`/`localhost` or HTTPS only. On a phone over
   plain-HTTP LAN you get the "secure (https) pages" message — use an area or map pin.
   Denying permission shows the manual alternatives.
5. Open *Canteen Alpha* → **Getting there**: choose an area and press **Show walking route**.
   With the default `ROUTING_PROVIDER=none` you get "≈ … straight-line · ~N min walk
   (estimate) — This is not a route: no path is drawn". With an openrouteservice key the
   routed distance, duration, attribution and a blue route line appear.
6. *Hall Dining Beta* (no coordinates) says its location has not been surveyed yet.
7. Admin: editing a place with coordinates requires **How the location was measured**.

### Manual testing (canteen features — demand, meal plans, managers)

Run `make seed` first (it creates `dev-manager@mealmind.test`, the manager of `[DEV] Synthetic
Canteen Alpha`). For a long sales history, use demo mode (`DEMO_MODE=true` + `make seed-demo`).

1. **Plan a meal (student):** sign in as any account → **Plan a meal** (phone: **Plan**) →
   choose day, canteen, meal time and food → **Submit meal intention**. It appears under "Your
   upcoming plans"; **Withdraw** removes it.
2. **Canteen dashboard (manager):** sign in as `dev-manager@mealmind.test` (password =
   `SEED_ACCOUNT_PASSWORD`) → **Manage**. Only **Canteen dashboard** is listed and only Canteen
   Alpha is in the list. **Dashboard** shows meals sold, estimated revenue, leftovers, the
   student rating and sales by food for the latest recorded day; **Record a day** saves a day.
   `/admin/places` shows "permission denied".
3. **Assign managers (admin):** as `dev-admin@mealmind.test` → **Manage → Canteen dashboard** →
   **Canteen managers** → enter a student's email → **Add manager**. The student must sign in
   again and then sees only that canteen. **Remove** on their last canteen makes them a student.
4. **Forecast:** **Forecast** shows expected meals, the range and how much to prepare; student
   plans are counted in "Pre-orders received".
5. **Build a meal (anyone, no sign-in):** home page → **Build a meal for Tk 100** (desktop
   header: **Build a meal**) → move the budget slider (Tk 40–150) and tick rice, meat/fish/egg,
   vegetables, dal. The best combo shows each item's price, the total cost and the money saved;
   other places follow. With the dev seed, Tk 100 gives Canteen Alpha's "Rice and dal set"
   (Tk 60) and Tk 150 adds "Egg curry meal" (total Tk 140).
6. **Compare places (anyone):** open a place (e.g. `[DEV] Synthetic Canteen Alpha`) →
   **Compare** → search and **Add** one or two more places (home page: **Compare places**).
   Choose an area to see walking estimates and enter a budget. The table marks the best place
   per row, and the summary explains the trade-off and which place the budget leaves out.
7. **Healthy food (anyone):** home page → **Healthy food** (`/healthy`) → tick filters such as
   **High protein** and **Balanced meal**, add a budget or "Verified nutrition only". Each card
   shows calories, protein, carbs and fat per serving with "Nutrition estimate" or "Verified
   nutrition" and the source. Place menus show the same line. Admins add values under **Manage →
   Places → (place) → menu item → Nutrition** (basis and source required). With the dev seed
   (run `make migrate` and `make seed` once), `[DEV]` items have synthetic values.
8. **Crowd now (anyone; reporting needs sign-in):** home page → **Crowd now** (`/crowd`) lists
   places reported in the last 30 minutes, quietest first, with Low / Moderate / Busy and the
   estimated wait. On a place page, **Crowd right now** → **Report the crowd here** (students:
   once per place every 10 minutes) or **Update crowd (staff)** for its canteen manager or an
   admin (e.g. `dev-manager@mealmind.test` on `[DEV] Synthetic Canteen Alpha`). Reports older
   than 30 minutes are shown only as "not live". Seeds add no crowd reports, so the list is
   empty until someone reports (run `make migrate` once).
9. **Campus picks (signed in):** home page → **Campus picks** (`/campus`, also linked from
   **For you**). Sections: popular among your department's students, popular among your
   hall's residents, popular near your department, trending near your start, and hidden gems
   near your department. Popularity counts other students' published reviews of 4★ or more
   (at least 3 students per group) and adds 30 % to the usual match score. Budget and walking
   limit stay hard limits. With the dev seed (run `make seed`), `dev-student@mealmind.test`
   is in `[DEV]` Department A / Hall A and sees `[DEV] Synthetic Canteen Alpha` as popular and
   `[DEV] Synthetic Street Food Zeta` as a hidden gem. Real departments
   need a campus area (Manage → areas, with `academic_unit_id`) before the nearby sections
   work.
10. **Budget planner (anyone; saving needs sign-in):** home page → **Budget planner**
    (`/budget`). Set the total food budget and the days (just today, 5, 7 or 10), and you see
    the amount per day and its split over breakfast, lunch, evening snacks and dinner. The
    example is Tk 1,400 / 7 days = Tk 200 → 50 / 80 / 20 / 50, and you can move each meal's
    share. **What each meal's budget buys** lists matching menu items within each amount, or
    how much more a meal needs. Signed-in students can **Save my plan** (run `make migrate`
    once).
11. **Ask MealMind (anyone):** home page → **Ask MealMind** (`/assistant`). Type a question in
    Bangla, English or Banglish, e.g. "TSC er ashepashe ৮০ takar moddhe bhalo khabar dekhao"
    or "Ajke khichuri kothay pawa jabe?", or click an example. **What I understood** shows the
    budget, place, walking limit, dish and preferences taken from the question; the results
    come only from MealMind's listings. Questions are read by built-in rules on the server; no
    external AI service is called and nothing needs to be set up.

## Environment variables

Copy-able defaults live in [`.env.example`](.env.example) (no real secrets). `.env` is
gitignored. The FastAPI settings (`services/api/src/mealmind_api/core/config.py`) read the
repo-root `.env`; Docker Compose reads it via `--env-file`. `API_INTERNAL_URL` is used only by
the Next.js server for the `/api/v1/*` rewrite and is never sent to the browser.

Maps and routing (details in [docs/MAPPING.md](docs/MAPPING.md)): `ROUTING_PROVIDER=none`
(default) gives straight-line estimates only and makes no external calls. For real walking
routes set `ROUTING_PROVIDER=openrouteservice` and `ROUTING_API_KEY` (server-side only — never
`NEXT_PUBLIC_*`). `NEXT_PUBLIC_MAP_TILE_URL` / `NEXT_PUBLIC_MAP_ATTRIBUTION` optionally replace
the OpenStreetMap tiles (public build-time values; `make web`/`dev`/`build` pass only these two
to Next.js).

Learned ranking ([docs/ML_ARCHITECTURE.md](docs/ML_ARCHITECTURE.md)): `ML_RANKING_ENABLED=true`
(set it to `false` to always use the weighted engine) and `ML_MODELS_DIR=artifacts/models` (must stay
inside the repository).

## Repository layout

```text
MealMind/
├── apps/web/            Next.js PWA (UI only; no business logic duplication)
├── services/api/        FastAPI app, Alembic migrations, pytest suite
├── ml/                  mealmind_ml package: data, preprocessing, features, training, evaluation
├── infra/               Docker Compose + PostGIS image and init scripts
├── docs/                Architecture, roadmap, progress, ADRs
├── data/                templates/ (CSV) · raw/ (private, ignored) · processed/ (ignored) · synthetic/ (labelled fixtures)
├── artifacts/           models/ and reports/ (generated files ignored)
├── scripts/             env.sh, ensure_env.py, bootstrap-tools.sh, tool-locks/, check-git-hygiene.sh
├── Makefile             single command interface
├── pyproject.toml       uv workspace root (+ Ruff / mypy config), uv.lock
└── package.json         pnpm workspace root, pnpm-workspace.yaml, pnpm-lock.yaml
```

## Troubleshooting

- **`Cannot connect to the Docker daemon`** — start Docker Desktop, then `make db-up`.
- **Port 5433/8000/3000 in use** — change `POSTGRES_PORT` / `API_PORT` / `WEB_PORT` in `.env`
  (if you change `API_PORT`, also update `API_INTERNAL_URL`, and `DATABASE_URL` for
  `POSTGRES_PORT`).
- **Changed `POSTGRES_PASSWORD` after first start** — the password is set only when the data
  directory is first initialised; run `make db-reset CONFIRM=1 && make db-up && make migrate`.
- **Web shows "API unreachable"** — make sure `make api` is running; the web server proxies
  `/api/v1/*` to `API_INTERNAL_URL`.
- **No confirmation email** — there is no real email provider yet; messages are written to
  `.tmp/mail/` (development) or `.tmp/e2e-mail/` (E2E).
- **"Missing or invalid CSRF token"** — reload the page (a fresh token is fetched automatically);
  cookies from another port/host are not shared.
- **Import says "Possible duplicate of existing place"** — a place with the same name already
  exists in that area. If it is the same place, set its *Dataset reference* to your `place_ref`
  in the admin edit page and import again.
- **Seed fails with `SEED_ACCOUNT_PASSWORD is missing`** — run `make env` (adds missing generated
  secrets to an existing `.env` without changing other values).
