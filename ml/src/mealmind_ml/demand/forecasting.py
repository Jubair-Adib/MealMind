"""Leakage-safe next-day demand forecasting with quantile models and a newsvendor rule.

Input frame: one row per (service_date, item_id, meal_time) with the columns in
``INPUT_COLUMNS``. Rows whose ``sold`` is NaN are the rows to forecast; every other column of
such a row must only contain information known before the service day starts (price,
pre-orders, calendar flags).

Features (all computed from strictly earlier *calendar* days of the same series, so a gap in
the records never shifts a lag onto the wrong day):

    day of week / weekend (Fri, Sat)       dow, is_weekend
    meal time, item                        meal_time, item_id (one-hot)
    previous sales                         sold_lag_1, sold_lag_7, sold_dow_mean_4,
                                           sold_mean_7, sold_mean_28
    price                                  price_bdt, price_ratio (vs 28-day mean)
    student meal intentions (pre-orders)   pre_orders (NaN = not collected)
    exam period / holiday / campus event   is_exam, is_holiday, is_event
    previous leftovers / sell-outs         leftover_lag_1, leftover_rate_7, sold_out_rate_7

Models: ``HistGradientBoostingRegressor`` (squared error for the point forecast; quantile loss
for q10/q50/q90). Missing numeric values are handled natively by the estimator, so an
uncollected pre-order count is "unknown", never zero.

Recommended preparation (newsvendor): prepare the demand quantile at the critical ratio
``shortage_cost / (shortage_cost + waste_cost)``, interpolated from q10/q50/q90 and clamped to
that band.

Limitation: the target is meals *sold*, which is capped by what was prepared. Rows marked
``sold_out`` are lower bounds of true demand; ``sold_out_rate_7`` lets the model see recent
sell-outs, but unmet demand is not observed.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date
from typing import Literal

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

CODE_VERSION = "1.0.0"
MODEL_FAMILY = "canteen-demand-hgb"
RANDOM_STATE = 20261205

INPUT_COLUMNS = (
    "service_date",
    "item_id",
    "meal_time",
    "price_bdt",
    "pre_orders",
    "prepared",
    "sold",
    "leftover",
    "sold_out",
    "is_exam",
    "is_holiday",
    "is_event",
)
SERIES = ["item_id", "meal_time"]
CATEGORICAL = ["item_id", "meal_time"]
NUMERIC = [
    "dow",
    "is_weekend",
    "price_bdt",
    "price_ratio",
    "pre_orders",
    "is_exam",
    "is_holiday",
    "is_event",
    "sold_lag_1",
    "sold_lag_7",
    "sold_dow_mean_4",
    "sold_mean_7",
    "sold_mean_28",
    "leftover_lag_1",
    "leftover_rate_7",
    "sold_out_rate_7",
]
FEATURES = CATEGORICAL + NUMERIC
TARGET = "sold"
QUANTILES = {"q10": 0.1, "q50": 0.5, "q90": 0.9}
WEEKEND_DAYS = (4, 5)  # Friday, Saturday (Bangladesh)

# Method selection: a learned model needs enough history to train AND to be checked on a
# held-out period; with less, a transparent same-weekday average is served instead.
ML_MIN_DAYS = 56
ML_MIN_ROWS = 300
BASELINE_MIN_DAYS = 7

Method = Literal["model", "baseline", "insufficient_history"]


# ---- Features ------------------------------------------------------------------------------


def _validate(frame: pd.DataFrame) -> None:
    missing = [c for c in INPUT_COLUMNS if c not in frame.columns]
    if missing:
        raise ValueError(f"missing input columns: {missing}")
    if frame.duplicated(["service_date", *SERIES]).any():
        raise ValueError("duplicate (service_date, item_id, meal_time) rows")


def _date_lag(df: pd.DataFrame, column: str, days: int) -> pd.Series:
    """Value of ``column`` exactly ``days`` calendar days earlier in the same series."""
    shifted = df[[*SERIES, "service_date", column]].copy()
    shifted["service_date"] = shifted["service_date"] + pd.Timedelta(days=days)
    merged = df[[*SERIES, "service_date"]].merge(
        shifted, on=[*SERIES, "service_date"], how="left", validate="one_to_one"
    )
    return pd.Series(merged[column].to_numpy(dtype=float), index=df.index)


def _past_window(df: pd.DataFrame, column: str, window: str, how: str) -> pd.Series:
    """Rolling ``how`` over the preceding ``window`` of calendar days (current day excluded)."""
    rolled = (
        df.set_index("service_date")
        .groupby(SERIES, sort=False)[column]
        .rolling(window, closed="left", min_periods=1)
    )
    result = rolled.mean() if how == "mean" else rolled.sum()
    values = result.reset_index().rename(columns={column: "_value"})
    merged = df[[*SERIES, "service_date"]].merge(
        values, on=[*SERIES, "service_date"], how="left", validate="one_to_one"
    )
    return pd.Series(merged["_value"].to_numpy(dtype=float), index=df.index)


def build_features(frame: pd.DataFrame) -> pd.DataFrame:
    """Return a copy sorted by series and date, with every feature column added."""
    _validate(frame)
    df = frame.copy()
    df["service_date"] = pd.to_datetime(df["service_date"])
    df["item_id"] = df["item_id"].astype(str)
    df["meal_time"] = df["meal_time"].astype(str)
    df = df.sort_values([*SERIES, "service_date"]).reset_index(drop=True)
    for col in ("price_bdt", "pre_orders", "prepared", "sold", "leftover"):
        df[col] = pd.to_numeric(df[col], errors="coerce").astype(float)
    for col in ("is_exam", "is_holiday", "is_event", "sold_out"):
        df[col] = df[col].fillna(False).astype(bool).astype(float)

    df["dow"] = df["service_date"].dt.day_of_week
    df["is_weekend"] = df["dow"].isin(WEEKEND_DAYS).astype(float)

    lags = {k: _date_lag(df, "sold", k) for k in (1, 7, 14, 21, 28)}
    df["sold_lag_1"] = lags[1]
    df["sold_lag_7"] = lags[7]
    same_dow = pd.concat([lags[k] for k in (7, 14, 21, 28)], axis=1)
    df["sold_dow_mean_4"] = same_dow.mean(axis=1, skipna=True)
    df["sold_mean_7"] = _past_window(df, "sold", "7D", "mean")
    df["sold_mean_28"] = _past_window(df, "sold", "28D", "mean")

    df["leftover_lag_1"] = _date_lag(df, "leftover", 1)
    left_7 = _past_window(df, "leftover", "7D", "sum")
    prep_7 = _past_window(df, "prepared", "7D", "sum")
    df["leftover_rate_7"] = left_7 / prep_7.where(prep_7 > 0)
    # Sell-outs only count on days that were actually recorded (sold known).
    df["_sold_out_known"] = df["sold_out"].where(df["sold"].notna())
    df["sold_out_rate_7"] = _past_window(df, "_sold_out_known", "7D", "mean")

    mean_price = _past_window(df, "price_bdt", "28D", "mean")
    df["price_ratio"] = df["price_bdt"] / mean_price.where(mean_price > 0)
    return df.drop(columns=["_sold_out_known"])


def trainable(features: pd.DataFrame) -> pd.DataFrame:
    """Rows with a known target and at least one week of the series' history."""
    known = features[features[TARGET].notna() & features["sold_mean_7"].notna()]
    return known.reset_index(drop=True)


# ---- Models --------------------------------------------------------------------------------


def _pipeline(loss: str, quantile: float | None = None) -> Pipeline:
    pre = ColumnTransformer(
        [
            ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CATEGORICAL),
            ("num", "passthrough", NUMERIC),
        ]
    )
    params: dict[str, object] = {
        "loss": loss,
        "max_iter": 200,
        "learning_rate": 0.06,
        "max_leaf_nodes": 31,
        "min_samples_leaf": 20,
        "l2_regularization": 0.1,
        "early_stopping": False,
        "random_state": RANDOM_STATE,
    }
    if quantile is not None:
        params["quantile"] = quantile
    return Pipeline([("pre", pre), ("hgb", HistGradientBoostingRegressor(**params))])


@dataclass
class DemandModel:
    """Point and quantile models fitted on rows up to ``trained_through``."""

    models: dict[str, Pipeline]
    trained_through: date
    training_rows: int

    def predict(self, features: pd.DataFrame) -> pd.DataFrame:
        """predicted, q10, q50, q90 (non-negative; quantiles made monotone)."""
        x = features[FEATURES]
        out = pd.DataFrame(index=features.index)
        out["predicted"] = np.clip(self.models["point"].predict(x), 0, None)
        qs = np.column_stack([self.models[k].predict(x) for k in QUANTILES])
        qs = np.maximum.accumulate(np.clip(qs, 0, None), axis=1)
        out["q10"], out["q50"], out["q90"] = qs[:, 0], qs[:, 1], qs[:, 2]
        return out


def fit(train: pd.DataFrame) -> DemandModel:
    """Fit on already-featurised, trainable rows (deterministic)."""
    if train.empty:
        raise ValueError("no training rows")
    x, y = train[FEATURES], train[TARGET].to_numpy(dtype=float)
    models = {"point": _pipeline("squared_error").fit(x, y)}
    for name, q in QUANTILES.items():
        models[name] = _pipeline("quantile", q).fit(x, y)
    last = pd.Timestamp(train["service_date"].max()).date()
    return DemandModel(models=models, trained_through=last, training_rows=len(train))


# ---- Preparation rule ----------------------------------------------------------------------


def critical_ratio(shortage_cost: float, waste_cost: float) -> float:
    if not (shortage_cost > 0 and waste_cost > 0):
        raise ValueError("costs must be positive")
    return shortage_cost / (shortage_cost + waste_cost)


def recommended_quantity(q10: float, q50: float, q90: float, ratio: float) -> int:
    """Demand quantile at ``ratio`` (linear between q10/q50/q90, clamped to the band)."""
    if not 0.0 < ratio < 1.0:
        raise ValueError("ratio must be in (0, 1)")
    value = float(np.interp(ratio, [0.1, 0.5, 0.9], [q10, q50, q90]))
    return math.ceil(value - 1e-9)


# ---- Evaluation ----------------------------------------------------------------------------


def _metrics(actual: np.ndarray, predicted: np.ndarray) -> dict[str, float]:
    mask = ~np.isnan(predicted)
    a, p = actual[mask], predicted[mask]
    if a.size == 0:
        return {"mae": math.nan, "rmse": math.nan, "wape": math.nan, "bias": math.nan, "rows": 0}
    err = p - a
    return {
        "mae": float(np.mean(np.abs(err))),
        "rmse": float(np.sqrt(np.mean(err**2))),
        "wape": float(np.sum(np.abs(err)) / max(float(np.sum(a)), 1e-9)),
        "bias": float(np.mean(err)),
        "rows": int(a.size),
    }


@dataclass
class Evaluation:
    """Chronological hold-out: train on days <= ``train_through``, test on the rest."""

    train_through: date
    test_days: int
    metrics: dict[str, dict[str, float]]
    daily: pd.DataFrame  # service_date, actual, predicted, baseline (test period totals)


def baseline_prediction(features: pd.DataFrame) -> pd.Series:
    """Same-weekday mean of the last four weeks, else the mean of the last seven days."""
    return features["sold_dow_mean_4"].fillna(features["sold_mean_7"])


def evaluate(features: pd.DataFrame, test_days: int) -> Evaluation:
    data = trainable(features)
    last = data["service_date"].max()
    cutoff = last - pd.Timedelta(days=test_days)
    train = data[data["service_date"] <= cutoff]
    test = data[data["service_date"] > cutoff].copy()
    if train.empty or test.empty:
        raise ValueError("not enough history for a hold-out evaluation")
    model = fit(train)
    pred = model.predict(test)
    test = test.join(pred)
    test["baseline"] = baseline_prediction(test)
    actual = test[TARGET].to_numpy(dtype=float)
    model_metrics = _metrics(actual, test["predicted"].to_numpy(dtype=float))
    inside = (actual >= np.floor(test["q10"].to_numpy())) & (
        actual <= np.ceil(test["q90"].to_numpy())
    )
    model_metrics["range_coverage"] = float(np.mean(inside))
    metrics = {
        "model": model_metrics,
        "baseline_same_weekday": _metrics(actual, test["baseline"].to_numpy(dtype=float)),
        "baseline_last_7_days": _metrics(actual, test["sold_mean_7"].to_numpy(dtype=float)),
    }
    daily = (
        test.groupby("service_date")
        .agg(actual=(TARGET, "sum"), predicted=("predicted", "sum"), baseline=("baseline", "sum"))
        .reset_index()
    )
    return Evaluation(
        train_through=pd.Timestamp(cutoff).date(),
        test_days=test_days,
        metrics=metrics,
        daily=daily,
    )


def hold_out_days(history_days: int) -> int:
    """About a fifth of the history, between two weeks and three months."""
    return max(14, min(90, history_days // 5))


# ---- Forecast ------------------------------------------------------------------------------


@dataclass
class Forecast:
    method: Method
    target_date: date
    history_days: int
    training_rows: int
    trained_through: date | None
    critical_ratio: float
    # One row per target series: item_id, meal_time, predicted, q10, q90, recommended
    # (NaN predicted = no usable history for that series).
    items: pd.DataFrame
    evaluation: Evaluation | None = None
    model: DemandModel | None = None  # returned so callers can cache it
    notes: list[str] = field(default_factory=list)


def forecast(
    history: pd.DataFrame,
    target: pd.DataFrame,
    *,
    shortage_cost: float = 1.5,
    waste_cost: float = 1.0,
    model: DemandModel | None = None,
    evaluation: Evaluation | None = None,
) -> Forecast:
    """Forecast every ``target`` row (one service date) from strictly earlier ``history``.

    ``model``/``evaluation`` may be passed from a cache; they must have been produced from the
    same ``history`` (the caller keys its cache by a fingerprint of that data).
    """
    dates = pd.to_datetime(target["service_date"]).dt.date.unique()
    if len(dates) != 1:
        raise ValueError("target must contain exactly one service date")
    target_date: date = dates[0]
    history = history[pd.to_datetime(history["service_date"]).dt.date < target_date]
    history = history[history["sold"].notna()]
    ratio = critical_ratio(shortage_cost, waste_cost)
    history_days = int(pd.to_datetime(history["service_date"]).dt.date.nunique())

    rows = target.copy()
    rows["sold"] = np.nan
    for col in ("prepared", "leftover"):
        rows[col] = np.nan
    rows["sold_out"] = False
    feats = build_features(pd.concat([history, rows], ignore_index=True))
    tgt = feats[feats["service_date"].dt.date == target_date].copy()
    out = tgt[SERIES].copy()

    method: Method
    notes: list[str] = []
    trained_through: date | None = None
    training_rows = 0
    train_rows = trainable(feats[feats["service_date"].dt.date < target_date])
    if history_days >= ML_MIN_DAYS and len(train_rows) >= ML_MIN_ROWS:
        method = "model"
        if evaluation is None:
            evaluation = evaluate(feats, hold_out_days(history_days))
        if model is None:
            model = fit(train_rows)
        pred = model.predict(tgt)
        trained_through, training_rows = model.trained_through, model.training_rows
        out["predicted"] = pred["predicted"].to_numpy()
        out["q10"] = pred["q10"].to_numpy()
        out["q90"] = pred["q90"].to_numpy()
        out["recommended"] = [
            recommended_quantity(a, b, c, ratio)
            for a, b, c in zip(pred["q10"], pred["q50"], pred["q90"], strict=True)
        ]
        # A series with no history at all has nothing to learn from: do not guess.
        unseen = tgt["sold_mean_28"].isna().to_numpy()
        out.loc[unseen, ["predicted", "q10", "q90", "recommended"]] = np.nan
    elif history_days >= BASELINE_MIN_DAYS:
        method = "baseline"
        evaluation, model = None, None
        base = baseline_prediction(tgt).to_numpy(dtype=float)
        out["predicted"] = base
        out["q10"] = np.nan
        out["q90"] = np.nan
        out["recommended"] = [math.nan if math.isnan(v) else math.ceil(v) for v in base]
        notes.append(
            f"Only {history_days} days of sales are recorded; a same-weekday average is shown. "
            f"The learned model and its uncertainty range need {ML_MIN_DAYS} days."
        )
    else:
        method = "insufficient_history"
        evaluation, model = None, None
        for col in ("predicted", "q10", "q90", "recommended"):
            out[col] = np.nan
        notes.append(
            f"Record at least {BASELINE_MIN_DAYS} days of sales to get a forecast "
            f"({history_days} so far)."
        )

    return Forecast(
        method=method,
        target_date=target_date,
        history_days=history_days,
        training_rows=training_rows,
        trained_through=trained_through,
        critical_ratio=ratio,
        items=out.reset_index(drop=True),
        evaluation=evaluation,
        model=model,
        notes=notes,
    )
