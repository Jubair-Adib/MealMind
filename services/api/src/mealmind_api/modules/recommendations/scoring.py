"""Explainable weighted recommendation score (pure functions, no I/O).

    S(i, j) = w_p·P(j) + w_d·D(i, j) + w_q·Q(j) + w_h·H(j) + w_e·E(j) + w_r·R(j)

Every component is in [0, 1] (higher is better); the weights are non-negative and sum to 1.
Exact definitions, missing-data policy and mode rules: docs/RECOMMENDATIONS.md.

Design rules
------------
* Hard eligibility filters run first and are reported (counts per reason); soft preferences
  only change the order.
* Rating-based components use a Bayesian average toward the institution-wide mean
  (pseudo-count ``k``): few ratings stay close to "typical", so review count neither inflates
  nor sinks a place. A place with NO ratings gets exactly the typical value -- not zero -- and
  the component is marked ``estimated`` with confidence n/(n+k).
* Price and distance are never imputed silently: unknown price excludes a place from
  budget-based ranking unless explicitly included (then neutral 0.5, marked ``estimated``);
  without a starting point the distance weight is redistributed (``not_used``).
* Team field observations are a checklist, never an official inspection; they count as
  ``OBSERVATION_WEIGHT`` student ratings inside H and E and are reported separately.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Literal

from mealmind_api.modules.survey import summary as survey

ALGORITHM_VERSION = "weighted-v1.1"  # v1.1: survey-derived cohort defaults (51 respondents)
FACTORS = ("price", "distance", "quality", "hygiene", "environment", "rating")
Factor = Literal["price", "distance", "quality", "hygiene", "environment", "rating"]
Status = Literal["observed", "estimated", "not_used"]

# Cohort-level defaults (docs/RECOMMENDATIONS.md §4, docs/SURVEY.md §5) come from the DU
# student survey summary (51 respondents, convenience sample; `make survey-build`):
# - weights: mean of each respondent's Q20 importance shares over the six factors;
# - budget Tk 80: median usual meal spend band upper bound (66.7 % spend Tk 80 or less);
# - flexibility 25 %: median extra taka accepted for better food / usual spend;
# - comfortable walk 15 min: median walk to today's go-to place + extra minutes accepted.
# Budget is a hard filter; the defaults are cohort-level, never anyone's individual answers.
COHORT_DEFAULT_WEIGHTS: dict[str, float] = {f: survey.default_weights()[f] for f in FACTORS}
DEFAULT_BUDGET_BDT = survey.default_budget_bdt()
DEFAULT_FLEXIBILITY_PCT = survey.default_flexibility_pct()
DEFAULT_MAX_WALK_MINUTES = survey.default_max_walk_minutes()
SHRINKAGE_K = 5.0  # pseudo-ratings pulling sparse evidence toward the typical place
OBSERVATION_WEIGHT = 2.0  # one team checklist visit counts like two student ratings
FALLBACK_PRIOR = 3.0  # scale midpoint
PRIOR_K = 20.0  # the institution-wide "typical place" is itself shrunk toward the midpoint
ACCEPTABLE_OVERALL = 3.0  # "acceptable" = shrunk overall rating >= 3/5
POOR_HYGIENE = 3.0  # hygiene-focused mode excludes places with shrunk hygiene < 3/5 ...
MIN_EVIDENCE = 3.0  # mode exclusions need at least 3 (weighted) ratings behind them
POOR_HYGIENE_MIN_EVIDENCE = MIN_EVIDENCE
RATING_COMPONENTS = ("quality", "hygiene", "environment", "rating", "value")
LOW_CONFIDENCE = 0.4
HIGH_CONFIDENCE = 0.7


# ---- Inputs ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class RatingStat:
    total: float  # sum of 1-5 ratings
    count: int

    @property
    def mean(self) -> float | None:
        return self.total / self.count if self.count else None


NO_RATINGS = RatingStat(0, 0)


@dataclass(frozen=True)
class MenuPrice:
    price_bdt: int
    is_vegetarian: bool | None


@dataclass(frozen=True)
class PlaceFeatures:
    """Everything the score may use about one place (all from stored data)."""

    key: str  # stable id (slug)
    name: str
    prices: tuple[MenuPrice, ...]  # confirmed: available, not archived, known price
    unknown_price_items: int
    latitude: float | None
    longitude: float | None
    overall: RatingStat = NO_RATINGS
    food_quality: RatingStat = NO_RATINGS
    taste: RatingStat = NO_RATINGS
    hygiene: RatingStat = NO_RATINGS
    environment: RatingStat = NO_RATINGS
    value: RatingStat = NO_RATINGS
    obs_hygiene: RatingStat = NO_RATINGS  # team field observations (checklist)
    obs_environment: RatingStat = NO_RATINGS
    temporarily_closed: bool = False


def prior_mean(total: float, count: int) -> float:
    """Institution-wide typical rating, shrunk toward 3/5 so a handful of ratings cannot drag
    every place's baseline (and the 3/5 "acceptable" bar) up or down."""
    return (total + PRIOR_K * FALLBACK_PRIOR) / (count + PRIOR_K)


@dataclass(frozen=True)
class Priors:
    """Institution-wide means (1-5) of published, visible ratings."""

    overall: float = FALLBACK_PRIOR
    food_quality: float = FALLBACK_PRIOR
    hygiene: float = FALLBACK_PRIOR
    environment: float = FALLBACK_PRIOR
    value: float = FALLBACK_PRIOR


@dataclass(frozen=True)
class Request:
    weights: dict[str, float]
    budget_bdt: int = DEFAULT_BUDGET_BDT
    flexibility_pct: int = DEFAULT_FLEXIBILITY_PCT
    max_walk_minutes: int = DEFAULT_MAX_WALK_MINUTES
    strict_walk_limit: bool = False  # hard filter only when the student asked for it
    vegetarian_only: bool = False
    include_unknown_prices: bool = False
    has_origin: bool = False
    walking_speed_mps: float = 1.25
    detour_factor: float = 1.3


# ---- Weights ----------------------------------------------------------------------------------


def normalize_weights(raw: dict[str, float]) -> dict[str, float]:
    """Non-negative weights scaled to sum to 1 (3 decimals, exact sum)."""
    values = {f: max(0.0, float(raw.get(f, 0.0))) for f in FACTORS}
    total = sum(values.values())
    if total <= 0:
        raise ValueError("At least one factor must have a positive importance.")
    rounded = {f: round(v / total, 3) for f, v in values.items()}
    biggest = max(FACTORS, key=lambda f: (rounded[f], -FACTORS.index(f)))
    rounded[biggest] = round(rounded[biggest] + 1 - sum(rounded.values()), 3)
    return rounded


def weights_from_importance(importance: dict[str, int]) -> dict[str, float]:
    """Slider importances (0-5 each) -> normalized weights."""
    return normalize_weights({f: float(importance.get(f, 0)) for f in FACTORS})


def importance_from_weights(weights: dict[str, float]) -> dict[str, int]:
    """Approximate 0-5 slider positions for stored weights (largest weight = 5)."""
    top = max(weights.values()) or 1.0
    return {f: round(5 * weights.get(f, 0.0) / top) for f in FACTORS}


# ---- Modes ------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Mode:
    key: str
    label: str
    description: str
    rule: str
    emphasis: dict[str, float]  # target weights blended with the student's weights
    alpha: float  # share of the emphasis in the final weights
    acceptable_only: bool = False
    requires_origin: bool = False
    strict_budget: bool = False
    exclude_poor_hygiene: bool = False
    quality_k_multiplier: float = 1.0
    uses_value_component: bool = False


MODES: dict[str, Mode] = {
    m.key: m
    for m in (
        Mode(
            "best_overall",
            "Best overall",
            "Your own balance of price, distance, quality, hygiene, environment and reviews.",
            "Score = your weights exactly (no emphasis).",
            {},
            0.0,
        ),
        Mode(
            "cheapest_acceptable",
            "Cheapest acceptable",
            "Lowest prices among places that students rate as acceptable.",
            "Hard: exclude places with >= 3 ratings averaging below 3/5 (adjusted). "
            "Weights = 70 % price + 30 % your weights.",
            {"price": 1.0},
            0.7,
            acceptable_only=True,
        ),
        Mode(
            "best_value",
            "Best value for money",
            "Good food at prices that suit your budget, using value-for-money ratings.",
            "Score = 60 % (35 % price + 30 % quality + 35 % value-for-money rating) "
            "+ 40 % your weights.",
            {"price": 0.35, "quality": 0.30, "value": 0.35},
            0.6,
            uses_value_component=True,
        ),
        Mode(
            "closest_acceptable",
            "Closest acceptable",
            "The nearest places students rate as acceptable. Needs a starting point.",
            "Hard: starting point required; exclude places with >= 3 ratings averaging below "
            "3/5 (adjusted). "
            "Weights = 70 % distance + 30 % your weights.",
            {"distance": 1.0},
            0.7,
            acceptable_only=True,
            requires_origin=True,
        ),
        Mode(
            "best_quality_within_budget",
            "Best quality within budget",
            "The best food you can get without exceeding your budget.",
            "Hard: no budget flexibility. Quality evidence shrunk twice as strongly. "
            "Weights = 60 % (60 % quality + 40 % reviews) + 40 % your weights.",
            {"quality": 0.6, "rating": 0.4},
            0.6,
            strict_budget=True,
            quality_k_multiplier=2.0,
        ),
        Mode(
            "hygiene_focused",
            "Hygiene-focused",
            "Places students and our team observed as cleaner. Not an official inspection.",
            "Hard: exclude places whose hygiene evidence (>= 3 ratings) averages below 3/5. "
            "Weights = 60 % hygiene + 40 % your weights.",
            {"hygiene": 1.0},
            0.6,
            exclude_poor_hygiene=True,
        ),
    )
}


def mode_weights(mode: Mode, user: dict[str, float]) -> dict[str, float]:
    """(1-alpha)·user + alpha·emphasis; ``value`` is an extra component only in best_value."""
    keys = (*FACTORS, "value")
    return {
        k: (1 - mode.alpha) * user.get(k, 0.0) + mode.alpha * mode.emphasis.get(k, 0.0)
        for k in keys
    }


# ---- Components -----------------------------------------------------------------------------


@dataclass
class Component:
    key: str
    value: float  # 0-1 used in the score
    status: Status
    confidence: float  # 0-1 evidence strength
    weight: float = 0.0
    contribution: float = 0.0
    details: dict[str, object] = field(default_factory=dict)


def shrink(
    stat: RatingStat,
    prior: float,
    k: float,
    extra: RatingStat = NO_RATINGS,
    extra_weight: float = 0.0,
) -> tuple[float, float, float]:
    """Bayesian average on the 1-5 scale -> (normalized 0-1, shrunk mean, effective n)."""
    n = stat.count + extra_weight * extra.count
    total = stat.total + extra_weight * extra.total
    mean = (total + k * prior) / (n + k)
    return (mean - 1) / 4, mean, n


def walk_minutes(distance_m: float, req: Request) -> float:
    return distance_m * req.detour_factor / req.walking_speed_mps / 60


def price_component(p: PlaceFeatures, req: Request, budget: float, cap: float) -> Component:
    affordable = sorted(x.price_bdt for x in p.prices if x.price_bdt <= cap)
    if not p.prices:
        return Component("price", 0.5, "estimated", 0.0, details={"reason": "no_known_prices"})
    share = sum(1 for x in p.prices if x.price_bdt <= budget) / len(p.prices)
    typical = affordable[len(affordable) // 2] if affordable else min(x.price_bdt for x in p.prices)
    cheapness = max(0.0, min(1.0, 1 - typical / cap))
    value = 0.6 * share + 0.4 * cheapness
    return Component(
        "price",
        value,
        "observed",
        1.0,
        details={
            "items_within_budget": sum(1 for x in p.prices if x.price_bdt <= budget),
            "known_price_items": len(p.prices),
            "typical_price_bdt": typical,
            "cheapest_bdt": min(x.price_bdt for x in p.prices),
            "budget_bdt": int(budget),
            "cap_bdt": int(cap),
        },
    )


def distance_component(distance_m: float | None, req: Request) -> Component:
    if not req.has_origin:
        return Component("distance", 0.0, "not_used", 0.0, details={"reason": "no_origin"})
    if distance_m is None:
        return Component("distance", 0.5, "estimated", 0.0, details={"reason": "no_coordinates"})
    minutes = walk_minutes(distance_m, req)
    value = 1 / (1 + (minutes / req.max_walk_minutes) ** 2)
    return Component(
        "distance",
        value,
        "observed",
        1.0,
        details={
            "straight_line_m": round(distance_m),
            "estimated_walk_minutes": max(1, math.ceil(minutes)),
            "method": "straight_line_estimate",
            "max_walk_minutes": req.max_walk_minutes,
        },
    )


def rating_component(
    key: str,
    stat: RatingStat,
    prior: float,
    k: float,
    obs: RatingStat = NO_RATINGS,
) -> Component:
    value, mean, n = shrink(stat, prior, k, obs, OBSERVATION_WEIGHT if obs.count else 0.0)
    status: Status = "observed" if n > 0 else "estimated"
    details: dict[str, object] = {
        "student_mean": round(stat.mean, 2) if stat.mean is not None else None,
        "student_count": stat.count,
        "shrunk_mean": round(mean, 2),
        "typical_mean": round(prior, 2),
    }
    if obs.count:
        details["team_mean"] = round(obs.mean or 0, 2)
        details["team_visits"] = obs.count
    return Component(key, value, status, n / (n + k), details=details)


# ---- Eligibility --------------------------------------------------------------------------------

EXCLUSION_REASONS = (
    "temporarily_closed",
    "no_known_price",
    "over_budget",
    "no_vegetarian_option",
    "no_location",
    "too_far",
    "not_acceptable",
    "poor_hygiene",
)


def budget_cap(req: Request, mode: Mode) -> float:
    flex = 0 if mode.strict_budget else req.flexibility_pct
    return req.budget_bdt * (1 + flex / 100)


def eligibility(
    p: PlaceFeatures, req: Request, mode: Mode, distance_m: float | None, priors: Priors
) -> str | None:
    """First failing hard filter (None = eligible). Order is fixed and documented."""
    if p.temporarily_closed:
        return "temporarily_closed"
    if not p.prices:
        if not req.include_unknown_prices:
            return "no_known_price"
    elif min(x.price_bdt for x in p.prices) > req.budget_bdt:
        # Budget: at least one confirmed item at or under the budget itself.
        return "over_budget"
    if req.vegetarian_only and not any(
        x.is_vegetarian and x.price_bdt <= budget_cap(req, mode) for x in p.prices
    ):
        return "no_vegetarian_option"
    if req.has_origin and req.strict_walk_limit:
        if distance_m is None:
            return "no_location"
        if walk_minutes(distance_m, req) > req.max_walk_minutes:
            return "too_far"
    if mode.acceptable_only:
        # Only places students actually rated poorly are removed; unrated or barely rated
        # places stay (with low confidence) -- missing evidence is not a bad rating.
        _, mean, n = shrink(p.overall, priors.overall, SHRINKAGE_K)
        if n >= MIN_EVIDENCE and mean < ACCEPTABLE_OVERALL:
            return "not_acceptable"
    if mode.exclude_poor_hygiene:
        _, mean, n = shrink(
            p.hygiene, priors.hygiene, SHRINKAGE_K, p.obs_hygiene, OBSERVATION_WEIGHT
        )
        if n >= POOR_HYGIENE_MIN_EVIDENCE and mean < POOR_HYGIENE:
            return "poor_hygiene"
    return None


# ---- Scoring ---------------------------------------------------------------------------------


@dataclass
class Scored:
    place: PlaceFeatures
    score: float
    confidence: float
    components: dict[str, Component]
    weights: dict[str, float]
    explanation: dict[str, object]


def score_place(
    p: PlaceFeatures,
    req: Request,
    mode: Mode,
    priors: Priors,
    distance_m: float | None,
) -> Scored:
    k = SHRINKAGE_K
    budget = float(req.budget_bdt)
    cap = budget_cap(req, mode)
    comps: dict[str, Component] = {
        "price": price_component(p, req, budget, cap),
        "distance": distance_component(distance_m, req),
        # Food quality: food-quality and taste ratings together (taste is part of quality).
        "quality": rating_component(
            "quality",
            RatingStat(p.food_quality.total + p.taste.total, p.food_quality.count + p.taste.count),
            priors.food_quality,
            k * mode.quality_k_multiplier,
        ),
        "hygiene": rating_component("hygiene", p.hygiene, priors.hygiene, k, p.obs_hygiene),
        "environment": rating_component(
            "environment", p.environment, priors.environment, k, p.obs_environment
        ),
        "rating": rating_component(
            "rating", p.overall, priors.overall, k * mode.quality_k_multiplier
        ),
    }
    if mode.uses_value_component:
        comps["value"] = rating_component("value", p.value, priors.value, k)
    weights = mode_weights(mode, req.weights)
    if not mode.uses_value_component:
        weights.pop("value", None)
    # Distance unavailable (no starting point): redistribute its weight proportionally.
    if comps["distance"].status == "not_used":
        weights = _redistribute(weights, "distance")
    score = 0.0
    evidence = 0.0
    evidence_weight = 0.0
    for key, comp in comps.items():
        comp.weight = round(weights.get(key, 0.0), 4)
        comp.contribution = comp.weight * comp.value
        score += comp.contribution
        if key in RATING_COMPONENTS:
            evidence += comp.weight * comp.confidence
            evidence_weight += comp.weight
    score = max(0.0, min(1.0, score))
    # Confidence = how strongly ratings back the subjective factors (price and distance are
    # stored facts). A place nobody rated has confidence 0 whatever its price or distance.
    confidence = evidence / evidence_weight if evidence_weight else 1.0
    return Scored(p, score, confidence, comps, weights, {})


def _redistribute(weights: dict[str, float], drop: str) -> dict[str, float]:
    rest = {k: v for k, v in weights.items() if k != drop}
    total = sum(rest.values())
    if total <= 0:
        return {**dict.fromkeys(weights, 0.0)}
    return {**{k: v / total for k, v in rest.items()}, drop: 0.0}


def confidence_label(confidence: float) -> str:
    if confidence >= HIGH_CONFIDENCE:
        return "high"
    return "medium" if confidence >= LOW_CONFIDENCE else "low"


@dataclass
class Ranking:
    items: list[Scored]
    excluded: dict[str, int]
    candidates: int


def rank(
    places: list[PlaceFeatures],
    req: Request,
    mode: Mode,
    priors: Priors,
    distances: Mapping[str, float | None],
) -> Ranking:
    """Filter, score and order deterministically (score, confidence, name, key)."""
    excluded = dict.fromkeys(EXCLUSION_REASONS, 0)
    scored: list[Scored] = []
    for p in places:
        reason = eligibility(p, req, mode, distances.get(p.key), priors)
        if reason:
            excluded[reason] += 1
            continue
        s = score_place(p, req, mode, priors, distances.get(p.key))
        s.explanation = explain(s, req, mode)
        scored.append(s)
    scored.sort(
        key=lambda s: (
            -round(s.score, 6),
            -round(s.confidence, 6),
            s.place.name.lower(),
            s.place.key,
        )
    )
    return Ranking(scored, excluded, len(places))


# ---- Explanations (only from stored data) --------------------------------------------------------

LABELS = {
    "price": "Price",
    "distance": "Distance",
    "quality": "Food quality",
    "hygiene": "Hygiene",
    "environment": "Environment",
    "rating": "Student reviews",
    "value": "Value for money",
}


def _count(n: object, one: str) -> str:
    n_int = round(float(n))  # type: ignore[arg-type]
    return f"{n_int} {one}{'' if n_int == 1 else 's'}"


def explain(s: Scored, req: Request, mode: Mode) -> dict[str, object]:
    c = s.components
    reasons: list[str] = []
    missing: list[str] = []

    price = c["price"]
    if price.details.get("reason") == "no_known_prices":
        price_text = "No confirmed prices yet, so price counts as neutral (included on request)."
        missing.append("prices")
    else:
        d = price.details
        price_text = (
            f"{d['items_within_budget']} of {d['known_price_items']} priced items cost "
            f"Tk {d['budget_bdt']} or less; a typical affordable item is "
            f"Tk {d['typical_price_bdt']}."
        )

    dist = c["distance"]
    if dist.status == "not_used":
        distance_text = "Distance not used: choose your location or an area to include it."
        basis = "none"
    elif dist.details.get("reason") == "no_coordinates":
        distance_text = (
            "This place's location has not been surveyed, so distance counts as neutral."
        )
        missing.append("location")
        basis = "none"
    else:
        d = dist.details
        distance_text = (
            f"About {d['straight_line_m']} m away in a straight line, roughly "
            f"{d['estimated_walk_minutes']} min on foot (estimate, not a walking route)."
        )
        basis = "straight_line_estimate"

    def rating_text(comp: Component, label: str, unit: str = "rating") -> str:
        d = comp.details
        parts: list[str] = []
        if d.get("student_count"):
            parts.append(f"students {d['student_mean']}/5 from {_count(d['student_count'], unit)}")
        if d.get("team_visits"):
            parts.append(
                f"team checklist {d['team_mean']}/5 from {_count(d['team_visits'], 'visit')}"
            )
        if not parts:
            missing.append(label.lower())
            return (
                f"{label}: no ratings yet, so a typical value ({d['typical_mean']}/5) "
                "is used with low confidence."
            )
        note = (
            " Few ratings, so it is pulled toward typical."
            if comp.confidence < LOW_CONFIDENCE
            else ""
        )
        return f"{label}: {'; '.join(parts)} (adjusted {d['shrunk_mean']}/5).{note}"

    quality_text = rating_text(c["quality"], "Food quality", "food-quality/taste rating")
    hygiene_text = rating_text(c["hygiene"], "Hygiene") + (
        " Student impressions and our team's checklist, not an official inspection."
    )
    environment_text = rating_text(c["environment"], "Environment")
    reviews_text = rating_text(c["rating"], "Overall reviews", "review")

    # Main reasons: the components contributing most above an average (0.5) component.
    lifts = sorted(
        (
            (k, comp.weight * (comp.value - 0.5))
            for k, comp in c.items()
            if comp.status != "not_used"
        ),
        key=lambda kv: -kv[1],
    )
    for key, lift in lifts[:2]:
        if lift > 0.01:
            reasons.append(_reason(key, c[key]))
    weakest = lifts[-1] if lifts else None
    caution = f"Weaker on {LABELS[weakest[0]].lower()}." if weakest and weakest[1] < -0.02 else None
    summary = (
        f"Recommended mainly for {' and '.join(r.split(':')[0].lower() for r in reasons)}."
        if reasons
        else "A balanced match for your preferences, without one standout factor."
    )
    if mode.key != "best_overall":
        summary += f" ({mode.label} mode.)"
    return {
        "summary": summary,
        "reasons": reasons,
        "caution": caution,
        "price": price_text,
        "distance": distance_text,
        "distance_basis": basis,
        "quality": quality_text,
        "hygiene": hygiene_text,
        "environment": environment_text,
        "reviews": reviews_text,
        "missing": sorted(set(missing)),
        "confidence": confidence_label(s.confidence),
    }


def _reason(key: str, comp: Component) -> str:
    d = comp.details
    if key == "price":
        return (
            f"Prices: {d.get('items_within_budget')} items within your "
            f"Tk {d.get('budget_bdt')} budget"
        )
    if key == "distance":
        return f"Distance: about {d.get('estimated_walk_minutes')} min walk (estimate)"
    if key in ("quality", "hygiene", "environment", "rating", "value"):
        return f"{LABELS[key]}: {d.get('shrunk_mean')}/5 adjusted for the number of ratings"
    return LABELS.get(key, key)
