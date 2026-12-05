# Sara: Canteen Demand Prediction (ML)

This is a self-contained module for **Feature 01: Canteen Demand Prediction**. It helps a canteen manager see how much of each item to prepare tomorrow. The goal is to avoid running out and to reduce food waste.

> **Scope status:** this is a **new requirement**. It is not part of the feasibility report's MVP list or Phase 2 list. Because of that, it lives in its own folder (`sara/`) and does not touch the main app (`services/api`, `apps/web`) or the database. Merging it into the main product needs a scope decision first.
>
> **Data status:** all data is **synthetic**: fictional canteens ("Shapla Demo Canteen", "Bokul Demo Canteen") and a generated academic calendar. Every row has `is_synthetic=True`, `synthetic_dataset="demo"`. The metrics show that the pipeline works. They are **not** evidence of real-world accuracy.

## What it does

| Input variable (spec) | Feature(s) |
| --- | --- |
| Day of the week & meal time | `dow`, `is_weekend` (Fri/Sat), `meal_time` |
| Previous food sales | `sold_lag_1`, `sold_lag_7`, `sold_mean_7`, `sold_mean_28` |
| Food price | `price_tk` (whole taka), `price_ratio` vs 28-day mean |
| Student meal intentions | `intentions` (pre-orders known the day before) |
| Exam period & university holidays | `is_exam`, `is_holiday` |
| Special campus events | `is_event` |
| Previous leftover food | `leftover_lag_1`, `leftover_rate_7` |

The module produces the following for each canteen × meal time × item:

* **Predicted demand**: gradient-boosted regressor (`HistGradientBoostingRegressor`, squared error).
* **Estimated range**: 10th–90th percentile from quantile-loss models.
* **Recommended preparation quantity**: the newsvendor rule. It prepares the demand quantile at `shortage_cost / (shortage_cost + waste_cost)`. The default costs are 1.5 vs 1.0, which gives the 60th percentile. The manager can change both costs on the dashboard.

**Leakage control:** lag features only use strictly earlier days, and tests check this. "Tomorrow" rows have their sales, preparation and leftover values blanked out before features are built.

**Evaluation:** the last 120 days are held out in date order. The model is compared with two baselines: *same day last week* and *mean of the last 7 days*. Reported metrics are MAE, RMSE, WAPE, bias and coverage of the 10–90% range.

Current run (synthetic data, 1,680 hold-out rows):

| | MAE | WAPE | 10–90% coverage |
| --- | --- | --- | --- |
| Model | 3.09 | 8.2% | 84% |
| Baseline: same day last week | 7.68 | 20.4% | n/a |
| Baseline: 7-day mean | 8.22 | 21.8% | n/a |

## Run it

Use the repository's `.venv`. No new dependencies are needed: it uses the already-locked scikit-learn, pandas, NumPy, joblib and FastAPI.

```bash
cd sara
../.venv/bin/python -m canteen_demand generate   # synthetic CSV -> sara/data/
../.venv/bin/python -m canteen_demand train      # hold-out metrics + artifact -> sara/artifacts/
../.venv/bin/python -m canteen_demand predict    # tomorrow's per-item plan
../.venv/bin/python -m canteen_demand predict --canteen "Shapla Demo Canteen" --shortage-cost 2

# Dashboard + JSON API at http://127.0.0.1:8100/
../.venv/bin/python -m uvicorn canteen_demand.api:app --host 127.0.0.1 --port 8100
```

API:

* `GET /api/canteen-demand/canteens`
* `GET /api/canteen-demand/forecast?canteen=&shortage_cost=1.5&waste_cost=1.0`

`sara/data/` and `sara/artifacts/` are generated and git-ignored. After changing the generator, delete both folders so they are rebuilt.

## Tests and checks

```bash
cd ..   # repository root
.venv/bin/python -m pytest sara -q -p no:cacheprovider
.venv/bin/ruff check sara && MYPYPATH=sara .venv/bin/mypy sara/canteen_demand
```

## Files

```text
sara/
  canteen_demand/
    data.py        synthetic generator (deterministic seed) + history/tomorrow split
    features.py    leak-free feature engineering shared by training and inference
    model.py       quantile models, newsvendor recommendation, hold-out evaluation
    service.py     data/artifact loading and forecast assembly
    api.py         FastAPI endpoints + dashboard route
    static/dashboard.html   manager dashboard (synthetic-data banner, chart, per-item plan)
    __main__.py    CLI
  tests/           pytest: generator, leakage, recommendation rule, evaluation, API
```

## Known limitations

* **Censored target:** the model learns *meals sold*, which are capped by what was prepared. On days when an item sold out, true demand was higher than recorded. Real data should log sell-out times or unmet requests.
* **Summed totals:** the dashboard's total range is the sum of per-item ranges. That is a conservative band, not a true joint interval.
* The "last 14 days" chart is in-sample for the served model, which was refitted on all history, and is labelled as such. Out-of-sample numbers are the hold-out metrics.
* Real use needs real sales logs from a consenting canteen, a real academic calendar, and evaluation on that data. Until then, results only demonstrate the method.
