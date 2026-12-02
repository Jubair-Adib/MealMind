# MealMind ML

Python package `mealmind_ml` (uv workspace member). Phase 1 = structure only.

| Path | Purpose |
| --- | --- |
| `src/mealmind_ml/data/` | Dataset loaders and explicit data contracts |
| `src/mealmind_ml/preprocessing/` | Cleaning/anonymisation: `data/raw` → `data/processed` |
| `src/mealmind_ml/features/` | Feature engineering (normalised `[0,1]`, higher = better) |
| `src/mealmind_ml/training/` | Deterministic training entry points → `artifacts/models/` |
| `src/mealmind_ml/evaluation/` | Held-out ranking metrics vs. the weighted baseline |
| `experiments/` | Versioned experiment configs (one folder per experiment) |
| `notebooks/` | Exploratory notebooks only; reusable logic belongs in `src/` |

Rules (from `CLAUDE.md`):

- No fabricated survey records, reviews or metrics. No placeholder models.
- The 21-response pilot survey is exploratory; never present it as university-wide.
- The recommendation baseline is the interpretable weighted score implemented in the
  API. A learned model must beat it on held-out data (split by user/time) before
  being described as better.
- Synthetic data lives only in `data/synthetic/` and must be labelled as synthetic.

```bash
make ml-test   # pytest for this package
```
