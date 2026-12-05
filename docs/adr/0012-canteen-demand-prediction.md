# ADR 0012 — Canteen demand prediction

- Status: accepted (2026-12-05)
- Scope: a **new requirement** that the team approved on 2026-12-05 ("Feature 01 — Canteen Demand
  Prediction"). It is not in the feasibility report's MVP or Phase 2 lists, and it does not change
  the student recommendation engine.
- Context: a canteen manager wants to know how many portions of each item to prepare for
  tomorrow. The prediction uses the day of the week, the meal time, past sales, the price,
  students' meal intentions (pre-orders), exam periods, holidays, campus events and past
  leftovers.

## Decision

1. **Data model** (migration `0012`). There are three institution-scoped tables:
   - `academic_calendar_days`: exam, holiday and event flags, plus a note;
   - `canteen_sales_records`: the price charged, and the quantities prepared, sold and left
     over, plus a sold-out flag;
   - `canteen_pre_orders`.

   Each record has one row per menu item, service day and meal time (`meal_time` enum:
   breakfast, lunch, snacks, dinner).
   - **Composite foreign keys** keep each item in its place and each place in its institution.
     They are (`place_id`, `institution_id`) → `food_places` and (`menu_item_id`, `place_id`)
     → `menu_items`.
   - **CHECK constraints** require `sold ≤ prepared` and `leftover ≤ prepared − sold`, and a
     sold-out row must have sold the whole preparation.
2. **Provenance inheritance.** Each record copies `is_synthetic`, `synthetic_dataset` and
   `data_source` from its place. Real places therefore never receive synthetic sales, and demo
   rows are removed together with the demo dataset.
3. **Model.** The model lives in `ml/src/mealmind_ml/demand/forecasting.py`. It uses
   scikit-learn `HistGradientBoostingRegressor`: one point model with squared error, and three
   quantile models at q10, q50 and q90.
   - **Features:** date-exact lags at 1 and 7 days; a same-weekday mean over 4 weeks; rolling
     means over 7 and 28 days (all strictly before the target); the price ratio; pre-orders;
     calendar flags; the previous day's leftovers; and the 7-day leftover and sell-out rates.
   - **Missing values:** pre-orders that were not recorded stay missing and are never treated as
     zero.
4. **Preparation rule (newsvendor).** The recommended quantity is the demand quantile at
   `shortage_cost / (shortage_cost + waste_cost)`. The default costs are 1.5 and 1.0. The value
   is interpolated between q10, q50 and q90 and kept within that band.
5. **Method selection and honesty.**
   - **Model:** used with at least 56 days and 300 rows of history.
   - **Seasonal baseline:** used with at least 7 days of history. It is the mean of the same
     weekday over the last 4 weeks.
   - **No forecast:** below 7 days the method is `insufficient_history`.

   A new series gets no invented number. Each forecast is evaluated on a chronological hold-out
   of `max(14, min(90, days/5))` days and compared with two baselines. Metrics computed on
   synthetic data are labelled as pipeline checks, not as validation.
6. **No stored model artifacts.** Models are fitted in-process when a forecast is requested.
   They are cached in memory (16 entries) under a fingerprint of the data, so any new or edited
   record refits the model. This avoids joblib files, activation and rollback for a model that is
   cheap to fit: about 5 s the first time, then about 0.2 s from cache.
7. **Access.** Only administrators can use the feature, at `/admin/canteen-demand` (API
   `/api/v1/admin/canteen-demand/*`). Places are limited to the `canteen` and `hall-dining`
   categories of the admin's own institution and to the visible synthetic datasets. Writes need
   CSRF protection and are audit-logged (`canteen_demand.day_saved`).
8. **Demo dataset.** `make seed-demo` adds a deterministic 300-day history for the fictional demo
   canteens and hall dining rooms (generator `VERSION 1.0.0`, part of the dataset digest), and
   `make demo-reset` removes it. It contains 71,742 sales records, 66,203 pre-orders and 63
   calendar days.

## Consequences

- **Censored demand.** Recorded sales understate demand on sold-out days. The model learns from
  the sell-out rate, but it does not un-censor the data. The API notes how many recent days sold
  out.
- **No canteen-manager role.** A dedicated role scoped to one place is future work, and so is a
  student pre-order UI. Pre-orders can now be entered only by administrators. (Students can
  now plan meals in the app; see ADR 0013.)
- **Cold start.** A real canteen needs about 8 weeks of records before the model is used.
