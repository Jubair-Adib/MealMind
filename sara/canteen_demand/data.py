"""Deterministic synthetic canteen-sales generator.

Everything produced here is SYNTHETIC. Canteen names are fictional, the academic calendar
(exam windows, holidays, events) is generated, and no row describes a real canteen or real
students. Every frame carries ``is_synthetic=True`` and ``synthetic_dataset="demo"`` so it
can never be mistaken for collected data (see docs/SYNTHETIC_DATA.md).

Simulated world, per canteen x day x meal time x menu item:

* base demand by item, scaled by day of week (Fri/Sat are the Bangladeshi weekend);
* price elasticity: demand ~ (price / reference_price) ** -0.6;
* exam periods +12 %, holidays x0.35, special campus events +25 %;
* student meal intentions (pre-orders): ~45 % of true demand plus a few no-shows, known the
  day before;
* the canteen prepares its 7-day average sales plus 25 %, so sales are censored at the
  prepared quantity (e.g. on event days) and the remainder is recorded as leftover.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import numpy as np
import pandas as pd

SYNTHETIC_DATASET = "demo"
MEAL_TIMES = ("breakfast", "lunch", "dinner")


@dataclass(frozen=True)
class MenuItem:
    name: str
    meal_time: str
    price_tk: int  # whole taka
    base_demand: float


MENU: tuple[MenuItem, ...] = (
    MenuItem("khichuri", "breakfast", 35, 45.0),
    MenuItem("paratha-dal", "breakfast", 25, 60.0),
    MenuItem("chicken-rice", "lunch", 70, 70.0),
    MenuItem("fish-rice", "lunch", 65, 50.0),
    MenuItem("vorta-bhaat", "lunch", 40, 55.0),
    MenuItem("egg-curry-rice", "dinner", 45, 60.0),
    MenuItem("chicken-rice", "dinner", 70, 40.0),
)

# Fictional canteens with a size multiplier.
CANTEENS: dict[str, float] = {"Shapla Demo Canteen": 1.0, "Bokul Demo Canteen": 0.7}

# Monday=0 ... Sunday=6. Friday/Saturday are the weekend in Bangladesh.
DOW_FACTOR = (1.05, 1.05, 1.0, 1.0, 0.55, 0.7, 1.1)
ELASTICITY = -0.6


def synthetic_calendar(start: date, end: date, seed: int = 7) -> pd.DataFrame:
    """Generated academic calendar: exam windows, holiday breaks and one-day events."""
    rng = np.random.default_rng(seed)
    days = pd.date_range(start, end, freq="D")
    cal = pd.DataFrame({"date": days.date})
    cal["is_exam"] = False
    cal["is_holiday"] = False
    cal["is_event"] = False
    n = len(cal)
    # Exam windows: ~3 weeks roughly every 6 months; holidays: ~10 days every ~4 months.
    for anchor in range(60, n, 180):
        s = anchor + int(rng.integers(0, 20))
        cal.loc[s : s + 20, "is_exam"] = True
    for anchor in range(100, n, 120):
        s = anchor + int(rng.integers(0, 15))
        cal.loc[s : s + 9, "is_holiday"] = True
        cal.loc[s : s + 9, "is_exam"] = False
    events = rng.choice(n, size=max(1, n // 30), replace=False)
    cal.loc[events, "is_event"] = True
    cal.loc[cal["is_holiday"], "is_event"] = False
    return cal


def generate(
    start: date = date(2025, 1, 1),
    end: date = date(2026, 11, 30),
    seed: int = 42,
) -> pd.DataFrame:
    """Return one row per (date, canteen, meal_time, item) with sales and context."""
    rng = np.random.default_rng(seed)
    cal = synthetic_calendar(start, end, seed=seed + 1)
    rows: list[dict[str, object]] = []
    # Occasional permanent price changes so the model sees price variation.
    price_now = {(c, m.meal_time, m.name): m.price_tk for c in CANTEENS for m in MENU}
    history: dict[tuple[str, str, str], list[int]] = {k: [] for k in price_now}

    for rec in cal.itertuples(index=False):
        d = date.fromisoformat(str(rec.date))
        for canteen, size in CANTEENS.items():
            for item in MENU:
                key = (canteen, item.meal_time, item.name)
                if rng.random() < 0.004:
                    # Occasional +/- Tk 5 change, kept within 30 % of the list price.
                    step = int(rng.choice([-5, 5]))
                    low, high = int(item.price_tk * 0.7), int(item.price_tk * 1.3)
                    price_now[key] = min(max(price_now[key] + step, low), high)
                price = price_now[key]

                mu = item.base_demand * size * DOW_FACTOR[d.weekday()]
                mu *= (price / item.price_tk) ** ELASTICITY
                if rec.is_exam:
                    mu *= 1.12
                if rec.is_holiday:
                    mu *= 0.35
                if rec.is_event:
                    mu *= 1.25
                mu *= 1.0 + 0.05 * np.sin(2 * np.pi * d.timetuple().tm_yday / 365.0)
                demand = int(rng.poisson(max(mu, 0.5)))
                # Pre-orders: some students register, a few registrations are no-shows.
                intentions = int(rng.binomial(demand, 0.45) + rng.poisson(2))

                # Canteen's own rule: recent average plus a 25 % buffer. Sales are capped
                # at the prepared amount (unmet demand is not observed).
                past = history[key]
                recent = past[-7:]
                base = float(np.mean(recent)) if recent else mu
                prepared = max(round(base * 1.25 + rng.normal(0, 2)), 5)
                sold = min(demand, prepared)
                past.append(sold)

                rows.append(
                    {
                        "date": d,
                        "canteen": canteen,
                        "meal_time": item.meal_time,
                        "item": item.name,
                        "price_tk": price,
                        "is_exam": bool(rec.is_exam),
                        "is_holiday": bool(rec.is_holiday),
                        "is_event": bool(rec.is_event),
                        "intentions": intentions,
                        "prepared": prepared,
                        "sold": sold,
                        "leftover": prepared - sold,
                    }
                )
    df = pd.DataFrame(rows)
    df["is_synthetic"] = True
    df["synthetic_dataset"] = SYNTHETIC_DATASET
    return df


def split_target_day(full: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split a generated frame into history and a "tomorrow" plan (its last day).

    The plan keeps only what is known before the day starts (menu, price, pre-orders,
    calendar flags); prepared/sold/leftover are blanked so they cannot leak.
    """
    target = max(full["date"])
    history = full[full["date"] < target].reset_index(drop=True)
    plan = full[full["date"] == target].copy()
    for col in ("prepared", "sold", "leftover"):
        plan[col] = np.nan
    return history, plan.reset_index(drop=True)
