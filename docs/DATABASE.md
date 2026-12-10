# MealMind Database Schema

PostgreSQL 18 + PostGIS 3 · SQLAlchemy 2 models in `services/api/src/mealmind_api/modules/*/models.py` ·
Alembic migrations in `services/api/migrations/versions/`. Phase 2 created the MVP schema;
Phase 3 (`0005`) extended the catalogue for management, discovery and dataset imports;
Phase 4 (`0006`) added coordinate provenance for maps and walking distances; Phase 5
(`0007`–`0009`) added institutions, review/moderation fields, synthetic-dataset provenance and
real DU reference geography; the approved extended features (2026-12-09, ADRs 0012–0021) added
`0012`–`0017` (canteen calendar/sales/pre-orders, meal intentions, canteen managers, menu-item
nutrition, crowd reports, budget plans), and `0018`–`0019` align survey-derived defaults and
reference departments. Every new table carries `is_synthetic` + `synthetic_dataset` with the
CHECK constraint and an institution-consistent foreign key. Identity,
profile, verification and **catalogue** tables are used by endpoints; review, preference and
recommendation tables exist with constraints but have **no API yet**.

## Conventions

| Topic | Rule |
| --- | --- |
| Keys | `UUID` primary keys (`gen_random_uuid()`) for entities; `INTEGER IDENTITY` for small reference tables; `BIGINT IDENTITY` for append-only logs. |
| Enums | `VARCHAR` + named `CHECK` constraint (not native PG enums) so values can be added with a simple migration. |
| Names | Deterministic constraint names: `pk_<table>`, `fk_<table>_<col>_<ref>`, `uq_<table>_<col>`, `ck_<table>_<name>`, `ix_<table>_<cols>`. |
| Time | `TIMESTAMPTZ`, stored in UTC (sessions use `timezone=UTC`); displayed in Asia/Dhaka by the UI. |
| Money | Whole Bangladeshi taka as `INTEGER` (`*_bdt`), `CHECK 1..100000`. `NULL` = unknown (never guessed). |
| Geography | `geography(Point,4326)` (WGS84 lon/lat) with GiST indexes; `ST_Distance` returns **meters**. Straight-line distance must be labelled an estimate. |
| Provenance | Catalogue rows carry `data_source` (`field_survey`, `owner_submitted`, `student_submitted`, `admin_entered`, `public_record`, `synthetic_seed`), `is_synthetic`, and verification status + `last_verified_at`. |
| Ratings | 1–5 `SMALLINT`; optional dimensions (hygiene, environment, value) keep **their own counts** so missing hygiene is never treated as good hygiene. |
| Privacy | No student ID numbers, no raw IPs, no evidence documents. Session/verification/CSRF secrets are stored only as SHA-256 hashes; passwords only as Argon2id hashes. |
| Deletion | User-owned data cascades on user deletion; moderation history and reviewer references use `RESTRICT` so accountability records cannot silently disappear. Catalogue records are **archived** (`archived_at`), never deleted by the application. |
| Visibility | A place is public only when `published_at IS NOT NULL AND archived_at IS NULL` (partial index `ix_food_places_public`); drafts and archived places never appear in discovery. |
| Search | `pg_trgm` GIN indexes on `food_places.name` and `menu_items.name` serve case-insensitive substring search (`ILIKE`, wildcards escaped). |
| Imports | Every committed CSV is stored verbatim in `import_batches` (SHA-256 unique → identical files import once); imported rows carry `import_batch_id`; `external_ref` keys make re-imports idempotent updates. |

## Migrations

| Revision | File | Contents |
| --- | --- | --- |
| `0001` | `20261201_0001_enable_postgis.py` | `CREATE EXTENSION postgis` (Phase 1, unchanged) |
| `0002` | `20261201_0002_identity_organization_verification_audit.py` | users, sessions, email tokens, consents, auth rate limits, academic units, halls, student profiles, DU verification requests, audit log |
| `0003` | `20261201_0003_food_place_catalogue_menus_prices.py` | campus areas, place/meal categories, food places, rating summaries, menu items, price history |
| `0004` | `20261201_0004_engagement_moderation_recommendations.py` | reviews, review reports, moderation actions, preference profiles, favourites, visits, recommendation runs/items/interactions |
| `0005` | `20261201_0005_catalogue_management_imports_observations.py` | `pg_trgm`; place publication/archival (`published_at`, `archived_at`), contact phone, `external_ref`, verifier, import provenance; menu dietary info **with source**, archival, `external_ref`; price-observation natural key; Bangladesh coordinate CHECKs; trigram + partial indexes; new `field_observations` and `import_batches`; reference taxonomy (6 place types, 6 meal categories, 4 named areas — names only, no coordinates); place status `hidden` replaced by archival |

| `0006` | `20261201_0006_geographic_provenance.py` | `location_method` (enum), `location_accuracy_m` (1–500 m), `location_observed_at` on `campus_areas` and `food_places`; CHECKs: coordinates require a method, `synthetic` method only on synthetic rows; backfill (`synthetic` for synthetic rows with coordinates, else `unspecified`) |

| `0007` | `20261201_0007_institutions.py` | `institutions` (DU = id 1); `institution_id` on academic units, halls, campus areas, users, student profiles, verification requests, food places (backfilled to DU); per-institution name uniqueness; composite FKs keeping related rows in one institution (see ADR 0008) |
| `0008` | `20261201_0008_reviews_demo_provenance.py` | `synthetic_dataset` (+ consistency CHECK) on users, food places, campus areas, academic units, halls, reviews (existing synthetic rows → `dev_fixture`); `synthetic_dataset_runs`; reviews: `rating_taste`, status `withdrawn`, `simulated_du_verified`, CHECKs `synthetic_never_verified`, `simulation_only_synthetic`; rating summaries: taste sum/count; moderation action `dismiss_report`; location method `external_reference`, `location_source` on areas and halls, `location_method` on halls |
| `0009` | `20261201_0009_du_reference_geography.py` | Real DU reference data: coordinates for TSC/Nilkhet/Palashi/Shahbagh and 9 more neighbourhood/landmark areas, 17 halls (14 with points, also offered as campus areas), 46 departments/institutes — OpenStreetMap-sourced points, ODbL (see `docs/SYNTHETIC_DATA.md` §1) |

| `0010` | `20261202_0010_recommendation_engine.py` | `user_preference_profiles.budget_flexibility_pct` (0–50, default 20); weight server defaults = cohort defaults (.20/.20/.22/.19/.09/.10; existing rows unchanged); `recommendation_runs.institution_id` (backfilled to DU), `mode` (CHECK: six modes), `origin_kind` (none/area/coordinates — coordinates are never stored) |
| `0011` | `20261203_0011_ml_ranking.py` | `ml_model_activations` (append-only, institution-scoped; latest row wins; a row without a model = weighted engine); `recommendation_runs.ranker` (`weighted`/`ml`) and `model_version` (set iff `ml`); `is_synthetic`/`synthetic_dataset` on recommendation runs, interactions and favourites (backfilled from the user); interaction type `visit_intent` |
| `0012` | `20261205_0012_canteen_demand_prediction.py` | `academic_calendar_days` (exam/holiday/event flags), `canteen_sales_records` (prepared/sold/leftover per item, meal time and day), `canteen_pre_orders`; unique `food_places (id, institution_id)` and `menu_items (id, place_id)` for composite foreign keys |
| `0013` | `20261205_0013_student_meal_intentions.py` | `meal_intentions`: a student's non-binding plan to eat one item at a canteen in one meal period (one per student, day and meal time); composite keys; provenance follows the account |
| `0014` | `20261205_0014_canteen_managers.py` | `users.role` accepts `canteen_manager`; `canteen_manager_assignments` (which canteens a manager runs). Downgrade turns remaining managers back into students |
| `0015` | `20261205_0015_menu_item_nutrition.py` | `menu_item_nutrition`: calories, protein, carbohydrates, fat per stated serving, basis `estimate`/`verified` and source; provenance follows the place |
| `0016` | `20261205_0016_crowd_reports.py` | `crowd_reports`: crowd level and waiting time per place, reporter and time (only recent reports count as live) |
| `0017` | `20261205_0017_meal_budget_plans.py` | `meal_budget_plans`: one plan per account (total Tk, days, breakfast/lunch/snacks/dinner shares) |
| `0018` | `20261208_0018_survey_cohort_defaults.py` | Preference-profile server defaults follow the DU student survey (51 respondents): weights .173/.189/.177/.185/.143/.133, budget flexibility 25 %; existing rows unchanged (`docs/SURVEY.md`, ADR 0022) |
| `0019` | `20261208_0019_survey_departments.py` | Departments named in the survey but missing from `0009`: Pharmacy (Faculty of Pharmacy) and Disaster Science and Climate Resilience; `public_record`, names only |
| `0020` | `20261210_0020_verification_id_proof.py` | ID-proof attachment columns on `student_verification_requests` (Jubair's branch). Legacy since `0021`: never written or read |
| `0021` | `20261210_0021_student_email_verification.py` | Student verification by institutional email (ADR 0023): `institutions.student_email_domains` (DU = `du.ac.bd`) and policy `institutional_email`; `student_profiles.du_verified_email`; statuses only `unverified`/`verified`, recalculated for existing profiles and review badges; the request table and `du_verification_request_id` stay as unused legacy data (nothing deleted) |

All revisions have working downgrades (`0019 → 0001`). The `0005` downgrade deliberately
fails if real places/menus still reference the reference rows it inserted (FK `RESTRICT`); `make test-db` runs a full
downgrade → upgrade → `alembic check` cycle on the test database before every DB test run.
Create new revisions with `make migration m="..."`; never edit an applied revision.

## Entity-relationship diagram

```mermaid
erDiagram
    users ||--o| student_profiles : "has profile"
    users ||--o{ user_sessions : "signs in with"
    users ||--o{ email_verification_tokens : "confirms email with"
    users ||--o{ user_consents : "grants"
    users ||--o{ student_verification_requests : "submits"
    users |o--o{ student_verification_requests : "reviews (admin)"
    student_verification_requests |o--o| student_profiles : "backs VERIFIED status"
    academic_units |o--o{ student_profiles : "department / institute"
    residential_halls |o--o{ student_profiles : "hall"
    users |o--o{ audit_logs : "actor"

    place_categories ||--o{ food_places : "categorises"
    campus_areas |o--o{ food_places : "located in"
    users |o--o{ food_places : "created by"
    food_places ||--o| place_rating_summaries : "aggregates"
    food_places ||--o{ menu_items : "offers"
    meal_categories |o--o{ menu_items : "categorises"
    menu_items ||--o{ menu_item_price_history : "price observations"

    food_places ||--o{ field_observations : "observed (team, not ratings)"
    users |o--o{ field_observations : "recorded by"
    import_batches |o--o{ food_places : "imported by"
    import_batches |o--o{ menu_items : "imported by"
    import_batches |o--o{ menu_item_price_history : "imported by"
    import_batches |o--o{ field_observations : "imported by"
    users |o--o{ import_batches : "committed by"
    academic_units |o--o{ campus_areas : "department area"
    residential_halls |o--o{ campus_areas : "hall area"
    food_places ||--o{ reviews : "receives"
    users ||--o{ reviews : "writes (1 per place)"
    reviews ||--o{ review_reports : "reported by"
    users ||--o{ review_reports : "reports"
    users ||--o{ moderation_actions : "moderates"
    reviews |o--o{ moderation_actions : "target"
    food_places |o--o{ moderation_actions : "target"
    review_reports |o--o{ moderation_actions : "resolves"

    users ||--o| user_preference_profiles : "explicit preferences"
    campus_areas |o--o{ user_preference_profiles : "default area"
    users ||--o{ user_favorites : "saves"
    food_places ||--o{ user_favorites : "saved"
    users ||--o{ place_visits : "visits"
    food_places ||--o{ place_visits : "visited"

    users ||--o{ recommendation_runs : "requests"
    recommendation_runs ||--o{ recommendation_run_items : "ranks"
    food_places ||--o{ recommendation_run_items : "ranked"
    users ||--o{ recommendation_interactions : "interacts"
    recommendation_run_items |o--o{ recommendation_interactions : "about a shown item"

    users {
        uuid id PK
        varchar email UK "lower-case"
        varchar password_hash "Argon2id"
        varchar role "student|moderator|admin"
        varchar status "active|suspended|deactivated"
        timestamptz email_verified_at "account (email) verification"
        bool is_synthetic
    }
    user_sessions {
        uuid id PK
        uuid user_id FK
        bytea token_hash UK "SHA-256"
        bytea csrf_token_hash
        timestamptz idle_expires_at
        timestamptz expires_at
        timestamptz revoked_at
        varchar revoked_reason
        uuid rotated_from_id FK
    }
    student_profiles {
        uuid user_id PK, FK
        varchar display_name
        int academic_unit_id FK
        int residential_hall_id FK
        varchar residency
        varchar admission_session "YYYY-YY"
        varchar du_verification_status
        timestamptz du_verified_at
        uuid du_verification_request_id FK
    }
    student_verification_requests {
        uuid id PK
        uuid user_id FK
        varchar evidence_type
        text evidence_description
        varchar status "pending|approved|rejected|withdrawn"
        uuid reviewed_by_id FK
        varchar decision_note
    }
    food_places {
        uuid id PK
        varchar slug UK
        int category_id FK
        int campus_area_id FK
        geography location "Point,4326 GiST, BD bounds"
        varchar external_ref UK "dataset place_ref"
        timestamptz published_at "NULL = draft"
        timestamptz archived_at "NULL = live"
        varchar verification_status
        timestamptz last_verified_at
        varchar data_source
        bool is_synthetic
    }
    menu_items {
        uuid id PK
        uuid place_id FK
        varchar name
        int current_price_bdt "whole taka; NULL = unknown"
        timestamptz price_last_verified_at
        bool is_vegetarian "NULL = unknown"
        varchar dietary_info_source "required with dietary info"
        timestamptz archived_at
    }
    field_observations {
        uuid id PK
        uuid place_id FK
        timestamptz observed_at
        smallint hygiene_rating "1-5 rubric, nullable"
        smallint environment_rating "1-5 rubric, nullable"
        varchar collector_code "pseudonymous"
    }
    import_batches {
        uuid id PK
        varchar kind
        varchar content_sha256 UK
        text raw_content "verbatim file"
        int row_count
    }
    menu_item_price_history {
        bigint id PK
        uuid menu_item_id FK
        int price_bdt
        timestamptz observed_at
        varchar data_source
        varchar verification_status
    }
    reviews {
        uuid id PK
        uuid place_id FK
        uuid author_id FK
        smallint rating_overall "1-5"
        smallint rating_hygiene "1-5 nullable"
        varchar status
        varchar author_du_status "snapshot"
    }
    user_preference_profiles {
        uuid user_id PK, FK
        int max_budget_bdt
        numeric weight_price "6 weights sum to 1"
        bool uses_default_weights
    }
    recommendation_run_items {
        uuid run_id PK, FK
        smallint rank PK
        uuid place_id FK
        numeric score "0..1"
        jsonb components
    }
    audit_logs {
        bigint id PK
        uuid actor_user_id FK
        varchar action
        varchar outcome
        jsonb details "no secrets"
    }
```

## Table purposes

| Table | Purpose | Phase-2 API |
| --- | --- | --- |
| `users` | Accounts: normalised email, Argon2id hash, role, status, email-verification timestamp, synthetic flag | yes |
| `user_sessions` | Opaque DB-backed sessions (hashed token + hashed CSRF token, idle/absolute expiry, revocation reason, rotation chain) | yes |
| `email_verification_tokens` | Single-use, expiring email-ownership tokens (hashed), bound to the address being verified | yes |
| `user_consents` | Explicit, revocable consents (interaction logging, geolocation, research use) with policy version | schema only |
| `auth_rate_limits` | Fixed-window counters keyed by HMAC digests (no raw IP/email) | yes (internal) |
| `academic_units` | Departments and institutes (with provenance and synthetic flag) | read-only |
| `residential_halls` | Halls with optional WGS84 location | read-only |
| `student_profiles` | One-to-one profile; DU-verification state that can only be `verified` with a reviewed request | yes |
| `student_verification_requests` | **Legacy** (ADR 0023): the retired document-review workflow, kept so no row is deleted; no API reads or writes it | yes |
| `audit_logs` | Append-only security/moderation events (actor, action, outcome, target, request id, non-sensitive details) | written |
| `campus_areas` | Named areas (kind: landmark, commercial area, department, residential hall) for manual location selection; optional centroid; links to department/hall records | yes (public list, admin CRUD, import) |
| `place_categories`, `meal_categories` | Reference taxonomies (seeded by `0005`) | read-only |
| `food_places` | Places with geography point, area, operational status, publication/archival lifecycle, verification status/date/verifier, provenance, contact phone, dataset ref | yes |
| `place_rating_summaries` | Per-place counts and sums per rating dimension (bounded by CHECKs) | schema only (reviews: later phase) |
| `menu_items` | Items with current price (whole BDT or unknown), price verification, availability, dietary info with source, archival | yes |
| `menu_item_price_history` | Append-only price observations with source, reporter, verifier, verification state, import batch | yes (admin) |
| `field_observations` | Team on-site hygiene/environment checklist observations (immutable; not student ratings) | yes |
| `import_batches` | Committed dataset files (verbatim content, SHA-256, counts, importer) | yes (admin) |
| `reviews` | One structured review per user per place; 1–5 ratings; author DU-status snapshot | schema only |
| `review_reports` | User reports on reviews (one per reporter per review) with resolution state | schema only |
| `moderation_actions` | Immutable moderator decisions with exactly one target | schema only |
| `user_preference_profiles` | Hard budget filter, default area, walk limit, six weights summing to 1 (placeholder defaults, labelled) | schema only |
| `user_favorites`, `place_visits` | Saved places and self-reported visits | schema only |
| `recommendation_runs`, `recommendation_run_items`, `recommendation_interactions` | Ranking inputs/outputs with per-component scores, and consented feedback that must reference an item actually shown | schema only |

## Phase 5 additions (summary)

- **`institutions`**: `id` (identity, DU = 1), `slug` (unique, slug format), `name`,
  `short_name` (unique), `country_code` (`^[A-Z]{2}$`), `timezone`, `is_active`,
  `verification_policy` (`institutional_email`), `verification_note`, `student_email_domains`
  (lowercase domains whose addresses and subdomains verify a student; DU: `du.ac.bd`; CHECK on
  format and at most 20), timestamps.
- **`synthetic_dataset_runs`**: `id` (uuid), `dataset` (`dev_fixture`|`demo`),
  `generator_version`, `seed` (bigint), `parameters` (jsonb), `counts` (jsonb),
  `content_sha256` (64 chars), `created_at`.
- **`institution_id`** (integer, not null, FK RESTRICT, default 1, indexed) on
  `academic_units`, `residential_halls`, `campus_areas`, `users`, `student_profiles`,
  `student_verification_requests`, `food_places`; `UNIQUE (id, institution_id)` on units, halls,
  areas and users; unique `(institution_id, name)` / `(institution_id, short_name)` replace the
  global name uniques.
- **`synthetic_dataset`** (`dev_fixture`|`demo`|NULL, indexed) + CHECK
  `is_synthetic = (synthetic_dataset IS NOT NULL)` on `users`, `food_places`, `campus_areas`,
  `academic_units`, `residential_halls`, `reviews`.
- **`reviews`**: `rating_taste` (1–5 or NULL), `simulated_du_verified` (bool), status adds
  `withdrawn`; CHECKs `author_du_status <> 'verified' OR NOT is_synthetic` and
  `NOT simulated_du_verified OR is_synthetic`.
- **`place_rating_summaries`**: `taste_sum`, `taste_count` (+ range CHECK; counts bounded by
  `review_count`).
- **`residential_halls`**: `location_method`, `location_source`; **`campus_areas`**:
  `location_source`; location method enum adds `external_reference`.

Tables: 30 (28 + `institutions`, `synthetic_dataset_runs`). Phase 6 (`0010`) adds columns only
(see the migration table). The column-level dictionary below
was generated in Phase 4; the Phase 5 columns and constraints are the ones listed here.

## Data dictionary

Generated from the SQLAlchemy metadata (the same metadata `alembic check` compares against the
database), so it matches the migrated schema.

#### `users`

| Column | Type | Null | Default | Key / reference |
| --- | --- | --- | --- | --- |
| `id` | UUID | no | gen_random_uuid() | PK |
| `email` | VARCHAR(254) | no |  | UNIQUE |
| `password_hash` | VARCHAR(255) | no |  |  |
| `role` | enum: `student`, `moderator`, `admin` | no | student |  |
| `status` | enum: `active`, `suspended`, `deactivated` | no | active |  |
| `email_verified_at` | TIMESTAMP WITH TIME ZONE | yes |  |  |
| `password_changed_at` | TIMESTAMP WITH TIME ZONE | no | now() |  |
| `last_login_at` | TIMESTAMP WITH TIME ZONE | yes |  |  |
| `is_synthetic` | BOOLEAN | no | false |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no | now() |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | no | now() |  |

Constraints and indexes:

- CHECK `ck_users_account_status`: `status must be one of the enum values listed above`
- CHECK `ck_users_email_has_at`: `position('@' in email) > 1`
- CHECK `ck_users_email_lowercase`: `email = lower(email)`
- CHECK `ck_users_user_role`: `role must be one of the enum values listed above`

#### `user_sessions`

| Column | Type | Null | Default | Key / reference |
| --- | --- | --- | --- | --- |
| `id` | UUID | no | gen_random_uuid() | PK |
| `user_id` | UUID | no |  | FK → `users.id` (CASCADE) |
| `token_hash` | BYTEA | no |  | UNIQUE |
| `csrf_token_hash` | BYTEA | no |  |  |
| `last_seen_at` | TIMESTAMP WITH TIME ZONE | no | now() |  |
| `idle_expires_at` | TIMESTAMP WITH TIME ZONE | no |  |  |
| `expires_at` | TIMESTAMP WITH TIME ZONE | no |  |  |
| `revoked_at` | TIMESTAMP WITH TIME ZONE | yes |  |  |
| `revoked_reason` | VARCHAR(32) | yes |  |  |
| `rotated_from_id` | UUID | yes |  | FK → `user_sessions.id` (SET NULL) |
| `user_agent` | VARCHAR(255) | yes |  |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | no | now() |  |

Constraints and indexes:

- CHECK `ck_user_sessions_expires_after_created`: `expires_at > created_at`
- CHECK `ck_user_sessions_idle_within_absolute`: `idle_expires_at <= expires_at`
- CHECK `ck_user_sessions_revocation_consistent`: `(revoked_at IS NULL) = (revoked_reason IS NULL)`
- CHECK `ck_user_sessions_revoked_reason_valid`: `revoked_reason IS NULL OR revoked_reason IN ('logout', 'logout_all', 'rotated', 'password_changed', 'user_revoked', 'admin_revoked', 'account_suspended', 'role_changed')`
- INDEX `ix_user_sessions_user_id_active` (`user_id`) WHERE `revoked_at IS NULL`
- INDEX `ix_user_sessions_user_id` (`user_id`)

#### `email_verification_tokens`

| Column | Type | Null | Default | Key / reference |
| --- | --- | --- | --- | --- |
| `id` | UUID | no | gen_random_uuid() | PK |
| `user_id` | UUID | no |  | FK → `users.id` (CASCADE) |
| `token_hash` | BYTEA | no |  | UNIQUE |
| `email` | VARCHAR(254) | no |  |  |
| `expires_at` | TIMESTAMP WITH TIME ZONE | no |  |  |
| `consumed_at` | TIMESTAMP WITH TIME ZONE | yes |  |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | no | now() |  |

Constraints and indexes:

- CHECK `ck_email_verification_tokens_expires_after_created`: `expires_at > created_at`
- INDEX `ix_email_verification_tokens_user_id` (`user_id`)

#### `user_consents`

| Column | Type | Null | Default | Key / reference |
| --- | --- | --- | --- | --- |
| `id` | UUID | no | gen_random_uuid() | PK |
| `user_id` | UUID | no |  | FK → `users.id` (CASCADE) |
| `consent_type` | enum: `interaction_logging`, `geolocation`, `research_use` | no |  |  |
| `policy_version` | VARCHAR(32) | no |  |  |
| `granted_at` | TIMESTAMP WITH TIME ZONE | no | now() |  |
| `revoked_at` | TIMESTAMP WITH TIME ZONE | yes |  |  |

Constraints and indexes:

- CHECK `ck_user_consents_consent_type`: `consent_type must be one of the enum values listed above`
- CHECK `ck_user_consents_revoked_after`: `revoked_at IS NULL OR revoked_at >= granted_at`
- INDEX `ix_user_consents_user_id` (`user_id`)
- UNIQUE INDEX `uq_user_consents_active` (`user_id`, `consent_type`) WHERE `revoked_at IS NULL`

#### `auth_rate_limits`

| Column | Type | Null | Default | Key / reference |
| --- | --- | --- | --- | --- |
| `bucket` | VARCHAR(64) | no |  | PK |
| `window_start` | TIMESTAMP WITH TIME ZONE | no |  | PK |
| `hits` | INTEGER | no |  |  |

Constraints and indexes:

- CHECK `ck_auth_rate_limits_hits_non_negative`: `hits >= 0`
- INDEX `ix_auth_rate_limits_window_start` (`window_start`)

#### `academic_units`

| Column | Type | Null | Default | Key / reference |
| --- | --- | --- | --- | --- |
| `id` | INTEGER | no |  | PK |
| `name` | VARCHAR(200) | no |  | UNIQUE |
| `short_name` | VARCHAR(32) | yes |  | UNIQUE |
| `kind` | enum: `department`, `institute` | no |  |  |
| `faculty_name` | VARCHAR(200) | yes |  |  |
| `is_active` | BOOLEAN | no | true |  |
| `data_source` | enum: `field_survey`, `owner_submitted`, `student_submitted`, `admin_entered`, `public_record`, `synthetic_seed` | no |  |  |
| `is_synthetic` | BOOLEAN | no | false |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no | now() |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | no | now() |  |

Constraints and indexes:

- CHECK `ck_academic_units_academic_unit_data_source`: `data_source must be one of the enum values listed above`
- CHECK `ck_academic_units_academic_unit_kind`: `kind must be one of the enum values listed above`

#### `residential_halls`

| Column | Type | Null | Default | Key / reference |
| --- | --- | --- | --- | --- |
| `id` | INTEGER | no |  | PK |
| `name` | VARCHAR(200) | no |  | UNIQUE |
| `short_name` | VARCHAR(32) | yes |  | UNIQUE |
| `location` | geography(Point,4326) | yes |  |  |
| `is_active` | BOOLEAN | no | true |  |
| `data_source` | enum: `field_survey`, `owner_submitted`, `student_submitted`, `admin_entered`, `public_record`, `synthetic_seed` | no |  |  |
| `is_synthetic` | BOOLEAN | no | false |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no | now() |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | no | now() |  |

Constraints and indexes:

- CHECK `ck_residential_halls_residential_hall_data_source`: `data_source must be one of the enum values listed above`
- INDEX `ix_residential_halls_location` (`location`) USING gist

#### `student_profiles`

| Column | Type | Null | Default | Key / reference |
| --- | --- | --- | --- | --- |
| `user_id` | UUID | no |  | PK; FK → `users.id` (CASCADE) |
| `display_name` | VARCHAR(80) | no |  |  |
| `academic_unit_id` | INTEGER | yes |  | FK → `academic_units.id` (RESTRICT) |
| `residential_hall_id` | INTEGER | yes |  | FK → `residential_halls.id` (RESTRICT) |
| `residency` | enum: `resident`, `attached`, `non_resident` | yes |  |  |
| `admission_session` | VARCHAR(7) | yes |  |  |
| `du_verification_status` | enum: `unverified`, `pending`, `verified`, `rejected` | no | unverified |  |
| `du_verified_at` | TIMESTAMP WITH TIME ZONE | yes |  |  |
| `du_verified_email` | VARCHAR(254) | yes |  | The confirmed institutional address that granted `verified` (ADR 0023) |
| `du_verification_request_id` | UUID | yes |  | Legacy FK → `student_verification_requests.id` (RESTRICT); unused |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no | now() |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | no | now() |  |

Constraints and indexes:

- CHECK `ck_student_profiles_admission_session_format`: `admission_session IS NULL OR admission_session ~ '^[0-9]{4}-[0-9]{2}$'`
- CHECK `ck_student_profiles_display_name_min`: `char_length(btrim(display_name)) >= 2`
- CHECK `ck_student_profiles_du_verification_status`: `du_verification_status must be one of the enum values listed above`
- CHECK `ck_student_profiles_du_verified_requires_email`: `(du_verification_status = 'verified') = (du_verified_at IS NOT NULL AND du_verified_email IS NOT NULL)`; `du_verification_status` is `unverified` or `verified`
- CHECK `ck_student_profiles_residency`: `residency must be one of the enum values listed above`
- INDEX `ix_student_profiles_academic_unit_id` (`academic_unit_id`)
- INDEX `ix_student_profiles_residential_hall_id` (`residential_hall_id`)

#### `student_verification_requests`

| Column | Type | Null | Default | Key / reference |
| --- | --- | --- | --- | --- |
| `id` | UUID | no | gen_random_uuid() | PK |
| `user_id` | UUID | no |  | FK → `users.id` (CASCADE) |
| `evidence_type` | enum: `student_id_card`, `registration_card`, `admission_letter`, `in_person`, `other_document` | no |  |  |
| `evidence_description` | TEXT | no |  |  |
| `status` | enum: `pending`, `approved`, `rejected`, `withdrawn` | no | pending |  |
| `submitted_at` | TIMESTAMP WITH TIME ZONE | no | now() |  |
| `reviewed_by_id` | UUID | yes |  | FK → `users.id` (RESTRICT) |
| `reviewed_at` | TIMESTAMP WITH TIME ZONE | yes |  |  |
| `decision_note` | VARCHAR(1000) | yes |  |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no | now() |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | no | now() |  |

Constraints and indexes:

- CHECK `ck_student_verification_requests_decision_requires_reviewer`: `status NOT IN ('approved', 'rejected') OR (reviewed_by_id IS NOT NULL AND reviewed_at IS NOT NULL AND char_length(btrim(decision_note)) >= 3)`
- CHECK `ck_student_verification_requests_evidence_description_length`: `char_length(btrim(evidence_description)) BETWEEN 10 AND 1000`
- CHECK `ck_student_verification_requests_no_self_review`: `reviewed_by_id IS NULL OR reviewed_by_id <> user_id`
- CHECK `ck_student_verification_requests_pending_not_reviewed`: `status <> 'pending' OR (reviewed_by_id IS NULL AND reviewed_at IS NULL)`
- CHECK `ck_student_verification_requests_verification_evidence_type`: `evidence_type must be one of the enum values listed above`
- CHECK `ck_student_verification_requests_verification_request_status`: `status must be one of the enum values listed above`
- INDEX `ix_student_verification_requests_status_submitted` (`status`, `submitted_at`)
- INDEX `ix_student_verification_requests_user_id` (`user_id`)
- UNIQUE INDEX `uq_student_verification_requests_one_pending` (`user_id`) WHERE `status = 'pending'`

#### `audit_logs`

| Column | Type | Null | Default | Key / reference |
| --- | --- | --- | --- | --- |
| `id` | BIGINT | no |  | PK |
| `occurred_at` | TIMESTAMP WITH TIME ZONE | no | now() |  |
| `actor_user_id` | UUID | yes |  | FK → `users.id` (SET NULL) |
| `action` | VARCHAR(64) | no |  |  |
| `outcome` | VARCHAR(16) | no |  |  |
| `target_type` | VARCHAR(32) | yes |  |  |
| `target_id` | VARCHAR(64) | yes |  |  |
| `request_id` | VARCHAR(64) | yes |  |  |
| `details` | JSONB | no | '{}'::jsonb |  |

Constraints and indexes:

- CHECK `ck_audit_logs_outcome_valid`: `outcome IN ('success', 'failure', 'denied')`
- INDEX `ix_audit_logs_action_occurred` (`action`, `occurred_at`)
- INDEX `ix_audit_logs_actor_occurred` (`actor_user_id`, `occurred_at`)
- INDEX `ix_audit_logs_target` (`target_type`, `target_id`)

#### `campus_areas`

| Column | Type | Null | Default | Key / reference |
| --- | --- | --- | --- | --- |
| `id` | INTEGER | no |  | PK |
| `slug` | VARCHAR(64) | no |  | UNIQUE |
| `name` | VARCHAR(120) | no |  | UNIQUE |
| `kind` | enum: `landmark`, `commercial_area`, `department`, `residential_hall`, `other` | no | other |  |
| `description` | VARCHAR(300) | yes |  |  |
| `academic_unit_id` | INTEGER | yes |  | FK → `academic_units.id` (SET NULL) |
| `residential_hall_id` | INTEGER | yes |  | FK → `residential_halls.id` (SET NULL) |
| `centroid` | geography(Point,4326) | yes |  |  |
| `location_method` | enum: `gps_phone`, `gps_device`, `surveyed_other`, `synthetic`, `unspecified` | yes |  |  |
| `location_accuracy_m` | SMALLINT | yes |  |  |
| `location_observed_at` | TIMESTAMP WITH TIME ZONE | yes |  |  |
| `data_source` | enum: `field_survey`, `owner_submitted`, `student_submitted`, `admin_entered`, `public_record`, `synthetic_seed` | no |  |  |
| `is_synthetic` | BOOLEAN | no | false |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no | now() |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | no | now() |  |

Constraints and indexes:

- CHECK `ck_campus_areas_campus_area_location_method`: `location_method must be one of the enum values listed above`
- CHECK `ck_campus_areas_location_accuracy_range`: `location_accuracy_m IS NULL OR location_accuracy_m BETWEEN 1 AND 500`
- CHECK `ck_campus_areas_location_has_method`: `centroid IS NULL OR location_method IS NOT NULL`
- CHECK `ck_campus_areas_synthetic_method_only_synthetic`: `location_method IS DISTINCT FROM 'synthetic' OR is_synthetic`
- CHECK `ck_campus_areas_area_kind`: `kind must be one of the enum values listed above`
- CHECK `ck_campus_areas_campus_area_data_source`: `data_source must be one of the enum values listed above`
- CHECK `ck_campus_areas_centroid_bounds`: `centroid IS NULL OR (ST_Y(centroid::geometry) BETWEEN 20.5 AND 26.7 AND ST_X(centroid::geometry) BETWEEN 88.0 AND 92.7)`
- CHECK `ck_campus_areas_slug_format`: `slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'`
- INDEX `ix_campus_areas_centroid` (`centroid`) USING gist

#### `place_categories`

| Column | Type | Null | Default | Key / reference |
| --- | --- | --- | --- | --- |
| `id` | INTEGER | no |  | PK |
| `slug` | VARCHAR(64) | no |  | UNIQUE |
| `name` | VARCHAR(120) | no |  | UNIQUE |

Constraints and indexes:

- CHECK `ck_place_categories_slug_format`: `slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'`

#### `meal_categories`

| Column | Type | Null | Default | Key / reference |
| --- | --- | --- | --- | --- |
| `id` | INTEGER | no |  | PK |
| `slug` | VARCHAR(64) | no |  | UNIQUE |
| `name` | VARCHAR(120) | no |  | UNIQUE |

Constraints and indexes:

- CHECK `ck_meal_categories_slug_format`: `slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'`

#### `food_places`

| Column | Type | Null | Default | Key / reference |
| --- | --- | --- | --- | --- |
| `id` | UUID | no | gen_random_uuid() | PK |
| `name` | VARCHAR(160) | no |  |  |
| `slug` | VARCHAR(180) | no |  | UNIQUE |
| `description` | TEXT | yes |  |  |
| `category_id` | INTEGER | no |  | FK → `place_categories.id` (RESTRICT) |
| `campus_area_id` | INTEGER | yes |  | FK → `campus_areas.id` (RESTRICT) |
| `location` | geography(Point,4326) | yes |  |  |
| `location_method` | enum: `gps_phone`, `gps_device`, `surveyed_other`, `synthetic`, `unspecified` | yes |  |  |
| `location_accuracy_m` | SMALLINT | yes |  |  |
| `location_observed_at` | TIMESTAMP WITH TIME ZONE | yes |  |  |
| `address_text` | VARCHAR(300) | yes |  |  |
| `opening_hours_note` | VARCHAR(300) | yes |  |  |
| `contact_phone` | VARCHAR(32) | yes |  |  |
| `external_ref` | VARCHAR(64) | yes |  | UNIQUE |
| `published_at` | TIMESTAMP WITH TIME ZONE | yes |  |  |
| `archived_at` | TIMESTAMP WITH TIME ZONE | yes |  |  |
| `status` | enum: `active`, `temporarily_closed`, `permanently_closed` | no | active |  |
| `verification_status` | enum: `unverified`, `verified`, `disputed` | no | unverified |  |
| `last_verified_at` | TIMESTAMP WITH TIME ZONE | yes |  |  |
| `data_source` | enum: `field_survey`, `owner_submitted`, `student_submitted`, `admin_entered`, `public_record`, `synthetic_seed` | no |  |  |
| `source_note` | VARCHAR(500) | yes |  |  |
| `is_synthetic` | BOOLEAN | no | false |  |
| `created_by_id` | UUID | yes |  | FK → `users.id` (SET NULL) |
| `last_verified_by_id` | UUID | yes |  | FK → `users.id` (SET NULL) |
| `import_batch_id` | UUID | yes |  | FK → `import_batches.id` (SET NULL) |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no | now() |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | no | now() |  |

Constraints and indexes:

- CHECK `ck_food_places_food_place_location_method`: `location_method must be one of the enum values listed above`
- CHECK `ck_food_places_location_accuracy_range`: `location_accuracy_m IS NULL OR location_accuracy_m BETWEEN 1 AND 500`
- CHECK `ck_food_places_location_has_method`: `location IS NULL OR location_method IS NOT NULL`
- CHECK `ck_food_places_synthetic_method_only_synthetic`: `location_method IS DISTINCT FROM 'synthetic' OR is_synthetic`
- CHECK `ck_food_places_archived_after_created`: `archived_at IS NULL OR archived_at >= created_at`
- CHECK `ck_food_places_contact_phone_format`: `contact_phone IS NULL OR contact_phone ~ '^[0-9+() -]{6,32}$'`
- CHECK `ck_food_places_external_ref_format`: `external_ref IS NULL OR external_ref ~ '^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$'`
- CHECK `ck_food_places_food_place_data_source`: `data_source must be one of the enum values listed above`
- CHECK `ck_food_places_food_place_verification_status`: `verification_status must be one of the enum values listed above`
- CHECK `ck_food_places_location_bounds`: `location IS NULL OR (ST_Y(location::geometry) BETWEEN 20.5 AND 26.7 AND ST_X(location::geometry) BETWEEN 88.0 AND 92.7)`
- CHECK `ck_food_places_name_min`: `char_length(btrim(name)) >= 2`
- CHECK `ck_food_places_place_status`: `status must be one of the enum values listed above`
- CHECK `ck_food_places_slug_format`: `slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'`
- CHECK `ck_food_places_verified_has_timestamp`: `verification_status <> 'verified' OR last_verified_at IS NOT NULL`
- INDEX `ix_food_places_campus_area_id` (`campus_area_id`)
- INDEX `ix_food_places_category_id` (`category_id`)
- INDEX `ix_food_places_location` (`location`) USING gist
- INDEX `ix_food_places_name_trgm` (`name`) USING gin {'name': 'gin_trgm_ops'}
- INDEX `ix_food_places_public` (`name`, `id`) WHERE `published_at IS NOT NULL AND archived_at IS NULL`
- INDEX `ix_food_places_status_area` (`status`, `campus_area_id`)

#### `place_rating_summaries`

| Column | Type | Null | Default | Key / reference |
| --- | --- | --- | --- | --- |
| `place_id` | UUID | no |  | PK; FK → `food_places.id` (CASCADE) |
| `review_count` | INTEGER | no | 0 |  |
| `overall_sum` | INTEGER | no | 0 |  |
| `food_quality_sum` | INTEGER | no | 0 |  |
| `hygiene_sum` | INTEGER | no | 0 |  |
| `hygiene_count` | INTEGER | no | 0 |  |
| `environment_sum` | INTEGER | no | 0 |  |
| `environment_count` | INTEGER | no | 0 |  |
| `value_sum` | INTEGER | no | 0 |  |
| `value_count` | INTEGER | no | 0 |  |
| `last_review_at` | TIMESTAMP WITH TIME ZONE | yes |  |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no | now() |  |

Constraints and indexes:

- CHECK `ck_place_rating_summaries_dimension_counts_bounded`: `hygiene_count <= review_count AND environment_count <= review_count AND value_count <= review_count`
- CHECK `ck_place_rating_summaries_environment_sum_in_range`: `environment_count >= 0 AND environment_sum BETWEEN environment_count AND 5 * environment_count`
- CHECK `ck_place_rating_summaries_food_quality_sum_in_range`: `review_count >= 0 AND food_quality_sum BETWEEN review_count AND 5 * review_count`
- CHECK `ck_place_rating_summaries_hygiene_sum_in_range`: `hygiene_count >= 0 AND hygiene_sum BETWEEN hygiene_count AND 5 * hygiene_count`
- CHECK `ck_place_rating_summaries_overall_sum_in_range`: `review_count >= 0 AND overall_sum BETWEEN review_count AND 5 * review_count`
- CHECK `ck_place_rating_summaries_value_sum_in_range`: `value_count >= 0 AND value_sum BETWEEN value_count AND 5 * value_count`

#### `menu_items`

| Column | Type | Null | Default | Key / reference |
| --- | --- | --- | --- | --- |
| `id` | UUID | no | gen_random_uuid() | PK |
| `place_id` | UUID | no |  | FK → `food_places.id` (CASCADE) |
| `meal_category_id` | INTEGER | yes |  | FK → `meal_categories.id` (RESTRICT) |
| `name` | VARCHAR(160) | no |  |  |
| `description` | VARCHAR(500) | yes |  |  |
| `current_price_bdt` | INTEGER | yes |  |  |
| `price_last_verified_at` | TIMESTAMP WITH TIME ZONE | yes |  |  |
| `price_verification_status` | enum: `unverified`, `verified`, `disputed` | no | unverified |  |
| `is_available` | BOOLEAN | no | true |  |
| `is_vegetarian` | BOOLEAN | yes |  |  |
| `dietary_notes` | VARCHAR(300) | yes |  |  |
| `dietary_info_source` | enum: `field_survey`, `owner_submitted`, `student_submitted`, `admin_entered`, `public_record`, `synthetic_seed` | yes |  |  |
| `external_ref` | VARCHAR(64) | yes |  |  |
| `archived_at` | TIMESTAMP WITH TIME ZONE | yes |  |  |
| `data_source` | enum: `field_survey`, `owner_submitted`, `student_submitted`, `admin_entered`, `public_record`, `synthetic_seed` | no |  |  |
| `is_synthetic` | BOOLEAN | no | false |  |
| `import_batch_id` | UUID | yes |  | FK → `import_batches.id` (SET NULL) |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no | now() |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | no | now() |  |

Constraints and indexes:

- CHECK `ck_menu_items_dietary_info_has_source`: `(is_vegetarian IS NULL AND dietary_notes IS NULL) OR dietary_info_source IS NOT NULL`
- CHECK `ck_menu_items_external_ref_format`: `external_ref IS NULL OR external_ref ~ '^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$'`
- CHECK `ck_menu_items_menu_item_data_source`: `data_source must be one of the enum values listed above`
- CHECK `ck_menu_items_menu_item_dietary_source`: `dietary_info_source must be one of the enum values listed above`
- CHECK `ck_menu_items_menu_price_verification_status`: `price_verification_status must be one of the enum values listed above`
- CHECK `ck_menu_items_name_not_blank`: `char_length(btrim(name)) >= 1`
- CHECK `ck_menu_items_price_range`: `current_price_bdt IS NULL OR current_price_bdt BETWEEN 1 AND 100000`
- CHECK `ck_menu_items_verified_price_has_timestamp`: `current_price_bdt IS NULL OR price_last_verified_at IS NOT NULL OR price_verification_status <> 'verified'`
- INDEX `ix_menu_items_meal_category_id` (`meal_category_id`)
- INDEX `ix_menu_items_name_trgm` (`name`) USING gin {'name': 'gin_trgm_ops'}
- INDEX `ix_menu_items_place_id` (`place_id`)
- INDEX `ix_menu_items_place_known_price` (`place_id`, `current_price_bdt`) WHERE `archived_at IS NULL AND is_available AND current_price_bdt IS NOT NULL`
- UNIQUE (`place_id`, `external_ref`)
- UNIQUE (`place_id`, `name`)

#### `menu_item_price_history`

| Column | Type | Null | Default | Key / reference |
| --- | --- | --- | --- | --- |
| `id` | BIGINT | no |  | PK |
| `menu_item_id` | UUID | no |  | FK → `menu_items.id` (CASCADE) |
| `price_bdt` | INTEGER | no |  |  |
| `observed_at` | TIMESTAMP WITH TIME ZONE | no |  |  |
| `recorded_at` | TIMESTAMP WITH TIME ZONE | no | now() |  |
| `data_source` | enum: `field_survey`, `owner_submitted`, `student_submitted`, `admin_entered`, `public_record`, `synthetic_seed` | no |  |  |
| `verification_status` | enum: `unverified`, `verified`, `disputed` | no | unverified |  |
| `reported_by_id` | UUID | yes |  | FK → `users.id` (SET NULL) |
| `verified_by_id` | UUID | yes |  | FK → `users.id` (SET NULL) |
| `note` | VARCHAR(300) | yes |  |  |
| `import_batch_id` | UUID | yes |  | FK → `import_batches.id` (SET NULL) |

Constraints and indexes:

- CHECK `ck_menu_item_price_history_price_history_data_source`: `data_source must be one of the enum values listed above`
- CHECK `ck_menu_item_price_history_price_history_verification_status`: `verification_status must be one of the enum values listed above`
- CHECK `ck_menu_item_price_history_price_range`: `price_bdt BETWEEN 1 AND 100000`
- CHECK `ck_menu_item_price_history_verified_has_verifier`: `verification_status <> 'verified' OR verified_by_id IS NOT NULL`
- INDEX `ix_menu_item_price_history_item_observed` (`menu_item_id`, `observed_at`)
- UNIQUE (`menu_item_id`, `observed_at`, `price_bdt`)

#### `field_observations`

| Column | Type | Null | Default | Key / reference |
| --- | --- | --- | --- | --- |
| `id` | UUID | no | gen_random_uuid() | PK |
| `place_id` | UUID | no |  | FK → `food_places.id` (CASCADE) |
| `external_ref` | VARCHAR(64) | yes |  | UNIQUE |
| `observed_at` | TIMESTAMP WITH TIME ZONE | no |  |  |
| `collector_code` | VARCHAR(32) | yes |  |  |
| `recorded_by_id` | UUID | yes |  | FK → `users.id` (SET NULL) |
| `hygiene_rating` | SMALLINT | yes |  |  |
| `environment_rating` | SMALLINT | yes |  |  |
| `handwashing_available` | BOOLEAN | yes |  |  |
| `drinking_water_visible` | BOOLEAN | yes |  |  |
| `seating_available` | BOOLEAN | yes |  |  |
| `shaded_or_indoor` | BOOLEAN | yes |  |  |
| `notes` | TEXT | yes |  |  |
| `data_source` | enum: `field_survey`, `owner_submitted`, `student_submitted`, `admin_entered`, `public_record`, `synthetic_seed` | no |  |  |
| `is_synthetic` | BOOLEAN | no | false |  |
| `import_batch_id` | UUID | yes |  | FK → `import_batches.id` (SET NULL) |
| `created_at` | TIMESTAMP WITH TIME ZONE | no | now() |  |

Constraints and indexes:

- CHECK `ck_field_observations_collector_code_format`: `collector_code IS NULL OR collector_code ~ '^[A-Za-z0-9_-]{1,32}$'`
- CHECK `ck_field_observations_environment_rating_range`: `environment_rating IS NULL OR environment_rating BETWEEN 1 AND 5`
- CHECK `ck_field_observations_external_ref_format`: `external_ref IS NULL OR external_ref ~ '^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$'`
- CHECK `ck_field_observations_field_observation_data_source`: `data_source must be one of the enum values listed above`
- CHECK `ck_field_observations_has_at_least_one_observation`: `num_nonnulls(hygiene_rating, environment_rating, handwashing_available, drinking_water_visible, seating_available, shaded_or_indoor) >= 1`
- CHECK `ck_field_observations_hygiene_rating_range`: `hygiene_rating IS NULL OR hygiene_rating BETWEEN 1 AND 5`
- CHECK `ck_field_observations_notes_length`: `notes IS NULL OR char_length(notes) <= 1000`
- INDEX `ix_field_observations_place_observed` (`place_id`, `observed_at`)

#### `import_batches`

| Column | Type | Null | Default | Key / reference |
| --- | --- | --- | --- | --- |
| `id` | UUID | no | gen_random_uuid() | PK |
| `kind` | enum: `campus_areas`, `food_places`, `menu_items`, `field_observations` | no |  |  |
| `filename` | VARCHAR(255) | no |  |  |
| `content_sha256` | VARCHAR(64) | no |  | UNIQUE |
| `raw_content` | TEXT | no |  |  |
| `row_count` | INTEGER | no |  |  |
| `created_count` | INTEGER | no |  |  |
| `updated_count` | INTEGER | no |  |  |
| `unchanged_count` | INTEGER | no |  |  |
| `summary` | JSONB | no |  |  |
| `imported_by_id` | UUID | yes |  | FK → `users.id` (SET NULL) |
| `committed_at` | TIMESTAMP WITH TIME ZONE | no | now() |  |

Constraints and indexes:

- CHECK `ck_import_batches_counts_consistent`: `row_count >= 0 AND created_count >= 0 AND updated_count >= 0 AND unchanged_count >= 0 AND created_count + updated_count + unchanged_count = row_count`
- CHECK `ck_import_batches_import_kind`: `kind must be one of the enum values listed above`
- CHECK `ck_import_batches_sha256_length`: `char_length(content_sha256) = 64`

#### `reviews`

| Column | Type | Null | Default | Key / reference |
| --- | --- | --- | --- | --- |
| `id` | UUID | no | gen_random_uuid() | PK |
| `place_id` | UUID | no |  | FK → `food_places.id` (CASCADE) |
| `author_id` | UUID | no |  | FK → `users.id` (CASCADE) |
| `rating_overall` | SMALLINT | no |  |  |
| `rating_food_quality` | SMALLINT | no |  |  |
| `rating_hygiene` | SMALLINT | yes |  |  |
| `rating_environment` | SMALLINT | yes |  |  |
| `rating_value` | SMALLINT | yes |  |  |
| `comment` | TEXT | yes |  |  |
| `visited_on` | DATE | yes |  |  |
| `status` | enum: `published`, `pending`, `hidden`, `removed` | no | published |  |
| `author_du_status` | enum: `unverified`, `pending`, `verified`, `rejected` | no |  |  |
| `is_synthetic` | BOOLEAN | no | false |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no | now() |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | no | now() |  |

Constraints and indexes:

- CHECK `ck_reviews_comment_length`: `comment IS NULL OR char_length(comment) <= 1000`
- CHECK `ck_reviews_rating_environment_range`: `rating_environment IS NULL OR rating_environment BETWEEN 1 AND 5`
- CHECK `ck_reviews_rating_food_quality_range`: `rating_food_quality BETWEEN 1 AND 5`
- CHECK `ck_reviews_rating_hygiene_range`: `rating_hygiene IS NULL OR rating_hygiene BETWEEN 1 AND 5`
- CHECK `ck_reviews_rating_overall_range`: `rating_overall BETWEEN 1 AND 5`
- CHECK `ck_reviews_rating_value_range`: `rating_value IS NULL OR rating_value BETWEEN 1 AND 5`
- CHECK `ck_reviews_review_author_du_status`: `author_du_status must be one of the enum values listed above`
- CHECK `ck_reviews_review_status`: `status must be one of the enum values listed above`
- INDEX `ix_reviews_author_id` (`author_id`)
- INDEX `ix_reviews_place_status_created` (`place_id`, `status`, `created_at`)
- UNIQUE (`place_id`, `author_id`)

#### `review_reports`

| Column | Type | Null | Default | Key / reference |
| --- | --- | --- | --- | --- |
| `id` | UUID | no | gen_random_uuid() | PK |
| `review_id` | UUID | no |  | FK → `reviews.id` (CASCADE) |
| `reporter_id` | UUID | no |  | FK → `users.id` (CASCADE) |
| `reason` | enum: `spam`, `offensive`, `false_information`, `conflict_of_interest`, `privacy`, `other` | no |  |  |
| `details` | TEXT | yes |  |  |
| `status` | enum: `open`, `dismissed`, `actioned` | no | open |  |
| `resolved_at` | TIMESTAMP WITH TIME ZONE | yes |  |  |
| `resolved_by_id` | UUID | yes |  | FK → `users.id` (SET NULL) |
| `created_at` | TIMESTAMP WITH TIME ZONE | no | now() |  |

Constraints and indexes:

- CHECK `ck_review_reports_details_length`: `details IS NULL OR char_length(details) <= 1000`
- CHECK `ck_review_reports_report_reason`: `reason must be one of the enum values listed above`
- CHECK `ck_review_reports_report_status`: `status must be one of the enum values listed above`
- CHECK `ck_review_reports_resolution_consistent`: `(status = 'open') = (resolved_at IS NULL)`
- INDEX `ix_review_reports_reporter_id` (`reporter_id`)
- INDEX `ix_review_reports_status_created` (`status`, `created_at`)
- UNIQUE (`review_id`, `reporter_id`)

#### `moderation_actions`

| Column | Type | Null | Default | Key / reference |
| --- | --- | --- | --- | --- |
| `id` | UUID | no | gen_random_uuid() | PK |
| `moderator_id` | UUID | no |  | FK → `users.id` (RESTRICT) |
| `action` | enum: `hide_review`, `restore_review`, `remove_review`, `warn_user`, `suspend_user`, `reinstate_user`, `hide_place`, `restore_place` | no |  |  |
| `target_type` | enum: `review`, `user`, `food_place` | no |  |  |
| `review_id` | UUID | yes |  | FK → `reviews.id` (RESTRICT) |
| `target_user_id` | UUID | yes |  | FK → `users.id` (RESTRICT) |
| `place_id` | UUID | yes |  | FK → `food_places.id` (RESTRICT) |
| `report_id` | UUID | yes |  | FK → `review_reports.id` (SET NULL) |
| `reason` | VARCHAR(1000) | no |  |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | no | now() |  |

Constraints and indexes:

- CHECK `ck_moderation_actions_exactly_one_target`: `(target_type = 'review' AND review_id IS NOT NULL AND target_user_id IS NULL AND place_id IS NULL) OR (target_type = 'user' AND target_user_id IS NOT NULL AND review_id IS NULL AND place_id IS NULL) OR (target_type = 'food_place' AND place_id IS NOT NULL AND review_id IS NULL AND target_user_id IS NULL)`
- CHECK `ck_moderation_actions_moderation_action_type`: `action must be one of the enum values listed above`
- CHECK `ck_moderation_actions_moderation_target_type`: `target_type must be one of the enum values listed above`
- CHECK `ck_moderation_actions_reason_min`: `char_length(btrim(reason)) >= 3`
- INDEX `ix_moderation_actions_moderator_id` (`moderator_id`)
- INDEX `ix_moderation_actions_place_id` (`place_id`)
- INDEX `ix_moderation_actions_review_id` (`review_id`)
- INDEX `ix_moderation_actions_target_user_id` (`target_user_id`)
- INDEX `ix_moderation_actions_target` (`target_type`, `created_at`)

#### `user_preference_profiles`

| Column | Type | Null | Default | Key / reference |
| --- | --- | --- | --- | --- |
| `user_id` | UUID | no |  | PK; FK → `users.id` (CASCADE) |
| `max_budget_bdt` | INTEGER | yes |  |  |
| `default_campus_area_id` | INTEGER | yes |  | FK → `campus_areas.id` (SET NULL) |
| `max_walk_minutes` | SMALLINT | yes |  |  |
| `vegetarian_only` | BOOLEAN | no | false |  |
| `weight_price` | NUMERIC(4, 3) | no | 0.250 |  |
| `weight_distance` | NUMERIC(4, 3) | no | 0.200 |  |
| `weight_quality` | NUMERIC(4, 3) | no | 0.200 |  |
| `weight_hygiene` | NUMERIC(4, 3) | no | 0.150 |  |
| `weight_environment` | NUMERIC(4, 3) | no | 0.100 |  |
| `weight_rating` | NUMERIC(4, 3) | no | 0.100 |  |
| `uses_default_weights` | BOOLEAN | no | true |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no | now() |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | no | now() |  |

Constraints and indexes:

- CHECK `ck_user_preference_profiles_max_budget_range`: `max_budget_bdt IS NULL OR max_budget_bdt BETWEEN 1 AND 100000`
- CHECK `ck_user_preference_profiles_max_walk_minutes_range`: `max_walk_minutes IS NULL OR max_walk_minutes BETWEEN 1 AND 120`
- CHECK `ck_user_preference_profiles_weight_distance_range`: `weight_distance >= 0 AND weight_distance <= 1`
- CHECK `ck_user_preference_profiles_weight_environment_range`: `weight_environment >= 0 AND weight_environment <= 1`
- CHECK `ck_user_preference_profiles_weight_hygiene_range`: `weight_hygiene >= 0 AND weight_hygiene <= 1`
- CHECK `ck_user_preference_profiles_weight_price_range`: `weight_price >= 0 AND weight_price <= 1`
- CHECK `ck_user_preference_profiles_weight_quality_range`: `weight_quality >= 0 AND weight_quality <= 1`
- CHECK `ck_user_preference_profiles_weight_rating_range`: `weight_rating >= 0 AND weight_rating <= 1`
- CHECK `ck_user_preference_profiles_weights_sum_to_one`: `abs(weight_price + weight_distance + weight_quality + weight_hygiene + weight_environment + weight_rating - 1) <= 0.005`

#### `user_favorites`

| Column | Type | Null | Default | Key / reference |
| --- | --- | --- | --- | --- |
| `user_id` | UUID | no |  | PK; FK → `users.id` (CASCADE) |
| `place_id` | UUID | no |  | PK; FK → `food_places.id` (CASCADE) |
| `created_at` | TIMESTAMP WITH TIME ZONE | no | now() |  |

Constraints and indexes:

- INDEX `ix_user_favorites_place_id` (`place_id`)

#### `place_visits`

| Column | Type | Null | Default | Key / reference |
| --- | --- | --- | --- | --- |
| `id` | UUID | no | gen_random_uuid() | PK |
| `user_id` | UUID | no |  | FK → `users.id` (CASCADE) |
| `place_id` | UUID | no |  | FK → `food_places.id` (CASCADE) |
| `visited_on` | DATE | no |  |  |
| `source` | enum: `self_reported`, `review` | no |  |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | no | now() |  |

Constraints and indexes:

- CHECK `ck_place_visits_visit_source`: `source must be one of the enum values listed above`
- INDEX `ix_place_visits_place_id` (`place_id`)
- INDEX `ix_place_visits_user_id` (`user_id`)
- UNIQUE (`user_id`, `place_id`, `visited_on`)

#### `recommendation_runs`

| Column | Type | Null | Default | Key / reference |
| --- | --- | --- | --- | --- |
| `id` | UUID | no | gen_random_uuid() | PK |
| `user_id` | UUID | no |  | FK → `users.id` (CASCADE) |
| `algorithm_version` | VARCHAR(32) | no |  |  |
| `budget_bdt` | INTEGER | yes |  |  |
| `campus_area_id` | INTEGER | yes |  | FK → `campus_areas.id` (SET NULL) |
| `weights` | JSONB | no |  |  |
| `filters` | JSONB | no | '{}'::jsonb |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | no | now() |  |

Constraints and indexes:

- CHECK `ck_recommendation_runs_budget_range`: `budget_bdt IS NULL OR budget_bdt BETWEEN 1 AND 100000`
- INDEX `ix_recommendation_runs_user_created` (`user_id`, `created_at`)

#### `recommendation_run_items`

| Column | Type | Null | Default | Key / reference |
| --- | --- | --- | --- | --- |
| `run_id` | UUID | no |  | PK; FK → `recommendation_runs.id` (CASCADE) |
| `rank` | SMALLINT | no |  | PK |
| `place_id` | UUID | no |  | FK → `food_places.id` (CASCADE) |
| `score` | NUMERIC(6, 5) | no |  |  |
| `components` | JSONB | no |  |  |

Constraints and indexes:

- CHECK `ck_recommendation_run_items_rank_positive`: `rank >= 1`
- CHECK `ck_recommendation_run_items_score_range`: `score >= 0 AND score <= 1`
- INDEX `ix_recommendation_run_items_place_id` (`place_id`)
- UNIQUE (`run_id`, `place_id`)

#### `recommendation_interactions`

| Column | Type | Null | Default | Key / reference |
| --- | --- | --- | --- | --- |
| `id` | UUID | no | gen_random_uuid() | PK |
| `user_id` | UUID | no |  | FK → `users.id` (CASCADE) |
| `run_id` | UUID | yes |  | FK → `recommendation_run_items.run_id` (CASCADE); FK → `recommendation_runs.id` (CASCADE) |
| `place_id` | UUID | no |  | FK → `food_places.id` (CASCADE); FK → `recommendation_run_items.place_id` (CASCADE) |
| `interaction` | enum: `impression`, `click`, `save`, `dismiss`, `helpful`, `not_helpful`, `too_expensive`, `too_far` | no |  |  |
| `comment` | TEXT | yes |  |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | no | now() |  |

Constraints and indexes:

- CHECK `ck_recommendation_interactions_comment_length`: `comment IS NULL OR char_length(comment) <= 500`
- CHECK `ck_recommendation_interactions_recommendation_interaction_type`: `interaction must be one of the enum values listed above`
- INDEX `ix_recommendation_interactions_place_id` (`place_id`)
- INDEX `ix_recommendation_interactions_run_id` (`run_id`)
- INDEX `ix_recommendation_interactions_user_created` (`user_id`, `created_at`)

