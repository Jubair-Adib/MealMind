"""Hall and department picks (pure rules)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from mealmind_api.modules.recommendations import cohorts as c
from mealmind_api.modules.recommendations import scoring as sc

NOW = datetime(2026, 12, 5, 7, 0, tzinfo=UTC)


def scored(key: str, score: float, reviews: int = 0, mean: float = 0.0) -> sc.Scored:
    place = sc.PlaceFeatures(
        key=key,
        name=key,
        prices=(),
        unknown_price_items=0,
        latitude=None,
        longitude=None,
        overall=sc.RatingStat(mean * reviews, reviews),
    )
    return sc.Scored(place, score, 1.0, {}, {}, {})


def like(
    key: str,
    unit: int | None = 1,
    hall: int | None = 7,
    days_ago: int = 1,
    user: uuid.UUID | None = None,
) -> c.Like:
    return c.Like(key, user or uuid.uuid4(), unit, hall, NOW - timedelta(days=days_ago))


def test_popularity_needs_three_students_and_is_an_extra_factor() -> None:
    likes = (
        [like("a") for _ in range(3)]
        + [like("b") for _ in range(2)]
        + [like("c", unit=2) for _ in range(9)]
    )
    counts = c.count_likes(likes, unit_id=1)
    assert counts == {"a": 3, "b": 2}
    picks = c.popular([scored("a", 0.5), scored("b", 0.9), scored("c", 0.9)], counts)
    assert [p.scored.place.key for p in picks] == ["a"]  # b: only 2 students; c: other dept
    assert picks[0].popularity == 3 / 8
    assert picks[0].final == 0.7 * 0.5 + 0.3 * 3 / 8

    # The same student twice is one student.
    u = uuid.uuid4()
    assert c.count_likes([like("a", user=u), like("a", user=u)]) == {"a": 1}
    assert c.count_likes(likes, hall_id=7)["c"] == 9


def test_popularity_does_not_override_the_score_entirely() -> None:
    counts = {"loved": 40, "good": 3}
    picks = c.popular([scored("loved", 0.2), scored("good", 0.9)], counts)
    # 0.7*0.9 + 0.3*0.375 = 0.7425 beats 0.7*0.2 + 0.3*0.889 = 0.4067
    assert [p.scored.place.key for p in picks] == ["good", "loved"]


def test_only_places_passing_hard_filters_can_appear() -> None:
    # popular() only sees the eligible list, so an excluded place never shows.
    assert c.popular([], {"over-budget": 50}) == []


def test_trending_compares_with_the_months_before() -> None:
    likes = (
        [like("new", days_ago=3) for _ in range(3)]
        + [like("steady", days_ago=5) for _ in range(3)]
        + [like("steady", days_ago=40 + i) for i in range(12)]  # 12 in 90 days = 4 per 30
        + [like("old", days_ago=100) for _ in range(9)]
    )
    picks = c.trending([scored("new", 0.4), scored("steady", 0.9), scored("old", 0.9)], likes, NOW)
    assert [p.scored.place.key for p in picks] == ["new"]
    assert picks[0].count == 3 and picks[0].extra["baseline"] == 0


def test_hidden_gems_are_well_rated_but_little_known() -> None:
    items = [
        scored("gem", 0.5, reviews=4, mean=4.5),
        scored("famous", 0.9, reviews=40, mean=4.6),
        scored("meh", 0.6, reviews=4, mean=3.8),
        scored("unknown", 0.7, reviews=2, mean=5.0),
        scored("popular-here", 0.8, reviews=4, mean=4.4),
    ]
    picks = c.hidden_gems(items, [4, 40, 4, 2, 4, 30, 10], exclude={"popular-here"})
    assert [p.scored.place.key for p in picks] == ["gem"]
    assert picks[0].extra == {"mean": 4.5, "reviews": 4}
    assert c.hidden_gems(items, [], set()) == []
