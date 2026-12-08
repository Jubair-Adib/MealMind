# ADR 0010 — Explainable weighted recommendation engine

- Status: Accepted (Phase 6, 2026-12-02). Migration `0010`. No new dependencies.

## Decisions

1. **Feasibility-report formula** `S = Σ w_f·component_f` with six components in [0, 1] and
   normalized weights; implemented as pure functions (`scoring.py`) shared by the API and the
   offline evaluation, so what is evaluated is exactly what is served.
2. **Hard filters before soft scoring**, each exclusion counted and returned.
3. **Bayesian averaging** (k = 5) toward a midpoint-shrunk institution prior for all rating
   components: no review-count bias, missing ratings never become zero, new places are neither
   penalised nor boosted. Mode exclusions require ≥ 3 ratings.
4. **Confidence** measures rating evidence only and is shown to students.
5. **Modes** blend a documented emphasis vector into the student's weights (`α`), plus explicit
   rules (acceptable / hygiene thresholds, strict budget, origin requirement, value-for-money
   component) — not just relabelled lists.
6. **Cohort default weights** derived from the pilot survey only where it has evidence
   (distance vs hygiene importance; quality preference), engineering assumptions elsewhere,
   labelled as such; DB server defaults updated to match. *Superseded 2026-12-08 by ADR 0022:
   all six weights and the budget/flexibility/walk defaults now come from the 51-response
   survey summary.*
7. **Explanations** templated from stored component details only.
8. **Privacy**: anonymous use allowed; runs/feedback stored only with the existing
   `interaction_logging` consent; precise coordinates never stored.
9. **Caching**: in-process feature snapshot keyed by institution + visible datasets, rebuilt
   when a cheap change token changes (counts, timestamps, rating and price sums) — correct
   under moderation and edits, fast otherwise.
10. **Evaluation** on the deterministic demo world against nearest / cheapest / highest-rated /
    random baselines with leave-one-student-out aggregates; results labelled synthetic.

## Alternatives rejected

- Learned weights / ML ranking (Phase 7; needs consented real interactions).
- Treating missing ratings as 0 or excluding unrated places (penalises new places).
- Raw means for ratings (rewards places with one perfect review).
- Database-side scoring in SQL (harder to test/explain; candidate sets are small).
