"""Recommendation-time features for the learned ranker (shared by training AND serving).

One function -- ``feature_matrix`` -- turns (candidate places, the student's request context,
the student's interaction history, place popularity) into the model's input. Training on the
synthetic logs and ranking in the API both call it, so there is no training/serving skew in
feature definitions.

Leakage rules (enforced by the callers and tested):

* Only information available when the recommendation is requested: stored prices,
  coordinates, published review aggregates, team observations, the student's explicit
  preferences and request, and interactions that happened BEFORE the request.
* No feature uses the label of the row being scored, the display position, or any hidden
  simulator attribute (latent quality, true weights, category affinity).
* Popularity counts exclude the student being scored (leave-one-student-out) during training
  and come only from training-split students during evaluation.

Every feature is listed in ``FEATURES`` with its group, definition, normalisation and missing-
value rule; docs/ML_ARCHITECTURE.md §3 is generated from the same table.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

import numpy as np
from numpy.typing import NDArray

from mealmind_api.modules.recommendations import scoring as sc

FEATURE_VERSION = "features-v1"
CATEGORY_SLUGS = ("canteen", "hall-dining", "restaurant", "cafe", "tong-shop", "street-food")
POSITIVE_EVENTS = frozenset({"visit_intent", "save", "helpful"})
NEGATIVE_EVENTS = frozenset({"not_helpful", "too_expensive", "too_far", "dismiss"})


@dataclass(frozen=True)
class FeatureSpec:
    name: str
    group: str
    definition: str
    normalization: str
    missing: str
    # Domain constraint: +1 = higher may only raise the score, -1 = only lower it, 0 = free.
    monotone: int = 0


def _w(f: str) -> FeatureSpec:
    return FeatureSpec(
        f"w_{f}",
        "preferences",
        f"Student's explicit {sc.LABELS[f].lower()} weight (cohort default if never saved).",
        "Already in [0,1]; the six weights sum to 1.",
        "Cohort default weights.",
    )


def _comp(key: str, group: str, what: str) -> FeatureSpec:
    return FeatureSpec(
        f"comp_{key}",
        group,
        f"Phase 6 component {what} (see docs/RECOMMENDATIONS.md).",
        "[0,1], higher is better.",
        "Bayesian-shrunk toward the typical place (never zero); see conf_* for evidence.",
        monotone=1,
    )


def _conf(key: str, group: str) -> FeatureSpec:
    return FeatureSpec(
        f"conf_{key}",
        group,
        f"Evidence strength of comp_{key}: n / (n + k) with n weighted ratings.",
        "[0,1].",
        "0 when nobody rated it.",
    )


def _contrib(key: str, group: str) -> FeatureSpec:
    return FeatureSpec(
        f"x_{key}",
        group,
        f"w_{key} x comp_{key}: this factor's term in the student's weighted score.",
        "[0,1].",
        "0 when the factor is not used (e.g. no starting point for distance).",
        monotone=1,
    )


FEATURES: tuple[FeatureSpec, ...] = (
    *(_w(f) for f in sc.FACTORS),
    FeatureSpec(
        "budget_log",
        "preferences",
        "Budget per item for this request (Tk).",
        "log(budget) / log(500), clipped to [0,1.2].",
        "Saved budget, else Tk 80 default.",
    ),
    FeatureSpec(
        "has_origin",
        "preferences",
        "1 if a starting point (area or rounded coordinates) was given.",
        "0/1.",
        "0.",
    ),
    _comp("price", "price", "P (budget fit + cheapness)"),
    FeatureSpec(
        "price_ratio",
        "price",
        "Typical affordable item price / budget (median of items within the budget cap).",
        "Ratio clipped to [0,3].",
        "Places without a known price are excluded by the hard filter before scoring.",
        monotone=-1,
    ),
    FeatureSpec(
        "cheapest_ratio",
        "price",
        "Cheapest confirmed item / budget.",
        "Clipped to [0,3].",
        "-",
        monotone=-1,
    ),
    FeatureSpec(
        "share_within_budget",
        "price",
        "Share of confirmed items priced at or under the budget.",
        "[0,1].",
        "-",
        monotone=1,
    ),
    _contrib("price", "price"),
    _comp("distance", "distance", "D (estimated walking time vs. comfortable walk)"),
    FeatureSpec(
        "walk_ratio",
        "distance",
        "Estimated walk minutes (straight line x detour / speed) / comfortable walk minutes.",
        "Clipped to [0,5]. An estimate, not a surveyed route.",
        "0 with has_origin = 0 (no starting point) or no surveyed coordinates.",
        monotone=-1,
    ),
    _contrib("distance", "distance"),
    _comp("quality", "quality", "Q (food-quality + taste ratings)"),
    _conf("quality", "quality"),
    _contrib("quality", "quality"),
    _comp("hygiene", "hygiene", "H (student hygiene ratings + team checklist)"),
    _conf("hygiene", "hygiene"),
    _contrib("hygiene", "hygiene"),
    _comp("environment", "environment", "E (environment ratings + team checklist)"),
    _conf("environment", "environment"),
    _contrib("environment", "environment"),
    _comp("rating", "reviews", "R (overall rating)"),
    _conf("rating", "reviews"),
    _contrib("rating", "reviews"),
    FeatureSpec(
        "review_count_log",
        "reviews",
        "Number of published reviews.",
        "log(1 + n) / log(101), clipped to [0,1.5].",
        "0.",
    ),
    _comp("value", "value", "value-for-money rating"),
    *(
        FeatureSpec(
            f"cat_{c.replace('-', '_')}",
            "category",
            f"1 if the place is a {c.replace('-', ' ')}.",
            "One-hot.",
            "All zero for an unknown category.",
        )
        for c in CATEGORY_SLUGS
    ),
    FeatureSpec(
        "veg_within_budget",
        "menu",
        "1 if a vegetarian item is priced within the budget cap.",
        "0/1.",
        "0 when vegetarian status is unknown.",
    ),
    FeatureSpec(
        "menu_size_log",
        "menu",
        "Confirmed priced items.",
        "log(1 + n) / log(31), clipped to [0,1.5].",
        "-",
    ),
    FeatureSpec(
        "pop_click_rate",
        "popularity",
        "Smoothed click rate of this place among OTHER students' logged impressions.",
        "(clicks + 1) / (impressions + 10).",
        "0.1 prior for places never shown.",
        monotone=1,
    ),
    FeatureSpec(
        "pop_positive_rate",
        "popularity",
        "Smoothed rate of visit intentions / saves / helpful marks among other students.",
        "(positives + 0.5) / (impressions + 10).",
        "0.05 prior.",
        monotone=1,
    ),
    FeatureSpec(
        "pop_impressions_log",
        "popularity",
        "How often other students were shown this place.",
        "log(1 + n) / log(1001), clipped to [0,1.5].",
        "0.",
    ),
    FeatureSpec(
        "h_place_seen_log",
        "place_history",
        "Times this student was shown this place before.",
        "log(1 + n) / log(21), clipped to [0,1.5].",
        "0 (no history).",
    ),
    FeatureSpec(
        "h_place_click_rate",
        "place_history",
        "This student's clicks on this place / (times shown + 1).",
        "[0,1).",
        "0.",
        monotone=1,
    ),
    FeatureSpec(
        "h_place_positive",
        "place_history",
        "This student's visit intentions / saves / helpful marks for this place.",
        "min(n, 5) / 5.",
        "0.",
        monotone=1,
    ),
    FeatureSpec(
        "h_place_negative",
        "place_history",
        "This student's negative feedback on this place (not for me / too expensive / too "
        "far / dismissed).",
        "min(n, 3) / 3.",
        "0.",
        monotone=-1,
    ),
    FeatureSpec(
        "h_place_saved",
        "place_history",
        "1 if the student saved this place as a favourite.",
        "0/1.",
        "0.",
        monotone=1,
    ),
    FeatureSpec(
        "h_category_lift",
        "category_history",
        "How much more often the student clicks this kind of place than their own average.",
        "(clicks_c + 2 r) / (shown_c + 2) - r with r = (clicks + 1) / (shown + 5).",
        "0 (no history).",
        monotone=1,
    ),
    FeatureSpec(
        "h_category_seen_log",
        "category_history",
        "Times the student was shown this kind of place.",
        "log(1 + n) / log(51), clipped to [0,1.5].",
        "0.",
    ),
    FeatureSpec(
        "h_sessions_log",
        "behaviour",
        "Earlier recommendation sessions of this student.",
        "log(1 + n) / log(21), clipped to [0,1.5].",
        "0 = cold start.",
    ),
    FeatureSpec(
        "h_click_rate",
        "behaviour",
        "Student's overall click rate.",
        "(clicks + 1) / (shown + 5).",
        "0.2 prior.",
    ),
    FeatureSpec(
        "h_too_expensive_rate",
        "behaviour",
        "'Too expensive' marks per earlier session.",
        "min(n / sessions, 1).",
        "0.",
    ),
    FeatureSpec(
        "h_too_far_rate",
        "behaviour",
        "'Too far' marks per earlier session.",
        "min(n / sessions, 1).",
        "0.",
    ),
    FeatureSpec(
        "h_price_gap",
        "behaviour",
        "price_ratio minus the mean price_ratio of places the student responded to positively.",
        "Clipped to [-2,2].",
        "0 without positive history.",
    ),
    FeatureSpec(
        "h_walk_gap",
        "behaviour",
        "walk_ratio minus the mean walk_ratio of places the student responded to positively.",
        "Clipped to [-3,3].",
        "0 without positive history or starting point.",
    ),
    *(
        FeatureSpec(
            f"h_rev_{k}",
            "behaviour",
            f"Revealed {sc.LABELS[k].lower()} preference x this place: (mean comp_{k} of places "
            f"the student clicked - mean comp_{k} of places they were shown), shrunk by "
            f"clicks / (clicks + 3), times (comp_{k} - mean shown comp_{k}).",
            "Product of two differences in [-1,1]; clipped to [-1,1].",
            "0 without clicks (cold start) or when the factor was not observed.",
            monotone=1,
        )
        for k in sc.FACTORS
    ),
)
FEATURE_NAMES: tuple[str, ...] = tuple(f.name for f in FEATURES)
MONOTONE: tuple[int, ...] = tuple(f.monotone for f in FEATURES)
INDEX = {name: i for i, name in enumerate(FEATURE_NAMES)}
# Groups used for explanations (occlusion) and permutation importance. "preferences" are the
# student's own settings: identical for every place in a request, so they never explain why one
# place ranks above another and are not occluded.
GROUP_LABELS: dict[str, str] = {
    "price": "Price for your budget",
    "distance": "Walking distance",
    "quality": "Food quality ratings",
    "hygiene": "Hygiene ratings",
    "environment": "Environment ratings",
    "reviews": "Overall student reviews",
    "value": "Value-for-money ratings",
    "category": "Type of place",
    "menu": "Menu",
    "popularity": "Popular with other students",
    "place_history": "Your history with this place",
    "category_history": "Your taste for this kind of place",
    "behaviour": "Similar to places you liked",
}
GROUPS: dict[str, tuple[int, ...]] = {
    g: tuple(i for i, f in enumerate(FEATURES) if f.group == g) for g in GROUP_LABELS
}
PERSONAL_GROUPS = frozenset({"place_history", "category_history", "behaviour"})


# ---- History -------------------------------------------------------------------------------------


@dataclass
class _PlaceHist:
    seen: int = 0
    clicks: int = 0
    positive: int = 0
    negative: int = 0
    saved: bool = False


@dataclass(frozen=True)
class HistoryEvent:
    """One earlier impression of a place to the student, with what they did."""

    place_key: str
    category: str | None
    price_ratio: float
    walk_ratio: float | None
    events: frozenset[str]
    # Phase 6 component values (sc.FACTORS order) when it was shown; None = not observed.
    components: tuple[float | None, ...] = ()


@dataclass
class History:
    """A student's interactions strictly before the request being scored."""

    sessions: int = 0
    seen: int = 0
    clicks: int = 0
    too_expensive: int = 0
    too_far: int = 0
    places: dict[str, _PlaceHist] = field(default_factory=dict)
    categories: dict[str, list[int]] = field(default_factory=dict)  # [seen, clicks]
    positive_price: list[float] = field(default_factory=list)
    positive_walk: list[float] = field(default_factory=list)
    # Per factor: [sum shown, n shown, sum clicked, n clicked] of component values.
    factor_sums: dict[str, list[float]] = field(default_factory=dict)

    def add_session(self, events: Iterable[HistoryEvent]) -> None:
        self.sessions += 1
        for ev in events:
            ph = self.places.setdefault(ev.place_key, _PlaceHist())
            ph.seen += 1
            self.seen += 1
            clicked = "click" in ev.events
            if ev.category:
                cell = self.categories.setdefault(ev.category, [0, 0])
                cell[0] += 1
                cell[1] += int(clicked)
            if clicked:
                ph.clicks += 1
                self.clicks += 1
            if ev.events & POSITIVE_EVENTS:
                ph.positive += 1
                self.positive_price.append(ev.price_ratio)
                if ev.walk_ratio is not None:
                    self.positive_walk.append(ev.walk_ratio)
            if ev.events & NEGATIVE_EVENTS:
                ph.negative += 1
            if "save" in ev.events:
                ph.saved = True
            self.too_expensive += int("too_expensive" in ev.events)
            self.too_far += int("too_far" in ev.events)
            for key, value in zip(sc.FACTORS, ev.components, strict=False):
                if value is None:
                    continue
                sums = self.factor_sums.setdefault(key, [0.0, 0.0, 0.0, 0.0])
                sums[0] += value
                sums[1] += 1
                if clicked:
                    sums[2] += value
                    sums[3] += 1

    def revealed(self, key: str) -> tuple[float, float]:
        """(shrunk revealed preference, mean shown value) for one factor."""
        cell = self.factor_sums.get(key)
        if not cell or cell[1] == 0 or cell[3] == 0:
            return 0.0, 0.5
        shown = cell[0] / cell[1]
        clicked = cell[2] / cell[3]
        return (clicked - shown) * cell[3] / (cell[3] + 3), shown

    def mark_saved(self, place_key: str) -> None:
        self.places.setdefault(place_key, _PlaceHist()).saved = True

    def copy(self) -> History:
        return History(
            sessions=self.sessions,
            seen=self.seen,
            clicks=self.clicks,
            too_expensive=self.too_expensive,
            too_far=self.too_far,
            places={k: _PlaceHist(**vars(v)) for k, v in self.places.items()},
            categories={k: list(v) for k, v in self.categories.items()},
            positive_price=list(self.positive_price),
            positive_walk=list(self.positive_walk),
            factor_sums={k: list(v) for k, v in self.factor_sums.items()},
        )

    @property
    def is_empty(self) -> bool:
        return self.sessions == 0 and not self.places


# ---- Popularity ----------------------------------------------------------------------------------


@dataclass
class Popularity:
    """Logged impressions/clicks/positives per place, with per-student counts so a student's
    own interactions can be excluded (leave-one-student-out)."""

    totals: dict[str, list[int]] = field(default_factory=dict)  # place -> [seen, clicks, pos]
    by_student: dict[str, dict[str, list[int]]] = field(default_factory=dict)

    def add(self, student: str, place_key: str, events: frozenset[str]) -> None:
        delta = (1, int("click" in events), int(bool(events & POSITIVE_EVENTS)))
        for cell in (
            self.totals.setdefault(place_key, [0, 0, 0]),
            self.by_student.setdefault(student, {}).setdefault(place_key, [0, 0, 0]),
        ):
            for i, d in enumerate(delta):
                cell[i] += d

    def counts(self, place_key: str, exclude_student: str | None) -> tuple[int, int, int]:
        seen, clicks, pos = self.totals.get(place_key, [0, 0, 0])
        if exclude_student is not None:
            own = self.by_student.get(exclude_student, {}).get(place_key)
            if own:
                seen, clicks, pos = seen - own[0], clicks - own[1], pos - own[2]
        return seen, clicks, pos


# ---- Feature rows ------------------------------------------------------------------------------


@dataclass(frozen=True)
class Candidate:
    """One eligible place with its Phase 6 scoring under the student's request."""

    place: sc.PlaceFeatures
    category: str | None
    scored: sc.Scored  # best_overall mode with the student's explicit weights


@dataclass(frozen=True)
class UserContext:
    weights: dict[str, float]
    budget_bdt: int
    budget_cap_bdt: float
    max_walk_minutes: int
    has_origin: bool


def _clip(x: float, lo: float, hi: float) -> float:
    return lo if x < lo else hi if x > hi else x


def _log_norm(n: float, top: float, cap: float = 1.5) -> float:
    return _clip(math.log1p(max(0.0, n)) / math.log(top), 0.0, cap)


def candidate_components(c: Candidate) -> tuple[float | None, ...]:
    """Phase 6 component values to store with a history event (None = not observed)."""
    return tuple(
        None if c.scored.components[k].status == "not_used" else c.scored.components[k].value
        for k in sc.FACTORS
    )


def history_event(c: Candidate, ctx: UserContext, events: Iterable[str]) -> HistoryEvent:
    price_ratio, walk_ratio = candidate_ratios(c, ctx)
    return HistoryEvent(
        c.place.key, c.category, price_ratio, walk_ratio, frozenset(events), candidate_components(c)
    )


def candidate_ratios(c: Candidate, ctx: UserContext) -> tuple[float, float | None]:
    """(price_ratio, walk_ratio or None) -- also stored with history events."""
    price = c.scored.components["price"].details
    typical = float(price.get("typical_price_bdt", ctx.budget_bdt) or ctx.budget_bdt)  # type: ignore[arg-type]
    dist = c.scored.components["distance"]
    walk = None
    if dist.status == "observed":
        walk = float(dist.details["estimated_walk_minutes"]) / max(1, ctx.max_walk_minutes)  # type: ignore[arg-type]
    return _clip(typical / max(1, ctx.budget_bdt), 0.0, 3.0), walk


def feature_row(
    c: Candidate,
    ctx: UserContext,
    history: History,
    popularity: Popularity,
    *,
    priors: sc.Priors,
    exclude_student: str | None = None,
) -> list[float]:
    comps = c.scored.components
    p = c.place
    w = ctx.weights
    price_ratio, walk = candidate_ratios(c, ctx)
    prices = p.prices
    cheapest = min((x.price_bdt for x in prices), default=ctx.budget_bdt)
    within = sum(1 for x in prices if x.price_bdt <= ctx.budget_bdt)
    value = sc.rating_component("value", p.value, priors.value, sc.SHRINKAGE_K)

    def comp(key: str) -> float:
        cp = comps[key]
        return 0.0 if cp.status == "not_used" else cp.value

    seen, clicks, pos = popularity.counts(p.key, exclude_student)
    ph = history.places.get(p.key, _PlaceHist())
    user_rate = (history.clicks + 1) / (history.seen + 5)
    cat_seen, cat_clicks = history.categories.get(c.category or "", [0, 0])
    walk_ratio = _clip(walk, 0.0, 5.0) if walk is not None else 0.0
    price_gap = (
        _clip(price_ratio - float(np.mean(history.positive_price)), -2.0, 2.0)
        if history.positive_price
        else 0.0
    )
    walk_gap = (
        _clip(walk_ratio - float(np.mean(history.positive_walk)), -3.0, 3.0)
        if history.positive_walk and walk is not None
        else 0.0
    )
    sessions = max(1, history.sessions)
    row: dict[str, float] = {
        **{f"w_{f}": float(w.get(f, 0.0)) for f in sc.FACTORS},
        "budget_log": _clip(math.log(max(ctx.budget_bdt, 1)) / math.log(500), 0.0, 1.2),
        "has_origin": 1.0 if ctx.has_origin else 0.0,
        "comp_price": comp("price"),
        "price_ratio": price_ratio,
        "cheapest_ratio": _clip(cheapest / max(1, ctx.budget_bdt), 0.0, 3.0),
        "share_within_budget": within / len(prices) if prices else 0.0,
        "x_price": w.get("price", 0.0) * comp("price"),
        "comp_distance": comp("distance"),
        "walk_ratio": walk_ratio,
        "x_distance": w.get("distance", 0.0) * comp("distance"),
        "review_count_log": _log_norm(p.overall.count, 101),
        "comp_value": value.value,
        **{f"cat_{s.replace('-', '_')}": 1.0 if c.category == s else 0.0 for s in CATEGORY_SLUGS},
        "veg_within_budget": 1.0
        if any(x.is_vegetarian and x.price_bdt <= ctx.budget_cap_bdt for x in prices)
        else 0.0,
        "menu_size_log": _log_norm(len(prices), 31),
        "pop_click_rate": (clicks + 1) / (seen + 10),
        "pop_positive_rate": (pos + 0.5) / (seen + 10),
        "pop_impressions_log": _log_norm(seen, 1001),
        "h_place_seen_log": _log_norm(ph.seen, 21),
        "h_place_click_rate": ph.clicks / (ph.seen + 1),
        "h_place_positive": min(ph.positive, 5) / 5,
        "h_place_negative": min(ph.negative, 3) / 3,
        "h_place_saved": 1.0 if ph.saved else 0.0,
        "h_category_lift": (cat_clicks + 2 * user_rate) / (cat_seen + 2) - user_rate,
        "h_category_seen_log": _log_norm(cat_seen, 51),
        "h_sessions_log": _log_norm(history.sessions, 21),
        "h_click_rate": user_rate,
        "h_too_expensive_rate": min(history.too_expensive / sessions, 1.0),
        "h_too_far_rate": min(history.too_far / sessions, 1.0),
        "h_price_gap": price_gap,
        "h_walk_gap": walk_gap,
    }
    for key in sc.FACTORS:
        rev, shown_mean = history.revealed(key)
        observed = comps[key].status != "not_used"
        row[f"h_rev_{key}"] = _clip(rev * (comp(key) - shown_mean), -1.0, 1.0) if observed else 0.0
    for key in ("quality", "hygiene", "environment", "rating"):
        row[f"comp_{key}"] = comp(key)
        row[f"conf_{key}"] = comps[key].confidence
        row[f"x_{key}"] = w.get(key, 0.0) * comp(key)
    return [row[name] for name in FEATURE_NAMES]


def feature_matrix(
    candidates: Sequence[Candidate],
    ctx: UserContext,
    history: History,
    popularity: Popularity,
    *,
    priors: sc.Priors,
    exclude_student: str | None = None,
) -> NDArray[np.float64]:
    if not candidates:
        return np.zeros((0, len(FEATURE_NAMES)))
    return np.asarray(
        [
            feature_row(c, ctx, history, popularity, priors=priors, exclude_student=exclude_student)
            for c in candidates
        ],
        dtype=float,
    )


def score_candidates(
    places: Sequence[sc.PlaceFeatures],
    categories: dict[str, str | None],
    req: sc.Request,
    priors: sc.Priors,
    distances: dict[str, float | None],
) -> list[Candidate]:
    """Eligible places (best_overall hard filters) with their Phase 6 scoring, ranked by the
    weighted engine -- the same order the weighted baseline returns."""
    ranking = sc.rank(list(places), req, sc.MODES["best_overall"], priors, distances)
    return [Candidate(s.place, categories.get(s.place.key), s) for s in ranking.items]


def user_context(req: sc.Request) -> UserContext:
    return UserContext(
        weights=dict(req.weights),
        budget_bdt=req.budget_bdt,
        budget_cap_bdt=sc.budget_cap(req, sc.MODES["best_overall"]),
        max_walk_minutes=req.max_walk_minutes,
        has_origin=req.has_origin,
    )
