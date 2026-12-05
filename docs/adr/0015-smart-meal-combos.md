# ADR 0015 — Smart meal combo generator

- Status: accepted (2026-12-05)
- Scope: a **new requirement** that the team approved on 2026-12-05 ("Feature 04 — Smart Meal
  Combo Generator"). It is not in the feasibility report's MVP or Phase 2 lists. It builds on
  the MVP budget filter (BDT prices with verification dates).
- Context: a student sets a budget (Tk 40–150 in the UI) and says what they want on the plate:
  rice, meat/fish/egg, vegetables, dal. MealMind suggests the items to buy, the total and the
  money left over.

## Decision

1. **Food groups from item names.** There is no food-group column. `groups_of()` reads whole
   words from the item name, in English and common Bangla transliterations (bhat, morog,
   maach, dim, sobji, bhaji, daal …). One dish can cover several groups ("Rice, dal & bhaji").
   Items with no recognised group are never chosen. This is a heuristic: a badly named item can
   be missed. A structured food-group field can replace it later without changing the API.
2. **Optimisation.** Exact 0/1 knapsack-style dynamic programme per place. The state is the set
   of covered wanted groups (at most 2⁴ = 16 states), each item is used at most once, and the
   budget is a hard limit. The objective is lexicographic: most wanted groups covered, then
   lowest total, then fewer items, then names (deterministic ties). A test compares it with
   brute force on 200 random menus.
3. **One place per combo.** A student eats in one place, so combos never mix places. Places are
   ranked by groups covered, total, rating (average, then count) and name.
4. **Which items take part.** Published places the deployment may show (institution and
   synthetic-dataset scope, as in the catalogue), and available, non-archived items with a
   known current price. An unknown price is never treated as affordable.
5. **API.** `GET /api/v1/meal-combos?budget_bdt=&groups=&limit=`: public, no sign-in, read-only,
   `Cache-Control: public, max-age=60`. Budget 10–1000; groups default to all four.
6. **No protein estimate.** The requested design showed "Est. protein". MealMind has no
   measured nutrition data for menu items, and inventing values is not allowed (CLAUDE.md: no
   fabricated results). The page says so instead. It can be added from a cited source (for
   example the Bangladesh Food Composition Table) as per-item data with its source shown.

## Consequences

- No migration and no new table. Prices shown are the latest recorded menu prices; the page
  warns that they may have changed.
- Coverage depends on item naming; the keyword list lives in one place
  (`modules/meal_combos/combos.py`) with parametrised tests.
