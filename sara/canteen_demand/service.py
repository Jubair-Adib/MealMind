"""Glue used by the CLI and the API: data, artifact and forecast assembly."""

from __future__ import annotations

from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

import pandas as pd

from . import data
from .features import build_features, trainable
from .model import MODEL_VERSION, DemandModel, evaluate, fit, forecast

SARA_ROOT = Path(__file__).resolve().parents[1]
ARTIFACT_DIR = SARA_ROOT / "artifacts"
DATA_DIR = SARA_ROOT / "data"


@lru_cache(maxsize=1)
def _dataset() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Synthetic world (cached to ``sara/data`` as CSV): (history, tomorrow's plan)."""
    path = DATA_DIR / "synthetic_canteen_sales.csv"
    if path.exists():
        full = pd.read_csv(path, parse_dates=["date"])
        full["date"] = full["date"].dt.date
    else:
        full = data.generate()
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        full.to_csv(path, index=False)
    return data.split_target_day(full)


def history() -> pd.DataFrame:
    return _dataset()[0]


def plan() -> pd.DataFrame:
    return _dataset()[1]


def train(test_days: int = 120) -> tuple[DemandModel, Path]:
    """Evaluate on a chronological hold-out, then refit on all history and save."""
    hist = history()
    feats = build_features(hist)
    evaluated, _ = evaluate(feats, test_days=test_days)
    final = fit(feats, trained_through=max(trainable(feats)["date"]))
    final.metrics = evaluated.metrics
    return final, final.save(ARTIFACT_DIR)


@lru_cache(maxsize=1)
def model() -> DemandModel:
    path = ARTIFACT_DIR / f"{MODEL_VERSION}.joblib"
    if not path.exists():
        return train()[0]
    return DemandModel.load(path)


def tomorrow_forecast(
    canteen: str | None = None,
    shortage_cost: float = 1.5,
    waste_cost: float = 1.0,
) -> pd.DataFrame:
    hist = history()
    rows = plan()
    if canteen is not None:
        if canteen not in set(rows["canteen"]):
            raise KeyError(canteen)
        rows = rows[rows["canteen"] == canteen]
        hist = hist[hist["canteen"] == canteen]
    return forecast(model(), hist, rows, shortage_cost, waste_cost)


def backtest_totals(canteen: str | None = None, days: int = 14) -> pd.DataFrame:
    """Daily actual vs. predicted totals for the last ``days`` days (one-step-ahead).

    The served model is refitted on all history, so these are in-sample for it; the
    dashboard labels them as such. Honest out-of-sample numbers are in ``metrics``.
    """
    hist = history()
    if canteen is not None:
        hist = hist[hist["canteen"] == canteen]
    feats = build_features(hist)
    last = max(feats["date"])
    recent = feats[feats["date"] > last - timedelta(days=days)].copy()
    recent = recent.join(model().predict_frame(recent))
    out: pd.DataFrame = (
        recent.groupby("date")
        .agg(actual=("sold", "sum"), predicted=("predicted", "sum"))
        .reset_index()
    )
    return out


def canteens() -> list[str]:
    return sorted(set(history()["canteen"]))


def target_date() -> date:
    return date.fromisoformat(str(plan()["date"].iloc[0]))
