# Data

| Folder | Contents | Git |
| --- | --- | --- |
| `raw/` | Original collected data (survey exports, consented interactions). May contain personal data. | **Ignored** — never commit |
| `processed/` | Sanitised, de-identified derivatives of `raw/`. | Ignored by default |
| `synthetic/` | Synthetic/demo data. Every file must state it is synthetic (filename prefix `synthetic_` and a header/README). | Tracked |

Rules:

- No real data is bundled with the repository. The student survey export (51 respondents, with
  names) belongs in the git-ignored `raw/survey/`; `make survey-build` writes anonymised rows to
  the git-ignored `processed/survey/` and the committed aggregate summary (`docs/SURVEY.md`).
- `survey/` (committed): the 51 survey responses without the name column (team decision,
  2026-12-08); see `docs/SURVEY.md` §2.
- `osm/` (committed): reviewed real food places drafted from OpenStreetMap (ODbL), ready to
  import with `make data-import`; see `osm/README.md`.
- `make osm-food-places` saves the OpenStreetMap response in `raw/osm/` and a draft
  `food_places.csv` for human review in `processed/osm/` (ODbL data; kept out of git).
- Never mix synthetic records into `raw/` or `processed/`, and never present synthetic records as
  real student data, reviews or verified places.
- Do not attach real student identities to anything outside `raw/`.
