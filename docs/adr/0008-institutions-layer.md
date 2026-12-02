# ADR 0008 — Institutions layer (University of Dhaka first)

- Status: Accepted (Phase 5, 2026-12-01). Migration `0007`. No new dependency or service.

## Context

MealMind launches for the University of Dhaka but is meant to expand so students of other
universities see food near their own campus. Retro-fitting institution scoping onto a full
dataset later would mean rewriting many tables and queries.

## Decisions

1. **`institutions` table** (slug, name, short name, country, time zone, active flag,
   `verification_policy`, note). DU is id 1, slug `du`, the only active institution.
2. **`institution_id` on** academic units, residential halls, campus areas, users, student
   profiles, DU-verification requests and food places; existing rows backfilled to DU. The
   server default `1` exists only for the single-institution period; services set it explicitly.
3. **Composite foreign keys** (`(x_id, institution_id) → x(id, institution_id)`) guarantee that a
   profile's account/department/hall, an area's department/hall, a place's area and a
   verification request's applicant all belong to the same institution. Account → profile and
   account → request use `ON UPDATE CASCADE` so moving a user later stays consistent.
4. **Uniqueness per institution** for names/short names; slugs stay globally unique (URLs).
5. **Scoping in code:** public endpoints use the deployment institution (`INSTITUTION_SLUG`);
   staff endpoints use the staff member's own `institution_id` (records of other institutions are
   404); imports only touch the importing administrator's institution; verification queues and
   decisions are per institution; reviews/moderation are scoped through the place.
6. **Per-institution verification policy** is a column now (`admin_document_review` for DU) so
   other universities can get their own procedure without schema changes.
7. **No UI for switching universities or onboarding** until requested.

## Consequences

- Adding a university = inserting an `institutions` row plus its reference data and setting
  `INSTITUTION_SLUG` (or, later, a per-request selection).
- The downgrade refuses if names would collide across institutions (no silent merges).
- Recommendation and analytics code must filter by institution from the start.
