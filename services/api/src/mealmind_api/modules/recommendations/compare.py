"""Side-by-side comparison of 2-3 places (Feature 05): which place is best on each row.

Pure function over already scored items (tested in ``tests/test_place_compare.py``). A row has a
winner only when at least two places have evidence for it; ties give several winners; missing
evidence never wins (an unknown price is not "cheapest", an unrated place not "most hygienic").

* ``price``   lowest typical price within the budget cap (the price component's median item);
* ``walk``    shortest estimated walk (straight-line estimate, only with a starting point);
* ``quality``, ``hygiene``, ``environment``  highest student mean **after shrinkage** toward the
  typical value (the same number the score uses: two ratings count less than fifty);
* ``reviews`` most published reviews;
* ``match``   highest match score among places that pass the hard filters.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from mealmind_api.modules.recommendations import schemas as s

ROWS = ("price", "walk", "quality", "hygiene", "environment", "reviews", "match")


@dataclass(frozen=True)
class Entry:
    eligible: bool
    item: s.RecommendationItem


def _component(item: s.RecommendationItem, key: str) -> s.ComponentOut | None:
    return next((c for c in item.components if c.key == key), None)


def typical_price(item: s.RecommendationItem) -> int | None:
    c = _component(item, "price")
    if c is None or c.status != "observed":
        return None
    value = c.details.get("typical_price_bdt")
    return int(value) if value is not None else None


def walk_minutes(item: s.RecommendationItem) -> int | None:
    d = item.place.distance
    return d.estimated_walk_minutes if d is not None else None


def adjusted_rating(item: s.RecommendationItem, key: str) -> float | None:
    c = _component(item, key)
    if c is None or not c.details.get("student_count"):
        return None
    return float(c.details["shrunk_mean"])


def _row_value(entry: Entry, row: str) -> float | None:
    item = entry.item
    getters: dict[str, Callable[[], float | None]] = {
        "price": lambda: _neg(typical_price(item)),
        "walk": lambda: _neg(walk_minutes(item)),
        "quality": lambda: adjusted_rating(item, "quality"),
        "hygiene": lambda: adjusted_rating(item, "hygiene"),
        "environment": lambda: adjusted_rating(item, "environment"),
        "reviews": lambda: float(item.place.rating.review_count) if item.place.rating else None,
        "match": lambda: item.score if entry.eligible else None,
    }
    return getters[row]()


def _neg(value: int | None) -> float | None:
    return -float(value) if value is not None else None


def best_by_row(entries: Sequence[Entry]) -> dict[str, list[str]]:
    """Row -> slugs of the best place(s); rows without a comparison are left out."""
    out: dict[str, list[str]] = {}
    for row in ROWS:
        values = [(e.item.place.slug, _row_value(e, row)) for e in entries]
        known = [(slug, v) for slug, v in values if v is not None]
        if len(known) < 2:
            continue
        top = max(v for _, v in known)
        if row == "reviews" and top == 0:
            continue
        out[row] = [slug for slug, v in known if v == top]
    return out
