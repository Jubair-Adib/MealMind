# ADR 0021 — AI Food Assistant (natural-language search)

- Status: accepted (2026-12-05); **amended 2026-12-09**: the optional Claude parser was removed
  (see "Amendment" below). Only the local rule parser exists.
- Scope: "Feature 10 — AI Food Assistant", a new team request (2026-12-05). It is a new way to
  reach MVP items 1–3 and 5 (discovery, budget, nearby options, explicit preferences). It does
  not change ranking, scores or hard filters, and it is not the Phase 2 learned personalisation.
- Context: students ask questions such as "TSC er ashepashe ৮০ takar moddhe bhalo khabar
  dekhao", "Ami CSE department-e achhi, ৫ minuter moddhe kothay khete pari?", "১০০ takar moddhe
  beshi protein kothay pabo?" or "Ajke khichuri kothay pawa jabe?". The brief requires that the
  assistant never makes up restaurants or prices: everything must come from the database.
- Decision by the team (2026-12-05): **both parsers**. Rule-based parsing is the default.
  Claude is used only when an API key is configured on the server, and the rules take over on
  any failure. *Superseded on 2026-12-09: rules only (Decision 3).*

## Decision

1. **The assistant only produces filters.** A question becomes budget, walking limit, start area
   or department, dish, healthy-food tags, vegetarian and a priority (= a recommendation mode).
   Results come from services that already exist:
   - a dish → a whole-word search of menu-item names (open, published places; available items);
   - health tags → the healthy-food list (items with recorded nutrition only);
   - otherwise → the recommendation engine, with the same hard filters and explanations.

   Budget and an explicit walking limit are hard filters everywhere. Walking times are
   straight-line estimates and are labelled as such.
2. **Rule parser (default, `parser.py`).** Pure and deterministic, so it is unit-tested.
   - It normalises the text: NFC, Bangla digits to ASCII, and Banglish/Bangla case endings
     (টিএসসির, nilkhete).
   - Areas, departments and dish words come from the database vocabulary (visible datasets of
     the institution only). Hand-written aliases exist only for real public reference names;
     they never carry coordinates.
   - Two-letter department codes need the word "department", because "ne" is also an everyday
     word. A bare number is never taken as a budget.
   - Out-of-range values are dropped with a note (allowed: Tk 10–5000, 1–60 min).
   - Each understood filter is shown back to the student with the words it came from.
3. **No external AI service (amended 2026-12-09).** The optional Claude parser (`llm.py`,
   `ASSISTANT_LLM_PROVIDER`, `ANTHROPIC_API_KEY`) was removed during the `sara` branch review.
   Sending students' typed questions to a third-party API is an external data transfer and an
   "LLM-powered" component that `CLAUDE.md` allows only with explicit approval, and it would
   need the unapproved `anthropic` package. The API keeps the `parser` object for a stable
   shape: `kind` is always `"rules"`, `model` and `fallback_reason` are always null.
4. **Dependency.** No `anthropic` package is added. Re-introducing any external model needs a
   new ADR, explicit approval of the data transfer and of the dependency (exact version, 7-day
   cooldown, `make audit`).
5. **Privacy and abuse.**
   - The endpoint is `POST /assistant/search`, so the question stays out of URLs and access
     logs. It is never stored, logged or sent to any other service.
   - CSRF is required, and requests are limited per IP (`ASSISTANT_QUERIES_PER_IP` per rate
     window), which also caps API spend.
   - The start point follows this order: the area or department in the question, then the start
     chosen in the UI, then the saved area. A department without a surveyed area is reported,
     never guessed.
6. **Honesty about "today".** MealMind has no live daily menu. Questions about today show open
   places with the item marked available, with a note to check at the counter.

## Consequences

- The assistant works without any AI provider; no student text leaves the server. Free-form
  phrasing the rules miss is a known limitation (extend `DISH_SYNONYMS` and the parser).
- New dish spellings are added to `DISH_SYNONYMS`. Menu words already work automatically.
- Real departments need a campus area (as in Feature 08) before "near my department" uses
  distance.
