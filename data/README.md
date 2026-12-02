# Data

| Folder | Contents | Git |
| --- | --- | --- |
| `raw/` | Original collected data (survey exports, consented interactions). May contain personal data. | **Ignored** — never commit |
| `processed/` | Sanitised, de-identified derivatives of `raw/`. | Ignored by default |
| `synthetic/` | Synthetic/demo data. Every file must state it is synthetic (filename prefix `synthetic_` and a header/README). | Tracked |

Rules:

- No real data is bundled with the repository. The pilot survey (21 respondents, 18 from CSE)
  is not included here; add it to `raw/` locally if authorised.
- Never mix synthetic records into `raw/` or `processed/`, and never present synthetic records as
  real student data, reviews or verified places.
- Do not attach real student identities to anything outside `raw/`.
