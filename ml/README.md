# MealMind ML (`mealmind_ml`)

Generic, domain-free learning-to-rank tooling (uv workspace member). The synthetic world, the
recommendation features and the serving code live in the API
(`services/api/src/mealmind_api/modules/recommendations/ml/`). See
[`docs/ML_ARCHITECTURE.md`](../docs/ML_ARCHITECTURE.md) and
[`docs/ML_EVALUATION.md`](../docs/ML_EVALUATION.md).

| Path | Purpose |
| --- | --- |
| `src/mealmind_ml/evaluation/metrics.py` | NDCG/Precision/Recall/MRR, Kendall τ (ranking agreement), bootstrap and paired-bootstrap CIs |
| `src/mealmind_ml/evaluation/propensity.py` | Position-bias (examination) propensity from exploration slots |
| `src/mealmind_ml/training/rankers.py` | Pointwise RF/GB/HGB and monotone pairwise logistic rankers; candidate grids |
| `src/mealmind_ml/training/splits.py` | Deterministic user-grouped splits, disjointness guard |
| `src/mealmind_ml/features/contributions.py` | Occlusion effects (explanations), group permutation importance |
| `src/mealmind_ml/registry.py` | Versioned artifacts; SHA-256 verified before `joblib.load` |
| `src/mealmind_ml/paths.py`, `reproducibility.py` | Repo-local paths, seeded RNG |

Rules (from `CLAUDE.md`):

- **Labelling.** Metrics computed on synthetic data are pipeline checks and must be labelled
  synthetic.
- **No fabrication.** No fabricated survey records, reviews or metrics.
- **Comparison with the baseline.** A learned model is "better" only where held-out, user-grouped
  comparisons with the weighted baseline support it, with confidence intervals.
- **Data separation.** Synthetic data stays separate from real data.

```bash
make test-ml   # pytest for this package
make ml-train  # train + evaluate on synthetic data (via the API package)
```
