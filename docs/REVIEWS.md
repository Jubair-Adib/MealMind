# Student reviews, ratings and moderation

Delivery Phase 5 (MVP item 6). Decisions: [ADR 0009](adr/0009-reviews-moderation-and-demo-data.md).
Endpoints: [`API.md`](API.md#implemented-endpoints-phase-5--reviews-moderation-deployment).

## 1. What a review contains

| Field | Rule |
| --- | --- |
| `rating_overall`, `rating_food_quality` | Required, integers 1–5 |
| `rating_taste`, `rating_hygiene`, `rating_environment`, `rating_value` | Optional, 1–5; *unrated* is stored as NULL and never counted as good |
| `comment` | Optional, ≤ 1,000 characters, no control characters, no links, not spammy |
| `visited_on` | Optional; not in the future (Asia/Dhaka), not older than 12 months |
| `created_at`, `updated_at` | Set by the server (UTC, shown in Asia/Dhaka) |

The form shows the two required star rows first and the four optional ones below, so a review
takes about 30 seconds. Stars are an accessible radio group (arrow keys, 44 px targets).

## 2. Eligibility

- Signed in, active account, and a **confirmed email address** (`REVIEW_REQUIRES_VERIFIED_EMAIL`).
- The place is published, not archived, belongs to this deployment's institution and is visible
  in the current mode.
- **One review per account per place.** `PUT …/reviews/me` creates it or replaces it; withdrawing
  keeps the row so the author can re-publish by editing.
- **DU verification is not required.** The badge "Verified DU email" appears only when the author
  had confirmed a University of Dhaka email address (ADR 0023; snapshot taken at each
  submission), and never for synthetic accounts (database CHECK `synthetic_never_verified`).
- Synthetic accounts may review only synthetic places; real places never get synthetic ratings.
- Hidden or held reviews cannot be edited or withdrawn by their author.

## 3. Anti-spam and abuse controls

- Rate limits per account: `REVIEWS_PER_HOUR` (6) and `REVIEWS_PER_DAY` (20) writes; reports
  `REVIEW_REPORTS_PER_HOUR` (20). Exceeding them returns `429` with `Retry-After`.
- Comments with links, 10+ repeated characters or very low character variety are rejected.
- The same comment (≥ 15 characters) posted on another place within 30 days → `409
  duplicate_review`.
- CSRF protection on every write; text is stored verbatim and escaped by React (no stored XSS).

## 4. Aggregates

`place_rating_summaries` is **recomputed from scratch** for the place after every create, edit,
withdrawal, hold, hide, restore or dismissal (no incremental drift). Only `published` reviews
count, and on real places only real reviews. Each dimension keeps its own count. The public
summary returns mean + count per dimension, the 1–5 distribution of overall ratings, the
number of verified-student and synthetic reviews, and the hygiene disclaimer. Means are plain
averages; rating-count shrinkage belongs to the recommendation score (Phase 6) — the UI shows
"Few reviews so far" under five reviews.

## 5. Hygiene: two separate signals

| Signal | Who | Shown as |
| --- | --- | --- |
| Student hygiene rating | Reviewers, optional | "Hygiene (student impression)" with count |
| Field observation | MealMind data team checklist | "Team field observations", separate section |

Neither is an official food-safety inspection or certification, and the UI says so.

## 6. Reporting and moderation

- Any eligible signed-in user can report a published review once (not their own) with a reason
  (spam, offensive, false information, conflict of interest, privacy, other) and optional
  details.
- **Auto-hold:** 3 open reports put the review in `pending` (hidden from the public and from
  aggregates) until a moderator decides.
- Moderators and administrators **of the same institution** use `/admin/moderation`:
  - *Hide* (published/held → hidden): resolves open reports as actioned.
  - *Restore* (hidden/held → published): resolves open reports as dismissed.
  - *Dismiss report*: one report; a held review returns to public view when fewer than 3 open
    reports remain.
  - Every decision requires a written reason (≥ 3 characters), creates an immutable
    `moderation_actions` row and an `audit_logs` entry, and recalculates the aggregate.
  - Staff cannot moderate their own reviews.
- Authors see moderator notes for hidden reviews on "My reviews" (`/account/reviews`).

## 7. Statuses

`published` → `withdrawn` (author) → `published` (author edits) · `published` → `pending`
(reports) → `published`/`hidden` (moderator) · `hidden` → `published` (moderator).
`removed` is reserved for future permanent removal and is not used yet.
