# DU student food-preference survey

How MealMind turns the team's Google Forms survey into product defaults, and where each
result is used. All numbers below come from the committed aggregate summary
`services/api/src/mealmind_api/modules/survey/data/du_food_survey_2026_summary.json`.
`make survey-build` regenerates it; `make survey-check` (part of `make check`) proves it still
matches the raw export.

## 1. Source and provenance

| | |
| --- | --- |
| Instrument | "MealMind – University of Dhaka Student Food Preference Survey", Google Forms, 31 questions |
| Respondents | **51** self-reported DU students |
| Wave 1 | 2026-09-29 – 2026-10-01, **22** responses (86 % CSE). The feasibility report's pilot analysis used the first **21** (18 CSE); one more arrived later on 1 October |
| Wave 2 | 2026-12-06 – 2026-12-07, **29** responses (no CSE; 17 other departments) |
| Confirmation | On 2026-12-08 the team confirmed that all 51 responses were submitted by real DU students themselves and may be used in the project |
| Purpose shown to respondents | The form's introduction (quoted below) named MealMind and said the answers would be used to improve its recommendations. The export contains no separate consent question |

**Reconciliation with the report.** `report_pilot_check` in the summary recomputes the
report's figures from the first 21 responses and gets them exactly: 21 respondents, 18 CSE,
90.5 % spend Tk 80 or less, distance importance 4.10, hygiene 4.00, 76.2 % would travel
farther, 71.4 % definitely/probably would use MealMind. A unit test pins these numbers.

Form introduction, as shown to every respondent:

> MealMind is a student-focused food recommendation platform being developed to help University
> of Dhaka students find suitable food places based on budget, distance, food quality, hygiene,
> environment, and personal preferences. This survey will help us understand students' real food
> habits and preferences so that MealMind can provide more relevant recommendations. The survey
> takes approximately 3–5 minutes.

## 2. Privacy and storage

- The raw export (with names) lives only in the git-ignored `data/raw/survey/`.
- **Published responses (decided by the team, 2026-12-08):** `data/survey/du_food_survey_2026_responses.csv`
  is the full export **without the name column** (40 columns, 51 rows; timestamps and free-text
  answers kept, whitespace trimmed), so students can check the results themselves. It was
  checked before publishing: no names, e-mail addresses or phone numbers in any other cell.
  Treat it as public: the repository is public.
- `make survey-build` writes an anonymised row file to the git-ignored `data/processed/survey/`.
  It has no names, no timestamps (only the wave) and no free text: place answers become
  canonical labels.
- The committed summary has **aggregates only**. Department and hall groups with fewer than 3
  respondents are combined into "Other". The raw-file SHA-256 and the field-survey place list
  are served only to administrators.
- No survey answer is stored in the database or attached to any account.

## 3. Codebook

`modules/survey/codebook.py` maps the 41 export columns to short codes and checks the header
text, so a re-ordered export fails loudly. Option wordings that changed between waves are
merged, e.g. "Department/Institute canteen" becomes "…canteen/tong" and "Food Price" becomes
"Price". Survey spellings of halls and departments map to the reference names in migration
0009 (e.g. "Shahidullah Hall" → "Dr. Muhammad Shahidullah Hall"). Names with no reference
match are kept as reported and flagged (§7).

| Scale | Coding |
| --- | --- |
| Q20 importance | Not 1 · Slightly 2 · Moderately 3 · Very 4 · Extremely 5 |
| Q11–17, Q30 ratings | 1–5 as answered |
| Q19 meal spend | band upper bound: <50 → 50, 50–80 → 80, 81–120 → 120, 121–180 → 180, >250 → 300 |
| Q18 walk to go-to place | band upper bound in minutes: <2 → 2, 2–5 → 5, 6–10 → 10, 11–15 → 15 |
| Q22 extra walk | No → 0, up to 5/10/15 → 5/10/15, "distance does not matter" → 15 (capped) |
| Q23 extra taka | No → 0, up to 20/50/100 → 20/50/100, ">100" → 100 (capped) |

## 4. Methods

- **Uncertainty.** Means come with a deterministic percentile bootstrap 95 % interval (2,000
  resamples, seed 20261208). Shares always show their count and `n`.
- **Cohort default weights.** For each respondent, the Q20 importance of the six engine
  factors is shifted to 0–4, so "not important" adds nothing, matching a 0 on the preference
  sliders. Food quality is the mean of *taste* and *food quality*. The six values are then
  divided by their sum. The default weight is the mean of these per-respondent shares, rounded
  to 3 decimals so they sum to exactly 1. Portion size, variety and service speed are
  reported but have no factor in the engine.
- **Default budget** = median band upper bound of Q19.
- **Comfortable walk** = median of (Q18 band upper bound + Q22 extra minutes).
- **Budget flexibility** = median of (Q23 extra taka / Q19 usual spend), capped at 50 %.
- **Mode order** follows Q25 ("when your budget is limited, what matters most"). Each answer
  matches one engine mode.

## 5. Key results (n = 51)

| Finding | Value |
| --- | --- |
| Importance, mean of 5 [95 % CI] | hygiene 4.10 [3.88, 4.31], food quality 4.06 [3.82, 4.28], distance 4.04 [3.80, 4.26], taste 3.90, price 3.82, portion 3.49, service speed 3.49, environment 3.41, variety 3.41, reviews 3.27 [3.02, 3.53] |
| Usual spend for one meal/snack | Tk 50–80: 54.9 % · Tk 81–120: 27.5 % · below Tk 50: 11.8 % · ≤ Tk 80: 66.7 % · ≤ Tk 120: 94.1 % |
| Would pay more for better, cleaner food | up to Tk 20: 49.0 % · up to Tk 50: 33.3 % · not at all: 7.8 % |
| Walk to today's go-to place | 2–5 min: 39.2 % · 6–10 min: 35.3 % · 11–15 min: 15.7 % |
| Would walk farther for better food | 72.5 % (up to 5 extra minutes is the most common answer) |
| Priority on a limited budget (Q25) | good quality within budget 45.1 % · most food for the price 23.5 % · hygiene 13.7 % · shortest distance 9.8 % · lowest price 7.8 % |
| Tie-breaker at similar prices (Q26) | distance 43.1 %, then food quality and hygiene 15.7 % each |
| Rating of current go-to place (1–5) | hygiene 2.45 [2.26, 2.65] is the lowest; value for money 3.47 is the highest; overall 3.02 |
| Would use MealMind | definitely 52.9 % · probably 23.5 % (76.5 % together) |
| Usefulness of verified DU reviews | 3.98 / 5 [3.71, 4.24] |
| Would rate places afterwards | sometimes 43.1 % · only if it takes < 30 s 31.4 % · regularly 15.7 % · probably not 9.8 % |
| Most wanted (Q28) | best food nearby, best value, student-friendly places (68.6 % each), cheapest nearby 60.8 %, healthy food 45.1 % |
| Most useful styles (Q29) | "best food near you" 72.5 %, "best value for money" 66.7 %, "best hygienic food nearby" 54.9 %, "top-rated by DU students" 52.9 % |

**The two waves differ.** Wave 2 spends more (51.7 % at or below Tk 80, against 86.4 % in
wave 1) and rates food quality as more important (4.22 against 3.66). Both waves are
convenience samples, so neither should be read as the "true" DU picture. The combined
defaults average over both.

## 6. Where the survey is used (traceability)

| Product behaviour | Survey basis | Code |
| --- | --- | --- |
| Cohort default weights: price 0.173, distance 0.189, quality 0.177, hygiene 0.185, environment 0.143, reviews 0.133 (each inside its bootstrap CI) | Q20 | `recommendations/scoring.py` (`COHORT_DEFAULT_WEIGHTS`, `ALGORITHM_VERSION = weighted-v1.1`) |
| Default budget Tk 80, flexibility 25 %, comfortable walk 15 min | Q19, Q23, Q18 + Q22 | `scoring.py` `DEFAULT_*` |
| Cohort-default explanation shown on For You | all of the above | `recommendations/service.py` `COHORT_NOTE` |
| Mode order on For You; "X % put this first" note under each mode | Q25 | `GET /recommendation-modes` (`survey_share`), `recommendations-view.tsx` |
| Public results page `/about/survey`, home and Data & ratings links | all | `GET /survey/summary`, `app/about/survey/` |
| Review form says "about 30 seconds: two ratings required" | Q31 (31.4 % only if < 30 s) | `components/reviews/review-form.tsx` |
| Admin "Survey field list": places students named, to visit first | Q7, Q8 | `GET /admin/survey/field-survey-candidates`, `app/admin/survey/` |
| Demo dataset students (synthetic): archetype mix, budgets, walking limits, residency | Q25, Q19 by Q25 group (smoothed), Q18 + Q22, Q4 | `demo/generator.py` 1.1.0 (`_survey_mix`) |
| Assistant understands "Zahurul Haque", "Amar Ekushay" hall spellings | Q3 | `assistant/parser.py` |
| Product priorities already built (evidence) | Q28/Q29: walking distance, value, hygiene, healthy food (45 %), hall/department picks (29 %), personalised (29 %) | Features 06, 08 and the learned ranker |

**Not used, on purpose:**
- Q11–17 ratings of named real places are **never** turned into ratings, reviews or hygiene
  values of any place (CLAUDE.md). They appear only as an unlinked aggregate ("how students
  rate their usual place today").
- The survey is not interaction data, so it is not used to train the learned ranker.
- The budget planner's 25/40/10/25 meal split stays an example: the survey asked about one
  meal, not a whole day.

## 7. Limitations and data quality

- Convenience sample: wave 1 is mostly CSE, wave 2 has no CSE, and departments and halls are
  unevenly covered (gender and year were not asked). Report results as "51 surveyed DU students", never as DU-wide statistics.
- Stated importance on a Likert scale is compressed: most factors score "very important".
  This makes the derived weights flatter than the old hand-set ones. The forced-choice items
  (Q25, Q26) separate priorities more clearly and drive the mode order. Behaviour logged with
  consent should eventually replace stated importance (ROADMAP row 9).
- Export clean-up: 32 cells had leading tabs or padding (trimmed). 2 respondent names repeat
  (counted only, rows kept: different departments and answers).
- Three names did not match the reference data of migration 0009 at first. "Ruqayyah Hall" is
  the English name of Rokeya Hall (OpenStreetMap way 686319396: name "রোকেয়া হল", name:en
  "Ruqayyah Hall"), so it is now an alias of Rokeya Hall. The departments "Pharmacy" (Faculty
  of Pharmacy) and "Disaster Science and Climate Resilience" are added by migration 0019. No
  survey name is unmatched now. All answers from these students were always counted; only the
  name check was affected.

## 8. Re-running

```bash
# put the Google Forms CSV export at data/raw/survey/responses_2026-12-07.csv (git-ignored)
make survey-build   # rewrites the committed summary + anonymised rows (git-ignored)
make survey-check   # summary == fresh build
```

After a rebuild, the recommendation defaults, the demo generator and the web page all follow
the new summary. Then run `make test`, and re-run `make seed-demo` and `make ml-train` for
demo/ML environments: the synthetic dataset changes when its calibration changes.
