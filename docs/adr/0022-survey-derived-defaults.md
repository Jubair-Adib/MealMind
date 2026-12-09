# ADR 0022 — Survey-derived defaults and survey data handling

- Status: Accepted (2026-12-08). Migration `0018`. No new dependencies.
- Context: the team's DU student food-preference survey grew from the report's 21-response
  pilot to 51 responses (2 waves). The team confirmed the responses are genuine and asked for
  them to be used across the product (`docs/SURVEY.md`).

## Decisions

1. **One committed aggregate summary is the single source.** A pure, deterministic pipeline
   (`modules/survey/`) reads the git-ignored raw export and writes
   `du_food_survey_2026_summary.json`. The API, the recommendation defaults, the demo generator
   and the tests read that file. `make survey-check` (in `make check`) fails if it drifts from
   the raw export.
2. **Privacy by construction.** Names and timestamps are dropped on read. Free text becomes
   canonical labels. Identifying characteristics and subgroup statistics need at least 5
   respondents, rare opinion answers (fewer than 3) are combined, combined rows are protected
   against subtraction, waves are published by size and dates only, and places named by fewer
   than 5 are left out (summary version 3, amended 2026-12-09).
   Only aggregates are committed or served; no row-level responses are published in any form,
   because name-less rows were re-identifiable by department, hall and living status. The
   raw-file hash and the place-mention list are admin-only.
3. **Cohort default weights = mean of per-respondent Q20 importance shares** (1–5 shifted to
   0–4, quality = mean of taste and food quality). This replaces the Phase 6 mix of two pilot
   ratios and engineering assumptions. Budget, flexibility and comfortable-walk defaults are
   survey medians. `ALGORITHM_VERSION` becomes `weighted-v1.1`. Migration `0018` aligns the
   DB server defaults; existing rows are not rewritten.
4. **Forced-choice answers order the modes** (Q25 maps one-to-one to five modes). Each mode
   carries a `survey_share` so the UI can say how many respondents put it first.
5. **Answers about named real places are never ratings.** Q7/Q8 give only an admin
   field-survey priority list. Q11–17 appear only as an unlinked aggregate. This follows the
   rule that real establishments never get fabricated or indirect ratings.
6. **Synthetic demo data is calibrated, not replaced.** Generator 1.1.0 draws archetype mix,
   budgets (per archetype, smoothed toward the overall mix), walking limits and residency from
   the summary. The data stays fictional and labelled synthetic.
7. **Evidence is labelled.** Every surface that uses the survey says "51 surveyed DU students,
   convenience sample". Nothing presents it as DU-wide statistics.

## Alternatives rejected

- **Raw means of Q20 as weights.** They are nearly identical to the chosen method but treat
  "not important" as a positive weight.
- **Weights from forced choices only (Q25/Q26).** Too few answers per category (4–23) and
  they do not cover environment or reviews.
- **Storing responses in PostgreSQL.** Not needed for any feature, and it would add personal
  data to the product database.
- **Turning go-to-place ratings into reviews.** Rejected: there is no account or consent behind
  them, the free-text place names are ambiguous, and real places must not get indirect ratings.

## Consequences

- Default weights are flatter than before (Likert compression), with environment and reviews
  up and quality and price down. The offline synthetic evaluation and any trained ML model
  must be re-run after `make seed-demo` (generator 1.1.0).
- A future survey round only needs a new export and `make survey-build`. Its waves must be
  added to `codebook.WAVES`.
