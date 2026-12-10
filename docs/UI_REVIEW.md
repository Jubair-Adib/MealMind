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

## Canteen demand pages (2026-12-05)

The pages were checked at 1280 and 360 px; the screenshots are in `.tmp/screenshots/canteen-*.png`.

| # | Observation | Fix |
| --- | --- | --- |
| C1 | 360 px record page: the document was 181 px too wide. An `sr-only` (absolute) span in the sold-out checkbox label escaped the scrolling table | Label made `relative`; overflow is 0 at both widths |
| C2 | The forecast page said "synthetic data" twice, in the banner and in the notes | Note removed from the API; the banner remains |
| C3 | The item table order changed between forecasts | Sorted by meal time, then by item name |
| C4 | The first chart palette (teal and leaf) was too hard to tell apart with normal vision | Validated `--chart-actual` and `--chart-forecast` tokens (see `DESIGN_SYSTEM.md`) |
| C5 | The recommended-quantity tile would have used the turmeric ticket, which is reserved for taka amounts | Ink border emphasis instead; prices keep `PriceTicket` |
| C6 | The chart's hover values could not be reached by keyboard | The focusable SVG with arrow keys shows a tooltip for the active day; a `<details>` table lists every value |

## Remaining visual issues

- Admin data tables still scroll horizontally on phones.
- Very long place names wrap to two lines in compact rows (acceptable, but untested with real
  names).
- Dark-mode tokens exist but no theme toggle is exposed.
- The Next.js dev indicator appears in development screenshots only; production builds do not
  show it.

## Plan your next meal (2026-12-05)

Checked at 1280 px and 360 px on the dev server (`.tmp/screenshots/plan-*.png`), signed in as
the dev admin, with a submit and withdraw round trip.

| # | Finding | Status |
| --- | --- | --- |
| P1 | No horizontal overflow at 1280 or 360 px; the header shows "Plan a meal", the phone bottom bar shows "Plan" (6 items fit at 360 px). | OK |
| P2 | Withdraw button's accessible name ran words together ("Withdrawlunch…"). | Fixed: explicit `aria-label` (unit test) |
| P3 | Prices use the turmeric `PriceTicket`; an unknown price shows the muted "Tk ?" ticket. | OK |
| P4 | Meal times a canteen does not serve are disabled (not hidden), so the four options keep their place. | OK |
| P5 | The home page (`/`) logged a React hydration mismatch in `UserNav` and `MobileNav` when signed in (predates this feature): the session check finished before the streamed header boundary hydrated. | Fixed: `useAuth` reports `loading` while a component hydrates (`useSyncExternalStore` server snapshot); 6 pages × signed in/out show no errors |

## Canteen manager dashboard (2026-12-05)

Checked on the dev server at 1280 px and 360 px as `dev-manager@mealmind.test`, and as the dev
admin (`.tmp/screenshots/manager-dashboard-*.png`, `admin-managers-panel.png`). Five temporary
synthetic sales rows were added for the screenshots and deleted afterwards.

| # | Finding | Status |
| --- | --- | --- |
| M1 | No horizontal overflow at 1280 or 360 px; the manager's navigation lists only "Canteen dashboard". | OK |
| M2 | "1 days of sales recorded" (Feature 01 text). | Fixed: singular/plural |
| M3 | Revenue showed "Tk 18240" without a thousands separator. | Fixed: `PriceTicket` formats amounts (en-IN grouping); the accessible label is unchanged |
| M4 | On phones the "Record a day" tab wrapped onto two lines. | Fixed: tabs stay on one line and the tab bar scrolls sideways |
| M5 | Sales by food: one series, so no legend; bars use `--chart-actual`, sorted largest first, each directly labelled with its value; the table adds prepared, leftover and revenue. | OK |
| M6 | Missing data is shown as missing: "—" with "No published reviews yet", rows without leftovers are counted, unpriced items are left out of revenue and counted. | OK |

## Build a meal (2026-12-05)

Checked on the dev server at 1280 px and 360 px with the dev seed, signed out
(`.tmp/screenshots/combo-*.png`, `home-header-1280.png`).

| # | Finding | Status |
| --- | --- | --- |
| C1 | No horizontal overflow at 1280 or 360 px; on phones the result follows the controls. The header link is hidden below `lg`, so the home chip is the phone entry point. | OK |
| C2 | Missing groups read "No meat, fish or egg, vegetables fits …": ungrammatical, and the commas were ambiguous. | Fixed: groups are separated by "·" and the sentence says "Not on the menu here, or over Tk N" |
| C3 | Turmeric tickets used only for taka amounts (item prices, total, saved, budget); covered groups use a check icon and text, not colour alone. | OK |
| C4 | No protein/nutrition number; the page explains why. | OK (by design, ADR 0015) |
| C5 | Next.js dev indicator shows "1 Issue": the anonymous `/auth/me` 401 logged by the browser. It also appears on the home page. | Pre-existing, not from this page |

## Compare places (2026-12-05)

Checked on the dev server at 1280 px and 360 px with three dev places
(`.tmp/screenshots/compare-*.png`).

| # | Finding | Status |
| --- | --- | --- |
| X1 | No horizontal overflow at 1280 or 360 px. | OK |
| X2 | At 360 px names broke mid-word ("Syntheti c") and the Tk 130 ticket was cut off. | Fixed: on phones the factor name is a full-width line above each row, so the three place columns use the whole width |
| X3 | An over-budget place showed its price as "Typical item within your budget"; a tea stall's Tk 12 tea was called a "Meal price". | Fixed: row is "Typical price"; over-budget places show a muted ticket and "cheapest item, over budget" |
| X4 | A place without coordinates said "Choose a starting point" although an area was chosen. | Fixed: "Location not surveyed" |
| X5 | Intermittent crash "Cannot read properties of null (reading 'slug')" on load: an aborted request resolved with no body. | Fixed: aborted/empty results are ignored (10 fresh loads, 0 errors) |
| X6 | "Best" is a check icon plus text; turmeric tickets only for taka and the match number. | OK |

## Healthy food and nutrition (2026-12-05)

Checked on the dev server at 1280 px and 360 px (`.tmp/screenshots/healthy-*.png`,
`menu-nutrition-1280.png`, `combo-protein-1280.png`).

| # | Finding | Status |
| --- | --- | --- |
| N1 | No horizontal overflow at 1280 or 360 px; filter cards are two columns on phones. | OK |
| N2 | Every card says "Nutrition estimate" or "Verified nutrition" with the source; synthetic values say so in the source and carry the DEV/Demo badge. | OK |
| N3 | On place menus the compact line read "820 kcal · 38 g · 92 g · 32 g": the grams had no visible labels. | Fixed: "38 g protein · 92 g carbs · 32 g fat" |
| N4 | The longer menu line pushed the price below the item instead of to the right. | Fixed: the item text takes the remaining width |
| N5 | Admin nutrition form not screenshotted: the dev server was stopped at the time. Covered by a unit test (required values and source, payload). | To check on the next run |

## Live crowd (2026-12-05)

| # | Finding | Status |
| --- | --- | --- |
| C1 | `/crowd` and the place "Crowd right now" section not screenshotted: the dev server was stopped. The E2E sweep checks `/crowd` and the place page for horizontal overflow from 360 to 1440 px, and the crowd spec runs on desktop and mobile viewports. | To check on the next run |
| C2 | Levels use leaf / teal / ink with a three-step bar, a label and an icon; red is not used (a busy canteen is not an error). | OK by design |

## Campus picks (2026-12-05)

| # | Finding | Status |
| --- | --- | --- |
| P1 | `/campus` was not screenshotted because the dev server was stopped. The E2E spec runs it on desktop and mobile viewports. | To check on the next run |
| P2 | The turmeric ticket is used only for the match number and taka prices. The popularity signal is a leaf icon with text, never colour alone. | OK by design |

## Meal budget planner (2026-12-05)

| # | Finding | Status |
| --- | --- | --- |
| B1 | `/budget` was not screenshotted because the dev server was stopped. Unit and E2E tests cover the layout text and flows. | To check on the next run |
| B2 | A four-colour stacked bar (as in the brief) was checked with OKLab ΔE and CVD simulation on the available tokens. The best adjacent order still has a normal-vision ΔE of 14.4, below the floor of 15. It was replaced by one teal bar per meal with labels and amounts. | Fixed by design |

## Ask MealMind (2026-12-05)

| # | Finding | Status |
| --- | --- | --- |
| A1 | `/assistant` was not screenshotted because the dev server was stopped. It is in the 360–1440 px overflow sweep, and the E2E spec runs on desktop and mobile viewports. | To check on the next run |
| A2 | Understood filters are neutral outline chips with a field label; the turmeric ticket stays for taka prices only, and red only for the error state. | OK by design |
| A3 | Each chip's tooltip shows the words it came from, and the parser in use (rules or Claude) is named above the chips, so students can see why results were chosen. | OK by design |

## Team integration review (2026-12-10)

Screenshots in `.tmp/screenshots/integration/` (not committed), desktop 1280 px and Pixel 7, of
the home page, sign-in, register and the Student email page after merging Jubair's redesign and
Anisha's homepage hierarchy.

| # | Finding | Resolution |
| --- | --- | --- |
| I1 | Redesign hard-coded colours (`#0d3b31`, `#ea6c00`, gradient stops) | Replaced by tokens `brand`, `brand-accent`, `hero-from/hero-to` (`DESIGN_SYSTEM.md`) |
| I2 | Home search button white on `#ea6c00` (3.2:1) and the Admin badge | Primary button (12.5:1); badge uses the ticket pair (4.8:1) |
| I3 | Dark-mode input border 2.4:1 | `--input` `#4D7B70` (3.1:1) |
| I4 | Home tools listed twice (pill strip and Anisha's tool lists) | Pills hold only the place types under "Browse by place"; tools live in "More ways to find your next meal" |
| I5 | Fixed home statistics ("80+ spots", "12 hubs") not backed by data; "verified taka prices" | Removed; prices described as dated |
| I6 | Synthetic-data banner removed from the root layout | Restored |
| I7 | Footer link to `/account/verification` was prefetched while signed out, so sign-in with `?next=` returned to `/login` | `prefetch={false}` on the footer link |
| I8 | Student email page | One explanation card and the email-confirmation card; no upload, form or approval step |

## UI overhaul review (2026-12-10, branch `design/mealmind-ui-overhaul`)

Browser audit harness: every route for anonymous, new student, student, admin and canteen
manager (40 page/role combinations), screenshots at 390 and 1280 px, horizontal overflow
measured at 360/390/768/1024/1280/1440/1920 px, console errors and failed requests recorded.
Screenshots in `.tmp/screenshots/ui/{baseline,pass1,pass2,pass3,final}/` (not committed).

| # | Finding (baseline) | Resolution |
| --- | --- | --- |
| U1 | Every admin page overflowed by 8 px at 360 px | Admin header wordmark hidden below 420 px; link and logo do not shrink |
| U2 | Learned-ranking dashboard overflowed by 136–176 px on phones | Root cause: `sr-only` labels in table headers escaped non-positioned scroll wrappers; wrappers are now `relative` (10 tables) |
| U3 | Phone home: hero wider than the screen, search button and tickets clipped | Single-column grid track `minmax(0,1fr)` and `min-w-0` on the search field |
| U4 | Page titles 2xl–4xl, widths 3xl–6xl, inconsistent spacing | `PageHeader`/`PageShell` everywhere; one title scale; wide pages share the header container |
| U5 | Six different select/input styles; button `lg` smaller than `default` | Base control styles + `controlClass`; button size ladder fixed |
| U6 | Sign-in/registration: duplicate logo, gradient ending above the footer | `AuthFrame`: form plus a photo panel listing what an account does; fills the space |
| U7 | Rating dimensions squeezed into two narrow columns | One divided column with score and count |
| U8 | No 404 page | Designed `not-found` with Explore and home actions |
| U9 | Area below short pages was white | Page colour on `html` |
| U10 | Account tabs cut off on phones without a hint | Fade hint on phones; section list beside the page from `lg` |
| U11 | Generic patterns: all-caps "BEST COMBO", stacked shadowed cards, card-per-signal lists | Sentence case; single surfaces with dividers; definition list for "How MealMind decides" |
| U12 | Console: `401` from the signed-out session check; `404` from `GET …/reviews/me` before a first review | By design in the API (anonymous probe, "no review yet"); browsers log them; not changed to keep API contracts |
