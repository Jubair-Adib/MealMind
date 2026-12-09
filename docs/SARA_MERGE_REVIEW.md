# `Sara` branch: review, remediation and scope decisions

- Reviewed branch: `jubair/Sara` at `0b059e7` (6 commits by Sandra-Sara, 2026-12-06 → 12-09),
  based on `main` at `8ecc986`.
- Remediation branch: `sara-remediation` (local only, not pushed, not merged).
- Status: **waiting for the owners' decisions in §4** before any merge.

## 1. Issues found in the first review and what was done

| # | Severity | Issue | Resolution on `sara-remediation` |
| --- | --- | --- | --- |
| 1 | High | Row-level survey responses (51 rows, no names, but re-identifiable) committed to a public repo | Removed; summary-only build; small-cell suppression (k = 3) on every categorical list and the place list; hygiene guard; strict policy restored. History still needs the plan in `SURVEY_HISTORY_REMEDIATION.md` |
| 2 | Medium | Optional Claude API parser in the AI Food Assistant (student text sent to a third party; unapproved `anthropic` dependency) | Removed (`llm.py`, settings, env vars, UI label, tests). Rule parser only; API shape kept (`parser.kind` is always `"rules"`). ADR 0021 amended |
| 3 | Medium | Ten features outside the MVP list, two of them Phase 2 | Kept on the branch, audited (§3); approvals needed (§4) |
| 4 | Medium | Duplicate standalone app `sara/` (own FastAPI on port 8100, the E2E API port) | Parity checked against `modules/canteen_demand` + `mealmind_ml.demand` (§2); `sara/` removed, so the port clash is gone |
| 5 | Low | Budget planner E2E failure | Not test state: the Next.js proxy got `ECONNRESET` from uvicorn (keep-alive race, both default to ~5 s), giving a 500. uvicorn now runs with `--timeout-keep-alive 65` in E2E and `make api`/`make dev` |
| 6 | Low | `minimatch` 11.0.9 advisory GHSA-3924-r96c-gp9w (dev tools only) | Not changed: needs approval (§4) |

## 2. `sara/` feature parity (checked before removal)

| `sara/` capability | Integrated equivalent |
| --- | --- |
| Synthetic canteen history generator | `modules/canteen_demand/demo.py` via `make seed-demo` (`demo` dataset, removable with `make demo-reset`) |
| Features: day of week, weekend, meal time, sales lags 1/7, means 7/28, price and price ratio, intentions, exam/holiday/event, leftover lag and 7-day rate | `mealmind_ml/demand/forecasting.py::build_features` (same set; leak-free tests in `ml/tests/test_demand_forecasting.py`) |
| `HistGradientBoostingRegressor` + 10/90 % quantile models | same, `forecasting._pipeline` |
| Newsvendor preparation quantity with editable shortage/waste costs | `critical_ratio`, `recommended_quantity`; costs are query parameters of the forecast endpoint and editable in the dashboard |
| Date-ordered hold-out, baselines "same day last week" and "7-day mean", MAE/RMSE/WAPE/bias/coverage | `forecasting.evaluate`, `hold_out_days`, shown in the forecast view |
| JSON API (`/api/canteen-demand/*`, no auth) | `/api/v1/admin/canteen-demand/*` with admin / canteen-manager auth, institution scope, CSRF |
| Static dashboard | `/admin/canteen-demand` (chart with table view, day recorder, forecast, managers) |
| CLI `generate/train/predict` | not kept as a CLI: generation is `make seed-demo`; training happens per request on the stored history |

Nothing in the Makefile, tests or CI referred to `sara/`.

## 3. Audit of the ten features

All ten have a migration (where they store data), Pydantic schemas, API tests, web pages,
Vitest and Playwright tests, and an ADR. Checks run on the remediated branch:

- **Permissions:** all 56 state-changing endpoints reject a request without a valid CSRF token
  (probed through the app). Canteen-demand endpoints need admin or canteen manager; managers see
  only assigned canteens (404 otherwise); manager assignment is admin-only and institution
  scoped. Nutrition editing is admin-only. Intentions, crowd reports, budget plans and campus
  picks need a signed-in user.
- **Synthetic/real separation:** every new table has `is_synthetic` + `synthetic_dataset` with
  the CHECK constraint. Synthetic accounts cannot add intentions or crowd reports to real
  places; synthetic nutrition is generated only for synthetic menu items; seeds refuse real
  places.
- **Privacy:** hall/department picks need at least 3 different students (`MIN_STUDENTS`);
  managers see totals only, never which student pre-ordered; crowd reports are rate-limited per
  student (`STUDENT_REPORT_INTERVAL_MINUTES`); assistant questions are never stored or sent out.
- **Honesty:** canteen forecasts on synthetic data carry the synthetic banner and are described
  as pipeline checks; walking times stay labelled estimates; crowd levels show report age and
  count.

| Feature | ADR | Report status | Needs approval? |
| --- | --- | --- | --- |
| 01 Canteen demand prediction | 0012 | New requirement (not MVP, not Phase 2) | **Yes** |
| 02 Canteen manager dashboard + `canteen_manager` role | 0014 | New requirement; adds a user role | **Yes** |
| 03 Student meal intentions (pre-orders) | 0013 | New requirement | **Yes** |
| 04 Smart meal combos | 0015 | Extension of MVP item 2 (budget) | Yes (new scope, low risk) |
| 05 Side-by-side place comparison | 0016 | Extension of MVP item 5 (reuses scores) | Yes (new scope, low risk) |
| 06 Healthy food and nutrition mode | 0017 | **Phase 2** (FR-20) built early | **Yes** (CLAUDE.md: Phase 2 not in MVP without approval) |
| 07 Live crowd and waiting time | 0018 | New requirement | **Yes** |
| 08 Hall and department picks | 0019 | **Phase 2** (FR-19) built early | **Yes** |
| 09 Meal budget planner | 0020 | Extension of MVP item 2 | Yes (new scope, low risk) |
| 10 AI Food Assistant (rules only now) | 0021 | New way to reach MVP items 1–3, 5 | Yes (new scope; external LLM removed) |

The ADRs record a team approval dated 2026-12-05. `CLAUDE.md` requires explicit approval before
scope changes; this review cannot confirm that approval, so the owners should confirm it (or
drop features) before merging.

Not changed by this remediation (also from `Sara`, reviewed and kept): the 51-response survey
defaults (aggregate summary only), the OpenStreetMap import with ODbL attribution and per-row
publish review, SMTP e-mail (credentials only from `.env`, STARTTLS, never logged), the Curzon
Hall photo (CC BY 3.0, credited on `/about/credits`), migrations 0012–0019.

## 4. Decisions needed from the owners

1. **Scope:** confirm (or remove) the ten features, especially the Phase 2 items 06 and 08 and
   the new manager role.
2. **History:** approve Step A (clean branch) and Step B (force-push or delete `jubair/Sara`) of
   `SURVEY_HISTORY_REMEDIATION.md`, and decide who contacts GitHub Support (Step C) and whether
   respondents are told (Step D).
3. **Merge method:** merge the clean branch (keeps Sara's commits) or squash-merge.
4. **Dependency:** approve raising `minimatch` from 11.0.9 to **11.0.10** (smallest patched
   version; published 2026-11-30, 9 days old, so it passes the 7-day cooldown; same SLSA
   provenance as 11.0.9, so no trust downgrade). Proposed change: a pnpm override
   `"minimatch@>=11.0.6 <11.0.10": "11.0.10"` in `pnpm-workspace.yaml`, then
   `pnpm install --no-frozen-lockfile` and `make audit`. This also affects `main`, where
   `make audit` currently fails on the same advisory.
5. **Survey publication:** the team's 2026-12-08 decision to publish name-less rows is reversed
   on this branch; confirm that aggregates-only is acceptable.
