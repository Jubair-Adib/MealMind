# ADR 0021 — AI Food Assistant (natural-language search)

- Status: accepted (2026-12-05)
- Scope: "Feature 10 — AI Food Assistant", a new team request (2026-12-05). It is a new way to
  reach MVP items 1–3 and 5 (discovery, budget, nearby options, explicit preferences). It does
  not change ranking, scores or hard filters, and it is not the Phase 2 learned personalisation.
- Context: students ask questions such as "TSC er ashepashe ৮০ takar moddhe bhalo khabar
  dekhao", "Ami CSE department-e achhi, ৫ minuter moddhe kothay khete pari?", "১০০ takar moddhe
  beshi protein kothay pabo?" or "Ajke khichuri kothay pawa jabe?". The brief requires that the
  assistant never makes up restaurants or prices: everything must come from the database.
- Decision by the team (2026-12-05): **both parsers**. Rule-based parsing is the default.
  Claude is used only when an API key is configured on the server, and the rules take over on
  any failure.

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
3. **Optional Claude parser (`llm.py`).** It runs only with `ASSISTANT_LLM_PROVIDER=anthropic`,
   `ANTHROPIC_API_KEY` set and the official `anthropic` SDK installed.
   - Model `claude-opus-5-5` (configurable), structured outputs, effort `low`, timeout 10 s, no
     SDK retries. Server-side refusal fallbacks are on for models that support them.
   - The schema's enums come from the same vocabulary, and every value is validated again, so
     Claude cannot point at an area, department or dish the database does not know. It never
     produces places, prices or ratings.
   - Only the question text is sent: no account id, profile or coordinates. The system prompt
     tells Claude to treat the question as data.
   - On a missing package, timeout, API error, rate limit, refusal or invalid output, the rules
     run instead. The response says which parser ran and why it fell back.
4. **Dependency.** The `anthropic` package is **not** added. Under the dependency policy, adding
   it needs explicit approval: an exact version at least 7 days old, installed with
   `UV_LOCKED=0 uv add 'anthropic==<exact>'`, followed by `make audit`. Until then, the optional
   path reports `package_missing` and the rules answer.
5. **Privacy and abuse.**
   - The endpoint is `POST /assistant/search`, so the question stays out of URLs and access
     logs. It is never stored or logged; LLM failures log only the error type.
   - CSRF is required, and requests are limited per IP (`ASSISTANT_QUERIES_PER_IP` per rate
     window), which also caps API spend.
   - The start point follows this order: the area or department in the question, then the start
     chosen in the UI, then the saved area. A department without a surveyed area is reported,
     never guessed.
6. **Honesty about "today".** MealMind has no live daily menu. Questions about today show open
   places with the item marked available, with a note to check at the counter.

## Consequences

- The assistant works offline from any AI provider. Claude can improve free-form phrasing, but
  it is never required and cannot change results beyond the filters.
- New dish spellings are added to `DISH_SYNONYMS`. Menu words already work automatically.
- Real departments need a campus area (as in Feature 08) before "near my department" uses
  distance.
