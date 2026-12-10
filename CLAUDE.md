# MealMind — Claude Code Project Instructions

## Identity and source of truth

MealMind is a student-focused food discovery and recommendation platform for University of Dhaka (DU) students, developed for the Internet Programming Lab by Team 404 Not Found.

Read `MealMind_Feasibility_Report_Final.pdf` (if present in this repository) before altering product scope. Its **Survey-Validated Edition (1 October 2026)** is the product requirements baseline. This file and `AGENTS.md` translate that report into implementation rules. When requirements conflict, use: (1) explicit current user instruction, (2) feasibility report for product scope, (3) the fixed architecture in these instructions, (4) existing repository patterns. Ask before changing architecture or expanding scope. Do not claim a proposal is an implemented feature.

## Hard filesystem boundary

**Repository root (absolute):** `/Users/farhanaalam/Code/IP Project/MealMind`

- All created, edited, generated, cached, temporary, downloaded, and exported **project artifacts** must remain inside this root (including scripts, test outputs, screenshots, datasets, model artifacts, logs, virtual environments, package stores where configurable).
- Never run commands that intentionally modify files outside the root, including parent directories, user home dotfiles, global package installations, or unrelated repositories. Do not use `sudo`, global installs, or external project worktrees.
- Use repo-local `.venv`, `node_modules`, `.pnpm-store`, `.cache`, `data/`, `artifacts/`, and `.tmp/` as appropriate; configure tools accordingly. System-provided read-only executables are fine.
- Always `cd "/Users/farhanaalam/Code/IP Project/MealMind"` before repository operations; quote paths containing spaces. Verify working directory before destructive actions.
- Do not access unrelated personal files. Seek explicit permission before any action requiring changes outside the root.

## Locked implementation stack — do not substitute

| Concern | Decision |
| --- | --- |
| Web/PWA | Next.js App Router, React, TypeScript (strict) |
| UI | Tailwind CSS, shadcn/ui, Lucide icons |
| API | Python FastAPI, Pydantic v2 |
| Database | PostgreSQL with PostGIS |
| Persistence | SQLAlchemy 2.x, Alembic migrations |
| ML/data | Python, scikit-learn, pandas, NumPy; joblib for trusted locally produced artifacts |
| Mapping | Leaflet and OpenStreetMap-compatible tiles with correct attribution |
| Authentication | FastAPI-managed, database-backed opaque sessions in Secure/HttpOnly/SameSite cookies; password hashes with Argon2 |
| Frontend tests | Vitest + React Testing Library; Playwright E2E |
| API/ML tests | pytest |
| Tooling | pnpm for frontend, uv for Python, Docker Compose for local PostgreSQL/PostGIS |
| Delivery | Responsive web app with PWA support; **no separate native mobile app in MVP** |

Use stable mutually compatible releases selected at initial setup and lock them in `pnpm-lock.yaml` and `uv.lock`; update only with authorization. Never introduce Supabase, Firebase, Prisma, MongoDB, Django, another frontend framework, third-party auth platform, paid mapping provider, LLM-powered recommender, or additional services without explicit approval. Favor a modular monolith and low/free-cost infrastructure.

## Dependency security policy

Applies to every dependency change by any agent or human. Enforcement lives in
`pnpm-workspace.yaml`, `scripts/env.sh`, `scripts/tool-locks/` and `make audit`; see
`docs/adr/0002-dependency-supply-chain-policy.md`.

- **Sources:** only `registry.npmjs.org` and `pypi.org`. No git, tarball-URL, `file:`/`link:` or other exotic dependencies (`blockExoticSubdeps: true`).
- **7-day release cooldown:** a new or changed dependency version must have been published at least 7 days earlier. pnpm enforces this (`minimumReleaseAge: 10080`, strict) and uv enforces it for Python (`[tool.uv] exclude-newer = "7 days"` in `pyproject.toml`).
- **Trust policy:** `trustPolicy: no-downgrade`. A version with weaker publish evidence than an earlier release is treated as a possible takeover until reviewed.
- **Exceptions** (cooldown or trust) are exact `name@version` entries only — never bare package names — with a written reason and, for cooldown exceptions, an expiry date, in `pnpm-workspace.yaml`. Each needs explicit user approval.
- **Exact versions:** `apps/web/package.json` uses exact versions (`savePrefix: ""`). Python versions are fixed by `uv.lock`.
- **Frozen lockfiles:** `pnpm-lock.yaml` and `uv.lock` are committed and never rewritten implicitly (`frozenLockfile: true`, `UV_LOCKED=1`, `verifyDepsBeforeRun: error`). Install with `make install`. An approved change is made deliberately, e.g. `pnpm add <pkg>@<exact> --no-frozen-lockfile` or `UV_LOCKED=0 uv add '<pkg>==<exact>'`.
- **Install/build scripts:** denied by default (`strictDepBuilds: true`). A package may run lifecycle scripts only after its script is reviewed and it is listed with `true` in `allowBuilds`. Never use `dangerouslyAllowAllBuilds`.
- **No ad-hoc executors:** do not use `pnpm dlx`, `pnpm create`, `npx`, `uvx` or `pipx run` for project work. pnpm 12.25.1 `dlx` was verified not to enforce the cooldown. If one is unavoidable, use an exact version you have verified is at least 7 days old, and get user approval.
- **No automatic upgrades or force fixes:** no `pnpm update`, `pnpm audit --fix`, `npm audit fix --force`, `uv lock --upgrade`, or `--force`/`--no-verify` installs without explicit user approval. Vulnerability fixes follow the same approval path.
- **Tooling:** pnpm and uv are installed only by `scripts/bootstrap-tools.sh` from the hash-pinned locks in `scripts/tool-locks/`. Docker base images are pinned by digest and apt packages by exact version. Service ports bind to `127.0.0.1`.
- **Verification:** run `make audit` (policy check on lockfiles, `pnpm audit`, `uv audit`, git-hygiene check) after any dependency change and report the actual results.

## Product scope: report-backed

**MVP (must implement):**
1. DU-focused food-place discovery around halls/departments and areas including TSC, Nilkhet, Palashi, and Shahbagh; searchable place details and maps.
2. Budget filter and price suitability in Bangladeshi taka (BDT/Tk); menu-item prices with `last_verified_at` where known.
3. Nearby options with estimated walking suitability; permit manual area selection so geolocation is optional.
4. Place quality, hygiene, environment and peer-review signals with **counts, source, and uncertainty**.
5. Explicit student preference/trade-off inputs and interpretable multi-factor ranked recommendations.
6. DU-student review workflow with actual verification states, fast structured ratings, moderation/reporting and anti-spam controls.
7. Login/account, food-place profiles, basic administrator verification and data correction support.

**Phase 2 (not silently included in MVP):** learning personalized preference weights from consented interactions, department/hall popularity patterns, healthy-food discovery, richer exploration and diversity features.

**Approved extended scope (owners' decision, 2026-12-09).** Ten features beyond the report's MVP list are approved and implemented (ADRs 0012–0021, review in `docs/SARA_MERGE_REVIEW.md`): (01) canteen demand prediction, (02) canteen manager dashboard and the `canteen_manager` role, (03) student meal intentions, (04) smart meal combos, (05) side-by-side place comparison, (06) healthy food and nutrition mode, (07) live crowd and waiting time, (08) hall and department picks, (09) meal budget planner, (10) a **rule-based** food assistant. 06 and 08 are report Phase 2 items brought forward by this decision; the rest of Phase 2 (learned weights from real consented data, richer exploration/diversity) still needs a request. Constraints that stay in force: the assistant uses no external LLM and never sends student text to another service; demand forecasts, nutrition values and crowd levels on synthetic data are labelled synthetic pipeline output; managers see only their assigned canteens and only totals; peer picks need at least 3 different students.

The pilot survey had **21 respondents** (18 from CSE). It is exploratory, not representative of all DU students. Key findings: 90.5% normally spend Tk 80 or less, distance importance 4.10/5, hygiene importance 4.00/5, 76.2% would travel farther for better food, and 71.4% definitely/probably would use MealMind. Treat these as **pilot observations**, never as university-wide statistics or production model validation.

**Survey (since 2026-12-08, `docs/SURVEY.md`, ADR 0022).** The same form now has **51 responses** (wave 1: 22, mostly CSE; wave 2: 29, other departments), confirmed genuine by the team. The committed aggregate summary (`modules/survey/data/…summary.json`, rebuilt by `make survey-build`, checked by `make survey-check`) is the only source of survey numbers in code: cohort default weights, default budget/flexibility/walk, mode order, the `/about/survey` page and the demo generator's calibration. Raw responses (with names) stay only in git-ignored `data/raw/survey/`. **Never commit, serve, export or copy row-level responses in any form, even without names** (department + hall + living status alone singled out 35 of 51 respondents). Only aggregates are published, with disclosure control: identifying characteristics (department, hall, living status, residency, daytime area, where students eat, places named) and every subgroup statistic need at least 5 respondents; opinion answers chosen by fewer than 3 are combined; combined rows always hold several answers so hidden counts cannot be recovered by subtraction; no answer is cross-tabulated with an identifying characteristic; survey waves are described by size and dates only, because wave 1 differs from the report's pilot by one respondent (`analysis.apply_disclosure_control`, tests on the committed file, `make audit` hygiene check). Answers about named real places are never turned into ratings, reviews or hygiene values. Always cite it as "51 surveyed DU students (convenience sample)".

## Development strategy, synthetic data and institutions (since Phase 5)

**Synthetic-data strategy.** Complete all remaining phases using realistic synthetic data; real
field data collection must not block development, testing, ML experiments or demonstrations.
The finished application must look and behave like a complete, professional product, not an
unfinished prototype (no placeholder pages, no fake functionality).

**Three strictly separated kinds of data** (machine-readable on every row: `is_synthetic` +
`synthetic_dataset`, enforced by `CHECK (is_synthetic = (synthetic_dataset IS NOT NULL))`):

| Kind | `synthetic_dataset` | Created by | Shown when |
| --- | --- | --- | --- |
| Real data | `NULL` | admin UI, CSV imports, students | always |
| Dev test fixtures (`[DEV]` names) | `dev_fixture` | `make seed` / `make seed-test` (E2E) | development/test, `DEMO_MODE=false` |
| Demonstration dataset (natural fictional names) | `demo` | `make seed-demo` (deterministic generator) | `DEMO_MODE=true` only, with a visible "Synthetic demonstration data" banner |

- Production/staging never show synthetic rows (`Settings.visible_synthetic_datasets == ()`),
  reject `DEMO_MODE=true`, and every seed/demo command refuses to run there.
- `make demo-reset` removes only `demo` rows, in one transaction, and refuses when real records
  depend on demo content. Never delete real or dev-fixture rows to "clean up" demo data.
- Synthetic accounts can never be genuinely DU-verified (service guards + DB CHECKs on reviews);
  demo data may only use the separately labelled `simulated_du_verified` flag. Synthetic
  accounts cannot review real places; real places never receive synthetic reviews, ratings or
  hygiene values.
- Synthetic results must never be presented as real-world evidence: ML metrics computed on
  synthetic data are pipeline checks, not model validation (see `docs/SYNTHETIC_DATA.md`).
- The import pipeline remains the path for real data; do not redesign tables for it.

**Real reference geography.** Real University of Dhaka hall, department and neighbourhood names
are public reference data (`data_source = public_record`, not synthetic). Coordinates for them
come only from cited external sources (OpenStreetMap, `location_method = external_reference`,
element id in `location_source`, ODbL attribution) or from field surveys; if no reliable source
exists, leave them unset. Food places in synthetic datasets are always fictional, with
synthetic coordinates around these real areas; never attach fabricated hygiene scores, reviews
or ratings to real establishments (e.g. real hall canteens).

**Institutions.** Every campus area, hall, department, account, student profile, verification
request and food place belongs to an institution (`institutions`, University of Dhaka = id 1,
the only active one). Composite foreign keys keep related rows in one institution; staff act
only on their own institution's records; public queries are scoped to `INSTITUTION_SLUG`.
Each institution can get its own verification policy. Do not build university switching or
onboarding until requested, but keep every new table/query institution-aware.

## Design system and PWA (since Phase 8)

- Follow `docs/DESIGN_SYSTEM.md` (tokens, type, components) and `docs/DESIGN_DIRECTION.md` ("Tong
  Stall"). Reuse `PriceTicket`, `CategoryMark`, `FoodPhoto`, `Toast` and the shadcn primitives;
  do not add one-off colours, fonts or card styles.
- **Price ticket.** Reserve the turmeric ticket for taka amounts and the match number. Use red
  only for errors and destructive actions.
- **Photography.** Use only licensed photos stored locally with credits in
  `lib/food-images.ts` and `/about/credits`. Photos never represent a specific listed place.
  Never hotlink.
- **Service worker.** It may cache only public static assets and `offline.html`. Never cache
  `/api/*` or HTML pages, and never auto-reload on first install (`docs/PWA.md`). Bump its
  `VERSION` when it changes.
- **Accessibility.**
  - Keep WCAG 2.2 AA: text ≥ 4.5:1, control boundaries ≥ 3:1, visible focus, skip link.
  - No horizontal overflow from 360 px to 1440 px (E2E sweep).
  - Respect reduced motion.
- **Visual QA.** Check redesigned pages with screenshots (`.tmp/screenshots/`, never committed)
  and log findings in `docs/UI_REVIEW.md`.
- **Design skill.** The vendored skill `.claude/skills/frontend-design/` is pinned (ADR 0011);
  update it only by repeating the audit.

## Recommendation engineering contract

Start with the feasibility-report baseline:

`S(i,j) = w_p*P_j + w_d*D_ij + w_q*Q_j + w_h*H_j + w_e*E_j + w_r*R_j`

Where each component is normalized to [0,1], higher is better, nonnegative weights sum to 1, and weights come from explicit preferences or a clearly labeled default. Price suitability depends on the user's budget; distance suitability depends on the user's chosen area/location. Never leak a user-specific distance into a global place score.

- Separate **hard filters** (e.g. maximum budget, explicit exclusions) from soft ranking preferences; show why an option ranked highly.
- Specify normalization, missing-value behavior, number-of-ratings shrinkage, tie breaking and weight defaults in tested code. Do not quietly convert unknown hygiene into good hygiene; mark insufficient evidence.
- Walking time based only on approximate geographic distance must be labeled an **estimate**, not a surveyed walking route. Never represent straight-line distance as verified road-network distance. If route-based walking is added later, use vetted pedestrian paths, not invented travel times.
- Cold start uses explicit preferences and interpretable content-based scoring. An actual ML extension must use original consented survey/review/interaction data, deterministic training/evaluation, a reproducible baseline comparison, and a documented artifact/version.
- Evaluate with held-out data and ranking metrics as appropriate (Precision@K, Recall@K, NDCG, MRR, ranking agreement), plus user studies. Prevent train/test leakage by user and time when appropriate. No fabricated results, reviews, model accuracy, or survey records.

## Data model boundaries

Represent users, student verification states, sessions, places, place coordinates, menu items/prices and verification timestamps, structured ratings/reviews, moderation reports, explicit preferences, recommendation interactions with consent, and administrator audit events. Use migrations for all schema changes. Geographic data uses PostGIS with documented SRID (WGS84/EPSG:4326 at ingestion); distance calculations must use meters correctly. Store times in UTC and display in Asia/Dhaka. Store currency as integer BDT minor-free amounts (whole taka) unless a requirement demands fractional amounts.

**Student verification is by institutional email only (ADR 0023):** an account is verified when it has confirmed an email address at one of its institution's `student_email_domains` (DU: `du.ac.bd` and its subdomains); it is set automatically by the server and bound to that address. Never ask for or store ID cards or identity documents, never add a manual approval step, and describe the badge as a verified DU email, not proof of enrolment. Never label an unverified account a verified DU student. Dev demo accounts and synthetic records must be visibly marked and kept separate from collected real data (see the dataset table above). Avoid attaching real student identities to publicly released survey exports.

## Trust, safety, and privacy

- Geolocation only after consent; always offer manual area selection. Do not store precise movement history by default.
- Sanitize user-generated content, validate on the server, protect against injection/XSS/CSRF and broken access control, rate-limit auth/reviews, and use moderation/reporting flows.
- Do not claim a location is medically/officially certified hygienic: hygiene values are subjective community observations unless independently verified, with counts and dates disclosed.
- Do not scrape sites against their terms or collect private restaurant/student data without permission.
- Keep secrets in untracked env files; provide `.env.example` without secret values. Do not print credentials or personal data in logs.
- Respect OSM tile-provider usage policies and attribution; no bulk tile downloading.

## Planned repository layout

```text
MealMind/
  CLAUDE.md
  AGENTS.md
  apps/web/                 # Next.js + PWA
  services/api/             # FastAPI, auth, domain logic, recommendations
  ml/                       # data contracts, experiments, training, evaluation
  infra/                    # local Docker Compose, deploy docs
  docs/                     # design, requirements traceability, ADRs, API docs
  data/                     # local sanitized data; raw private data ignored
  artifacts/                # locally trained models, reports; large files ignored
  scripts/                  # repo-scoped setup/verification helpers
```

This is a proposed structure, **not a claim those folders already exist**. Keep data contracts and ownership clear; avoid duplicate business logic between the Next.js client and FastAPI. FastAPI is the authoritative backend and recommendation implementation. Browser calls must not reveal secrets.

## Work protocol for Claude Code

1. Inspect existing files and git state first; do not overwrite user work.
2. Before coding, identify the relevant report requirement and MVP/Phase-2 status; implement the smallest coherent change.
3. For each change, update migrations, API schemas, validations, unit tests, and docs as required. Never edit migrations already applied to shared environments; add a new migration.
4. Run relevant formatting, linting, type checking, and targeted tests; report commands and actual pass/fail results. If unavailable, say so instead of pretending.
5. Do not auto-commit, auto-push, deploy, delete data, rotate secrets, or install system-wide software without explicit approval.
6. Document significant accepted choices in `docs/adr/`; **do not switch locked technologies** as an opportunistic improvement.
7. Finish with a short summary: files changed, behavior, verification performed, remaining risks, and whether the work belongs to MVP or Phase 2.

## Quality bar

- Accessible responsive interface for low-end student devices, fast core flows, comprehensible BDT prices and approximate walking times.
- Python type hints, TypeScript strict mode, deterministic tests, proper exception handling, consistent API error schema, pagination/filtering, data integrity constraints.
- Seeded demo content must be transparent about its source; no silent fabrication of verified places or peer reviews.
- Maintain a traceable separation between report evidence, engineering assumptions, and tested outcomes.

**Do not begin implementation merely because this instruction file is read. Wait for the user's next requested task.**
