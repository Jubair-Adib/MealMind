# Learned ranking — architecture (Phase 7)

> **Status:** implemented and served in development/test/demo only. Every model so far was trained
> on the **synthetic** demo dataset. A synthetic-trained model never serves staging/production
> (enforced in code). Evaluation and its limits: [`ML_EVALUATION.md`](ML_EVALUATION.md).

Phase 7 adds a learned ranker on top of the Phase 6 explainable weighted engine
([`RECOMMENDATIONS.md`](RECOMMENDATIONS.md)). It **re-orders** the places that pass the Phase 6 hard
filters. It never replaces them. The weighted engine stays the fallback for every failure and the
only ranker for the five rule-based modes.

## 1. Components and data flow

```text
demo world (generator.py, seed 20261201)        real data (future, consented)
        │                                              │
interactions.py  ── 1,000 sessions / 10,000 impressions ── recommendation_runs/items/interactions
        │                                              │
ml/dataset.py    SessionInstance (logged slates) · RankInstance (all eligible places, synthetic only)
        │
ml/features.py   60 features, ONE function for training and serving (feature_matrix)
        │
mealmind_ml      rankers (pointwise RF/GB/HGB, pairwise logistic) · metrics · splits · registry
        │
ml/training.py   fit → select on validation students → refit → test + 5-fold user-grouped CV
        │
artifacts/models/<version>/  model.joblib · manifest.json · evaluation.json · evaluation.md
        │
ml_model_activations (DB)  version + pinned SHA-256 per institution, append-only
        │
ml/serving.py    verify → load → history + popularity → rank → measured explanations → fallback
        │
GET /recommendations (ranker=auto|ml|weighted) · GET /recommendations/model · /admin/ml/*
```

| Location | Responsibility |
| --- | --- |
| `services/api/.../demo/interactions.py` | Deterministic behavioural simulator: hidden traits, logged sessions, events, favourites |
| `services/api/.../recommendations/ml/features.py` | Feature specification (`FEATURES`), history and popularity accumulators, `feature_matrix` |
| `.../ml/dataset.py` | Training and evaluation instances; leakage controls |
| `.../ml/training.py` | Model comparison, selection, promotion gate, CV, report |
| `.../ml/serving.py` | Activation lookup, verified loading, ML ranking, explanations, fallback reasons |
| `.../ml/admin.py`, `ml/router.py` | Public model info, admin listing/detail/activation/rollback |
| `.../ml/cli.py` | `make ml-train`, `ml-models`, `ml-activate`, `ml-deactivate`, `ml-rollback`, `ml-real-check` |
| `ml/src/mealmind_ml/` | Domain-free tooling: `evaluation/metrics.py`, `evaluation/propensity.py`, `training/rankers.py`, `training/splits.py`, `features/contributions.py`, `registry.py` |

Design choices:

- **Modularity.** The API depends only on the `Ranker` protocol (`fit`, `predict`, `params`) and on
  the manifest. Swapping the model family needs no API change.
- **Domain code.** The synthetic world, the features and the Phase 6 components stay in the API
  package, which is the authoritative recommendation implementation (CLAUDE.md). Generic ML code
  stays in `ml/`.
- **Dependencies.** No new dependencies. The ML stack (scikit-learn 1.9.1, NumPy, SciPy, joblib)
  was already locked in `uv.lock`.

## 2. Synthetic interaction data

Data provenance is covered in `SYNTHETIC_DATA.md` §7. In summary:

- **Volume.** About 1,000 sessions × 10 shown places = 10,000 impressions, from all 250 synthetic
  students over the 80 fictional places, spread across the 12 weeks before 30 November 2026.
- **Logging policy.** Phase 6 `weighted-v1.0` (best overall, the student's stated weights). 3 of
  the 10 slots show random eligible places at random positions (exploration).
- **Behaviour.** Each student has hidden traits: revealed weights scattered around their stated
  weights and tilted by an assumed population stated-vs-revealed gap, category affinity,
  non-linear price and distance sensitivity, habit, and pickiness. Students examine positions with
  decreasing probability (position bias) and react as follows:
  - click when a place appeals;
  - then possibly plan a visit (`visit_intent`) or save it (favourite), or mark it `helpful` or
    `not_helpful`;
  - otherwise sometimes `too_expensive`, `too_far` or `dismiss`.
- **Graded label** of an impression: 0 = ignored or negative feedback, 1 = click,
  2 = visit intention or helpful, 3 = saved.
- **Storage.** `make seed-demo` stores runs, items, events and favourites as `demo` rows (with
  `is_synthetic` and `synthetic_dataset`) of demo students only. The hidden traits are never
  stored.

## 3. Features (`features-v1`, 60 columns)

Every feature is available when the recommendation is requested. Each spec in `FEATURES` carries
its group, definition, normalisation, missing-value rule and monotone direction.

| Group (explanation label) | Features | Normalisation / missing data |
| --- | --- | --- |
| preferences (not explained) | `w_price … w_rating`, `budget_log`, `has_origin` | weights sum to 1 (cohort defaults if unsaved); log budget / log 500 |
| Price for your budget | `comp_price` (P), `price_ratio`, `cheapest_ratio`, `share_within_budget`, `x_price` | ratios to the budget clipped to [0,3]; unknown-price places are hard-filtered first |
| Walking distance | `comp_distance` (D), `walk_ratio`, `x_distance` | straight-line **estimate** / comfortable walk, clipped to [0,5]; 0 with `has_origin=0` |
| Food quality / Hygiene / Environment / Overall reviews | `comp_*`, `conf_*`, `x_*`, `review_count_log` | Phase 6 Bayesian shrinkage (no ratings → typical value, never 0); `conf = n/(n+k)` |
| Value-for-money ratings | `comp_value` | shrunk like the others |
| Type of place | `cat_*` one-hot (6) | all zero for an unknown category |
| Menu | `veg_within_budget`, `menu_size_log` | unknown vegetarian status counts as no |
| Popular with other students | `pop_click_rate`, `pop_positive_rate`, `pop_impressions_log` | smoothed `(clicks+1)/(seen+10)`; **leave-one-student-out** |
| Your history with this place | `h_place_seen_log`, `h_place_click_rate`, `h_place_positive`, `h_place_negative`, `h_place_saved` | 0 = no history |
| Your taste for this kind of place | `h_category_lift`, `h_category_seen_log` | lift vs. the student's own click rate, smoothed |
| Similar to places you liked | `h_sessions_log`, `h_click_rate`, `h_too_*_rate`, `h_price_gap`, `h_walk_gap`, `h_rev_*` (6) | revealed preference = mean component of clicked minus shown items, shrunk by `clicks/(clicks+3)` |

`x_k = w_k · comp_k` is that factor's term in the student's own weighted score, so the model can
reproduce the baseline and learn corrections to it.

**Leakage rules** (tested in `tests/test_ml_pipeline.py`):

- History uses only sessions strictly before the scored one.
- No feature reads a row's own label, its display position or a hidden simulator attribute.
- Review aggregates exclude the scored student's own reviews.
- Popularity excludes the scored student and, during evaluation, comes from training students
  only.

## 4. Models and objectives

| Family | Objective | Constraints |
| --- | --- | --- |
| Random Forest | pointwise regression on graded labels | `monotonic_cst` |
| Gradient Boosting | pointwise regression | none available in scikit-learn, so **comparison only** |
| HistGradientBoosting | pointwise regression | `monotonic_cst` |
| **Pairwise logistic** (RankNet/RankSVM-style) | logistic loss on within-session preference pairs `x_i − x_j` | sign-bounded coefficients (L-BFGS-B) |

**Monotonic constraints** (+1 / −1 on 30 features). A better rating, a cheaper price, a shorter
walk, a favourite or positive feedback may never lower a place's score. A version that was trained
unconstrained learned negative weights on hygiene, distance and value-for-money, through
collinearity with the price features. That produced nonsensical explanations ("value-for-money ↑"
for a place rated 2.5/5) at no accuracy benefit. Only constraint-respecting families can be
selected.

**Position bias.** Two approaches were tested and rejected:

- *Position as a model input:* it is collinear with the logging policy's own score and destroyed
  the quality signal.
- *Inverse-propensity-weighted training:* it added variance and lowered held-out quality.

Position propensities, estimated from the exploration slots, are used for IPS-corrected *logged
evaluation* instead.

The selected model is **the monotone pairwise logistic ranker (C = 0.1)**. Selection is described
in `ML_EVALUATION.md`.

## 5. Model management

- **Versions.** `artifacts/models/<version>/` (gitignored), named `ranker-YYYYMMDD-HHMMSS-<family>`.
  A version is never overwritten and is written atomically (temporary directory, then rename).
- **Manifest.** `manifest.json` records:
  - family, objective and parameters;
  - feature version, full feature specs and monotone constraints;
  - dataset provenance: generator/interaction versions, seeds, content SHA-256s, counts and
    logging policy;
  - training configuration, `config_sha256` and seed;
  - split sizes, metrics summary and promotion gate;
  - serving statistics: training mean (occlusion reference), p01/p99 (in-range check), score
    quantiles (ML-match percentile);
  - runtime library versions, UTC timestamp and the `artifact_sha256`.
- **Reproducibility.** Same configuration → same data hashes → identical predictions
  (`test_training_is_reproducible`). `make ml-train-test` / `--reuse` reuses a version with an
  identical `config_sha256`.
- **Activation.** Append-only `ml_model_activations` (institution, version, **pinned artifact
  SHA-256**, action `activate|deactivate|rollback`, reason, actor, `clock_timestamp()`). The latest
  row wins. An activation requires an existing, hash-consistent, feature-compatible artifact that
  passed its promotion gate. A synthetic model is refused outside development/test. Each decision
  is also an audit-log event.
- **Rollback.** Re-activates the most recent different version. **Deactivate** means the weighted
  engine only.
- **Trusted loading.** joblib/pickle executes code, so:
  1. the version name is validated;
  2. the path must resolve inside `ML_MODELS_DIR` (itself inside the repository) with no symlinks;
  3. the file's SHA-256 must equal both the manifest and the database pin;
  4. only then is it loaded, and it must be a known ranker type.

  Listing and admin views never unpickle.

## 6. Serving

1. Phase 6 builds the snapshot, applies the hard filters and computes the components (unchanged).
2. If `mode = best_overall`, `ranker ≠ weighted`, `ML_RANKING_ENABLED` is true and an activation
   resolves to a verified, compatible model, the model scores every eligible place.
3. **History** is rebuilt from the student's own stored runs, feedback and favourites, **only while
   the recommendation-history consent is active**. Revoking consent stops it immediately.
   Anonymous students get cold-start ranking (preferences only).
4. **Popularity** comes from logged interactions of the institution and the visible datasets,
   excluding the requesting student (60-second cache).
5. The order is by model score, with ties broken by the weighted score, then the original order.
6. **Explanations** come from occlusion on the top results: for each feature group, the score
   difference if that group took its training-average values. For the linear model this is the
   exact additive contribution. Each factor shows its share and the stored facts behind it
   (prices, minutes, rating counts, click counts). Groups with < 4 % of the total effect are
   omitted. The Phase 6 breakdown remains available unchanged.
7. **Confidence** = Phase 6 rating evidence × share of inputs inside the training p01–p99 range
   (labels high ≥ 0.7, medium ≥ 0.4). **ML match** is the score's percentile among validation
   predictions (display only).
8. **Fallback reasons** (always shown to the student): `requested_weighted`, `mode_uses_rules`,
   `disabled_by_configuration`, `no_active_model`, `deactivated`, `synthetic_model_not_allowed`,
   `artifact_missing`, `integrity_failed`, `manifest_invalid`, `incompatible_features`,
   `unknown_model_type`, `prediction_error`.
9. Consented runs store `ranker`, `model_version` and the `learned-v1` algorithm version, plus
   provenance from the user (`is_synthetic`, `synthetic_dataset`).

Public responses never include file paths, hashes, feature statistics or training records
(`test_model_info_is_public_but_reveals_no_internals`).

## 7. Configuration

| Variable | Default | Meaning |
| --- | --- | --- |
| `ML_RANKING_ENABLED` | `true` | Kill switch: `false` means the weighted engine always serves |
| `ML_MODELS_DIR` | `artifacts/models` | Must resolve inside the repository (validated) |

## 8. Real-data path (not yet possible)

`make ml-real-check` counts **real, consented** runs, impressions and clicks against minimums
(150 students, 1,500 sessions, 15,000 impressions, 1,500 clicks). It never trains. The procedure
is in `ML_EVALUATION.md` §7: train only on consented real logs with exploration, select by logged
IPS metrics on user-grouped folds, then confirm online before activating in production.
