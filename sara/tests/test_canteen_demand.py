from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
import pytest
from canteen_demand import data
from canteen_demand.features import FEATURES, build_features, trainable
from canteen_demand.model import (
    critical_ratio,
    evaluate,
    fit,
    forecast,
    recommended_quantity,
)


@pytest.fixture(scope="module")
def small() -> pd.DataFrame:
    return data.generate(start=date(2026, 1, 1), end=date(2026, 6, 30), seed=1)


def test_generator_is_deterministic_and_labelled(small: pd.DataFrame) -> None:
    again = data.generate(start=date(2026, 1, 1), end=date(2026, 6, 30), seed=1)
    pd.testing.assert_frame_equal(small, again)
    assert small["is_synthetic"].all()
    assert (small["synthetic_dataset"] == "demo").all()
    assert (small["sold"] <= small["prepared"]).all()
    assert (small["leftover"] == small["prepared"] - small["sold"]).all()
    assert all("Demo" in c for c in small["canteen"].unique())


def test_lag_features_use_only_past_days(small: pd.DataFrame) -> None:
    feats = build_features(small)
    one = feats[(feats["canteen"] == feats["canteen"].iloc[0]) & (feats["item"] == "khichuri")]
    one = one.reset_index(drop=True)
    assert np.isnan(one.loc[0, "sold_lag_1"])
    assert one.loc[10, "sold_lag_1"] == one.loc[9, "sold"]
    assert one.loc[10, "sold_lag_7"] == one.loc[3, "sold"]
    assert one.loc[10, "sold_mean_7"] == pytest.approx(one.loc[3:9, "sold"].mean())
    assert one.loc[10, "leftover_lag_1"] == one.loc[9, "leftover"]


def test_changing_target_day_sales_does_not_change_its_features(small: pd.DataFrame) -> None:
    tampered = small.copy()
    last = tampered["date"].max()
    tampered.loc[tampered["date"] == last, ["sold", "leftover"]] = 999
    a = build_features(small)
    b = build_features(tampered)
    cols = [c for c in FEATURES if c not in ("canteen", "meal_time", "item")]
    pd.testing.assert_frame_equal(a.loc[a["date"] == last, cols], b.loc[b["date"] == last, cols])


def test_critical_ratio_and_recommendation() -> None:
    assert critical_ratio(1.5, 1.0) == pytest.approx(0.6)
    with pytest.raises(ValueError, match="positive"):
        critical_ratio(0, 1)
    assert recommended_quantity(10, 20, 30, 0.5) == 20
    assert recommended_quantity(10, 20, 30, 0.7) == 25
    assert recommended_quantity(10, 20, 30, 0.99) == 30  # clamped to q90
    with pytest.raises(ValueError, match="ratio"):
        recommended_quantity(10, 20, 30, 1.0)


def test_evaluate_beats_baselines_and_is_chronological(small: pd.DataFrame) -> None:
    feats = build_features(small)
    model, test = evaluate(feats, test_days=30)
    assert min(test["date"]) > model.trained_through
    m = model.metrics
    assert m["model"]["mae"] < m["baseline_same_day_last_week"]["mae"]
    assert m["model"]["mae"] < m["baseline_mean_last_7_days"]["mae"]
    assert 0.5 < m["model"]["interval_10_90_coverage"] <= 1.0
    assert (test["q10"] <= test["q50"]).all()
    assert (test["q50"] <= test["q90"]).all()


def test_forecast_for_unseen_day(small: pd.DataFrame) -> None:
    history, plan = data.split_target_day(small)
    assert plan["sold"].isna().all()
    feats = build_features(history)
    model = fit(feats, trained_through=max(trainable(feats)["date"]))
    fc = forecast(model, history, plan, shortage_cost=1.5, waste_cost=1.0)
    assert len(fc) == len(plan)
    assert (fc["predicted"] >= 0).all()
    assert (fc["recommended_prep"] >= np.floor(fc["q10"])).all()
    assert (fc["recommended_prep"] <= np.ceil(fc["q90"])).all()
    # Higher shortage cost never recommends preparing less.
    cautious = forecast(model, history, plan, shortage_cost=4.0, waste_cost=1.0)
    assert (cautious["recommended_prep"] >= fc["recommended_prep"]).all()


def test_forecast_rejects_multi_day_plan(small: pd.DataFrame) -> None:
    feats = build_features(small)
    model = fit(feats, trained_through=max(trainable(feats)["date"]))
    with pytest.raises(ValueError, match="exactly one date"):
        forecast(model, small, small.tail(20), 1.5, 1.0)
