"""FastAPI app: JSON forecast API plus the canteen-manager dashboard.

Run:  .venv/bin/python -m uvicorn canteen_demand.api:app --app-dir sara --port 8100
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict

from . import service

STATIC = Path(__file__).parent / "static"

app = FastAPI(title="MealMind Canteen Demand Prediction (Sara)", version="0.1.0")


class ItemForecast(BaseModel):
    model_config = ConfigDict(frozen=True)
    canteen: str
    meal_time: str
    item: str
    price_tk: int
    intentions: int
    predicted: int
    range_low: int
    range_high: int
    recommended_prep: int


class DayPoint(BaseModel):
    date: str
    actual: int
    predicted: int


class ForecastResponse(BaseModel):
    target_date: str
    canteen: str | None
    synthetic: bool
    model_version: str
    context: dict[str, bool]
    total_predicted: int
    total_range_low: int
    total_range_high: int
    total_recommended_prep: int
    items: list[ItemForecast]
    recent_days: list[DayPoint]
    holdout_metrics: dict[str, dict[str, float]]
    notes: list[str]


@app.get("/api/canteen-demand/canteens")
def list_canteens() -> list[str]:
    return service.canteens()


@app.get("/api/canteen-demand/forecast")
def get_forecast(
    canteen: Annotated[str | None, Query(max_length=80)] = None,
    shortage_cost: Annotated[float, Query(gt=0, le=10)] = 1.5,
    waste_cost: Annotated[float, Query(gt=0, le=10)] = 1.0,
) -> ForecastResponse:
    try:
        fc = service.tomorrow_forecast(canteen, shortage_cost, waste_cost)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Unknown canteen") from exc
    model = service.model()
    items = [
        ItemForecast(
            canteen=r["canteen"],
            meal_time=r["meal_time"],
            item=r["item"],
            price_tk=int(r["price_tk"]),
            intentions=int(r["intentions"]),
            predicted=round(r["predicted"]),
            range_low=math.floor(r["q10"]),
            range_high=math.ceil(r["q90"]),
            recommended_prep=int(r["recommended_prep"]),
        )
        for r in fc.to_dict(orient="records")
    ]
    first = fc.iloc[0]
    recent = service.backtest_totals(canteen)
    return ForecastResponse(
        target_date=str(first["date"]),
        canteen=canteen,
        synthetic=model.synthetic_dataset is not None,
        model_version=model.version,
        context={k: bool(first[k]) for k in ("is_exam", "is_holiday", "is_event")},
        total_predicted=sum(i.predicted for i in items),
        # Item quantiles do not add up exactly; summed bounds are a conservative band.
        total_range_low=sum(i.range_low for i in items),
        total_range_high=sum(i.range_high for i in items),
        total_recommended_prep=sum(i.recommended_prep for i in items),
        items=items,
        recent_days=[
            DayPoint(date=str(r["date"]), actual=int(r["actual"]), predicted=round(r["predicted"]))
            for r in recent.to_dict(orient="records")
        ],
        holdout_metrics=model.metrics,
        notes=[
            "Synthetic demonstration data: fictional canteens and a generated calendar.",
            "Hold-out metrics on synthetic data are pipeline checks, not real-world accuracy.",
            "Recommended preparation = demand quantile at shortage/(shortage+waste) cost ratio.",
        ],
    )


@app.get("/", include_in_schema=False)
def dashboard() -> FileResponse:
    return FileResponse(STATIC / "dashboard.html")
