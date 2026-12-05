# ADR 0020 — Meal budget planner

- Status: accepted (2026-12-05)
- Scope: "Feature 09 — Intelligent Budget Planner", a new team request (2026-12-05). It builds
  on MVP item 2 (budget in taka and price suitability). The report does not list a multi-day
  planner, so this is an extension: it does not change ranking, filters or the per-item budget
  that recommendations use.
- Context: a student sets a daily or multi-day food budget, sees the amount available per day
  and its split over breakfast, lunch, evening snacks and dinner. The brief's example is Tk 1,400
  over 7 days = Tk 200 a day = 50 / 80 / 20 / 50. The split is adjustable to the student's
  preference.

## Decision

1. **Arithmetic on the server** (`modules/budget_planner/rules.py`, unit-tested). This keeps
   business logic out of the client.
   - Per day is total ÷ days, rounded down to whole taka.
   - Shares are whole percentages that add up to 100.
   - The taka split uses the largest-remainder method, so the four meals always add up to the
     day exactly. Ties go to the earlier meal.
   - The client only rebalances the share sliders, which is input handling: moving one meal
     spreads the rest proportionally, in exact integer arithmetic.
2. **Example allocation 25 / 40 / 10 / 25 %.** It reproduces the brief's example. It is
   labelled as an example and is not a survey result. A meal set to 0 % is skipped.
3. **Limits.** Between 1 and 31 days, and Tk 20 to Tk 2,000 per day. These are enforced by
   Pydantic and by database CHECK constraints.
4. **Saved plan** (migration `0017`). Table `meal_budget_plans` has one row per account,
   tied to the user and institution by a composite key, with provenance from the account.
   - `GET/PUT/DELETE /me/budget-plan` require sign-in. PUT and DELETE also require CSRF.
   - Without a saved plan, GET returns the example with `saved=false`.
5. **"Intelligent": what each meal's amount buys.** `GET /budget-plan/options` is public.
   It takes the total, the days and the shares, and returns the allocation plus, per meal:
   - the menu items normally sold at that meal (the Feature 03 mapping by menu category;
     uncategorised items count for lunch) that cost no more than the meal's amount;
   - the number of items and places;
   - up to 3 places, each with the dearest item still within the amount, best adjusted rating
     first (shrunk toward 3/5 with 5 pseudo-reviews);
   - when nothing fits, the cheapest item for that meal and the shortfall in taka.

   No item is guessed for a meal. If no item has that meal's category, the page says so.
6. **UI.** `/budget` ("Meal budget planner") has:
   - a total budget slider and day choices (just today, 5, 7 or 10 days);
   - the amount available per day and a row per meal with its share, amount and a
     single-colour bar.

   A four-colour stacked bar was rejected. With the design tokens available (turmeric is
   reserved for taka), the closest adjacent pair stays below the normal-vision separation
   floor of 15 ΔE. One-colour bars with text labels need no colour coding.

## Consequences

- Suggestions are only as current as recorded menu prices. The page says so.
- Places are not filtered by distance here. The planner is about money, and location-based
  choice stays in For you and Campus picks.
