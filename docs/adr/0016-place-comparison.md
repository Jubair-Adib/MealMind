# ADR 0016 — Side-by-side food place comparison

- Status: accepted (2026-12-05)
- Scope: a **new requirement** that the team approved on 2026-12-05 ("Feature 05 — Side-by-Side
  Food Place Comparison"). It is not in the feasibility report's MVP or Phase 2 lists. It reuses
  the MVP recommendation score (UC-03: trade distance for better quality).
- Context: a student picks two or three places and compares price, walking time, taste,
  hygiene, environment, reviews and match score in one table, with a plain-language trade-off
  ("B has the better match score, but A is cheaper and closer").

## Decision

1. **One scoring path.** `GET /recommendations/compare?places=&places=[&places=]` scores each
   place exactly like `/recommendations/places/{slug}` (same snapshot, preferences, budget and
   starting point), so the comparison and the recommendations never disagree. No new table.
2. **Best per row on the server** (`recommendations/compare.py`, pure and unit-tested):
   lowest typical price, shortest estimated walk, highest taste/hygiene/environment *after
   shrinkage* (few ratings count less), most reviews, highest match among eligible places.
   A row has a winner only when at least two places have evidence; ties name all; missing
   evidence never wins.
3. **Honest cells.** Ratings show the student mean with the count; "No ratings yet" when there
   are none. A place over budget keeps its column but its match reads "Left out: …" and its
   price is marked "cheapest item, over budget". Walking time is an estimate from straight-line
   distance; without a starting point it is not shown; without coordinates it says "Location
   not surveyed". Hygiene is described as student observation, not an inspection.
4. **No place photos.** The requested mock-up showed photos of each canteen. MealMind's photo
   rule forbids photos that represent a specific listed place without a licensed photo of that
   place, so the column header uses the category mark instead.
5. **Web.** `/compare?places=a,b,c` (shareable; the starting point is never put in the URL).
   Entry points: "Compare" on every place page and "Compare places" on the home page.
   The summary sentence is composed in the browser from `best` and the exclusion reasons.

## Consequences

- "Typical price" is the middle-priced item within the budget cap, not a full-meal price:
  MealMind does not know which items make a meal. The label says "Typical price" for that reason.
- The comparison is private (`Cache-Control: private, no-store`) because it may use the signed-in
  student's preferences.
