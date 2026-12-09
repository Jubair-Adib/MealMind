# ADR 0014 — Canteen managers

- Status: accepted (2026-12-05)
- Scope: a **new requirement** that the team approved on 2026-12-05 ("Feature 02 — Canteen
  Manager Dashboard"). It is not in the feasibility report's MVP or Phase 2 lists. It builds on
  canteen demand prediction (ADR 0012) and student meal plans (ADR 0013).
- Context: a canteen's manager needs today's numbers and the forecast for their own canteen,
  and must not see or change other canteens' data.

## Decision

1. **Role.** `canteen_manager` joins `student`, `moderator` and `admin` (migration `0014`
   widens `ck_users_user_role`; downgrade turns managers back into students first).
2. **Assignment.** Table `canteen_manager_assignments` holds (`user_id`, `place_id`) pairs.
   Composite foreign keys keep the account and the canteen in one institution, and provenance
   follows the account.
   - **Who assigns:** only admins, by the account's email, within their institution.
   - **Role changes:** assigning a student makes them a canteen manager, and removing their last
     canteen makes them a student again. Each role change ends their sessions, as any role change
     does, and both actions are audit-logged (`canteen_demand.manager_assigned`, `…_removed`).
   - **Refusals:** admins and moderators cannot also be managers (409). Inactive accounts are
     refused, and synthetic accounts cannot manage real canteens (403).
3. **Access.** The canteen demand routes accept admins and canteen managers (`CanteenAuth`).
   - **Admins** see every canteen of their institution, as before.
   - **Managers** see only their assigned canteens. Any other canteen returns 404, not 403, so a
     manager cannot learn which canteens exist.
   - **Assignments:** only admins can list or change them.
   - **Rest of Manage:** a manager has no access (the routes stay admin- or staff-only), and the
     web navigation shows a manager only the canteen dashboard.
4. **Dashboard** (`GET …/places/{id}/dashboard?day=`). It covers one day: today if it has sales,
   otherwise the latest recorded day, or the day the user picks (never a future day).
   - **Day figures:** meals sold and prepared, leftovers (with the number of rows that have no
     leftover recorded), estimated revenue (sold times the price charged, or the current price;
     items with no price are counted and left out), the same weekday last week, and student
     plans for the next day.
   - **Sales by item.**
   - **Student rating:** the mean of published reviews with their count, or none if there are
     no reviews.
5. **Dev fixture.** `make seed` creates `dev-manager@mealmind.test` and assigns it to `[DEV]
   Synthetic Canteen Alpha`. `make demo-reset` refuses to run while real accounts manage demo
   canteens.

## Consequences

- **Revenue is an estimate.** It is not a till total: it depends on the recorded price.
- **Rating is all-time.** The rating is the place's overall average over all time, not that
  day's.
- **No self-service.** A manager cannot ask to manage a canteen. An admin must confirm who runs
  it outside the app.
- **Shared routes.** Managers use the `/admin/canteen-demand` routes and the `/admin` area. The
  path name stays the same so admin links keep working.
