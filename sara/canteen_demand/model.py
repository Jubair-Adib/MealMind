"""Training, evaluation and prediction for canteen demand.

Models (scikit-learn ``HistGradientBoostingRegressor``):
  * ``point`` - squared error, the headline "predicted demand";
  * ``q10`` / ``q50`` / ``q90`` - quantile loss, the "estimated range" and the inputs for
    the recommended preparation quantity.

Recommended preparation quantity uses the newsvendor rule: prepare the demand quantile at
the critical ratio ``shortage_cost / (shortage_cost + waste_cost)``. With the default
costs (a missed meal costs 1.5x a wasted one) that ratio is 0.6, slightly above the median,
so the canteen leans toward not running out but does not over-produce to the 90th
percentile. The quantile is linearly interpolated between the q10/q50/q90 predictions.

Evaluation is chronological (train on the past, test on the most recent months) and always
compared with two simple baselines. On synthetic data the metrics only show that the pipeline
works; they are not evidence of real-world accuracy.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

from .features import CATEGORICAL, FEATURES, NUMERIC, TARGET, build_features, trainable

MODEL_VERSION = "canteen-demand-0.1.0"
QUANTILES = {"q10": 0.1, "q50": 0.5, "q90": 0.9}
RANDOM_STATE = 20261205


def _pipeline(loss: str, quantile: float | None = None) -> Pipeline:
    pre = ColumnTransformer(
        [
            ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CATEGORICAL),
            ("num", "passthrough", NUMERIC),
        ]
    )
    kwargs: dict[str, object] = {
        "loss": loss,
        "max_iter": 300,
        "learning_rate": 0.05,
        "max_leaf_nodes": 31,
        "min_samples_leaf": 20,
        "random_state": RANDOM_STATE,
    }
    if quantile is not None:
        kwargs["quantile"] = quantile
    return Pipeline([("pre", pre), ("hgb", HistGradientBoostingRegressor(**kwargs))])


@dataclass
class DemandModel:
    models: dict[str, Pipeline]
    trained_through: date
    version: str = MODEL_VERSION
    synthetic_dataset: str | None = "demo"
    metrics: dict[str, dict[str, float]] = field(default_factory=dict)

    # ---------- persistence (trusted, locally produced artifacts only) ----------
    def save(self, directory: Path) -> Path:
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{self.version}.joblib"
        joblib.dump(self, path)
        meta = {
            "version": self.version,
            "trained_through": self.trained_through.isoformat(),
            "synthetic_dataset": self.synthetic_dataset,
            "metrics": self.metrics,
            "note": "Metrics on synthetic data are pipeline checks, not model validation.",
        }
        (directory / f"{self.version}.json").write_text(json.dumps(meta, indent=2) + "\n")
        return path

    @staticmethod
    def load(path: Path) -> DemandModel:
        obj = joblib.load(path)
        if not isinstance(obj, DemandModel):
            raise TypeError(f"{path} is not a DemandModel artifact")
        return obj

    # ---------- prediction ----------
    def predict_frame(self, feats: pd.DataFrame) -> pd.DataFrame:
        """Predictions for already-featurised rows. Quantiles are made monotone."""
        x = feats[FEATURES]
        out = pd.DataFrame(index=feats.index)
        out["predicted"] = np.clip(self.models["point"].predict(x), 0, None)
        qs = np.column_stack([self.models[k].predict(x) for k in QUANTILES])
        qs = np.maximum.accumulate(np.clip(qs, 0, None), axis=1)  # q10 <= q50 <= q90
        out["q10"], out["q50"], out["q90"] = qs[:, 0], qs[:, 1], qs[:, 2]
        return out


def critical_ratio(shortage_cost: float, waste_cost: float) -> float:
    if shortage_cost <= 0 or waste_cost <= 0:
        raise ValueError("costs must be positive")
    return shortage_cost / (shortage_cost + waste_cost)


def recommended_quantity(q10: float, q50: float, q90: float, ratio: float) -> int:
    """Interpolate the demand quantile at ``ratio`` from q10/q50/q90 (clamped to the band)."""
    if not 0.0 < ratio < 1.0:
        raise ValueError("ratio must be in (0, 1)")
    value = float(np.interp(ratio, [0.1, 0.5, 0.9], [q10, q50, q90]))
    return int(np.ceil(value))


def fit(features: pd.DataFrame, trained_through: date) -> DemandModel:
    data = trainable(features)
    data = data[pd.to_datetime(data["date"]) <= pd.Timestamp(trained_through)]
    x, y = data[FEATURES], data[TARGET]
    models: dict[str, Pipeline] = {"point": _pipeline("squared_error").fit(x, y)}
    for name, q in QUANTILES.items():
        models[name] = _pipeline("quantile", q).fit(x, y)
    synthetic = bool(features.get("is_synthetic", pd.Series([False])).any())
    return DemandModel(
        models=models,
        trained_through=trained_through,
        synthetic_dataset="demo" if synthetic else None,
    )


def _metrics(y: np.ndarray, pred: np.ndarray) -> dict[str, float]:
    err = pred - y
    return {
        "mae": float(np.mean(np.abs(err))),
        "rmse": float(np.sqrt(np.mean(err**2))),
        "wape": float(np.sum(np.abs(err)) / max(np.sum(y), 1e-9)),
        "bias": float(np.mean(err)),
    }


def evaluate(features: pd.DataFrame, test_days: int = 120) -> tuple[DemandModel, pd.DataFrame]:
    """Chronological hold-out: train before the last ``test_days`` days, test on them."""
    data = trainable(features)
    last = max(data["date"])
    cutoff = last - timedelta(days=test_days)
    model = fit(features, trained_through=cutoff)
    test = data[data["date"] > cutoff].copy()
    pred = model.predict_frame(test)
    test = test.join(pred)
    y = test[TARGET].to_numpy(dtype=float)

    model.metrics = {
        "model": _metrics(y, test["predicted"].to_numpy()),
        "baseline_same_day_last_week": _metrics(y, test["sold_lag_7"].to_numpy()),
        "baseline_mean_last_7_days": _metrics(y, test["sold_mean_7"].to_numpy()),
    }
    inside = (y >= np.floor(test["q10"])) & (y <= np.ceil(test["q90"]))
    model.metrics["model"]["interval_10_90_coverage"] = float(np.mean(inside))
    model.metrics["split"] = {
        "train_through_ordinal": float(cutoff.toordinal()),
        "test_rows": float(len(test)),
    }
    return model, test


def forecast(
    model: DemandModel,
    history: pd.DataFrame,
    plan: pd.DataFrame,
    shortage_cost: float = 1.5,
    waste_cost: float = 1.0,
) -> pd.DataFrame:
    """Per-item forecast for the plan rows (one target date) given full history."""
    target_dates = set(plan["date"])
    if len(target_dates) != 1:
        raise ValueError("plan must contain exactly one date")
    target = target_dates.pop()
    if max(history["date"]) >= target:
        history = history[history["date"] < target]
    feats = build_features(pd.concat([history, plan], ignore_index=True))
    rows = feats[feats["date"] == target].copy()
    rows = rows.join(model.predict_frame(rows))
    ratio = critical_ratio(shortage_cost, waste_cost)
    rows["recommended_prep"] = [
        recommended_quantity(a, b, c, ratio)
        for a, b, c in zip(rows["q10"], rows["q50"], rows["q90"], strict=True)
    ]
    cols = [
        "date",
        "canteen",
        "meal_time",
        "item",
        "price_tk",
        "intentions",
        "is_exam",
        "is_holiday",
        "is_event",
        "predicted",
        "q10",
        "q90",
        "recommended_prep",
    ]
    result: pd.DataFrame = rows[cols].reset_index(drop=True)
    return result
