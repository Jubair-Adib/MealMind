"""Feature engineering shared by training and inference.

The same function builds features for historical rows and for "tomorrow" rows, so the
two can never drift apart. Lag features only look at strictly earlier days of the same
(canteen, meal_time, item) series: no target leakage.

Input variables (from the feature specification):
  day of week + meal time   -> ``dow``, ``is_weekend``, ``meal_time``
  previous food sales       -> ``sold_lag_1``, ``sold_lag_7``, ``sold_mean_7``, ``sold_mean_28``
  food price                -> ``price_tk``, ``price_ratio`` (vs 28-day mean price)
  student meal intentions   -> ``intentions``
  exam period / holidays    -> ``is_exam``, ``is_holiday``
  special campus events     -> ``is_event``
  previous leftover food    -> ``leftover_lag_1``, ``leftover_rate_7``
"""

from __future__ import annotations

import pandas as pd

SERIES_KEY = ["canteen", "meal_time", "item"]
CATEGORICAL = ["canteen", "meal_time", "item"]
NUMERIC = [
    "dow",
    "is_weekend",
    "price_tk",
    "price_ratio",
    "intentions",
    "is_exam",
    "is_holiday",
    "is_event",
    "sold_lag_1",
    "sold_lag_7",
    "sold_mean_7",
    "sold_mean_28",
    "leftover_lag_1",
    "leftover_rate_7",
]
FEATURES = CATEGORICAL + NUMERIC
TARGET = "sold"


def build_features(frame: pd.DataFrame) -> pd.DataFrame:
    """Return ``frame`` sorted by series/date with feature columns added.

    Rows whose target is unknown (NaN ``sold``) can be included at the end of a series;
    their lags are computed from the preceding known days.
    """
    df = frame.sort_values([*SERIES_KEY, "date"]).reset_index(drop=True).copy()
    dates = pd.to_datetime(df["date"])
    df["dow"] = dates.dt.day_of_week
    df["is_weekend"] = df["dow"].isin([4, 5]).astype(int)
    for col in ("is_exam", "is_holiday", "is_event"):
        df[col] = df[col].astype(int)

    g = df.groupby(SERIES_KEY, sort=False)
    sold_prev = g["sold"].shift(1)
    left_prev = g["leftover"].shift(1)
    prep_prev = g["prepared"].shift(1)
    df["sold_lag_1"] = sold_prev
    df["sold_lag_7"] = g["sold"].shift(7)
    df["leftover_lag_1"] = left_prev

    key = [df[k] for k in SERIES_KEY]
    df["sold_mean_7"] = sold_prev.groupby(key).transform(
        lambda s: s.rolling(7, min_periods=1).mean()
    )
    df["sold_mean_28"] = sold_prev.groupby(key).transform(
        lambda s: s.rolling(28, min_periods=1).mean()
    )
    left_sum = left_prev.groupby(key).transform(lambda s: s.rolling(7, min_periods=1).sum())
    prep_sum = prep_prev.groupby(key).transform(lambda s: s.rolling(7, min_periods=1).sum())
    df["leftover_rate_7"] = (left_sum / prep_sum.where(prep_sum > 0)).fillna(0.0)
    mean_price = g["price_tk"].transform(lambda s: s.rolling(28, min_periods=1).mean())
    df["price_ratio"] = df["price_tk"] / mean_price
    return df


def trainable(df: pd.DataFrame) -> pd.DataFrame:
    """Rows with a known target and a full week of history."""
    return df.dropna(subset=[TARGET, "sold_lag_7"]).reset_index(drop=True)
