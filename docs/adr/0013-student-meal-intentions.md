# ADR 0013 — Student meal intentions

- Status: accepted (2026-12-05)
- Scope: a **new requirement** that the team approved on 2026-12-05 ("Feature 03 — Student
  Meal Intention System"). It is not in the feasibility report's MVP or Phase 2 lists. It links
  student-facing MealMind to the canteen demand forecast (ADR 0012).
- Context: a student can say in advance what they will probably eat ("lunch tomorrow, chicken
  rice at this canteen"). There is no payment and no order. The forecast uses these signals as
  pre-orders.

## Decision

1. **Data model** (migration `0013`). Table `meal_intentions` has one row per student, service
   day and meal time (unique). It stores the place and the menu item. Saving again replaces
   the plan and deleting withdraws it.
   - **Composite foreign keys:** (`user_id`, `institution_id`) → `users`, (`place_id`,
     `institution_id`) → `food_places` and (`menu_item_id`, `place_id`) → `menu_items`. They
     keep the student, the canteen and the item in one institution and the item in its place.
   - **Provenance** follows the student's account. Synthetic accounts cannot plan meals at
     real canteens (service guard), so real demand signals never include synthetic plans.
2. **What can be planned.** Published, non-archived `canteen` and `hall-dining` places of the
   deployment's institution that the deployment may show, and their available items. An item's
   meal times are its meal-category defaults plus the meal times it sold in during the last 60
   days. Plans are allowed from today to 7 days ahead (Asia/Dhaka).
3. **API.** All routes need a signed-in account, and writes need CSRF protection:
   `GET /meal-plans/options`, `GET /me/meal-intentions`, and `PUT` and `DELETE
   /me/meal-intentions/{day}/{meal_time}`. Responses are `private, no-store`.
4. **Forecast link.** For each item, meal and day, the model's `pre_orders` input is the
   admin-entered pre-orders plus the student plans. If students planned a meal period, an item
   nobody chose there counts as 0 rather than unknown. If neither source has data, the value
   stays missing. Plans are part of the data fingerprint, so a new or withdrawn plan refits the
   cached model. Forecast items, totals and the day sheet report `student_plans` separately.
5. **Privacy.** Admins see only counts per item, never which student planned what.
6. **Demo reset.** `make demo-reset` refuses to run while real accounts have plans at demo
   canteens, because deleting those places would delete real rows.

## Consequences

- **Not a commitment.** Plans are non-binding, so the model learns how much they predict.
  History before this feature has no student plans, so their effect is learned only as plans
  accumulate.
- **Double counting.** Admins must enter only pre-orders collected outside the app, or a plan
  is counted twice. The day sheet says so.
- **No cut-off time.** A plan for today can still be changed after the meal has started.
- **No rate limit.** Each student has at most four plans per day, so the table stays small.
- **Synthetic demo history** has no student plans; only admin-entered pre-orders are simulated.
