# MealMind REST API — v1 contracts

Base path `/api/v1`. Live, authoritative schema: `GET /api/v1/openapi.json` (Swagger UI at
`/api/docs`, ReDoc at `/api/redoc`). Browsers call it same-origin through the Next.js rewrite.

## Conventions

- **JSON** request/response bodies; request bodies reject unknown fields (`422`).
- **Errors** always use one envelope:
  `{"error": {"code": "...", "message": "...", "request_id": "...", "details": [...]}}`.
  `details` (validation) is a list of `{loc, msg, type}` — submitted values are never echoed.
  Common codes: `validation_error` (422), `not_authenticated` / `invalid_credentials` /
  `account_inactive` (401), `forbidden` / `csrf_failed` (403), `not_found` (404),
  `email_taken` / `request_pending` / `profile_incomplete` / `not_pending` / `self_change` /
  `synthetic_account` (409), `invalid_token` / `hall_required` (400), `rate_limited` (429 +
  `Retry-After`), `internal_error` (500, generic message). Catalogue/import codes:
  `duplicate` / `archived` / `not_archived` (409), `import_invalid` (422, `details` = full import
  report), `payload_too_large` (413, any request body over `MAX_REQUEST_BODY_BYTES`, default
  2.5 MB).
- **Auth:** HttpOnly session cookie; every `POST/PUT/PATCH/DELETE` requires `X-CSRF-Token`
  (see `docs/AUTHENTICATION.md`).
- **Pagination:** `?limit=` (1–100, default 20) `&offset=`; response
  `{"items": [...], "total": n, "limit": l, "offset": o}`.
- **Times** ISO-8601 UTC; **money** integer BDT; **IDs** UUID strings (reference data: integers).
- Every response carries `X-Request-ID`.

## Implemented endpoints (Phase 2)

| Method | Path | Auth | CSRF | Description |
| --- | --- | --- | :-: | --- |
| GET | `/health`, `/health/live` | — | | Readiness (DB + PostGIS, 200/503) / liveness |
| GET | `/auth/csrf` | optional | | Issue (or rotate, if signed in) the CSRF token cookie |
| POST | `/auth/register` | — | ✓ | `{email, password, display_name}` → `201 MeResponse`, signs in, sends email link |
| POST | `/auth/login` | — | ✓ | `{email, password}` → `MeResponse`, new session (old one rotated) |
| POST | `/auth/logout` | optional | ✓ | `204`, revokes this session, clears cookies |
| POST | `/auth/logout-all` | user | ✓ | `204`, revokes every session of the user |
| GET | `/auth/me` | user | | `{user, profile}` |
| GET | `/auth/sessions` | user | | Active sessions (`current` flag) |
| DELETE | `/auth/sessions/{id}` | user | ✓ | Revoke one of *my* sessions (`404` otherwise) |
| POST | `/auth/password` | user | ✓ | `{current_password, new_password}` → rotates this session, revokes others |
| POST | `/auth/email-verification/request` | user | ✓ | `202 {status: sent|already_verified}` |
| POST | `/auth/email-verification/confirm` | — | ✓ | `{token}` → `UserOut` with `email_verified_at` |
| GET | `/profile` | user | | `ProfileOut` |
| PUT | `/profile` | user | ✓ | `{display_name, academic_unit_id, residential_hall_id, residency, admission_session}` |
| GET | `/reference/academic-units` | — | | Departments/institutes (`is_synthetic`, `data_source`) |
| GET | `/reference/residential-halls` | — | | Halls (`is_synthetic`, `data_source`) |
| GET | `/verification/du` | user | | My DU status + request history |
| POST | `/verification/du` | user | ✓ | `{evidence_type, evidence_description}` → `201` |
| POST | `/verification/du/{id}/withdraw` | user (owner) | ✓ | Withdraw my pending request |
| GET | `/admin/verification-requests` | moderator, admin | | Queue, `?status=pending|approved|rejected|withdrawn` + pagination |
| POST | `/admin/verification-requests/{id}/approve` | admin | ✓ | `{decision_note}` (3–1000 chars) |
| POST | `/admin/verification-requests/{id}/reject` | admin | ✓ | `{decision_note}` |
| GET | `/admin/users` | admin | | `?q=<email prefix>` + pagination |
| PATCH | `/admin/users/{id}` | admin | ✓ | `{role?, status?, reason}`; revokes target's sessions; not on self; moving a user away from `canteen_manager` removes all their canteen assignments |

Key response shapes (see OpenAPI for full schemas):

```jsonc
// MeResponse
{
  "user": {"id": "uuid", "email": "a@example.com", "role": "student", "status": "active",
           "email_verified_at": null, "is_synthetic": false, "created_at": "…Z"},
  "profile": {"display_name": "Nadia", "academic_unit": {"id": 1, "name": "…", "short_name": "…", "is_synthetic": false},
              "residential_hall": null, "residency": "non_resident", "admission_session": "2022-23",
              "du_verification_status": "unverified", "du_verified_at": null, "is_complete": true}
}
```

## Implemented endpoints (Phase 3 — catalogue, discovery, imports)

### Public discovery (no authentication)

| Method | Path | Description |
| --- | --- | --- |
| GET | `/places` | Paginated discovery of **published, non-archived** places |
| GET | `/map/places` | Every matching place **with coordinates** for the map: same filters as `GET /places`, no sort or paging, ordered by name, at most 500 (`truncated`, `total`, `places_without_location`) |
| GET | `/places/{slug}` | Place details incl. coordinates, provenance, price summary, field-observation summary (404 for drafts/archived) |
| GET | `/places/{slug}/menu` | Non-archived menu items; `price_bdt: null` = unknown |
| GET | `/areas` | Campus areas with kind, optional centroid and public place count |
| GET | `/place-categories`, `/meal-categories` | Reference taxonomies |

`GET /places` query parameters:

| Parameter | Meaning |
| --- | --- |
| `q` (1–100 chars) | Case-insensitive substring match on place name **or** any non-archived menu-item name. `%`, `_`, `\` are escaped. |
| `area`, `category` (repeatable) | Slugs; multiple values are OR-ed. Invalid slug format → 422; unknown slug → no results. |
| `status` (repeatable) | `active`, `temporarily_closed`, `permanently_closed`. **Default: everything except `permanently_closed`.** |
| `budget_bdt`, `price_min_bdt`, `price_max_bdt` (1–100000) | See budget semantics below. `price_min_bdt > price_max_bdt` → 422. |
| `sort` | `name` (default), `price_low` (cheapest confirmed item first; places without confirmed prices last), `recently_verified` (newest `last_verified_at` first, unverified last). Ties always break by name, then id → deterministic pages. |
| `limit` (1–50, default 20), `offset` (0–10000) | Offset pagination; response also echoes `sort`. |

**Budget semantics.** A *confirmed item* is a menu item that is available, not archived and has
a **known** current price. With any of `budget_bdt` / `price_min_bdt` / `price_max_bdt`, a place
matches only if at least one confirmed item satisfies `price ≥ price_min_bdt` and
`price ≤ min(price_max_bdt, budget_bdt)` (inclusive). Unknown prices and unavailable items
never count as within budget. Each item reports `within_budget_items` (count of matching
confirmed items; `null` when no price filter was given) and `prices` =
`{min_bdt, max_bdt, known_price_items, unknown_price_items}` over confirmed items only.

### Admin catalogue (role `admin`; CSRF on writes; all writes audit-logged)

| Method | Path | Description |
| --- | --- | --- |
| GET / POST | `/admin/places` | List all (filter `q`, `visibility=draft|published|archived`) / create (starts as **draft**) |
| GET / PATCH | `/admin/places/{id}` | Details / partial update (coordinates must be inside the Dhaka service box; `verification_status` may only be set to `unverified`/`disputed`) |
| POST | `/admin/places/{id}/publish`, `/unpublish`, `/archive`, `/restore` | Visibility lifecycle (archive replaces deletion) |
| POST | `/admin/places/{id}/verify` | `{note}` → verified now, by this admin |
| GET / POST | `/admin/places/{id}/menu-items` | All items incl. archived / create (optional initial `price`) |
| PATCH | `/admin/menu-items/{id}` | Edit item details; dietary info requires `dietary_info_source` |
| GET / POST | `/admin/menu-items/{id}/prices` | History (newest first) / record an observation `{price_bdt, observed_at, data_source, verified, note}` — append-only; becomes current only if it is the latest; future timestamps rejected |
| POST | `/admin/menu-items/{id}/price/clear` | `{reason}` → current price unknown (history kept) |
| POST | `/admin/menu-items/{id}/archive`, `/restore` | Hide/show an item without deleting it |
| GET / POST | `/admin/places/{id}/observations` | Team field observations (at least one value; ratings 1–5) |
| POST / PATCH | `/admin/areas`, `/admin/areas/{slug}` | Create/update campus areas (kind, centroid, links) |

### Admin dataset imports (role `admin`)

| Method | Path | Description |
| --- | --- | --- |
| POST | `/admin/imports/preview` | `{kind, filename, content}` → `ImportReport` (no writes): per-row action `create`/`update`/`unchanged`/`error`, issues `{row, column, message, severity}`, counts, `already_imported` |
| POST | `/admin/imports/commit` | Same body; one transaction — any error → `422 import_invalid` and nothing written; identical file (SHA-256) → `already_imported`, no changes |
| GET | `/admin/imports` | Committed batches (counts, importer, time) |
| GET | `/admin/imports/{id}/raw` | Original file, verbatim (`text/csv`, attachment, `nosniff`) |
| GET | `/admin/imports/templates/{kind}` | CSV header template |

`kind` ∈ `campus_areas`, `food_places`, `menu_items`, `field_observations`; limits: 1 MB and
5 000 rows per file (`IMPORT_MAX_BYTES`, `IMPORT_MAX_ROWS`). Column dictionary and rules:
`docs/DATA_COLLECTION.md`. Offline validation: `make data-validate kind=… file=…`.

## Implemented endpoints (Phase 4 — nearby places, walking estimates, routes)

Details, formulas and privacy rules: [`MAPPING.md`](MAPPING.md).

Additional `GET /places` parameters:

| Parameter | Meaning |
| --- | --- |
| `near_lat` + `near_lon` | Origin (WGS84 degrees, both required, inside the Dhaka service box). Rounded server-side to 4 dp; never stored or logged. |
| `near_area` | Origin = the area's surveyed centroid (exclusive with `near_lat`/`near_lon`). |
| `radius_m` (50–5000) | Straight-line radius, default 1500 (`NEARBY_DEFAULT_RADIUS_M`); max `NEARBY_MAX_RADIUS_M`. |
| `max_walk_minutes` (1–60) | Estimated walk limit → straight-line radius `t·60·speed/detour` (estimate-based, see MAPPING.md §3). |
| `sort=nearest` | Straight-line distance ascending, then name, id. |

`radius_m`, `max_walk_minutes` or `sort=nearest` without an origin → `422 validation_error`.
With an origin, only places with coordinates within the radius are returned; each item has
`distance: {straight_line_m, estimated_walk_m, estimated_walk_minutes}` (always an
**estimate**) and the response has `location: {origin_source, area, latitude, longitude,
requested_radius_m, effective_radius_m, max_walk_minutes, places_without_location,
estimation: {method: "straight_line_estimate", distance_source, walking_speed_mps,
detour_factor, formula, note}}`. Items also expose `latitude`/`longitude` (null when not
surveyed). `GET /areas` adds `has_coordinates`, `location_method`, `location_accuracy_m`;
`GET /places/{slug}` adds `location_method`, `location_accuracy_m`, `location_observed_at`.

| Method | Path | Description |
| --- | --- | --- |
| GET | `/places/{slug}/walking-route?from_lat=&from_lon=` or `?from_area=` | Routed walking path **or** labelled straight-line estimate (published places only) |
| GET | `/routing/status` | Provider, `routing_available`, profile, attribution, assumptions, cache TTL, max route distance (no secrets) |

Walking-route response: `{place_slug, origin, origin_source, destination, method:
"routed"|"straight_line_estimate", provider, attribution, distance_m, duration_s,
duration_minutes, straight_line_m, geometry (GeoJSON LineString [lon, lat] or null),
fallback_reason, cached, assumptions, note}`. `fallback_reason` ∈ `not_configured`, `too_far`,
`quota_protection`, `timeout`, `provider_error`, `no_route`, `quota_exceeded`,
`invalid_response`. Provider failures never produce an error response — they produce an
estimate with `geometry: null`.

Location error codes (HTTP 422): `location_out_of_area` (origin outside the service box),
`area_without_coordinates` (area has no surveyed centroid), `destination_without_location`
(place has no coordinates). Too many route requests from one client → `429 rate_limited`.
Admin place/area writes accept `location_method` (`gps_phone`, `gps_device`,
`surveyed_other`; required with coordinates), `location_accuracy_m` (1–500) and
`location_observed_at`.

## Implemented endpoints (Phase 5 — reviews, moderation, deployment)

Rules and statuses: [`REVIEWS.md`](REVIEWS.md). All public endpoints are scoped to the
deployment's institution and only show the synthetic datasets allowed in the current mode
(production: none; `DEMO_MODE=true`: `demo`; otherwise `dev_fixture`).

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| GET | `/deployment` | – | `{institution, demo_mode, synthetic_datasets_visible}` (drives the demo banner) |
| GET | `/places/{slug}/reviews?sort=newest\|oldest\|highest\|lowest&limit=1..50&offset=` | – | `{summary, items, total, limit, offset, sort}`; summary = mean + count per dimension, 1–5 distribution, verified/synthetic counts, hygiene note |
| GET | `/places/{slug}/reviews/me` | student | Your review of the place (any status) or 404 |
| PUT | `/places/{slug}/reviews/me` | student + CSRF | Create (201) or edit (200) your review |
| DELETE | `/places/{slug}/reviews/me` | student + CSRF | Withdraw (status `withdrawn`; re-publish by PUT) |
| GET | `/me/reviews?limit&offset` | signed in | Your review history incl. status and moderator note for hidden reviews |
| POST | `/reviews/{id}/reports` | student + CSRF | `{reason, details?}`; one per user and review |
| GET | `/moderation/reviews?state=open\|hidden` | moderator/admin | Queue items `{review, open_reports, report_count, history}` (own institution only) |
| POST | `/moderation/reviews/{id}/hide`, `/restore` | moderator/admin + CSRF | `{reason (3-1000), report_id?}`; audit-logged; aggregate recalculated |
| POST | `/moderation/reports/{id}/dismiss` | moderator/admin + CSRF | `{reason}` |
| GET | `/moderation/reviews/{id}/history` | moderator/admin | Moderation trail (newest first) |

Review body (`ReviewInput`): `rating_overall` and `rating_food_quality` (1–5, required);
`rating_taste`, `rating_hygiene`, `rating_environment`, `rating_value` (1–5 or null);
`comment` (≤ 1000, no links); `visited_on` (date, not future, ≤ 12 months old). Unknown fields
→ 422.

Error codes: `email_not_verified` (403), `synthetic_account` (403, synthetic account on a real
place), `own_review` (403), `review_moderated` (409, hidden/held reviews are read-only for the
author), `duplicate_review` (409), `already_reported` (409), `not_hideable`/`not_hidden`/
`not_open` (409), `rate_limited` (429 + `Retry-After`).

Also new in Phase 5: list items carry `rating: {overall_mean, review_count} | null` and
`synthetic_dataset`; areas carry `location_source` (citation for OpenStreetMap points); admin
location method `external_reference`; `/academic-units` and `/residential-halls` are scoped to
the institution (real DU departments and halls). Staff endpoints only reach records of the
staff member's own institution (others → 404).

## Implemented endpoints (Phase 6 — recommendations)

Scoring rules, normalization, modes and evaluation: [`RECOMMENDATIONS.md`](RECOMMENDATIONS.md).

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| GET | `/recommendation-modes` | – | Six modes with label, description, documented rule, `requires_origin` (`Cache-Control: public, max-age=3600`) |
| GET | `/recommendations` | optional | Ranked, explained places (saved preferences when signed in, cohort defaults otherwise) |
| GET | `/recommendations/places/{slug}` | optional | One place's score breakdown in a mode, its rank, or why it is excluded |
| GET | `/recommendations/runs/{run_id}` | owner | A stored run (only exists with consent) |
| GET | `/recommendations/runs/{run_id}/places/{slug}/explanation` | owner | Stored breakdown and explanation of one result |
| POST | `/recommendations/runs/{run_id}/feedback` | owner + CSRF + consent | `{place_slug, interaction: click\|save\|dismiss\|helpful\|not_helpful\|too_expensive\|too_far, comment?}`; 60/window |
| GET / PUT | `/me/preferences` | signed in (+ CSRF for PUT) | `{importance: {price…rating: 0-5}}` or `reset_weights`, `max_budget_bdt` (10–5000), `budget_flexibility_pct` (0–50), `max_walk_minutes` (1–60), `default_area_slug` / `clear_default_area`, `vegetarian_only` → weights normalized to sum 1 |
| GET / PUT | `/me/recommendation-consent` | signed in (+ CSRF for PUT) | `{granted}` — the `interaction_logging` consent that allows storing runs and feedback |

Query parameters of `/recommendations` and `/recommendations/places/{slug}`: `mode`
(`best_overall`, `cheapest_acceptable`, `best_value`, `closest_acceptable`,
`best_quality_within_budget`, `hygiene_focused`); origin `near_lat`+`near_lon` or `near_area`
(Phase 4 rules; otherwise the saved starting area when `use_saved_area=true`); `budget_bdt`
(10–5000); `max_walk_minutes` (1–60, a **hard** limit); `vegetarian_only`;
`include_unknown_prices`; `imp_price`, `imp_distance`, `imp_quality`, `imp_hygiene`,
`imp_environment`, `imp_rating` (0–5, all or none — per-request weights); `limit` (1–20).

Response (`RecommendationResponse`): `run_id` (null unless consent), `algorithm_version`,
`mode`, `context` (budget, flexibility, cap, walk limit, origin source/area, weights source,
weights, `effective_weights` after mode emphasis and redistribution, `distance_method`),
`candidates`, `eligible`, `excluded` (counts per reason), `items` (`rank`, `place`, `score`
0–1, `confidence` + label, `components[]` with `value`, `weight`, `contribution`, `status`
observed/estimated/not_used, `confidence`, `details`, and `explanation`),
`insufficient_evidence`, `notes`. Personalised responses are `Cache-Control: private, no-store`.

Errors: `location_required` (422, distance mode without a starting point), `validation_error`
(422: unknown mode, incomplete or all-zero importances, unknown area), `consent_required` (409,
feedback without consent), 404 for unknown places/runs or another student's run.

## Implemented endpoints (Phase 7 — learned ranking)

Architecture and evaluation: [`ML_ARCHITECTURE.md`](ML_ARCHITECTURE.md),
[`ML_EVALUATION.md`](ML_EVALUATION.md) (synthetic data only).

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| GET | `/recommendations?ranker=auto\|ml\|weighted` | optional | `auto` (default): the active learned model orders **best overall** results, otherwise (other modes, no or failed model) the weighted engine; `weighted` forces the Phase 6 formula |
| GET | `/recommendations/model` | – | Public model information: `available`, `ranker`, `fallback_reason` + message, `model_version`, `model_label`, `objective`, `trained_at`, `feature_version`, `feature_count`, `training_data` (kind, counts), `evaluation_kind` (`synthetic`), `headline` metrics with 95 % CIs, `notice`. No files, hashes or feature statistics (`Cache-Control: no-store`) |
| GET | `/admin/ml/models` | admin | Serving status, active version, all versions (family, data provenance, splits, gate, metrics summary, `loadable`/`load_error` from a hash check without unpickling) and the last 50 activation decisions (own institution) |
| GET | `/admin/ml/models/{version}` | admin | Summary, feature specs, training configuration, runtime versions, full evaluation JSON and markdown report |
| POST | `/admin/ml/activation` | admin + CSRF | `{model_version: string\|null, reason}` — activate a verified, gate-passing, feature-compatible version (422 otherwise, 404 unknown) or `null` = learned ranking off; audit-logged |
| POST | `/admin/ml/rollback` | admin + CSRF | `{reason}` — re-activate the most recent different version (409 if none) |

Additions to `RecommendationResponse`:
- `algorithm_version` is `learned-v1` when the model ordered the list.
- `ranker` = `{kind: ml|weighted, requested, model_version, model_label, trained_on, fallback_reason, fallback_message, personalization: history|preferences|none, history_sessions, notice}`.
- Each item gets `ml` (null for the weighted engine): `score` (raw), `match` (0–1 percentile), `confidence` + label (rating evidence × in-training-range share), `in_distribution`, `weighted_rank`, `personalized`, `summary`, and `factors[]` (`key`, `label`, `effect` = measured occlusion effect, `share`, `direction` up/down, `detail` with the stored facts).
- `score`, `components` and `explanation` remain the exact Phase 6 breakdown.

Feedback now also accepts `interaction: visit_intent`. `save` also adds the place to the student's
favourites. History is used for personalisation only while the recommendation-history consent is
active.

Fallback reasons: `requested_weighted`, `mode_uses_rules`, `disabled_by_configuration`,
`no_active_model`, `deactivated`, `synthetic_model_not_allowed`, `artifact_missing`,
`integrity_failed`, `manifest_invalid`, `incompatible_features`, `invalid_version`, `unsafe_path`,
`unknown_model_type`, `prediction_error`.

## Implemented endpoints (Phase 8 — product redesign support)

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| GET | `/places/{slug}/menu/{item_id}/prices` | – | Dated price observations of one current menu item of a published place, newest first (max 24): `price_bdt`, `observed_at`, `verification_status`, `is_current`. No notes, recorder or internal fields; 404 for unknown or archived items, other places' items and unpublished places |
| GET | `/me/favorites` | signed in | Your saved places that are still published and visible (list items, newest saved first; `Cache-Control: private, no-store`) |
| PUT | `/me/favorites/{slug}` | signed in + CSRF | Save a published place (idempotent, 204; 404 if not public). Rows carry the user's provenance |
| DELETE | `/me/favorites/{slug}` | signed in + CSRF | Remove a saved place (204; 404 if not saved) |

`save` feedback on a recommendation (Phase 7) also adds the place to the saved places.

> **Scope.** The sections below cover the ten extended features approved by the owners on
> 2026-12-09 (ADRs 0012–0021). Every state-changing endpoint requires the session-bound CSRF
> token.

## Implemented endpoints (canteen demand prediction, 2026-12-05)

See [ADR 0012](adr/0012-canteen-demand-prediction.md).

- **Access:** administrators only. Every response is `Cache-Control: private, no-store`.
- **Places:** only `canteen` and `hall-dining` places of the admin's own institution that are
  visible in the current mode.

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| GET | `/admin/canteen-demand/places` | admin | Places available for demand records |
| GET | `/admin/canteen-demand/places/{id}/days/{YYYY-MM-DD}` | admin | Day sheet: calendar flags plus one row per (item, meal time) with price, pre-orders, prepared, sold, leftover and sold-out. Items default to meal times by category |
| PUT | `/admin/canteen-demand/places/{id}/days/{YYYY-MM-DD}` | admin + CSRF | Save the sheet. An empty row clears it. Future days (at most 14 ahead) accept pre-orders only. 422 on rule violations or another place's item. Rows inherit the place's provenance. Audit-logged |
| GET | `/admin/canteen-demand/places/{id}/forecast?target_date&shortage_cost&waste_cost` | admin | Forecast for the target date (default: tomorrow in Asia/Dhaka, at most 7 days ahead). Costs are > 0 and ≤ 10 (defaults 1.5 and 1.0) |

The forecast response includes:
- `method`: `model`, `baseline` or `insufficient_history`;
- `model_version`, `trained_through`, `history_days`, `training_rows`;
- `critical_ratio`;
- `calendar`;
- per item: `predicted`, `range_low`, `range_high` (the q10 and q90 values from the learned model
  only), `recommended_prep`, `pre_orders`, `sold_same_day_last_week`, and `actual_sold` for
  past dates (values are null when there is no history);
- `totals` and per-meal `meals`;
- `evaluation`: hold-out MAE, RMSE, WAPE and bias for the model and both baselines, model range
  coverage, and out-of-sample daily `actual`/`predicted`/`baseline` points;
- `notes`.

## Implemented endpoints (student meal plans, 2026-12-05)

A meal plan (intention) is a student's non-binding note of what they will probably eat at a
canteen in one meal period: no payment and no order (ADR 0013). All routes need a signed-in
account; writes need the CSRF header. Responses are `Cache-Control: private, no-store`.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/v1/meal-plans/options` | Plannable canteens and hall dining rooms, their available items (`price_bdt`, `meal_times`) and the allowed days (`first_day` = today, `last_day` = today + 7, Asia/Dhaka) |
| GET | `/api/v1/me/meal-intentions` | Your plans from today on, ordered by day and meal |
| PUT | `/api/v1/me/meal-intentions/{day}/{meal_time}` | Body `{place_id, menu_item_id}`; creates or replaces your plan for that meal (200). 403 until the account's email is confirmed (when `REVIEW_REQUIRES_VERIFIED_EMAIL`, as for reviews: plans count as pre-orders); 422 when the item is not offered at that meal time (the `meal_times` of `/meal-plans/options`) |
| DELETE | `/api/v1/me/meal-intentions/{day}/{meal_time}` | Withdraws the plan (204) |

Errors: 401 when signed out; 403 when the CSRF header is missing or a demonstration account
targets a real canteen; 404 for an unknown or hidden canteen or an item not at that canteen;
422 for a day outside the window or an unknown `meal_time`.

The canteen demand endpoints now report `student_plans` on each forecast item, in the forecast
totals and on each day-sheet row. A forecast's `pre_orders` includes the student plans.

## Implemented endpoints (canteen managers, 2026-12-05)

Role `canteen_manager` (ADR 0014). The canteen demand routes above now accept admins **and**
canteen managers. A manager sees only assigned canteens: `GET /places` lists only those, and
every other canteen returns 404.

| Method | Path | Who | Purpose |
| --- | --- | --- | --- |
| GET | `/api/v1/admin/canteen-demand/places/{place_id}/dashboard?day=` | admin, manager | One day's `meals_sold`, `meals_prepared`, `leftover` (+ `leftover_unrecorded`), `revenue_bdt` (estimated: sold × price; `revenue_unpriced_items`), `sold_same_day_last_week`, `rating_average` + `rating_count`, `student_plans_next_day`, `items[]` (sold, prepared, leftover, sold_out, revenue_bdt). Default day: today if recorded, else the latest recorded day; future days return 404. |
| GET | `/api/v1/admin/canteen-demand/places/{place_id}/managers` | admin | The canteen's managers |
| POST | `/api/v1/admin/canteen-demand/places/{place_id}/managers` | admin | Body `{email}`: make a student (or manager) of the admin's institution a manager of this canteen; returns the list. 404 unknown email, 409 admin/moderator or inactive account, 403 synthetic account for a real canteen |
| DELETE | `/api/v1/admin/canteen-demand/places/{place_id}/managers/{user_id}` | admin | Remove; the last canteen turns the account back into a student (204) |

Role changes end the account's sessions. Writes need the CSRF header and are audit-logged.

## Implemented endpoints (smart meal combos, 2026-12-05)

Public, no sign-in (ADR 0015). `Cache-Control: public, max-age=60`.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/v1/meal-combos?budget_bdt=&groups=&limit=` | `budget_bdt` 10–1000 (hard limit), `groups` repeated from `rice`, `protein`, `vegetable`, `dal` (default all four), `limit` 1–20 (default 5). Returns `budget_bdt`, `wanted`, `places_considered` and `combos[]`: per place the cheapest set of priced, available items that covers the most wanted groups — `place` (id, slug, name, category, area, rating average and count, `synthetic_dataset`), `items[]` (name, `price_bdt`, `price_checked_at`, `groups`), `total_bdt`, `saved_bdt`, `covered`, `missing`. Ranked by groups covered, total, rating, name. 422 on invalid input. |

## Implemented endpoints (place comparison, 2026-12-05)

ADR 0016. Optional sign-in (saved preferences are used when signed in); `Cache-Control: private,
no-store`.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/v1/recommendations/compare?places=&places=[&places=]` | Two or three different slugs (422 otherwise; 404 if one is not a visible published place), plus the usual recommendation query (`near_area` or `near_lat`/`near_lon`, `budget_bdt`, `mode`, `imp_*` …). Returns `mode`, `context`, `places[]` in the order requested (`eligible`, `excluded_reason`, `rank`, `item` = the same item as `/recommendations/places/{slug}`) and `best`: row (`price`, `walk`, `quality`, `hygiene`, `environment`, `reviews`, `match`) → slugs of the best place(s), present only when at least two places have evidence. |

## Implemented endpoints (healthy food and nutrition, 2026-12-05)

ADR 0017. Values are per serving and always carry `basis` (`estimate` or `verified`) and `source`.

| Method | Path | Who | Purpose |
| --- | --- | --- | --- |
| GET | `/api/v1/healthy-items?filters=&budget_bdt=&verified_only=&sort=&limit=&offset=` | public | Available items of visible published places **with recorded nutrition**. `filters` repeated from `high_protein`, `low_calorie`, `vegetarian`, `less_oily`, `balanced`, `budget_protein` (AND); `sort` `price` (default), `protein`, `calories`, `protein_per_taka`. Returns `items[]` (price, place, `nutrition`, matched `tags`, `protein_per_taka`), `total`, `rules` (the rule text per tag) and `items_with_nutrition`. `Cache-Control: public, max-age=60`. |
| PUT | `/api/v1/admin/menu-items/{item_id}/nutrition` | admin | Body `serving_description`, `serving_grams?`, `calories_kcal`, `protein_g`, `carbs_g`, `fat_g`, `basis`, `source` (≥ 3 chars). 422 when calories do not match the macros. Returns the admin menu item. Audit-logged. |
| DELETE | `/api/v1/admin/menu-items/{item_id}/nutrition` | admin | Remove the values (the item then matches no nutrition filter). Audit-logged. |

### AI Food Assistant (Feature 10, ADR 0021)

| Method | Path | Who | Purpose |
| --- | --- | --- | --- |
| POST | `/api/v1/assistant/search` | public, CSRF, rate-limited per IP | Body `query` (2–300 chars, Bangla/English/Banglish; never stored), optional `near_area` or `near_lat`+`near_lon` (used when the question names no place). Returns `intent` (`places`, `dish`, `healthy`), `parser` (`kind` always `rules`; `model` and `fallback_reason` always null — no external LLM is called), `interpretation` (`budget_bdt`, `max_walk_minutes`, `origin`, `origin_reason`, `department`, `dish`, `health_tags`, `vegetarian_only`, `mode`, `chips[]` with `matched_text`), `notes`, and one result kind: `recommendations` (a normal recommendation response, top 5), `dishes[]` (menu items of open places with price, check date, place, rating, walking estimate) or `healthy[]` (healthy-food items with walking estimate), plus `total`. Results come only from the database. `private, no-store`. |

### Meal budget planner (Feature 09, ADR 0020)

| Method | Path | Who | Purpose |
| --- | --- | --- | --- |
| GET | `/api/v1/me/budget-plan` | signed in | The saved plan, or the example allocation with `saved=false`: `total_bdt`, `days`, `per_day_bdt`, `shares` (`breakfast`, `lunch`, `snacks`, `dinner` %) and `meals[]` (`meal`, `share_pct`, `amount_bdt`; whole taka, sum = per day). `private, no-store`. |
| PUT | `/api/v1/me/budget-plan` | signed in, CSRF | Body `total_bdt`, `days` (1–31), `shares` (sum 100). Tk 20–2,000 per day. 422 otherwise. |
| DELETE | `/api/v1/me/budget-plan` | signed in, CSRF | Forget the plan (returns the example). |
| GET | `/api/v1/budget-plan/options?total_bdt=&days=&breakfast_pct=&lunch_pct=&snacks_pct=&dinner_pct=` | public | `plan` (the allocation, as above) and `meals[]`: `amount_bdt`, `items_within`, `places_within`, `options[]` (one item per place, the dearest within the amount, best adjusted rating first, max 3), `cheapest_bdt`, `shortfall_bdt` (when nothing fits). `categories` lists the menu categories counted per meal. `Cache-Control: public, max-age=60`. |

### Hall and department picks (Feature 08, ADR 0019)

| Method | Path | Who | Purpose |
| --- | --- | --- | --- |
| GET | `/api/v1/recommendations/campus?near_area=&near_lat=&near_lon=&budget_bdt=&max_walk_minutes=&vegetarian_only=&use_saved_area=` | signed in | Five `sections` (`department_popular`, `hall_popular`, `near_department`, `trending_near_you`, `hidden_gems`), each with `title`, `rule`, `status` (`ok`, `empty`, `needs_department`, `needs_hall`, `needs_location`, `no_department_area`), `anchor` (area distances are measured from) and `picks[]` (`item` = a normal recommendation item, `final_score` = 0.7 × score + 0.3 × popularity, `popularity`, `students`, `signal`). Hard filters (budget, walking limit from the anchor) apply before popularity. Popularity counts other students' published reviews of 4★+ with at least 3 students per group. Also returns `department`, `hall`, `context`, `popularity_weight`, `min_students`, `notes`. `private, no-store`. |

### Live crowd and waiting time (Feature 07, ADR 0018)

| Method | Path | Who | Purpose |
| --- | --- | --- | --- |
| GET | `/api/v1/crowd` | public | `live[]`: places with a report in the last 30 min (`live_minutes`), quietest first, each with `status` (`level` low/moderate/busy, `wait_band`, `wait_min_minutes`, `wait_max_minutes` (null = open-ended), `source` staff/student, `reports`, `confidence`, `updated_at`, `age_minutes`). `not_live[]`: reported in the last 12 h but not in the live window (no level shown). `no-store`. |
| GET | `/api/v1/places/{slug}/crowd` | public | One place's `status` (not live: `level` null, `updated_at` = last report), and `you` (signed in: `can_report`, `reason`, `source`, `next_report_at`; else null). `private, no-store`. 404 for unknown/unpublished places. |
| POST | `/api/v1/places/{slug}/crowd-reports` | signed in, CSRF | Body `level`, `wait_band` (`under_5`, `5_to_10`, `10_to_20`, `over_20`). Staff (the place's canteen manager or an admin) set the status on their own (audit `crowd.staff_update`); students: 403 until their email is confirmed (when `REVIEW_REQUIRES_VERIFIED_EMAIL`, the same rule as reviews), 429 if they reported the place in the last 10 min, 20 reports per account per hour. 403 for synthetic accounts on real places. Returns the new place crowd (201). |

Also: `MenuItemOut.nutrition` (public menu and admin menu) and, on `/meal-combos`, `protein_g` +
`protein_basis` per combo (null unless every item has recorded nutrition).

## Implemented endpoints (student survey, 2026-12-08)

ADR 0022, `docs/SURVEY.md`. Aggregates only; the raw responses are never served.

| Method | Path | Who | Purpose |
| --- | --- | --- | --- |
| GET | `/api/v1/survey/summary` | public | The committed survey summary without admin fields: `n`, `waves` (size and dates only), `report_pilot_check`, `respondents` (department/hall/living groups < 5 combined), `importance[]` (mean, sd, `ci95`, `top2_share`, distribution), `defaults` (weights + `weights_ci95`, `budget_bdt`, `max_walk_minutes`, `flexibility_pct`, `method`), `spend`, `walking`, `tradeoffs`, `mode_preference`, `current_habits`, `product`, `demo_calibration`, `data_quality`. 404 when `INSTITUTION_SLUG` is not `du`. `public, max-age=3600`. |
| GET | `/api/v1/admin/survey/field-survey-candidates` | admin (DU) | Places named in Q7/Q8 with `respondents`, `as_go_to`, `as_nearest`, `area_hint`, `unmatched_answers` and a note that these are not ratings. `private, no-store`. |

Also: `GET /recommendation-modes` now lists best overall first, then modes by survey priority
(Q25), each with `survey_share` (null for best overall).

## Planned contracts (documented only — NOT implemented yet)

These follow the same conventions and will be specified in OpenAPI when built. The database
tables already exist (`docs/DATABASE.md`).

| Area (phase) | Planned endpoints | Notes |
| --- | --- | --- |
| Favourites & visits | `GET/PUT/DELETE /me/favorites/{place_id}`; `POST /me/visits` | Tables exist; no endpoints yet |
| Password reset (with email provider) | `POST /auth/password-reset/request`, `POST /auth/password-reset/confirm` | Requires real email delivery first |
