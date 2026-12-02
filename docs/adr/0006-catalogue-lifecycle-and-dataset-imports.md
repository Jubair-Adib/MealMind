# ADR 0006 — Catalogue lifecycle, price history and dataset imports

- Status: Accepted (Phase 3, 2026-12-01). Within the locked stack; no new dependencies.

## Decisions

1. **Archive, never delete.** Places and menu items have `archived_at`; places also have
   `published_at` (NULL = draft). Public discovery shows only published, non-archived places.
   The old `hidden` operational status was removed (migration `0005` converts it to archived).
2. **Append-only prices.** Every price is an observation in `menu_item_price_history` with
   source and verification. The latest observation sets the current price; older (backdated)
   observations only enrich history. "Unknown" is represented by a NULL current price, never a
   guess, and never counts as within budget.
3. **Explicit budget semantics** (see `docs/API.md`): confirmed items only = available,
   not archived, known price; bounds inclusive.
4. **Field observations ≠ ratings.** Team checklist observations live in their own immutable
   table and are labelled publicly as team observations, not student ratings or inspections.
5. **Dietary facts need a source** (DB CHECK); NULL means unknown.
6. **CSV import pipeline** with a single column spec driving templates, docs tests, the CLI
   validator and the API. Preview never writes; commit is one transaction; whole-file
   idempotency via SHA-256 (`import_batches`, raw file kept verbatim) and row idempotency via
   `external_ref`. Duplicate detection: in-file keys and names, and name+area against existing
   places. Synthetic rows cannot be mixed with real rows.
7. **No new dependency for uploads.** CSV text travels in a JSON body (FastAPI multipart would
   need `python-multipart`); size is capped by an ASGI body-limit middleware (413) and by
   `IMPORT_MAX_BYTES` / `IMPORT_MAX_ROWS`.
8. **Search** uses PostgreSQL `pg_trgm` GIN indexes with escaped `ILIKE` (no search service).
9. **Reference taxonomy in a migration**: six place types, six meal categories and the four
   named campus areas (names only — coordinates must be collected).

## Consequences

- No hard deletes means data-retention requests need an explicit admin procedure (future).
- Area centroids are empty until collected, so distance features (later phase) depend on the
  field dataset.
- Very large datasets must be split into ≤ 1 MB files.
