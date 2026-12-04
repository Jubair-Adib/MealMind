# MealMind UI/UX (Phase 8)

How each surface serves the main job, deciding where to eat now. This covers the student
experience, account, admin, interaction and accessibility. Visual rules are in
[`DESIGN_SYSTEM.md`](DESIGN_SYSTEM.md).

## 1. Information architecture

| Area | Routes | Navigation |
| --- | --- | --- |
| Student | `/`, `/places`, `/places/[slug]`, `/recommendations`, `/about/data`, `/about/credits` | Top bar (Explore, For you, search, account); phone bottom bar (Home, Explore, For you, Reviews, Account) |
| Account | `/account`, `/account/preferences`, `/account/saved` *(new)*, `/account/reviews`, `/account/verification`, `/profile/setup` | Account tabs under the header |
| Staff | `/admin`, `/admin/places[/…]`, `/admin/imports`, `/admin/moderation`, `/admin/verifications`, `/admin/ml` | Separate dark staff header, side navigation (phone: scrolling tabs); the student footer and bottom bar are hidden |
| System | `/offline.html` | Served by the service worker when offline |

## 2. Student experience

- **Home.**
  - Above the fold, the task (search, three budget tickets, kinds of place) sits beside the
    real TSC tea-stall photo.
  - Next comes a dish rail. Each photo runs a real dish search across menus.
  - Then "Recommended for you" (live top 3 with a price ticket and the ranker used) and "How
    MealMind decides" (four honest rules).
  - System status stays small at the bottom.
  - There are no marketing statistics.
- **Explore (`/places`).**
  - Desktop: a sticky filter panel (search, budget presets, area, type, sort, closed-places
    toggle, location and walking limits) beside the results.
  - Phone: search plus a Filters toggle; location stays visible.
  - Rows lead with a category mark, the place name and a "from Tk" ticket, then the meta
    (type, area), rating, range, items within budget and verification. List/Map switching and
    pagination are kept.
- **Place details.**
  - An identity band shows name, type, area, rating with count, price ticket and range, menu
    size, *Save place* and Reviews.
  - Main column: menu and prices (checked or reported date per item, **price history** on
    demand), then reviews with distribution, then team checklist observations.
  - Side column (on phones it comes before the menu): *How it matches you* with the match
    ticket, *Getting there* (location, consent-gated map, labelled estimate) and *About*
    (hours, checks, source).
  - Student ratings and the team checklist are labelled separately and never called
    inspections.
- **For You.**
  - Mode selector on top; desktop controls column (situation, adjust what matters).
  - The ranker status says which ranker ordered the list, with the Personalised/Formula switch,
    the synthetic-model notice and an explicit fallback notice.
  - The **top pick** is featured with the full reasoning ("Why it matches you" with measured
    factors and stored facts, weaker factor, formula rank, evidence) and feedback.
  - Ranks 2–10 are compact rows with one measured reason and a match ticket, expandable to the
    same detail and feedback.
  - Missing data and estimates stay labelled. Synthetic results are marked on every place
    ("Demo") and in the global banner.
- **Account.**
  - Profile and security: email confirmation, password, signed-in devices.
  - Preferences and recommendation settings.
  - **Saved places** (new favourites API).
  - My reviews and DU verification.

## 3. Admin experience

- **Overview:** live counts from existing paged endpoints (reviews awaiting moderation, pending
  DU verification, published and draft places, the ranker serving recommendations). Urgent
  counts above zero are red. Moderators see only their sections.
- **Workflows:** places and menus, imports, moderation and verification keep their Phase 3–7
  confirmation rules (mandatory reasons, preview before import, CSRF, audit). They now sit
  inside the staff layout at full width.
- **ML model management:** the Phase 7 dashboard; activation and rollback require a reason.
- No invented metrics: when a count fails to load, the tile shows "—".

## 4. Interaction details

- Hover changes border or colour; focus always shows a 2 px teal outline or ring.
- Button press shows a 1 px translate plus a slight scale.
- Expanding panels ("Why this place?", price history, score breakdown) use `aria-expanded` and
  `aria-controls`; the chevron rotates.
- Searches submit to URL state (shareable, back-button friendly).
- Budget and walking buttons are `aria-pressed` toggles.
- Saving shows a status line; removing a saved place confirms in a status line that persists in
  the empty state.
- PWA update and connectivity changes appear as toasts.
- Maps load tiles only after "Show map" (Phase 4 consent).
- Reduced motion disables all transitions and animations.

## 5. Accessibility review (WCAG 2.2 AA targets)

| Check | Result |
| --- | --- |
| Text contrast | All text tokens ≥ 4.5:1 (lowest 5.0:1 teal on canvas); see `DESIGN_SYSTEM.md` |
| Non-text contrast (1.4.11) | Input borders 3.4:1, star icons 3.5:1 (numbers always shown) |
| Keyboard | Skip link (E2E-tested); all controls are native buttons, links or inputs; focus visible everywhere; sticky panels do not trap focus |
| Target size (2.5.8) | Buttons ≥ 32 px (default 40 px); phone navigation 60 px rows; inline text links in prose are exempt |
| Structure | One h1 per page, landmark navs with labels (Main, Account, Quick navigation, Account sections, Manage sections, Quick searches), lists for ranked results, captioned tables |
| Screen readers | Price tickets aria-labelled; rank and match labelled; decorative icons `aria-hidden`; toasts use `role=status` / `alert` in a polite live region |
| Language | `lang="en"`; Bangla glyphs render in both faces |
| Reflow | No horizontal overflow at 360, 390, 412, 768, 1280 and 1440 px (E2E sweep for home, explore, For You, place and credits) |

**Known gaps:**
- Admin tables use horizontal scrolling on phones rather than a stacked layout.
- No formal screen-reader user study was done.
- Colour-blind simulation was checked only by reasoning: category marks also carry an icon and
  text, and red counts carry the number itself.
