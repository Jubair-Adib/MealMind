# Phase 8 visual review log

Screenshots are local artifacts (gitignored):
- final set: `.tmp/screenshots/phase8/<view>-<page>.png`;
- iterations: `.tmp/screenshots/phase8/iter/`.

Views:
- `desktop-1440`, `laptop-1280` (desktop Chrome);
- `tablet-768`;
- `android-412` (Pixel 7), `android-390`, `android-360`.

Pages: home, explore, place, for-you, credits, offline, account-saved, admin, admin-ml.

All screenshots use the synthetic demo dataset (`DEMO_MODE=true`). Its banner is visible in
every view.

## Checklist (applied to every major page)

- [x] **Typography:** one h1; Baloo only for headings, names and numerals; body at 16 px; line
  length ≤ ~70 ch; no all-caps eyebrows.
- [x] **Alignment:** left-aligned grid; shared container edges (`max-w-6xl` student,
  `max-w-7xl` admin).
- [x] **Content density:** rows not card grids; one featured block per page at most.
- [x] **Image cropping:** focal points set per photo; no faces cut at frame edges in hero crops.
- [x] **Spacing:** sections 40–48 px apart; rows 16 px padding.
- [x] **Navigation:** active state visible (teal underline, turmeric pill on phones, accent in
  admin).
- [x] **Mobile ergonomics:** primary actions reachable; bottom bar does not cover content
  (`pb-24` footer, scroll padding); controls ≥ 32 px.
- [x] **Hierarchy:** the decision information (price, match, distance, evidence) comes before
  long content.
- [x] **Visual differentiation:** the price ticket and the real tea-stall photo carry the
  identity; no gradients, glass, emoji or purple.
- [x] **No overflow:** E2E sweep at six widths.

## Iterations (what the screenshots showed and what changed)

| # | Observation | Fix |
| --- | --- | --- |
| 1 | Home: an 800-weight headline read cartoonish | Weight 700 |
| 2 | Home: "from Tk" tickets in the teaser too small to read | Ticket at base size |
| 3 | Home: dish rail snapped its first tile to the screen edge on phones (scroll-snap ignores padding) | `scroll-padding` on the rail; desktop rail aligned to the container |
| 4 | Explore: narrow centred column, filters stacked above monotone rows, empty space at 1280 px | Two-pane layout, sticky filter panel, category marks, price tickets |
| 5 | Place: one long column; menu, location and reviews competing | Identity band; main and side columns; decision aids before the menu on phones (grid order) |
| 6 | Place: menu rows too tall (badge line + history line) | Dietary info as inline text; price history inline |
| 7 | Place: side headings smaller than main headings | Unified h2 scale |
| 8 | For You: ten identical tall cards repeating the same sentence | Featured top pick plus compact ranked rows with one measured reason |
| 9 | For You: pill mode chips and monospace model version (generated-design tells) | 6 px radius chips; plain text version |
| 10 | Admin overview: empty grey grid cell; awkward version wrapping | Separate tiles; `overflow-wrap:anywhere` |
| 11 | Admin header avatar showed "[" for "[DEV] …" names | First letter or digit |
| 12 | Phone admin header wrapped "Back to the student app" | Short label on phones |
| 13 | 360 px For You: three badges stacked per compact row | Evidence badge hidden on compact rows below `sm` (still in the top pick and expanded detail) |
| 14 | Contrast audit: input borders 1.7:1, star colour 2.5:1 | `#858BA5` (3.4:1) and `#B47F00` (3.5:1) |

## Defects found by tests during the review

- **First-install reload.** The service worker's first install triggered `controllerchange` →
  reload, wiping forms mid-typing (caught by E2E). Fixed: reload only after the user accepts
  the update.
- **Duplicate search label.** The header search duplicated the explorer's label (strict-mode
  E2E failure). Fixed: the header search is hidden on `/places` and has a distinct label.
- **Lost removal confirmation.** Removing the last saved place lost the confirmation (unit
  test). Fixed: the confirmation stays visible in the empty state.

## Remaining visual issues

- Admin data tables still scroll horizontally on phones.
- Very long place names wrap to two lines in compact rows (acceptable, but untested with real
  names).
- Dark-mode tokens exist but no theme toggle is exposed.
- The Next.js dev indicator appears in development screenshots only; production builds do not
  show it.
