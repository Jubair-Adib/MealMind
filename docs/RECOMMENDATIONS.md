# Explainable weighted recommendations

Delivery Phase 6 (MVP item 5). Engine version **`weighted-v1.0`**. Decisions: [ADR 0010](adr/0010-weighted-recommendation-engine.md).
Code: `services/api/src/mealmind_api/modules/recommendations/` — `scoring.py` (pure formula,
modes, eligibility, explanations), `service.py` (data, preferences, consent, caching,
persistence), `router.py`, `evaluation.py`. No machine learning is used in this phase.

## 1. Pipeline

1. **Candidates** — published, not archived, not permanently closed food places of the
   deployment's institution, in the datasets visible in the current mode (real data; plus
   `dev_fixture` in development or `demo` in demo mode; never synthetic rows in production).
2. **Hard filters** (order fixed; each exclusion is counted and returned in `excluded`):
   `temporarily_closed` → `no_known_price` (unless `include_unknown_prices`) → `over_budget`
   (no confirmed item ≤ budget) → `no_vegetarian_option` (if vegetarian only) → `no_location` /
   `too_far` (only with an explicit `max_walk_minutes` and a starting point) → mode rules
   (`not_acceptable`, `poor_hygiene`).
3. **Soft score** for every eligible place (§2), with a confidence value (§6).
4. **Order**: score desc, confidence desc, name, slug — deterministic.
5. **Explanation** generated only from the stored numbers used in the score (§7).

## 2. Formula and components

```
S(i, j) = w_p·P(j) + w_d·D(i, j) + w_q·Q(j) + w_h·H(j) + w_e·E(j) + w_r·R(j)
```

All components are in [0, 1], higher is better; weights are ≥ 0 and sum to 1, so S ∈ [0, 1]
(shown as a 0–100 "match"). Each item returns every component's value, weight, contribution
(weight × value, the contributions add up to S), status and evidence.

| Component | Definition |
| --- | --- |
| **P price** | Over confirmed (available, not archived, known-price) items: `P = 0.6·A + 0.4·C`, where `A` = share of items priced ≤ budget `B`, and `C = clamp(1 − m / cap)` with `m` = median price of items ≤ `cap = B·(1 + flexibility)` (flexibility 0–50 %, default 20 %; 0 in *best quality within budget*). |
| **D distance** | Straight-line distance (haversine, metres) from the chosen starting point → estimated walk minutes `t = d·1.3 / 1.25 m/s / 60` (Phase 4 assumptions) → `D = 1 / (1 + (t / T)²)` with `T` = comfortable walk (default 15 min): 1 at the door, 0.5 at `T`, 0.2 at `2T`. Always an **estimate**, never a route. |
| **Q food quality** | Food-quality and taste ratings together, Bayesian-averaged (§3), `(mean − 1)/4`. |
| **H hygiene** | Student hygiene ratings plus team field-checklist visits (each visit counts as 2 ratings), Bayesian-averaged, `(mean − 1)/4`. Never an official inspection. |
| **E environment** | Student environment ratings plus team checklist environment scores, as H. |
| **R reviews** | Overall student rating, Bayesian-averaged, `(mean − 1)/4`. |
| *V value* | Value-for-money ratings — used **only** in *best value* mode (§5). |

## 3. Normalization, shrinkage and missing data

- **Bayesian average** for every rating-based component:
  `mean* = (Σ ratings + k·μ) / (n + k)` with `k = 5` pseudo-ratings (×2 for quality and
  reviews in *best quality within budget*) and `μ` the institution's typical value.
  This prevents review-count bias in both directions: one 5-star review cannot beat fifty
  4.6-star reviews, and one 1-star review cannot sink a new place.
- **Typical value μ** is itself shrunk toward the scale midpoint:
  `μ = (Σ all visible counted ratings + 20·3) / (N + 20)`, so a handful of ratings in the whole
  institution cannot move every place's baseline (or the 3/5 "acceptable" bar).
- **Missing ratings** → the component uses μ (`status: estimated`, confidence 0) — **never
  zero**, and the explanation lists the dimension under `missing`.
- **Unknown prices** → excluded from budget-based ranking by default (counted as
  `no_known_price`); with `include_unknown_prices=true` they are ranked with P = 0.5
  (`estimated`, listed as missing).
- **No starting point** → D is `not_used`; its weight is redistributed proportionally to the
  other factors (shown in `effective_weights`).
- **Place without coordinates** (with a starting point) → D = 0.5 (`estimated`), unless a
  strict walking limit was requested (then excluded as `no_location`).
- Only `published` reviews count, and real places only count real reviews (Phase 5 rule), so
  moderation (hide, hold, restore) changes scores immediately.

## 4. Weights and preferences

- **Cohort defaults** (`weights_source: cohort_default`), used until a student saves their own
  (since `weighted-v1.1`, ADR 0022, method in `docs/SURVEY.md` §4):
  price 0.173, distance 0.189, food quality 0.177, hygiene 0.185, environment 0.143,
  reviews 0.133 — the mean of each survey respondent's Q20 importance shares (51 respondents;
  each weight inside its bootstrap 95 % interval);
  - default budget Tk 80 (median usual meal spend; 66.7 % spend Tk 80 or less);
  - budget flexibility 25 % (median extra taka accepted for better food / usual spend);
  - comfortable walk 15 min (median walk to today's go-to place + extra minutes accepted).
  Values are read from the committed survey summary, never typed by hand. The survey is a
  convenience sample: cohort-level evidence, not anyone's individual preference and not
  representative of all DU students. (Phase 6 used two pilot ratios plus engineering
  assumptions: 0.20/0.20/0.22/0.19/0.09/0.10 with 20 % flexibility.)
- **Student preferences** (`/me/preferences`): six importance sliders 0–5 →
  `w_f = importance_f / Σ importance` (rounded to 3 decimals; the largest absorbs rounding so
  the sum is exactly 1; DB CHECK ±0.005). All zero is rejected. Also budget (Tk 10–5000),
  flexibility (0–50 %), comfortable walk (1–60 min), usual starting area, vegetarian only.
  Demo-dataset students already carry archetype weights from the generator.
- **Per-request overrides**: `imp_price … imp_rating` (all six or none) try weights without
  saving them (anonymous visitors use this; signed-in students can then save).

## 5. Modes

Final weights = `(1 − α)·student weights + α·mode emphasis` (sums to 1).

Modes are listed best overall first, then in the order survey respondents chose the matching
"when my budget is limited" priority (Q25): best quality within budget 45 %, best value 24 %,
hygiene-focused 14 %, closest 10 %, cheapest 8 % (`survey_share` in `/recommendation-modes`).

| Mode | α | Emphasis | Extra rules |
| --- | --- | --- | --- |
| Best overall | 0 | – | none |
| Cheapest acceptable | 0.7 | price | excludes places with ≥ 3 ratings whose adjusted overall < 3/5 |
| Best value for money | 0.6 | 35 % price, 30 % quality, 35 % value-for-money rating (V) | – |
| Closest acceptable | 0.7 | distance | needs a starting point (`422 location_required`); acceptable rule as above |
| Best quality within budget | 0.6 | 60 % quality, 40 % reviews | no budget flexibility; quality/review evidence shrunk twice as strongly |
| Hygiene-focused | 0.6 | hygiene | excludes places whose hygiene evidence (≥ 3 weighted ratings) averages < 3/5 |

Exclusions in modes always need **at least 3 ratings** behind them: missing evidence is not a
bad rating, so new places stay in the list (with low confidence).

## 6. Cold start and confidence

- Students without history or saved preferences get the cohort defaults and content-based
  scoring (no collaborative signals exist in this phase).
- **Confidence** = weight-averaged `n/(n+k)` over the rating-based components (Q, H, E, R, V)
  — how strongly ratings back the subjective factors. Price and distance are stored facts and
  do not raise confidence. Labels: high ≥ 0.7, medium ≥ 0.4, low otherwise. A place nobody
  rated scores like a typical place on Q/H/E/R (not penalised, not boosted) and is labelled
  "Few or no reviews"; `insufficient_evidence` is true when every returned place is low.

## 7. Explanations

Each item has `summary`, up to two `reasons` (the factors lifting the score most above an
average 0.5 component), an optional `caution` (the weakest factor), one sentence per factor
(price, distance, quality, hygiene, environment, reviews), `missing` dimensions,
`distance_basis` (`straight_line_estimate` or `none`) and the confidence label. Every sentence
is built from the stored numbers in the component details (counts, means, prices, metres); the
distance sentence always says "estimate, not a walking route"; hygiene always says "not an
official inspection". Routed walking (Phase 4) is shown on the place page, not used for ranking.

## 8. API, privacy and caching

Endpoints are listed in [`API.md`](API.md#implemented-endpoints-phase-6--recommendations).
- Anonymous visitors get recommendations with cohort defaults; nothing is stored.
- Runs, ranked items (with breakdown and explanation) and feedback are stored **only with the
  `interaction_logging` consent** ("Save my recommendation history"), revocable at any time.
  Stored runs keep the mode, budget, weights, filters and the chosen *area* — never precise
  coordinates (`origin_kind` records only none/area/coordinates).
- Feature snapshots (prices, rating aggregates, observations, coordinates per institution and
  visible datasets) are cached in-process and rebuilt whenever a change token (row counts,
  latest timestamps and rating/price sums) changes — any edit, price update or moderation
  decision invalidates it. Personalised responses are `Cache-Control: private, no-store`;
  the mode list is `public, max-age=3600`.

## 9. Evaluation (synthetic only)

`make rec-eval` → `artifacts/reports/recommendation_eval_synthetic.{json,md}`.

**Protocol.** Demo world (generator 1.0.0, seed 20261201), 250 synthetic students, each with
their home area, budget and comfortable walk. Every method ranks the **same** eligible set
(best-overall hard filters; median 78 candidates). Rating aggregates are leave-one-student-out
(the student's own reviews removed). Ground truth = the generator's latent appeal
(`latent_utility`), which the engine never sees; relevant = top 10 % (≥ 3). NDCG uses appeal
quartile gains 0–3. 95 % intervals: seeded bootstrap over students.

| Method | NDCG@5 | NDCG@10 | P@5 | P@10 | R@10 | MRR |
| --- | --- | --- | --- | --- | --- | --- |
| Weighted, student's own weights | 0.993 | 0.979 | 0.834 | 0.662 | 0.828 | 0.982 |
| Weighted, cohort defaults (cold start) | 0.958 | 0.931 | 0.676 | 0.550 | 0.687 | 0.930 |
| Highest-rated (raw mean) | 0.926 | 0.853 | 0.522 | 0.391 | 0.488 | 0.802 |
| Nearest | 0.786 | 0.757 | 0.458 | 0.378 | 0.472 | 0.677 |
| Cheapest | 0.378 | 0.461 | 0.098 | 0.170 | 0.212 | 0.211 |
| Random (seeded) | 0.391 | 0.401 | 0.106 | 0.110 | 0.137 | 0.284 |

(Full 95 % intervals are in the report; the NDCG@10 intervals of all six methods are mutually
non-overlapping, e.g. cohort defaults [0.923, 0.939] vs highest-rated [0.839, 0.867].)

**Limitations — read before quoting any number.**
- These are **synthetic** results. They show the pipeline behaves sensibly; they are **not**
  evidence of real-world recommendation accuracy and must always be labelled "synthetic".
- The ground truth comes from the same generator family as the data, and the student's own
  weights appear both in the latent appeal and in "weighted, own weights" — that row is an
  optimistic upper bound. The cohort-default row (no personal weights) is the fairer one.
- The latent appeal uses similar signals (price, distance, quality, hygiene, popularity) to the
  engine, which favours weighted methods over single-signal baselines.
- No user study, no real interactions, no temporal split (ratings are not time-ordered in a
  meaningful way in the demo world).

## 9a. Learned re-ranking (Phase 7)

In **best overall** mode, an active learned ranker can re-order the places this engine finds
eligible. The hard filters, components and breakdown on this page stay authoritative and are
returned unchanged. Every other mode, `ranker=weighted`, and any model failure use this weighted
engine. See [`ML_ARCHITECTURE.md`](ML_ARCHITECTURE.md) and [`ML_EVALUATION.md`](ML_EVALUATION.md).

## 10. Known limitations

- Price uses all confirmed items, so cheap drinks or snacks make a place look affordable even
  if meals cost more ("typical affordable item Tk 16"). Meal-level budgets need menu
  categories in the price component (future work).
- Distance is a straight-line estimate from a single starting point.
- Weights and mode emphasis (α, thresholds, k = 5, team visit = 2 ratings) are documented
  engineering choices, not fitted; Phase 7 may learn weights from consented interactions.
- Confidence describes rating evidence only, not price freshness.
