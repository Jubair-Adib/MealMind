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
| PATCH | `/admin/users/{id}` | admin | ✓ | `{role?, status?, reason}`; revokes target's sessions; not on self |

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

## Planned contracts (documented only — NOT implemented yet)

These follow the same conventions and will be specified in OpenAPI when built. The database
tables already exist (`docs/DATABASE.md`).

| Area (phase) | Planned endpoints | Notes |
| --- | --- | --- |
| Favourites & visits | `GET/PUT/DELETE /me/favorites/{place_id}`; `POST /me/visits` | Tables exist; no endpoints yet |
| Password reset (with email provider) | `POST /auth/password-reset/request`, `POST /auth/password-reset/confirm` | Requires real email delivery first |
