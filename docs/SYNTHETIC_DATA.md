# Synthetic data

MealMind is built and demonstrated with **realistic synthetic data** so that real field data
collection never blocks development, testing, ML experiments or demos. This document explains
what is generated, how, and what it may and may not be used for. Rules for agents are in
`CLAUDE.md` / `AGENTS.md` ("Development strategy, synthetic data and institutions").

## 1. Three separate kinds of data

| Kind | `synthetic_dataset` | Source | Visible when |
| --- | --- | --- | --- |
| Real data | `NULL` | Admin UI, CSV imports (`docs/DATA_COLLECTION.md`), real students | Always |
| Dev test fixtures | `dev_fixture` | `make seed` (`data/synthetic/*.csv`, `[DEV]` names, 3 sign-in test accounts) | Development/test with `DEMO_MODE=false` (E2E tests use these) |
| Demonstration dataset | `demo` | `make seed-demo` (generator below) | `DEMO_MODE=true` only, with the banner "Synthetic demonstration data" |

Every synthetic row has `is_synthetic = true` **and** a dataset name; the database enforces
`is_synthetic = (synthetic_dataset IS NOT NULL)` on users, food places, campus areas, academic
units, residential halls and reviews. Menu items, prices and observations inherit their place's
dataset. Production and staging never display synthetic rows and refuse `DEMO_MODE` and every
seed command.

**Real reference geography is not synthetic.** University of Dhaka neighbourhoods (TSC, Nilkhet,
Palashi, Shahbagh, Azimpur, Chankharpul, Bakshibazar, Katabon, Doel Chattar, Arts Faculty,
Science Library, Charukola, DU Metro Station), 17 residential halls and 46 departments/institutes
are inserted by migration `0009` with `data_source = public_record`; migration `0019` adds the
two departments named in the student survey (Pharmacy, Disaster Science and Climate Resilience;
names only). Coordinates come from
OpenStreetMap (Overpass API, data timestamp 2026-12-01T11:43:06Z; © OpenStreetMap contributors,
ODbL) and record the OSM element in `location_source`. Hall points are a representative feature
inside the hall (building, mosque, entrance road) — approximate and unsurveyed. Three halls had
no reliable OSM match and have no coordinates. BUET halls near Palashi were deliberately
excluded. Recently renamed halls whose current official name could not be confirmed are not
included yet.

## 2. Commands

```bash
make seed-demo                # generate + store (idempotent; prints counts and content hash)
make seed-demo seed=42        # another reproducible world
make seed-demo force=1        # regenerate even if unchanged
make demo-stats               # distribution statistics, no writes
make demo-reset               # remove every demo row (only demo rows)
DEMO_MODE=true make dev       # show it in the app (add DEMO_MODE=true to .env to persist)
```

- **Idempotent:** if the latest `synthetic_dataset_runs` row has the same content hash and the
  rows are present, nothing is written (~1 s). Otherwise the old demo rows are removed and the
  new world inserted **in one transaction** (~5 s); a failure leaves the database unchanged.
- **Safe reset:** only rows with `synthetic_dataset = 'demo'` are deleted (moderation actions,
  reviews, places with their menus/prices/observations/summaries, demo accounts with their
  profiles/preferences). The reset **refuses** if real records depend on demo content (real
  reviews/reports/moderation/favourites/visits/recommendation records on demo places), because
  deleting would remove real data. Dev fixtures and real data are never touched.
- Demo accounts (`…@demo.mealmind.test`) have a non-hash password marker and **cannot sign
  in**. Use the dev fixture accounts (`dev-student@…`, `dev-moderator@…`, `dev-admin@…`) to
  explore demo mode interactively.

## 3. Reproducibility

- Generator: `services/api/src/mealmind_api/modules/demo/generator.py`, version **1.0.0**,
  default seed **20261201**, fixed reference date **2026-11-30** (no timestamps depend on
  "now").
- Each stage (`places`, `menus`, `observations`, `students`, `reviews`, `reports`) has its own
  `random.Random` seeded from `sha256(seed:stage)`; changing one stage does not shift another.
- The SHA-256 of the full generated world is stored in `synthetic_dataset_runs` with the
  version, seed, parameters and counts. Same seed + version + reference data ⇒ same hash
  (tested). Seed 20261201 currently gives `9816aeb48140…`.
- Pure Python standard library (no new dependencies); the generator has no database access.
  `seeding.py` loads the reference geography and writes the result.

## 4. Methodology and assumptions

All numbers below are **engineering assumptions chosen to look plausible**, not measurements and
not survey results, **except the synthetic students' mix** (generator 1.1.0, ADR 0022): their
archetype shares, budgets (per archetype, smoothed toward the overall mix), comfortable walking
limits and residency are drawn from the `demo_calibration` block of the DU survey summary
(51 respondents, `docs/SURVEY.md`). Only shares are used; every demo student stays fictional.
Archetype weight centres, places, prices and ratings remain assumptions.

**Places (80).** 14 canteens, 10 hall-dining rooms, 14 restaurants, 12 cafés, 14 tong shops,
16 street-food stalls, spread over 12 real neighbourhood hubs, 40–380 m from the hub point in a
random direction (`location_method = synthetic`). Names combine Bangla words (flowers, rivers,
seasons) with a category suffix and are checked against a blocklist of well-known real Dhaka
food businesses; hall-dining places never use real hall names. Each place has hidden latent
attributes in [0, 1]: quality, hygiene, environment, popularity and a price level. Category
means: street food and tong shops cheap with low hygiene/environment; restaurants and cafés
pricier with higher hygiene/environment. Hygiene and environment rise with price level and
quality. 4 % are temporarily closed.

**Menus (600 items, 1,011 price observations).** Category-specific pools of common Bangladeshi
items (paratha, khichuri, tehari, kacchi biryani, bhorta, singara, fuchka, chotpoti, cha, lassi,
mishti doi…) with base prices in taka scaled by the place's price level (±10 %) and rounded to
Tk 5 (to Tk 1 under Tk 20). 5 % of prices unknown, 5 % unavailable. 0–2 earlier observations
per item, each about 6 % cheaper 60–80 days earlier; 60–70 % marked verified by the demo data
team account. Vegetarian flags only where obvious, always with a source.

**Field observations (44).** ~45 % of places get 1–2 checklist visits; ratings derive from
latent hygiene/environment plus noise. Labelled as synthetic team observations, separate from
student ratings.

**Students and preferences (250 each).** Fictional display names (common Bangla first name +
initial) — no real people. Real DU departments; real halls (women's halls for female names);
55 % resident, 30 % attached, 15 % non-resident; home area = their hall's point (residents) or
a hub. Five archetypes with Dirichlet-style weights around a centre: budget-first (34 %),
nearby-first (22 %), quality seeker (18 %), hygiene-conscious (14 %), balanced (12 %). Weights
are 3-decimal values summing exactly to 1 (DB CHECK). Budgets depend on archetype (Tk 50–220).
None is DU-verified; 35 % carry the clearly labelled *simulated verified* flag.

**Reviews (2,000) and reports (28).** Review counts per student follow a heavy-tailed
(Pareto) distribution. Which places a student reviews is sampled without replacement with
probability ∝ (0.2 + popularity) · exp(3 · appeal), where appeal (`latent_utility`) combines the
student's weights with affordability (median item price vs budget), nearness
(exp(−distance/700 m) from home), quality, hygiene, environment and popularity. Ratings: food
quality, taste, hygiene and environment = 1 + 4·latent + personal harshness + Gaussian noise;
value for money from affordability and quality; overall = the student's weighted mix,
stretched ×1.3 around 3 (students use the ends of the scale). Optional dimensions are left
unrated 15–30 % of the time. 45 % have a short templated comment mentioning a dish from that
place's menu. Visits within 180 days of the reference date. 2 % withdrawn, 1 % hidden by the
demo moderator (with a moderation action); reports target hidden and some harsh reviews.

## 5. Resulting distributions (seed 20261201)

| Statistic | Value |
| --- | --- |
| Current item prices | min Tk 5, median Tk 40, max Tk 310; 80.6 % at or under Tk 80 |
| Median price by type | tong shop 18, canteen 35, hall dining 35, street food 40, café 45, restaurant 65 |
| Published overall ratings (1–5) | 6 · 89 · 420 · 846 · 568 (mean 3.98) |
| Student budgets | median Tk 80; 52 % at or under Tk 80 |
| Archetypes | 86 budget-first, 60 nearby-first, 39 quality, 33 hygiene, 32 balanced |

Built-in relationships are tested (`tests/test_demo_generator.py`): high-quality places get
clearly higher food-quality ratings; cafés are rated more hygienic than street food;
budget-first students review cheaper places than quality seekers.

## 6. Limitations

- Ratings are a little optimistic (mean ≈ 4) and comments are templated; real reviews are
  noisier, sparser and more varied.
- Distances use straight lines from a single home point; real students move between classes,
  halls and tuition.
- Prices, hours, categories and latent attributes are invented; they do not describe any real
  place, and the place locations are random points near real neighbourhoods.
- No seasonality, Ramadan hours, price shocks, closures or new openings.
- Student archetypes and weights are assumptions, not survey-fitted.

## 7. Recommendation interactions (~10,000) — Phase 7

`modules/demo/interactions.py` (version 1.0.0) simulates **1,000 logged sessions × 10 shown places
= 10,000 impressions** for the 250 demo students. Seeded stages `interactions:traits` and
`interactions:sessions` are separate from the base world, which is unchanged: generator 1.0.0
keeps the same content hash. `make seed-demo` stores them. `make demo-stats` prints their summary.

- **Hidden traits (never stored).** Each student has:
  - *revealed weights:* Gamma-scattered around their stated profile weights and multiplied by an
    assumed population gap `REVEALED_TILT` (price ×1.35, distance ×1.35, hygiene ×0.7,
    environment ×0.75) — students state that they care about hygiene more than they act on it;
  - *category affinity:* archetype tendency + individual noise;
  - *price steepness:* 3–9 in a logistic on typical price / budget;
  - *walking tolerance:* their comfortable walk × lognormal noise;
  - *habit* and a *click threshold*.
- **Sessions.** A per-student count (lognormal activity, at least 1). Times fall in the 12 weeks
  before 30 November 2026. The origin is the home area 70 % of the time, otherwise a random hub;
  the budget is the student's own 75 % of the time, otherwise ×0.75/1.25/1.5.
- **What was shown (logging policy).** The Phase 6 `weighted-v1.0` engine, best overall mode,
  stated weights: its top 7, plus 3 random eligible places at random positions (exploration).
- **Behaviour.** A position is examined with probability `0.95 / position^0.6`. A click follows
  `sigmoid(12 · (utility − 0.78 − threshold))`. After a click the student may plan a visit
  (`visit_intent`) or save the place (a favourite, at most once), or mark it `helpful`;
  `not_helpful` only appears without a visit intention. Non-clicked examined places sometimes get
  `too_expensive`, `too_far` or `dismiss`. A favourite adds a habit bonus later.
- **Graded label.** Saved 3 · visit intention or helpful 2 · click 1 · otherwise or negative 0.
- **Observed (seed 20261201, real DU reference).**
  - Events: 1,761 clicks (17.6 %), 840 visit intentions, 244 saves, 271 helpful, 145 not
    helpful, 104 too far, 9 too expensive, 167 dismissals.
  - Click-through by position falls from about 57 % (1st) to about 8 % (10th); exploration slots
    get about 5 %.
- **Storage.** `recommendation_runs` (`ranker='weighted'`, `filters.simulated=true`, logging
  policy), `recommendation_run_items`, `recommendation_interactions` and `user_favorites`. All are
  `is_synthetic=true, synthetic_dataset='demo'`, owned by demo students and only referencing demo
  places, and deleted with them by `make demo-reset`.

**Assumptions to keep in mind.** The calibration constants (click pivot, slopes, exploration
share) and the revealed-preference tilt are engineering assumptions. They are not measured from
DU students. The ML gain in `ML_EVALUATION.md` depends on the tilt.

## 8. Restrictions on claims

- Results computed on synthetic data (rankings, Precision@K, NDCG, accuracy…) demonstrate that
  the pipeline works. They are **not** evidence of real-world performance and must be labelled
  "synthetic data" wherever shown, including reports and slides.
- Because the generator knows the latent truth, a model can look unrealistically good on it.
  Never compare such numbers with results on real data.
- The Phase 7 learned ranker is trained and evaluated on these interactions; its metrics are
  reported only as synthetic experiments (`docs/ML_EVALUATION.md`), and a synthetic-trained model
  can never serve staging/production.
- Never mix demo rows into real-data analyses: filter `synthetic_dataset IS NULL`.

## 9. Replacing it with real data

1. Collect places, menus, prices and observations with the field guide and import them
   (`docs/DATA_COLLECTION.md`) — they become real rows (`synthetic_dataset IS NULL`).
2. Real student reviews arrive through the normal review workflow.
3. Switch `DEMO_MODE` off and run `make demo-reset` on environments that had demo data.
4. No schema or code changes are needed: every query already separates the datasets.
