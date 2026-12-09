# MealMind Original Dataset Collection Guide

For the Team 404 Not Found data-collection team. This is the methodology for collecting the
**original** food-place, menu, price and observation data that MealMind publishes, and for
importing it safely. Nothing in MealMind may be invented: if you did not observe or receive a
value from a source that consented, leave the cell **empty**.

> MealMind ships with **no real place data**. Everything currently visible in development is
> `[DEV] Synthetic …` fixture data (`data/synthetic/`), which must never be used as evidence,
> mixed with real data, or included in ML evaluation.

## 1. Data layout and lifecycle

| Folder | Contents | Git | Rules |
| --- | --- | --- | --- |
| `data/templates/` | Header-only CSV templates (generated from the importer spec) | tracked | Start every file from these |
| `data/raw/` | Field sheets, phone exports, scans, the CSV as first typed | **ignored** | Never edit after the visit; keep originals |
| `data/processed/` | Cleaned CSVs ready to import (one per batch) | ignored | Derived from raw; keep both |
| `data/synthetic/` | `synthetic_*.csv` development fixtures | tracked | `data_source=synthetic_seed` only; never real |

The importer also stores each committed file **verbatim** in the database
(`import_batches.raw_content`, with its SHA-256), so the exact source of every imported row
can be traced (`import_batch_id` on places, menu items, price observations and observations).
Corrections are made by importing a new file (or editing in the admin UI), never by altering
history: price observations are append-only and field observations are immutable.

Recommended naming: `data/raw/2026-11-20_nilkhet_C07.csv` →
`data/processed/2026-11-20_nilkhet_places_v1.csv`.

## 2. Collection procedure

1. **Plan the route** by campus area (TSC, Nilkhet, Palashi, Shahbagh, halls, departments).
   Assign each collector a pseudonymous **collector code** (e.g. `C07`). Codes, not names,
   go into the data.
2. **Introduce yourself and ask permission** from the owner/manager. Explain that MealMind is
   a student project listing food places and prices around DU. If they decline, record
   nothing beyond what is visible from public space, or skip the place.
3. **Record place metadata** (name as displayed, type, area, landmark address, opening hours as
   observed or stated). Take coordinates **standing at the entrance** following §2a. Never copy
   coordinates from memory or from another map service whose terms forbid it.
4. **Record menu items and prices** exactly as written on the menu board or as stated by staff.
   Whole taka only. If the price is not displayed and staff will not state it, leave
   `price_bdt` **empty** (unknown) — do not estimate. Note whether each item is currently sold.
5. **Dietary information** only if the owner/staff states it or it is printed; put who said it
   in `dietary_source`. Otherwise leave `is_vegetarian` empty (unknown, not "no").
6. **Field observations** (hygiene/environment) use the rubric in §5. They are the team's
   structured observations, **not** student ratings and **not** an official hygiene
   inspection; they are shown publicly with that label and their date.
7. **Do not collect**: names or phone numbers of staff or customers, photos of people,
   personal mobile numbers (only a public business number with consent), student identities,
   or survey responses (survey data is a separate, consented process).
8. **Same day**: copy the sheet into `data/raw/`, then type the CSV into `data/processed/`.

## 2a. Geographic data: entrance and area coordinates (Phase 4)

MealMind computes distances and walking times from these points, so they must be measured, not
estimated. No real coordinates are bundled with MealMind; the four named areas (TSC, Nilkhet,
Palashi, Shahbagh) have **no coordinates** until the team collects them.

**Food-place entrance (`food_places.csv`)**

1. Stand at the main public entrance (or the counter of a street stall), outdoors if possible.
2. Use a GPS app that shows accuracy (e.g. the phone's built-in compass/map app or a GPS-status
   app). Wait 20–30 seconds until the accuracy value stops improving.
3. Record latitude and longitude in **decimal degrees, WGS84** with 5–6 decimals
   (e.g. `23.73181`, `90.39580`). Latitude around DU is ~23.7, longitude ~90.4 — the importer
   rejects swapped values and any point outside the Dhaka service area
   (lat 23.66–23.80, lon 90.33–90.46; configurable `GEO_*` settings) and the database rejects
   points outside Bangladesh.
4. Record `coordinate_method` and `coordinate_accuracy_m` (the accuracy radius the app shows).
   Target ≤ 15 m; > 30 m produces an import **warning** — re-measure on the next visit.
5. Do not take coordinates from inside buildings with poor sky view if you can step outside.

**Campus-area reference point (`campus_areas.csv`)**

- An area point is a *reference* for "near this area" distances (e.g. the TSC main gate, the
  Nilkhet book-market crossing, a hall's main gate). Choose a well-known, publicly accessible
  spot, describe it in `description` (e.g. "TSC main gate on Fuller Road"), and measure it the
  same way as an entrance.
- For department/hall areas, link the record with `academic_unit` / `residential_hall`.

**`coordinate_method` values**

| Value | Use when |
| --- | --- |
| `gps_phone` | Measured on site with a phone's GPS (most collections) |
| `gps_device` | Measured with a dedicated GNSS/GPS receiver |
| `surveyed_other` | Another on-site survey method; explain in `source_note`/`description` |
| `external_reference` | Copied from a published source such as OpenStreetMap — approximate, **not** surveyed; cite the source (e.g. OSM element id) in `source_note` and respect its licence (ODbL attribution) |
| `synthetic` | Only for `synthetic_seed` fixture rows in `data/synthetic/` |

Rules enforced by the importer and database: coordinates require a method; a method without
coordinates is rejected; `synthetic` only for synthetic rows; accuracy must be 1–500 m. The
coordinate's observation time is the row's `collected_at`. Legacy coordinates entered before
these rules carry the method `unspecified` and should be re-measured.

**Privacy:** record only business locations. Never record where students or staff live, and
never upload GPS tracks — a single point per place is enough.

## 3. Verification and provenance

| `data_source` | Meaning | Place `verified=yes` allowed? | Prices become |
| --- | --- | --- | --- |
| `field_survey` | Seen first-hand by a team member on site | yes | **verified** (dated `price_observed_at`) |
| `owner_submitted` | Provided by the owner/manager | yes | unverified |
| `student_submitted` | Reported by a student (not yet checked) | no | unverified |
| `admin_entered` | Entered by an admin from other permitted sources | no | unverified |
| `public_record` | Public document/notice with permission to use | no | unverified |
| `synthetic_seed` | Development fixture — **never real** | no | unverified |

- `verified=yes` sets the place's verification status and `last_verified_at = collected_at`.
  `verified=no` never removes an existing verification (absence of a check is not evidence).
- Prices shown to students always carry their status (verified / unverified / unknown) and
  date. Only **available items with a known price** count for budget filters.
- Re-verify places and prices at least once per semester; an older `last_verified_at` is
  displayed as such, not hidden.

## 4. Quality control

1. **Two-person check**: a second team member compares each processed CSV with the raw sheet
   (10 % random sample at minimum; 100 % for prices).
2. **Validate offline** (no database needed):
   ```bash
   make data-validate kind=food_places file=data/processed/2026-11-20_nilkhet_places_v1.csv
   ```
3. **Preview in the admin UI** (`/admin/imports`): it re-checks references (categories, areas,
   existing `place_ref`s), duplicates against existing places, coordinates, and shows exactly
   which rows will be created, updated or left unchanged. Nothing is written by a preview.
4. **Commit** only when the preview has no errors. The import is a single transaction: if any
   row fails, nothing is imported. Committing the identical file again is a no-op.
5. Check the result on the public pages, then spot-check prices on the next visit.

Common errors and fixes: swapped latitude/longitude (the importer rejects points outside the
Dhaka service area); prices with "Tk"/decimals (use digits only); duplicate `place_ref`;
a place that already exists under another reference (set its external reference in the admin
UI to your `place_ref`, then re-import).

## 5. Observation rubric (hygiene and environment, 1–5)

Score only what you can see during a normal visit; leave empty if not assessed.

| Score | Hygiene (food handling area & surfaces) | Environment (seating, shade, crowding, noise) |
| --- | --- | --- |
| 5 | Clean surfaces, covered food, clean utensils, waste bin, handwashing used | Comfortable seating, shade/indoor, orderly |
| 4 | Minor issues (e.g. some uncovered items) | Adequate seating, mostly comfortable |
| 3 | Mixed: several visible issues | Limited seating or exposed to sun/rain |
| 2 | Frequent issues (dirty surfaces, uncovered food) | Crowded/uncomfortable, little seating |
| 1 | Serious visible issues | Very poor conditions |

Yes/no checklist columns record presence only (`handwashing_available`,
`drinking_water_visible`, `seating_available`, `shaded_or_indoor`). Notes must be factual and
must not identify people.

## 6. Data dictionary (CSV templates)

General rules: UTF-8 CSV with a header row; column order is free but names must match exactly;
empty cell = unknown/not applicable; dates `YYYY-MM-DD` or ISO 8601 (no timezone = Asia/Dhaka);
booleans `yes`/`no`; maximum 1 MB and 5 000 rows per file; one file must not mix
`synthetic_seed` rows with real rows.

### `campus_areas.csv` — key `area_slug`

| Column | Required | Description |
| --- | --- | --- |
| `area_slug` | yes | Stable lowercase id (`nilkhet`, `hall-x`). Existing: `tsc`, `nilkhet`, `palashi`, `shahbagh` (names only; coordinates still to be collected). |
| `name` | yes | Display name (unique). |
| `kind` | yes | `landmark`, `commercial_area`, `department`, `residential_hall`, `other`. |
| `latitude`, `longitude` | no | Measured reference point, WGS84 decimal degrees; both or neither (§2a). |
| `coordinate_method` | if coordinates | `gps_phone`, `gps_device`, `surveyed_other`, `external_reference` (`synthetic` only for fixtures). |
| `coordinate_accuracy_m` | no | Accuracy radius shown by the device, 1–500 m (> 30 m warns). |
| `description` | no | Short description. |
| `academic_unit` | no | Short name of a department/institute record (for `kind=department`). |
| `residential_hall` | no | Short name of a hall record (for `kind=residential_hall`). |
| `data_source` | yes | See §3. |
| `collected_at` | yes | Collection date. |
| `collector_code` | no | Pseudonymous code. |

### `food_places.csv` — key `place_ref`

| Column | Required | Description |
| --- | --- | --- |
| `place_ref` | yes | Your stable unique id, e.g. `FP-0001`. Re-importing the same ref updates the place. |
| `name` | yes | Name as displayed. |
| `category` | yes | `canteen`, `hall-dining`, `restaurant`, `cafe`, `tong-shop`, `street-food`. |
| `area` | no | Campus area slug. |
| `address` | no | Landmark-based address. |
| `latitude`, `longitude` | no | Measured at the entrance; both or neither; must be inside the Dhaka service area (§2a). |
| `coordinate_method` | if coordinates | How they were measured (§2a). |
| `coordinate_accuracy_m` | no | Accuracy radius shown by the device, 1–500 m (> 30 m warns). |
| `opening_hours` | no | As observed/stated, free text. |
| `contact_phone` | no | Public business number only, with consent. |
| `operational_status` | yes | `active`, `temporarily_closed`, `permanently_closed`. |
| `description` | no | Neutral description (no ratings or claims). |
| `data_source` | yes | See §3. |
| `source_note` | no | Free-text provenance (e.g. "menu board photographed, owner consented"). |
| `collected_at` | yes | Visit date. |
| `collector_code` | no | Pseudonymous code. |
| `verified` | yes | `yes` only for `field_survey`/`owner_submitted` data confirmed on this visit. |
| `publish` | yes | `yes` to make the place publicly visible (otherwise it stays a draft). |

### `menu_items.csv` — key (`place_ref`, `item_ref`)

| Column | Required | Description |
| --- | --- | --- |
| `place_ref` | yes | Ref of a place already imported. |
| `item_ref` | yes | Item id unique within the place, e.g. `M-001`. |
| `item_name` | yes | As written on the menu. |
| `meal_category` | no | `breakfast`, `rice-meals`, `snacks`, `fast-food`, `beverages`, `sweets-desserts`. |
| `description` | no | Portion/ingredients as stated. |
| `price_bdt` | no | Whole taka; **empty = unknown**. An empty price never erases a known price. |
| `price_observed_at` | if price | When the price was seen. Each priced row adds a price observation; the newest observation becomes the current price; history is kept. |
| `available` | yes | `yes` if currently sold. Unavailable items never count for budget filters. |
| `is_vegetarian` | no | `yes`/`no`; empty = unknown. |
| `dietary_notes` | no | e.g. "contains egg", as stated. |
| `dietary_source` | if dietary info | Who stated it (a `data_source` value). |
| `data_source` | yes | See §3 (`field_survey` prices are marked verified). |
| `collected_at` | yes | Visit date. |
| `collector_code` | no | Pseudonymous code. |

### `field_observations.csv` — key `observation_ref`

| Column | Required | Description |
| --- | --- | --- |
| `observation_ref` | yes | Unique id, e.g. `OBS-2026-0001`. Observations are immutable: corrections need a new ref. |
| `place_ref` | yes | Ref of a place already imported. |
| `observed_at` | yes | Visit date/time. |
| `collector_code` | yes | Pseudonymous code (kept internal; not shown publicly). |
| `hygiene_rating` | no | 1–5 per §5 rubric. |
| `environment_rating` | no | 1–5 per §5 rubric. |
| `handwashing_available` | no | yes/no. |
| `drinking_water_visible` | no | yes/no. |
| `seating_available` | no | yes/no. |
| `shaded_or_indoor` | no | yes/no. |
| `notes` | no | Factual, no personal data, ≤ 1000 characters. |
| `data_source` | yes | Normally `field_survey`. |

At least one observation value is required per row.

## 7. Import instructions

1. Import in dependency order: **campus areas → food places → menu items → field observations.**
2. Admin UI: sign in as an admin → **Manage → Imports** (`/admin/imports`) → choose the kind
   and file → **Preview** → fix any listed rows → **Import**.
3. API (scripts): `POST /api/v1/admin/imports/preview` and `/commit` with
   `{"kind", "filename", "content"}` (admin session + CSRF), see `docs/API.md`.
4. Templates: `data/templates/*.csv` or **Download template** in the UI.
4a. **Draft from OpenStreetMap** (food places only): `make osm-food-places` sends one Overpass
   request for named restaurants, cafés, fast food, food courts and food-related
   `amenity=fixme` notes in the DU area, and writes
   `data/processed/osm/food_places_osm_<date>.csv` (git-ignored; the raw response goes to
   `data/raw/osm/`). `make osm-food-places json=data/raw/osm/<file>.json` rebuilds it offline.
   The draft copies only OSM facts (name, point, address, opening hours) with
   `data_source=public_record`, `coordinate_method=external_reference`, `verified=no`,
   `publish=no` and the OSM element plus "© OpenStreetMap contributors (ODbL)" in
   `source_note`. No rating, review, hygiene value, menu or price is created. Only places
   within 500 m of a DU area are kept; a name that mentions a DU hall gets that hall's area,
   a name that mentions any other hall (e.g. BUET halls) is left out and listed, bare names
   like "Canteen" or "Hall Dining" are left out, and spacing/punctuation in names is tidied. **Check every
   row** (OSM points can be outdated or misplaced; `amenity=fixme` rows are flagged), delete
   wrong ones, then import it like any other file and publish places individually.
   Review decisions can also be kept in a small CSV (`place_ref,decision,area,note`;
   decisions `publish`, `keep_unpublished`, `exclude`) and applied with
   `make osm-review draft=<draft.csv> decisions=<review.csv> [default=publish]`, which writes
   `<draft>_reviewed.csv`. `verified` always stays `no`: only an on-site check or the owner
   can verify a place.
5. Every commit is recorded in **Recent imports** with counts and a link to the original file,
   and in the audit log.

## 8. Privacy and ethics checklist

- [ ] Permission asked at every place; refusals respected.
- [ ] No personal names, personal phone numbers, faces or student IDs in any file.
- [ ] Collector codes only; the code ↔ person list is kept offline by the team lead.
- [ ] Raw files stay in `data/raw/` (gitignored); never commit or share them publicly.
- [ ] Only business locations recorded — no homes, no GPS tracks of people.
- [ ] Hygiene/environment values described as team observations with dates, never as
      certification or official inspection results.
- [ ] Synthetic data never mixed with real data, and excluded from evaluation datasets.
- [ ] Survey data (51 respondents, `docs/SURVEY.md`) is not part of this dataset and is not
      treated as representative of all DU students. Its place mentions (admin "Survey field
      list") only set the order of field visits; they are never place ratings.
