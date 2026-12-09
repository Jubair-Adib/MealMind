"""Per-row winners for the side-by-side comparison (pure)."""

from __future__ import annotations

from typing import Any

from mealmind_api.modules.catalog.schemas import DistanceInfo, RatingBrief
from mealmind_api.modules.recommendations import schemas as s
from mealmind_api.modules.recommendations.compare import Entry, best_by_row


def build(model: Any, **fields: Any) -> Any:
    """Partial model for these pure functions (only the fields they read)."""
    return model.model_construct(**fields)


def entry(
    slug: str,
    *,
    price: int | None = None,
    walk: int | None = None,
    hygiene: tuple[float, int] | None = None,
    reviews: int = 0,
    score: float = 0.5,
    eligible: bool = True,
) -> Entry:
    components = [
        build(
            s.ComponentOut,
            key="price",
            status="observed" if price is not None else "estimated",
            details={"typical_price_bdt": price} if price is not None else {},
        ),
        build(
            s.ComponentOut,
            key="hygiene",
            status="observed" if hygiene else "estimated",
            details={"shrunk_mean": hygiene[0], "student_count": hygiene[1]}
            if hygiene
            else {"shrunk_mean": 3.5, "student_count": 0},
        ),
    ]
    place = build(
        s.RecommendedPlace,
        slug=slug,
        distance=DistanceInfo(straight_line_m=1, estimated_walk_m=1, estimated_walk_minutes=walk)
        if walk is not None
        else None,
        rating=RatingBrief(overall_mean=4.0, review_count=reviews) if reviews else None,
    )
    item = build(s.RecommendationItem, place=place, score=score, components=components)
    return Entry(eligible, item)


def test_winners_ties_and_missing_evidence() -> None:
    best = best_by_row(
        [
            entry("a", price=65, walk=3, hygiene=(3.6, 10), reviews=45, score=0.82),
            entry("b", price=85, walk=8, hygiene=(4.3, 120), reviews=120, score=0.88),
            entry("c", price=65, score=0.95, eligible=False),
        ]
    )
    assert best["price"] == ["a", "c"]  # tie: both named
    assert best["walk"] == ["a"]
    assert best["hygiene"] == ["b"]  # c has no hygiene ratings: never "most hygienic"
    assert best["reviews"] == ["b"]
    assert best["match"] == ["b"]  # c scores higher but fails a hard filter


def test_a_row_needs_two_places_with_evidence() -> None:
    best = best_by_row([entry("a", price=60, walk=4), entry("b")])
    assert "price" not in best and "walk" not in best and "reviews" not in best
    assert "hygiene" not in best
    assert best["match"] == ["a", "b"]
