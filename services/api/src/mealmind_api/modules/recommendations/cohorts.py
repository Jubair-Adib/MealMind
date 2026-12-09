"""Hall and department based picks (Feature 08, report FR-19). Pure; tests: test_cohorts.py.

Popularity is an *additional* ranking factor on top of the normal weighted score, applied only
to places that already passed the student's hard filters (budget, walking limit, …): a popular
place that breaks a constraint is never recommended.

* **Signal.** A "like" is a published review with an overall rating of 4/5 or more (public,
  moderated, one per student and place). Saved places and other private actions are not used.
  The viewer's own reviews never count.
* **Privacy floor.** A group (department, hall, area) makes a place "popular" only when at
  least ``MIN_STUDENTS`` different students of that group liked it, so no single student's
  taste is revealed.
* **Popularity** = likes / (likes + ``POPULARITY_K``) in [0, 1): a few likes count a little,
  many likes approach 1 without ever dominating. **Final** = (1 - w) * score + w * popularity
  with w = ``POPULARITY_WEIGHT``.
* **Trending** = at least ``MIN_STUDENTS`` likes in the last ``TRENDING_DAYS`` and more than in
  an average ``TRENDING_DAYS`` of the ``BASELINE_DAYS`` before.
* **Hidden gem** = well rated (≥ ``GEM_MIN_REVIEWS`` reviews averaging ≥ ``GEM_MIN_MEAN``) but
  with no more reviews than the median reviewed place, and not already in a popular section.
"""

from __future__ import annotations

import statistics
import uuid
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from mealmind_api.modules.recommendations import scoring as sc

MIN_STUDENTS = 3
POPULARITY_K = 5.0
POPULARITY_WEIGHT = 0.3
LIKED_MIN_OVERALL = 4
TRENDING_DAYS = 30
BASELINE_DAYS = 90
GEM_MIN_REVIEWS = 3
GEM_MIN_MEAN = 4.2
SECTION_LIMIT = 6


@dataclass(frozen=True)
class Like:
    place_key: str
    user_id: uuid.UUID
    unit_id: int | None
    hall_id: int | None
    at: datetime


@dataclass
class Pick:
    scored: sc.Scored
    final: float
    popularity: float
    count: int | None  # likes behind the pick (None for hidden gems)
    extra: dict[str, float | int] = field(default_factory=dict)


def popularity(likes: int) -> float:
    return likes / (likes + POPULARITY_K) if likes > 0 else 0.0


def blend(score: float, pop: float) -> float:
    return (1 - POPULARITY_WEIGHT) * score + POPULARITY_WEIGHT * pop


def count_likes(
    likes: Iterable[Like], *, unit_id: int | None = None, hall_id: int | None = None
) -> dict[str, int]:
    """Distinct students per place, optionally only one department or hall."""
    seen: dict[str, set[uuid.UUID]] = {}
    for like in likes:
        if unit_id is not None and like.unit_id != unit_id:
            continue
        if hall_id is not None and like.hall_id != hall_id:
            continue
        seen.setdefault(like.place_key, set()).add(like.user_id)
    return {k: len(v) for k, v in seen.items()}


def _order(p: Pick) -> tuple[float, float, str, str]:
    return (
        -round(p.final, 6),
        -round(p.scored.score, 6),
        p.scored.place.name.lower(),
        p.scored.place.key,
    )


def popular(
    items: Iterable[sc.Scored], counts: Mapping[str, int], limit: int = SECTION_LIMIT
) -> list[Pick]:
    picks = []
    for s in items:
        n = counts.get(s.place.key, 0)
        if n >= MIN_STUDENTS:
            pop = popularity(n)
            picks.append(Pick(s, blend(s.score, pop), pop, n))
    return sorted(picks, key=_order)[:limit]


def trending(
    items: Iterable[sc.Scored], likes: Iterable[Like], now: datetime, limit: int = SECTION_LIMIT
) -> list[Pick]:
    recent_from = now - timedelta(days=TRENDING_DAYS)
    base_from = recent_from - timedelta(days=BASELINE_DAYS)
    recent: dict[str, set[uuid.UUID]] = {}
    base: dict[str, set[uuid.UUID]] = {}
    for like in likes:
        if recent_from <= like.at <= now:
            recent.setdefault(like.place_key, set()).add(like.user_id)
        elif base_from <= like.at < recent_from:
            base.setdefault(like.place_key, set()).add(like.user_id)
    picks = []
    for s in items:
        n = len(recent.get(s.place.key, ()))
        before = len(base.get(s.place.key, ())) * TRENDING_DAYS / BASELINE_DAYS
        if n >= MIN_STUDENTS and n > before:
            pop = popularity(n)
            picks.append(Pick(s, blend(s.score, pop), pop, n, {"baseline": round(before, 1)}))
    return sorted(picks, key=_order)[:limit]


def hidden_gems(
    items: Iterable[sc.Scored],
    review_counts: Iterable[int],
    exclude: set[str],
    limit: int = SECTION_LIMIT,
) -> list[Pick]:
    reviewed = [c for c in review_counts if c > 0]
    if not reviewed:
        return []
    ceiling = statistics.median(reviewed)
    picks = []
    for s in items:
        stat = s.place.overall
        mean = stat.mean
        if (
            s.place.key not in exclude
            and mean is not None
            and stat.count >= GEM_MIN_REVIEWS
            and mean >= GEM_MIN_MEAN
            and stat.count <= ceiling
        ):
            picks.append(
                Pick(s, s.score, 0.0, None, {"mean": round(mean, 2), "reviews": stat.count})
            )
    picks.sort(
        key=lambda p: (
            -p.extra["mean"],
            -round(p.scored.score, 6),
            p.scored.place.name.lower(),
            p.scored.place.key,
        )
    )
    return picks[:limit]
