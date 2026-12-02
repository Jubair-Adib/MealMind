# MealMind Roadmap

Derived from the feasibility report (Survey-Validated Edition, 1 October 2026) via `CLAUDE.md`
and `AGENTS.md`. Each phase starts **only when explicitly requested**. Order may change on
instruction.

Legend: ✅ done · ⏳ not started

> **Strategy (since Phase 5):** all remaining phases are completed with realistic synthetic data
> (`docs/SYNTHETIC_DATA.md`); real data collection must not block development, ML experiments
> or demos, and synthetic results are never presented as real-world evidence. The product must
> look complete and professional. MealMind is institution-aware (University of Dhaka first);
> other universities can be added later without redesign (ADR 0008).

> **Naming:** "Phase 1 / 1.1 / 2" in `docs/PROGRESS.md` are *delivery steps* requested by the
> team (Phase 2 = schema + authentication + user management = rows 2–3; Phase 3 = food
> places, menus and data management = row 4a; Phase 4 = maps, location and walking distance = row 4b; Phase 5 = reviews, moderation and
> synthetic demo data = row 5; Phase 6 = explainable weighted recommendations = row 6). They are
> different from the feasibility report's **post-MVP "Phase 2" features** listed further down,
> none of which have been started.

## MVP delivery sequence

| # | Phase | Scope | Status |
| --- | --- | --- | --- |
| 1 | **Foundation** | Monorepo, tooling, FastAPI skeleton + health, PostgreSQL/PostGIS, Alembic infra, Next.js PWA shell, ML skeleton, tests, docs | ✅ |
| 2 | **Schemas & contracts** | Full MVP schema (26 tables, migrations 0002–0004, PostGIS points + GiST, BDT prices, provenance, rating counts), versioned `/api/v1` auth/profile/verification contracts, pagination/error conventions, idempotent synthetic dev seed (departments, halls, test accounts). Docs: `docs/DATABASE.md`, `docs/API.md` | ✅ (Phase 2) |
| 3 | **Auth & permissions** | Argon2id, DB-backed opaque sessions (idle/absolute expiry, rotation, revocation), HttpOnly/SameSite/Secure cookies, signed session-bound CSRF, DB-backed rate limits, RBAC (student/moderator/admin), email-verification architecture (dev outbox), DU-student verification with admin approval, audit log, login/registration/profile/account/verification/admin-review UI. Docs: `docs/AUTHENTICATION.md` | ✅ (Phase 2) — admin place/menu CRUD moved to row 4 |
| 4a | **Food places, menus & data management** | Admin place/menu/price CRUD with archival, provenance and verification timestamps; append-only price history; field observations; public discovery API + UI (search, area/type/status/budget filters, deterministic sorting, pagination); dataset CSV templates, validation, preview/commit import with duplicate detection and idempotency; field-collection guide (`docs/DATA_COLLECTION.md`); synthetic catalogue fixtures | ✅ (Phase 3) |
| 4b | **Maps, location & walking distance** | Consent-gated geolocation, manual area selection and map pin; PostGIS nearby search, radius and estimated-walk filters, nearest sort; labelled straight-line estimates; optional openrouteservice walking routes with caching, quotas and fallback; Leaflet map (consent-gated OSM tiles, attribution, synthetic markers distinguished); coordinate provenance (migration 0006). Docs: `docs/MAPPING.md` | ✅ (Phase 4) — real coordinates still to be collected |
| 5 | **Reviews, moderation & synthetic demo data** | Structured 1–5 ratings (overall, taste, quality, hygiene, environment, value), comments, visit dates; create/edit/withdraw; aggregates with counts and distributions; verified-DU badges; reporting, auto-hold, moderation queue with reasons and audit trail; anti-spam and rate limits; institutions layer (DU first); real DU reference geography (OSM); deterministic demo dataset (`make seed-demo`), demo mode, safe reset; design-system foundation and phone bottom navigation. Docs: `docs/REVIEWS.md`, `docs/SYNTHETIC_DATA.md` | ✅ (Phase 5) — data-correction requests from students still open |
| 6 | **Explainable weighted recommendations** | `S = w_p·P + w_d·D + w_q·Q + w_h·H + w_e·E + w_r·R` with [0,1] components, hard filters before scoring, Bayesian shrinkage (no review-count bias, missing ≠ zero), confidence, six documented modes, cohort default weights + student preferences, factor breakdowns and explanations, consented runs/feedback, snapshot cache; synthetic offline evaluation vs nearest/cheapest/highest-rated. Docs: `docs/RECOMMENDATIONS.md` | ✅ (Phase 6) |
| 7 | Evaluation & hardening | Baseline evaluation (Precision@K, Recall@K, NDCG, MRR) on held-out original data, controlled ML experiment only with sufficient consented data, PWA install/offline strategy, PNG icons, CSP, integration and accessibility testing | ⏳ |

## Report Phase 2 — post-MVP features (not silently included; not started)

- Learned personalised preference weights from consented interactions.
- Department/hall popularity patterns.
- Healthy-food discovery.
- Richer exploration and diversity features.

## Open follow-ups from delivery Phases 2–6

- Real email provider (required before any deployment) and password-reset flow.
- Organise the in-person DU-verification process (where/when admins check evidence).
- PNG PWA icons, CSP header, offline strategy (row 7).
- Collect real data with the field guide: area centroids, places, menus, prices (none exist yet).
- Survey real area centroids and place entrances (method + accuracy); until then all
  coordinates are synthetic.
- Review openrouteservice terms/limits and test real routing with a team key before enabling
  `ROUTING_PROVIDER=openrouteservice`; measure campus walking speed/detour to replace the
  1.25 m/s × 1.3 assumptions.
- Choose a tile provider with a suitable plan before any large launch (OSM tiles: pilot only).
- Student data-correction requests for place details (report wrong price/hours) — MVP item 7.
- Generate ~10,000 recommendation interactions from the demo world model in Phase 7.
- Meal-level price suitability (drinks/snacks currently make places look cheaper).
- Learned weights / ML ranking against the weighted baseline (Phase 7, consented data only).
- Verify current official names of recently renamed DU halls and add them; survey hall
  entrances to replace approximate OSM points.
- University switching/onboarding for additional institutions (only when requested).
- Optional: photo evidence storage for verification/price checks (needs a storage decision).

## Standing constraints

- Locked stack; no new services/frameworks without approval.
- Pilot survey (21 respondents, 18 CSE) is exploratory — never presented as university-wide.
- No fabricated places, reviews, survey records or model metrics.
- Hygiene values are community observations, not official certification.
