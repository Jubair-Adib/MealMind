# ADR 0003 — Database schema conventions

- Status: Accepted (Phase 2, 2026-12-01). Within the locked stack (PostgreSQL/PostGIS,
  SQLAlchemy 2, Alembic). Details: `docs/DATABASE.md`.

## Decisions

1. **Full MVP schema now, APIs incrementally.** 26 tables in three domain migrations
   (`0002` identity/organization/verification/audit, `0003` catalogue, `0004`
   engagement/moderation/recommendations). Tables without endpoints carry their constraints
   today so later phases cannot store invalid states.
2. **UUID primary keys** for entities (non-enumerable public IDs); identity integers for
   small reference tables; bigint identity for append-only logs.
3. **Enums as VARCHAR + named CHECK** (SQLAlchemy `native_enum=False`) — adding a value is a
   plain migration, unlike `ALTER TYPE … ADD VALUE`.
4. **PostGIS without GeoAlchemy2.** A 15-line `GeographyPoint` type renders
   `geography(Point,4326)`, registers with reflection, and is compared/rendered by
   `migrations/env.py`. Avoids a new dependency; spatial SQL is written explicitly.
5. **Integrity in the database**, not just the API: e.g. DU `verified` requires a reviewed
   request; ratings 1–5; prices 1–100 000 BDT; preference weights sum to 1 (±0.005);
   moderation actions have exactly one matching target; recommendation feedback must reference
   an item that was actually shown (composite FK).
6. **Provenance on catalogue data:** `data_source`, `is_synthetic`, verification status and
   `last_verified_at`; per-dimension rating counts so missing hygiene is not good hygiene.
7. **Privacy by schema:** no student ID numbers, raw IPs or uploaded documents; secrets only
   as hashes.
8. **Autogenerate with review.** `alembic -x only_tables=…` scopes revisions; every revision
   has a tested downgrade and `alembic check` must report no drift.

## Consequences

- Placeholder default preference weights exist in the schema and are labelled
  (`uses_default_weights`); they are NOT derived from the pilot survey and must be justified
  in the ranking phase.
- Later phases may refine catalogue tables via new migrations; applied revisions are immutable.
