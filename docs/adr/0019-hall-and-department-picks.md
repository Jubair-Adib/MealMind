# ADR 0019 — Hall and department picks

- Status: accepted (2026-12-05)
- Scope: "Feature 08 — Hall & Department Based Recommendations" (report FR-19). The report
  lists department/hall popularity patterns under **Phase 2**. The team asked for it on
  2026-12-05, so it is built ahead of the rest of Phase 2. It does not learn weights or change
  the MVP ranking.
- Context: show sections based on the student's profile, such as "Popular among CSE
  students", "Popular near Curzon Hall", "Popular among Nazrul Hall residents", "Trending near
  TSC" and "Hidden gems near your department". Popularity is an additional ranking factor.
  Popular places that break the budget or distance constraints must not be recommended.

## Decision

1. **Signal: public reviews only.**
   - A "like" is a published review with an overall rating of at least 4/5.
   - The viewer's own reviews are never counted.
   - Saved places, visits and other private activity are not used.
   - Only accounts of the same institution and of visible datasets count.
2. **Privacy floor.** A group (department, hall, everyone near an area) makes a place
   "popular" only when at least **3 different students** in it liked the place.
3. **Popularity is one extra factor**, not a replacement for the score
   (`modules/recommendations/cohorts.py`, unit-tested):
   - popularity = likes / (likes + 5)
   - final = 0.7 × the usual weighted score + 0.3 × popularity
   - Tie-break: score, then name.
4. **Hard filters first.** Each section ranks only the places that pass the normal hard
   filters (budget, vegetarian, mode rules). Each section also treats the student's walking
   limit as a hard filter, measured from that section's anchor:

   | Section | Anchor |
   | --- | --- |
   | Department popularity, hall popularity, trending | the chosen start |
   | "Popular near …", hidden gems | the department's campus area |

   Without a chosen start, the department and hall sections are not limited by distance, and
   the response says so.
5. **Sections.**

   | Section | Rule |
   | --- | --- |
   | Popular among {department} students | likes from the department |
   | Popular among {hall} residents/students | likes from the hall; "residents" when the viewer lives there |
   | Popular near {department area} | likes from everyone |
   | Trending near {start} | ≥ 3 likes in the last 30 days, more than an average 30 days of the 90 before |
   | Hidden gems near your department | ≥ 3 reviews averaging ≥ 4.2/5, no more reviews than the median reviewed place, not already in the department or "popular near" section |

6. **Department location.** A department's location is a campus area linked to it
   (`campus_areas.academic_unit_id`, set by staff with a recorded location method). No
   department location is guessed. When none exists, the nearby sections report
   `no_department_area` and show nothing. Halls already have OSM-cited areas.
7. **API.** `GET /recommendations/campus` (sign-in required, `private, no-store`). It takes
   the same query parameters as `/recommendations` (start, budget, walking limit, …) and
   returns:
   - the five sections, each with `status`, `rule`, `anchor` and `picks`;
   - each pick with its normal recommendation item, `final_score`, `popularity`, `students`
     and a readable `signal`.
8. **No new tables.** No migration is needed.
9. **Dev fixtures.** `make seed` adds:
   - five `[DEV] Synthetic Peer` students (DEV-DA/DEV-HA and DEV-DB/DEV-HB);
   - seven synthetic reviews on `[DEV]` Canteen Alpha (popular) and Street Food Zeta (two
     likes, so a hidden gem rather than popular);
   - a `[DEV]` department area for DEV-DA with a synthetic location;
   - the DEV-DA department and DEV-HA hall on the dev student's profile.

   The demo dataset is unchanged. Real departments have no campus area yet, so the nearby
   sections stay empty in demo mode until staff add them.

## Consequences

- With few reviews, most groups stay below the 3-student floor, so sections are empty rather
  than guessed.
- The weight (30 %), the shrinkage (5), the windows (30/90 days) and the gem thresholds are
  engineering assumptions, not results. They are constants in `cohorts.py`.
- Learning weights from consented interactions is still Phase 2 and is not started here.
