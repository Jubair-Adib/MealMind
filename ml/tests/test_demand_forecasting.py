from __future__ import annotations

import math
from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from mealmind_ml.demand import forecasting as f

START = date(2026, 1, 1)


def synthetic_history(days: int, seed: int = 3, items: int = 3) -> pd.DataFrame:
    """Small deterministic world: weekday pattern, exam boost, pre-orders ~ 45 % of demand."""
    rng = np.random.default_rng(seed)
    rows = []
    for d in range(days):
        day = START + timedelta(days=d)
        exam = 40 <= d < 55
        for i in range(items):
            mu = (30 + 15 * i) * (0.55 if day.weekday() in (4, 5) else 1.0) * (1.2 if exam else 1)
            demand = int(rng.poisson(mu))
            prepared = int(mu * 1.25)
            sold = min(demand, prepared)
            rows.append(
                {
                    "service_date": day,
                    "item_id": f"item-{i}",
                    "meal_time": "lunch",
                    "price_bdt": 50 + 10 * i,
                    "pre_orders": float(rng.binomial(demand, 0.45)),
                    "prepared": prepared,
                    "sold": sold,
                    "leftover": prepared - sold,
                    "sold_out": demand > prepared,
                    "is_exam": exam,
                    "is_holiday": False,
                    "is_event": False,
                }
            )
    return pd.DataFrame(rows)


def target_rows(history: pd.DataFrame, day: date) -> pd.DataFrame:
    last = history[history["service_date"] == history["service_date"].max()].copy()
    last["service_date"] = day
    for col in ("prepared", "sold", "leftover"):
        last[col] = np.nan
    last["pre_orders"] = 20.0
    out: pd.DataFrame = last.reset_index(drop=True)
    return out


def test_lags_are_date_exact_across_gaps() -> None:
    hist = synthetic_history(30, items=1)
    hist = hist[hist["service_date"] != START + timedelta(days=19)]  # day 19 not recorded
    feats = f.build_features(hist)
    by_day = {
        pd.Timestamp(d).date(): (float(l1), float(l7), float(m7), float(s))
        for d, l1, l7, m7, s in zip(
            feats["service_date"],
            feats["sold_lag_1"],
            feats["sold_lag_7"],
            feats["sold_mean_7"],
            feats["sold"],
            strict=True,
        )
    }
    day20, day27 = START + timedelta(days=20), START + timedelta(days=27)
    assert math.isnan(by_day[day20][0])  # day 19 missing: not day 18's value
    assert by_day[day27][1] == by_day[day20][3]
    window = [by_day[day27 - timedelta(days=k)][3] for k in range(1, 8)]
    assert by_day[day27][2] == pytest.approx(sum(window) / len(window))


def test_target_day_values_never_reach_its_features() -> None:
    hist = synthetic_history(40)
    last = hist["service_date"].max()
    tampered = hist.copy()
    tampered.loc[tampered["service_date"] == last, ["sold", "leftover"]] = 999
    tampered.loc[tampered["service_date"] == last, "sold_out"] = True
    a = f.build_features(hist)
    b = f.build_features(tampered)
    cols = list(f.NUMERIC)
    rows_a = a[a["service_date"] == pd.Timestamp(last)][cols].reset_index(drop=True)
    rows_b = b[b["service_date"] == pd.Timestamp(last)][cols].reset_index(drop=True)
    pd.testing.assert_frame_equal(rows_a, rows_b)


def test_duplicate_rows_are_rejected() -> None:
    hist = synthetic_history(10, items=1)
    with pytest.raises(ValueError, match="duplicate"):
        f.build_features(pd.concat([hist, hist.tail(1)]))


def test_preparation_rule() -> None:
    assert f.critical_ratio(1.5, 1.0) == pytest.approx(0.6)
    with pytest.raises(ValueError, match="positive"):
        f.critical_ratio(0.0, 1.0)
    assert f.recommended_quantity(10, 20, 30, 0.5) == 20
    assert f.recommended_quantity(10, 20, 30, 0.7) == 25
    assert f.recommended_quantity(10, 20, 30, 0.95) == 30  # clamped to q90
    with pytest.raises(ValueError, match="ratio"):
        f.recommended_quantity(10, 20, 30, 1.0)


def test_method_selection_by_history_length() -> None:
    few = synthetic_history(3)
    fc = f.forecast(few, target_rows(few, START + timedelta(days=3)))
    assert fc.method == "insufficient_history"
    assert fc.items["predicted"].isna().all()

    short = synthetic_history(20)
    fc = f.forecast(short, target_rows(short, START + timedelta(days=20)))
    assert fc.method == "baseline"
    assert fc.items["q10"].isna().all() and fc.items["predicted"].notna().all()
    assert fc.evaluation is None and fc.notes


def test_model_forecast_beats_baselines_on_holdout_and_is_deterministic() -> None:
    hist = synthetic_history(150)
    day = START + timedelta(days=150)
    fc = f.forecast(hist, target_rows(hist, day), shortage_cost=1.5, waste_cost=1.0)
    assert fc.method == "model" and fc.evaluation is not None
    assert fc.trained_through == day - timedelta(days=1)
    m = fc.evaluation.metrics
    assert m["model"]["mae"] < m["baseline_last_7_days"]["mae"]
    assert 0.5 <= m["model"]["range_coverage"] <= 1.0
    items = fc.items
    assert (items["q10"] <= items["q90"]).all()
    assert (items["recommended"] >= np.floor(items["q10"])).all()
    assert (items["recommended"] <= np.ceil(items["q90"])).all()
    again = f.forecast(hist, target_rows(hist, day), shortage_cost=1.5, waste_cost=1.0)
    pd.testing.assert_frame_equal(fc.items, again.items)
    cautious = f.forecast(hist, target_rows(hist, day), shortage_cost=4.0, waste_cost=1.0)
    assert (cautious.items["recommended"] >= fc.items["recommended"]).all()


def test_history_on_or_after_target_is_ignored() -> None:
    hist = synthetic_history(80, items=6)
    day = START + timedelta(days=70)
    fc = f.forecast(hist, target_rows(hist[hist["service_date"] < day], day))
    assert fc.trained_through is not None and fc.trained_through < day
    assert fc.history_days == 70


def test_new_series_without_history_is_not_guessed() -> None:
    hist = synthetic_history(80)
    day = START + timedelta(days=80)
    tgt = target_rows(hist, day)
    new = tgt.iloc[[0]].copy()
    new["item_id"] = "brand-new-item"
    fc = f.forecast(hist, pd.concat([tgt, new], ignore_index=True))
    row = fc.items[fc.items["item_id"] == "brand-new-item"].iloc[0]
    assert math.isnan(row["predicted"]) and math.isnan(row["recommended"])
