# MealMind — Repository Instructions for Codex and Coding Agents

## Mission

Implement MealMind as a University of Dhaka student-focused, location-aware food recommendation PWA for the Internet Programming Lab. The product baseline is `MealMind_Feasibility_Report_Final.pdf` (Survey-Validated Edition, 1 October 2026). Read `CLAUDE.md` as the complementary human-readable architecture guide; this file is the cross-agent operating contract. Do **not** assume the repository has already been scaffolded.

## Non-negotiable sandbox

`/Users/farhanaalam/Code/IP Project/MealMind`

This is the only permitted project working directory. **Never create, modify, delete, download, cache, or emit project artifacts outside this path.** Quote the path in shell commands; resolve the current directory before running destructive commands. Do not modify parent folders, unrelated repositories, `$HOME` configuration, global package locations, or system tools. Keep local runtime state and temporary files beneath this project (`.tmp/`, `.cache/`, `.venv/`, `.pnpm-store/`, etc.). Use repo-local commands and dependencies; seek approval rather than performing a write outside the root. Never use `sudo` or global installs. Read-only inspection of system executables is acceptable.

## Stack lock — shared by all agents

- **Frontend:** Next.js App Router + React + strict TypeScript; Tailwind CSS; shadcn/ui; Lucide icons.
- **Backend:** Python FastAPI + Pydantic v2; API owns authentication, reviews, data access and recommendations.
- **Storage:** PostgreSQL + PostGIS; SQLAlchemy 2.x + Alembic migrations.
- **ML:** scikit-learn + pandas + NumPy, trained/evaluated in Python; no fake ML labels.
- **Maps:** Leaflet + OpenStreetMap-compatible tiles with attribution; approximate time/distance clearly labeled.
- **Auth:** FastAPI-managed opaque, DB-backed sessions using HttpOnly/Secure/SameSite cookies; Argon2 password hashing and CSRF protections for state-changing requests.
- **Testing:** pytest, Vitest/React Testing Library, Playwright.
- **Tools:** pnpm, uv, Docker Compose; lockfiles required. Responsive PWA for mobile, no separate native app in MVP.

No substitutions, service additions or framework migrations without explicit user authorization. Select compatible versions during initial setup, record them in lockfiles, and avoid unrequested dependency upgrades.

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

## Requirements and delivery order

**MVP features (report-backed):** DU-local place listings and discovery; food/menu price data in Tk; maximum-budget filters; location/area selection and nearby sorting; quality/hygiene/environment information with provenance; clear price–distance–quality trade-offs; weighted recommendation rankings; user accounts, DU student verification states and short structured reviews; moderation and correction paths; basic admin tools.

**Phase 2:** behavior-learned personalization, hall/department popularity, and healthy-food discovery. Do not implement Phase 2 until requested. **Approved extended scope (2026-12-09):** ten features are approved and built (ADRs 0012–0021: canteen demand prediction, canteen managers, meal intentions, meal combos, place comparison, healthy food (Phase 2, brought forward), live crowd, hall/department picks (Phase 2, brought forward), budget planner, rule-based food assistant with no external LLM); see `docs/SARA_MERGE_REVIEW.md`. The original 21-response survey is useful for pilot feasibility and preference initialization but not university-wide statistical claims; 18 respondents were from CSE. Since 2026-12-08 the survey has 51 responses (two waves) and drives cohort defaults through one committed aggregate summary; see `docs/SURVEY.md` and ADR 0022. Raw responses stay in git-ignored `data/raw/survey/`; never commit, serve or copy row-level responses, even without names. Publish aggregates only: identifying characteristics and subgroup statistics need at least 5 respondents, rare opinion answers (fewer than 3) are combined, combined rows can never be recovered by subtraction, and waves are described by size and dates only (`docs/SURVEY.md` §2).

**Student verification (ADR 0023):** a student is verified only by confirming an email address at an accepted institutional domain (DU: `du.ac.bd` and subdomains), automatically and server-side. No ID cards, documents or manual approval; the badge means a verified DU email, not proof of enrolment.

**Recommended feature sequence, subject to explicit user request:**
1. Repo scaffold, docs, local PostgreSQL/PostGIS and health checks.
2. Schemas, migrations, seed/demo pipeline, core API contracts.
3. Authentication, permissions, student verification and place/menu CRUD.
4. Food discovery UI, budget/distance filters, map, detail views.
5. Structured reviews, moderation, corrections and auditability.
6. Transparent weighted ranking and recommendation explanation UI.
7. Baseline evaluation, controlled ML experiment, PWA and integration testing.

Do not begin a feature simply because it appears here; implement only the user-requested step.

## Shared directory conventions

```text
apps/web/             Next.js frontend (UI only, no duplicate backend ownership)
services/api/         FastAPI application, migrations, tests, auth and ranking
ml/                   original-data contracts, experiments, training/evaluation
infra/                Docker Compose, environment/deployment configuration
docs/                 report traceability, ADRs, API/model documentation
data/                 local data (private/raw data gitignored)
artifacts/            model files and metrics (large/generated files gitignored)
scripts/              repo-contained helper scripts
```

Directory layout is a target and may not exist yet. Keep route controllers thin, domain and ranking logic independently testable, data schemas explicit, and API contracts versioned under `/api/v1`. Database access stays server-side. No real credentials in committed files; maintain `.env.example` only.

## Development strategy, synthetic data and institutions (since Phase 5)

Shared with `CLAUDE.md`; both files must stay consistent.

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

## Recommendation contract

Report baseline: `S(i,j) = w_p*P_j + w_d*D_ij + w_q*Q_j + w_h*H_j + w_e*E_j + w_r*R_j`.

- All six components normalized to `[0,1]` and oriented so higher means better; nonnegative weights normalized to sum to 1.
- Price suitability uses the student's budget; `D_ij` is derived from their selected area/consented location. Hard budget constraints are applied before scoring.
- Write documented handling for missing ratings, sparse sample counts, default weights, normalization, clipping, and deterministic sorting. Unknown hygiene must never imply safety.
- Show plain-language recommendation explanations, sources, rating counts, and when information was verified.
- Distinguish straight-line/geographic approximations from actual walking paths; do not make up road-network distances or ETA values.
- First establish and test weighted rules; any learned model needs sufficient original consented data, reproducible train/test splits, held-out metrics (such as NDCG@K/Precision@K/MRR), and comparison with the exact baseline. Never state performance numbers without measured results.

## Required data and domain discipline

Use PostgreSQL/PostGIS and Alembic, including appropriate tables for users, sessions, verification, places, coordinates, menu items, price verification history/timestamps, ratings/reviews, moderation reports, preferences, consented interactions, and audit events. Store geographical coordinates with an explicit SRID, distance values in meters, time in UTC, displayed local time in Asia/Dhaka, and prices as integer whole BDT unless fractions are explicitly required.

Store real survey data and personal identifiers securely and minimize retention. Never seed fake student feedback as if it were verified. Keep synthetic/demo content marked. Verification badges only reflect actual verification workflows; do not imply university endorsement. Hygiene scores are subjective student observations and should not be represented as official inspection certificates.

## Security, privacy, and operational rules

- Consent before geolocation; manual area selection always available; avoid tracking movement by default.
- Enforce object-level authorization, server validation, CSRF protection, Argon2 password storage, login/review rate limits, sanitization, abuse reporting and moderation.
- Keep secrets in ignored project-local env files, never frontend bundles or output logs.
- Respect OSM tile attribution/provider policy and third-party source permissions; no unauthorized scraping.
- Handle outdated menus/prices through timestamps and verified corrections.
- Use graceful fallbacks with explicit labels, not fabricated data, for missing coordinates, routing, scores, or external services.

## Execution checklist for every coding task

1. Confirm PWD and inspect git status; preserve uncommitted changes.
2. Read the relevant code, `CLAUDE.md`, and source report excerpts; state assumptions where the report is silent.
3. Determine whether the task is MVP or Phase 2 and make the smallest scoped change.
4. Include relevant migrations, schema/API validation and test coverage.
5. Use deterministic, local tests where possible. Run only checks supported by the existing environment; report exact commands/results.
6. Do not make unrelated refactors, change the stack, rewrite established APIs, auto-commit/push, deploy, delete user data, or alter global settings without consent.
7. Summarize changes, tests actually run, unresolved issues, and next recommended implementation step.

## Working with multiple agents

Both Claude Code and Codex operate on **one codebase, one database schema, one API contract and one locked stack**. Before changing shared files, inspect the current state; coordinate or use separate nonoverlapping tasks if simultaneous sessions exist. Never silently overwrite another agent's changes. Architectural decisions belong in `docs/adr/` only after approval. Follow the same naming conventions, migrations, tests, and report-to-feature traceability regardless of agent.

## Definition of done

A feature is done only when it is demonstrably functional, responsive, accessible, validated server-side, authorization-safe, tested at the appropriate layers, and documented where needed. Any external dependency or incomplete requirement is explicitly disclosed. A trained model is not "better" unless comparison metrics support that statement.

**These instructions configure the project; they do not authorize autonomous implementation. Await the user's next task.**
