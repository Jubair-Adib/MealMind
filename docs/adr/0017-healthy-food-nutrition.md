# ADR 0017 — Healthy food and nutrition mode

- Status: accepted (2026-12-05)
- Scope: "Feature 06 — Healthy Food & Nutrition Mode". The feasibility report lists healthy-food
  discovery (FR-20) under **Phase 2**; the team asked for it now (2026-12-05), so it is built
  ahead of the rest of Phase 2. Learning personal weights and other Phase 2 items are unchanged.
- Context: students want to filter food by high protein, low calorie, vegetarian, less oily,
  balanced meal and budget protein. Every food item can carry calories, protein, carbohydrate,
  fat and serving size, and estimated values must be labelled separately from verified ones.

## Decision

1. **Data** (migration `0015`). Table `menu_item_nutrition`, one row per menu item: serving
   description and optional grams, kcal, protein, carbohydrate and fat (per serving), `basis`
   (`estimate` = calculated from a cited table or recipe; `verified` = measured or confirmed
   first-hand) and a required `source`. A composite key ties the row to its item and the item's
   place; provenance (`is_synthetic`, `synthetic_dataset`) follows the place.
2. **No invented values for real places.** Real items get nutrition only from an admin
   (`PUT/DELETE /admin/menu-items/{id}/nutrition`, CSRF, audit-logged) with basis and source.
   Calories that do not match the macros (Atwater 4/4/9, ±35 % + 30 kcal) are refused as a
   likely typing mistake. Dev fixtures and the demo dataset get clearly labelled synthetic
   values (`modules/nutrition/synthetic.py`); some dishes are deliberately left without values.
3. **Filters are fixed rules** (`modules/nutrition/rules.py`, unit-tested, returned by the API):
   high protein ≥ 20 g; low calorie ≤ 400 kcal; vegetarian = marked vegetarian with a source;
   less oily ≤ 10 g fat; balanced = 300–900 kcal with protein 10–35 %, carbohydrate 45–65 % and
   fat 20–35 % of energy (adult AMDR, Institute of Medicine 2005); budget protein ≥ 10 g and
   ≥ 0.2 g protein per taka. Unknown is never healthy: an item without nutrition matches no
   nutrition filter; unknown vegetarian status is not vegetarian. "Less oily" is judged by fat
   per serving, because cooking oil is not recorded separately.
4. **API.** Public `GET /healthy-items?filters=&budget_bdt=&verified_only=&sort=` (filters
   combine with AND; sort by price, protein, calories or protein per taka). The public menu
   (`/places/{slug}/menu`) includes `nutrition` per item.
5. **Combos (Feature 04).** A combo now shows "Est. protein" — the sum of its items' recorded
   protein — only when every item has recorded nutrition; "Protein" without "Est." only when all
   are verified. This replaces ADR 0015 §6 (no protein at all) now that a sourced data path exists.
6. **Wording.** Pages say the values are a general guide, not medical or dietary advice.

## Consequences

- Real places show nutrition only after the team records it with a source; until then the
  healthy list shows only synthetic dev/demo items (in development or demo mode).
- A structured oil/cooking-method field could later replace "fat per serving" for "less oily".
