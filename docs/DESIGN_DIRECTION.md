# MealMind design direction (Phase 8)

Written with the vendored *frontend-design* skill (ADR 0011). The process was:

1. ground the design in the subject;
2. sketch three distinct directions;
3. review each against the brief and the skill's list of "generated-design" tells;
4. choose and revise;
5. build, then critique from screenshots ([`UI_REVIEW.md`](UI_REVIEW.md)).

## 1. Subject, audience, job

- **Subject:** where to eat around the University of Dhaka. The places are canteens, hall dining
  rooms, tong (tea) stalls, street-food carts, cafés and small restaurants around TSC, Nilkhet,
  Palashi, Shahbagh and Azimpur.
- **Audience:** DU students on phones, often outdoors, typically spending Tk 80 or less on an item
  (pilot survey, exploratory). Some read Bangla first.
- **Primary job:** decide *where to go now*, for this budget and this walk, and trust why. It is
  not ordering, delivery or reservations. The interface helps a student compare and decide.
- **Material and vernacular of the subject:**
  - the hand-painted tea-stall carts at TSC — rickshaw art: birds, flowers, bold outlines in
    red, teal, turmeric yellow and leaf green on white;
  - prices written on boards in taka;
  - steel plates, banana leaf, tea in glasses;
  - signage lettering in Bangla and English side by side.

## 2. Three directions

### A. "Tong Stall" — rickshaw-paint signage, disciplined *(selected)*

- **Personality:** cheerful, local, trustworthy. Like a well-kept tea-stall board: bold where it
  matters (prices and the top pick), plain everywhere else.
- **Palette:**

  | Name | HEX | Role |
  | --- | --- | --- |
  | Ink indigo | `#22264B` | Text, primary buttons, outlines |
  | Paper | `#FFFFFF` | Surfaces |
  | Canvas | `#F3F4F8` | Page background |
  | Turmeric | `#F2B21B` | Price tickets and the match tag; the one bold element |
  | Painted teal | `#0E7385` | Links, focus ring, map, selection |
  | Leaf green | `#2E7D4F` | Positive evidence |
  | Rickshaw red | `#C8283A` | Logo stripe, errors and destructive actions only |
- **Type:**
  - *Baloo Da 2*, 600–800 — headlines, place names and price numerals. A Bangla + Latin face
    whose rounded, sign-painted shapes come from the same street vernacular as the carts.
  - *Hind Siliguri*, 400–700 — UI and body. Bangla + Latin, compact, legible at small sizes.
  - Two clearly distinct families. Both are self-hosted and OFL-licensed.
- **Navigation:**
  - phone — four-item bottom bar (Home, Explore, For you, You) with a thumb-reach primary action;
  - desktop — a slim top bar with the search field in it;
  - admin — its own side navigation.
- **Density:** list rows with dividers rather than card grids. Cards only where a thing is a
  distinct object (the top recommendation, a dish photo).
- **Images:** real, licensed Bangladeshi food and stall photography from Wikimedia Commons, with
  credits. Photos show *dishes and campus context*, never a specific listed place (no photo
  implies "this is that restaurant"). Radius 6 px, no filters.
- **Layout:** left-aligned, 12-column on desktop (task on the left, evidence on the right); one
  column on phones. Long text limited to about 70 characters.

### B. "Campus Ledger" — chalkboard data sheet *(rejected)*

- **Personality:** analytical, editorial, dense — a canteen chalkboard crossed with a comparison
  table.
- **Palette:** blackboard `#1F2A24`, chalk `#F1EFE6`, DU red brick `#9C3B2A`, highlighter yellow
  `#E8D44D`, slate `#5F6B66`.
- **Type:** Space Grotesk for numbers and headings, Source Serif for prose.
- **Navigation:** persistent left rail on all sizes; tables as the main view.
- **Density:** very high; comparison tables first.
- **Images:** none; type and data only.
- **Rejected because:**
  - it reads as the "dark background + one bright accent" and "broadsheet with hairlines"
    defaults;
  - a dark UI glares less indoors but performs poorly outdoors on low-end phones in daylight,
    where students use it;
  - tables-first is hostile to the main mobile job.

### C. "Banana Leaf" — fresh, photo-led *(rejected)*

- **Personality:** appetising, lifestyle, airy, like a food magazine.
- **Palette:** banana-leaf green `#3E7B3A`, steel `#C9CDD2`, rice white `#FBFBF7`, chilli
  `#D1452E`, mustard `#D9A21B`.
- **Type:** DM Serif Display headings + Inter body.
- **Navigation:** large hero carousel, tab bar.
- **Density:** low; big photo cards for every place.
- **Images:** full-bleed food photos on every card.
- **Rejected because:**
  - it needs a photo *per place*, which MealMind does not have; using stock dish photos per
    place would misrepresent places, a no-fabrication violation;
  - serif display + Inter, the green identity and big rounded photo cards are exactly the
    templated food-app look the brief rejects;
  - low density slows comparison.

## 3. Review of the chosen plan against the brief (revisions made)

| Check | First draft | Revision |
| --- | --- | --- |
| Cream background + clay accent tell | Draft used warm ivory (the Phase 5 tokens) | Cool white/canvas; turmeric only as a small tag colour |
| Rickshaw art as decoration everywhere | Ornamental borders on sections | Cut. The *photo* carries the folk art; UI stays plain ink-on-white. One small painted stripe in the logo mark |
| Identical rounded cards | Place cards in a grid | Divided list rows; one featured block for the #1 recommendation |
| Middle-dot meta strings, ALL-CAPS eyebrows, `→` buttons, mono data labels | Present in Phase 5–7 UI | Removed from redesigned components; meta rendered as separate, labelled items; sentence-case labels; no arrows in button text |
| Big-number hero with stats | "80 places · 2,000 reviews" hero | Removed. The hero is the search task next to the TSC tea-stall photo |
| Red as primary colour | Rickshaw red for buttons | Indigo for actions; red reserved for errors and the logo stripe, so meaning stays clear |
| Motion | Fade-in on every card | One state-change motion vocabulary (expand, confirm, toast); reduced-motion respected |

## 4. The one memorable thing

**The price ticket** is a turmeric tag with a notched edge that shows taka in Baloo Da 2. The
budget is the decision students care most about, so prices get the boldness:
- on rows: "from Tk 10" and the typical affordable price;
- on the For You top pick: the match.

Everything around it is quiet: ink text, hairline dividers, generous but consistent spacing.

## 5. Copy principles

- Plain, student-facing, sentence case.
- Actions say what happens ("Save preferences", "Show map", "I'll go here").
- Empty and error states say what to do next.
- Estimates are always called estimates.
- Hygiene is always "student impressions", never an inspection.
- Synthetic data is always labelled.
