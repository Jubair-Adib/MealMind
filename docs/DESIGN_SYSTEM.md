# MealMind design system (Phase 8, "Tong Stall")

The rationale behind these choices is in [`DESIGN_DIRECTION.md`](DESIGN_DIRECTION.md). The code is
the source of truth:

- `apps/web/src/app/globals.css` — tokens, fonts, utilities;
- `apps/web/src/components/ui/*` — shadcn/ui primitives;
- `components/brand`, `components/catalog`, `components/media` — MealMind-specific components.

## 1. Tokens

### Colour (light)

| Token | HEX | Use | Contrast |
| --- | --- | --- | --- |
| `--ink` / `--foreground` / `--primary` | `#22264B` | Text, primary buttons, outlines, admin header | 14.5:1 on white |
| `--card` | `#FFFFFF` | Surfaces (header, lists, panels) | — |
| `--canvas` / `--background` | `#F3F4F8` | Page background | ink 13.2:1 |
| `--muted-foreground` | `#565C78` | Secondary text | 6.6:1 white, 6.0:1 canvas |
| `--ticket` | `#F2B21B` | Price tickets, match tag, active phone-nav item | ink on ticket 7.7:1 |
| `--teal` / `--ring` | `#0E7385` | Links, focus ring, active underline, selection | 5.5:1 white |
| `--leaf` | `#2E7D4F` | Positive evidence (items within budget, success) | 5.1:1 |
| `--destructive` | `#C8283A` | Errors, destructive actions, logo stripe only | 5.5:1 |
| `--accent` / `--accent-foreground` | `#E3F1F3` / `#0A4F5B` | Notices, active admin nav | 8.0:1 |
| `--border` | `#DCDFE8` | Dividers, decorative only | — |
| `--input` | `#858BA5` | Input and outline-button boundaries | 3.4:1 (non-text ≥ 3:1) |
| `--rating` | `#B47F00` | Star icons (number always shown alongside) | 3.5:1 |

A dark palette (`.dark`) mirrors these roles: ink `#15172B` background, turmeric becomes the
primary. Category marks use six fixed tints (canteen teal, hall-dining indigo, restaurant red,
café brown, tong-shop turmeric, street-food green), each pairing ≥ 4.5:1 for its icon.

### Chart colours

These are used only in data charts; the first user is the canteen-demand chart.

| Token | Light | Dark | Use |
| --- | --- | --- | --- |
| `--chart-actual` | `#00819F` | `#2EABBD` | Recorded values (solid line) |
| `--chart-forecast` | `#B47F00` | `#C98F14` | Model predictions (dashed line) |

- **Validation:** both pairs passed the dataviz palette validator (CVD and normal-vision
  separation, contrast against the card surface) in light and dark mode. Teal paired with leaf
  failed normal-vision separation and was rejected.
- **Never colour alone:** each series also has a line style, a legend, an end label and a table
  view.
- **Text colour:** text uses text tokens, never the series colours.

### Typography

| Role | Face | Weight | Size |
| --- | --- | --- | --- |
| Display (h1) | Baloo Da 2 | 700 | 2.35rem phone → 3.75rem desktop (home); 1.875–2.25rem (pages) |
| Section (h2) | Baloo Da 2 | 700 | 1.5rem (main), 1.25rem (side column) |
| Place names, taka numerals, ticket | Baloo Da 2 | 700 | 1.125–1.875rem |
| Body / UI | Hind Siliguri | 400 / 500 / 600 / 700 | 16px base, 14px secondary, 12px captions |

- **Loading:** both faces are self-hosted woff2 (Bangla, Latin, Latin-ext subsets,
  `font-display: swap`). No external font requests are made.
- **Line length:** about 70 characters (`max-w-xl`/`max-w-2xl` on prose).
- **Casing:** headings use `text-wrap: balance`; sentence case throughout; no all-caps labels.

### Spacing, radius, elevation, breakpoints, motion

- **Spacing:** the Tailwind 4 px scale. Rhythm: 4 (inline), 12–16 (inside rows), 24–40 (between
  sections), 48 (major blocks).
- **Radius:** `--radius` 6 px, used for controls, rows and photos; 4 px badges; ticket notch by
  `clip-path`. The phone-nav active pill and avatar are the only fully round shapes.
- **Elevation:**
  - flat by default, with a 1 px border;
  - the featured recommendation and "How it matches you" use a 2 px ink border, not a shadow;
  - toasts are the only shadowed element.
- **Breakpoints:** Tailwind defaults (`sm` 640, `md` 768, `lg` 1024, `xl` 1280). Phone layout
  below `sm` (bottom navigation); two-column task/evidence layouts from `lg`.
- **Motion (150–200 ms, `--ease-standard`):** used only for state changes (active underline,
  expand chevron, ticket lift on hover, toast entrance, button press). Everything is disabled
  under `prefers-reduced-motion`.

## 2. Components

| Pattern | Implementation | Notes |
| --- | --- | --- |
| Buttons | `ui/button.tsx` | Default 40 px tall (touch); `sm` 32 px; ink primary with an inset bottom edge; outline on white with a 3:1 border; ghost; destructive (tinted red) |
| Inputs and search | `ui/input.tsx`, home and header search | 40 px (home 52 px with a 2 px ink border), visible teal focus ring |
| Filters | Explorer sticky side panel (`places-explorer.tsx`) | Budget preset buttons, selects, walking chips, location; the phone "Filters" toggle |
| Navigation | `layout/site-header.tsx`, `mobile-nav.tsx`, `account/account-nav.tsx`, `admin/admin-nav.tsx` | Student top bar with a teal active underline; phone bottom bar; account tabs; separate admin header and side navigation |
| Dialogs and menus | Native `<select>` and `<details>`, expandable panels with `aria-expanded` | No modal is used for core flows (keeps phone navigation simple) |
| Tables | Admin ML dashboard, score breakdown | Captioned, scrollable on phones (`overflow-x-auto`), minimum widths set |
| Review ratings | `reviews/stars.tsx`, `catalog/badges.tsx` (`RatingChip`) | The number and count are always shown next to the stars |
| Price ticket | `catalog/price-ticket.tsx`, `.ticket` utility | The one bold element; aria-labelled ("from Tk 10", "Price not known") |
| Category mark | `catalog/category-mark.tsx` | Type at a glance without fake photos; decorative (the type is also text) |
| Recommendation explanation | `recommendations/recommendation-card.tsx` (featured / compact), `ml-factors.tsx`, `score-breakdown.tsx`, `ranker-status.tsx` | Measured factor effects plus the Phase 6 table; synthetic-model notice |
| Photos | `media/food-photo.tsx`, `lib/food-images.ts` | Licensed, local, alt text, optional credit caption |
| Empty, loading, error | `catalog/states.tsx`, `ui/skeleton.tsx` | Empty states give the next action; errors say what failed and offer retry |
| Toasts | `ui/toast.tsx` (`ToastProvider`, `useToast`) | Polite live region above the phone navigation; used for update, offline/online and confirmations |

## 3. The price ticket

`.ticket` is a turmeric tag with a notched left edge (`clip-path`) in Baloo Da 2. Use it only
for:
- whole-taka amounts ("from Tk 10");
- the recommendation match number.

Never use it as a generic badge or button, except the three budget quick searches on the home
page, which *are* taka amounts.

## 4. Writing

The rules are listed in `DESIGN_DIRECTION.md` §5. Other conventions:

- Meta information is separate items with spacing, not middle-dot strings.
- Buttons never use arrow suffixes.

## 5. Brand assets

- **Logo mark:** `components/brand/logo.tsx` (inline SVG, ৳ in Baloo Da 2).
- **App icons:** `public/icons/icon-192.png`, `icon-512.png`, `icon-maskable-512.png` (80 % safe
  zone), `apple-touch-icon.png`, plus an SVG fallback.
- **Favicons:** `app/icon.png` (48 px), `app/apple-icon.png`.

## 6. Imagery

Eleven photographs from Wikimedia Commons (CC BY / CC BY-SA), listed with authors on
`/about/credits`:
- dishes — chotpoti, fuchka cart, khichuri, tehari, kacchi biryani, singara with cha, paratha,
  rice and fish, nimki and singara;
- context — a Dhaka tea shop and the TSC tea-stall cart.

**Handling:**
- downloaded once, resized with macOS `sips` to 640 px and 1280 px JPEG, served locally through
  `next/image` with `images.unoptimized` (no runtime optimiser; `sharp` stays a denied build
  dependency);
- treatment: `object-cover` with a per-image focal point, 6 px radius, no filters;
- photos never stand in for a specific listed place.
