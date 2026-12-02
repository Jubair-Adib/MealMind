# ADR 0009 — Reviews, moderation, reference geography and synthetic demo data

- Status: Accepted (Phase 5, 2026-12-01). Migrations `0008`, `0009`. No new dependencies.

## Decisions

1. **Reuse the Phase 2 review schema**, adding `rating_taste`, status `withdrawn`,
   `simulated_du_verified`, `synthetic_dataset`, and CHECKs: synthetic reviews are never
   `verified`; the simulation flag only on synthetic rows. One review per user and place;
   edits replace it (PUT upsert).
2. **Aggregates are recomputed per place** after every change instead of incremented, so
   moderation and withdrawals can never leave drift. Only published reviews count; real places
   count only real reviews.
3. **Moderation** reuses `review_reports` and `moderation_actions` (new action
   `dismiss_report`), requires a reason for every decision, writes the audit log, auto-holds
   reviews at 3 open reports, and is limited to staff of the place's institution.
4. **Anti-spam** with DB-backed per-user hourly/daily limits (existing rate-limit table), link
   and repetition filters and cross-place duplicate detection; email confirmation required.
5. **Dataset separation** with `synthetic_dataset` (`dev_fixture` | `demo` | NULL) on users,
   places, areas, units, halls and reviews, `CHECK (is_synthetic = (synthetic_dataset IS NOT
   NULL))`, and `Settings.visible_synthetic_datasets` (production: none; demo mode: `demo`;
   otherwise `dev_fixture`). `DEMO_MODE` is rejected in staging/production.
6. **Deterministic demo generator** in pure Python (stdlib `random`, per-stage seeds, fixed
   reference date, content hash in `synthetic_dataset_runs`), with a latent world model so
   ratings and choices depend on price, distance, quality and hygiene. Interactions for ML are
   prepared (`latent_utility`, `Targets.interactions`) but generated in later phases.
7. **Real reference geography from OpenStreetMap** (`location_method = external_reference`,
   cited element, ODbL attribution), inserted by migration as real `public_record` data; points
   left unset where no reliable match exists. All demo businesses are fictional.
8. **Design-system foundation:** forest-green primary, warm-ivory surfaces, charcoal text
   (OKLCH tokens, light and dark), rating colour token, motion-safe entrance animation, phone
   bottom navigation, demo banner; full refinement remains Phase 8.

## Alternatives rejected

- Incremental aggregate updates (risk of drift under moderation).
- Separate database/schema for demo data (two connection paths, harder E2E; the dataset column
  with CHECKs and a single visibility rule is simpler and testable).
- Faker or numpy for the generator (new dependencies without real benefit).
- Inventing coordinates for real places (forbidden by CLAUDE.md).
