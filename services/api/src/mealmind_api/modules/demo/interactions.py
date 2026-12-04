"""Deterministic SYNTHETIC recommendation interactions for the demo world (pure, no database).

~10,000 logged impressions (1,000 sessions x 10 places) by the 250 synthetic students over the
80 fictional places, with clicks, visit intentions, favourites and positive/negative feedback.
Every number below is an ENGINEERING ASSUMPTION (docs/SYNTHETIC_DATA.md §7), not a measurement
of real DU students; nothing here is a real interaction or survey response.

Behavioural model
-----------------
Each student gets hidden traits (separate seeded stage, so the base demo world is unchanged):

* ``true_weights`` -- revealed preferences scattered around the STATED weights stored in their
  preference profile and tilted by a population-wide stated-vs-revealed gap
  (``REVEALED_TILT``: in behaviour, price and walking distance matter more, and hygiene and
  environment less, than students state). This gap is an ASSUMPTION modelled on the general
  survey-research finding that stated importance overweights socially desirable attributes; it
  is NOT a MealMind finding, and it is the main structure a learned ranker can discover beyond
  the weighted formula (docs/ML_EVALUATION.md §6);
* ``category_affinity`` -- a taste for some kinds of place (tea stalls, cafés, ...), partly
  explained by the archetype, partly individual;
* ``price_steepness`` / ``walk_tolerance`` -- how sharply affordability and walking time
  matter (non-linear, unlike the linear weighted score);
* ``habit`` -- how much a favourite place keeps attracting them;
* ``click_threshold`` -- how picky they are.

``expected_utility`` combines these with the hidden place attributes of the base world. It is
the ground truth for offline evaluation and is never visible to any ranking method.

Logging policy: what students were SHOWN comes from the Phase 6 weighted engine
(``weighted-v1.0``, best overall mode, the student's stated weights) with 3 of 10 slots filled
by uniformly random eligible places at uniformly random positions (exploration), as a
production system would log it; the exploration slots make position bias estimable.
Students examine positions with decreasing probability (position bias), click when the place
appeals to them, and sometimes mark a visit intention, save a favourite or give feedback.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, time, timedelta
from typing import Any

from mealmind_api.modules.demo import generator as g
from mealmind_api.modules.recommendations import scoring as sc

INTERACTIONS_VERSION = "1.0.0"
SESSIONS = 1_000
SLATE_SIZE = 10
EXPLORATION_SLOTS = 3
WINDOW_DAYS = 84
LOGGING_POLICY = f"{sc.ALGORITHM_VERSION}+explore{EXPLORATION_SLOTS}of{SLATE_SIZE}"
CATEGORIES = ("canteen", "hall-dining", "restaurant", "cafe", "tong-shop", "street-food")
# Archetype -> typical category taste (individual noise is added on top).
ARCHETYPE_TASTE: dict[str, dict[str, float]] = {
    "budget_first": {"tong-shop": 0.35, "street-food": 0.3, "canteen": 0.25, "restaurant": -0.35,
                     "cafe": -0.35},
    "nearby_first": {"canteen": 0.25, "hall-dining": 0.25, "restaurant": -0.1},
    "quality_seeker": {"restaurant": 0.45, "cafe": 0.3, "tong-shop": -0.3, "hall-dining": -0.3},
    "hygiene_conscious": {"cafe": 0.35, "restaurant": 0.25, "street-food": -0.5,
                          "tong-shop": -0.35},
    "balanced": {},
}  # fmt: skip
AFFINITY_SCALE = 0.16
# Population-wide multiplier on stated weights in actual behaviour (see module docstring).
REVEALED_TILT = {
    "price": 1.35,
    "distance": 1.35,
    "quality": 1.0,
    "hygiene": 0.7,
    "environment": 0.75,
    "rating": 1.0,
}
HABIT_SCALE = 0.12
# Appeal at which an examined place is clicked half the time (calibrated so that roughly one in
# five impressions is clicked, with strong position bias).
CLICK_PIVOT = 0.78
# Graded relevance of an impression (the strongest event wins; negative feedback -> 0).
EVENT_GAIN = {"click": 1, "helpful": 2, "visit_intent": 2, "save": 3}
NEGATIVE_EVENTS = ("not_helpful", "too_expensive", "too_far", "dismiss")


@dataclass(frozen=True)
class Traits:
    student_ref: str
    true_weights: dict[str, float]
    category_affinity: dict[str, float]
    price_steepness: float
    walk_tolerance_min: float
    habit: float
    click_threshold: float


@dataclass(frozen=True)
class Context:
    origin_slug: str
    latitude: float
    longitude: float
    budget_bdt: int
    max_walk_minutes: int
    vegetarian_only: bool


@dataclass
class GImpression:
    position: int
    place_ref: str
    source: str  # "engine" | "explore"
    engine_score: float
    events: list[str] = field(default_factory=list)

    @property
    def label(self) -> int:
        if any(e in NEGATIVE_EVENTS for e in self.events):
            return 0
        return max((EVENT_GAIN.get(e, 0) for e in self.events), default=0)


@dataclass
class GSession:
    ref: str
    student_ref: str
    created_at: datetime
    context: Context
    impressions: list[GImpression]


@dataclass
class GFavorite:
    student_ref: str
    place_ref: str
    created_at: datetime


@dataclass
class InteractionSet:
    version: str
    seed: int
    logging_policy: str
    traits: dict[str, Traits]  # hidden ground truth: never stored in the database or shown
    sessions: list[GSession]
    favorites: list[GFavorite]

    def counts(self) -> dict[str, int]:
        events: dict[str, int] = {}
        for s in self.sessions:
            for imp in s.impressions:
                for e in imp.events:
                    events[e] = events.get(e, 0) + 1
        return {
            "sessions": len(self.sessions),
            "impressions": sum(len(s.impressions) for s in self.sessions),
            "favorites": len(self.favorites),
            **{f"events_{k}": v for k, v in sorted(events.items())},
        }

    def content_hash(self) -> str:
        payload = json.dumps(
            {
                "version": self.version,
                "seed": self.seed,
                "sessions": [asdict(s) for s in self.sessions],
                "favorites": [asdict(f) for f in self.favorites],
            },
            sort_keys=True,
            default=str,
        ).encode()
        return hashlib.sha256(payload).hexdigest()


# ---- Ground truth -----------------------------------------------------------------------------


def typical_price(prices: tuple[sc.MenuPrice, ...], budget: float) -> float | None:
    """Median of the items within 120 % of the budget, else the cheapest item."""
    if not prices:
        return None
    within = sorted(p.price_bdt for p in prices if p.price_bdt <= budget * 1.2)
    if within:
        return float(within[len(within) // 2])
    return float(min(p.price_bdt for p in prices))


def walk_minutes(distance_m: float) -> float:
    return distance_m * 1.3 / 1.25 / 60


def expected_utility(
    traits: Traits,
    place: g.GPlace,
    ctx: Context,
    prices: tuple[sc.MenuPrice, ...],
) -> float:
    """Hidden appeal of ``place`` to the student in this context (ground truth, no noise)."""
    w = traits.true_weights
    t = typical_price(prices, ctx.budget_bdt)
    ratio = (t if t is not None else ctx.budget_bdt) / max(ctx.budget_bdt, 1)
    price_fit = 1 / (1 + math.exp(traits.price_steepness * (ratio - 0.8)))
    minutes = walk_minutes(
        g.distance_m(ctx.latitude, ctx.longitude, place.latitude, place.longitude)
    )
    near = math.exp(-((minutes / traits.walk_tolerance_min) ** 1.6))
    reputation = 0.5 * place.popularity + 0.5 * place.quality
    return (
        w["price"] * price_fit
        + w["distance"] * near
        + w["quality"] * place.quality
        + w["hygiene"] * place.hygiene
        + w["environment"] * place.environment
        + w["rating"] * reputation
        + AFFINITY_SCALE * traits.category_affinity.get(place.category, 0.0)
    )


def _traits(world: g.DemoWorld) -> dict[str, Traits]:
    rng = g.stage_rng(world.seed, "interactions:traits")
    out: dict[str, Traits] = {}
    for st in world.students:
        raw = {
            k: rng.gammavariate(max(0.05, st.weights[k] * REVEALED_TILT[k] * 25), 1)
            for k in g.WEIGHT_KEYS
        }
        total = sum(raw.values())
        taste = ARCHETYPE_TASTE.get(st.archetype, {})
        affinity = {
            c: g.clamp(taste.get(c, 0.0) + rng.gauss(0, 0.45), -1.0, 1.0) for c in CATEGORIES
        }
        out[st.ref] = Traits(
            student_ref=st.ref,
            true_weights={k: round(v / total, 4) for k, v in raw.items()},
            category_affinity={c: round(v, 4) for c, v in affinity.items()},
            price_steepness=round(rng.uniform(3.0, 9.0), 3),
            walk_tolerance_min=round(st.max_walk_minutes * math.exp(rng.gauss(0, 0.25)), 2),
            habit=round(rng.uniform(0, 1), 3),
            click_threshold=round(rng.gauss(0.0, 0.035), 4),
        )
    return out


# ---- Generation ---------------------------------------------------------------------------------


def place_prices(world: g.DemoWorld) -> dict[str, tuple[sc.MenuPrice, ...]]:
    out: dict[str, list[sc.MenuPrice]] = {}
    for item in world.menu_items:
        if item.is_available and item.current_price_bdt is not None:
            out.setdefault(item.place_ref, []).append(
                sc.MenuPrice(item.current_price_bdt, item.is_vegetarian)
            )
    return {k: tuple(sorted(v, key=lambda x: x.price_bdt)) for k, v in out.items()}


def _sigmoid(x: float) -> float:
    return 1 / (1 + math.exp(-x))


def _session_counts(rng: random.Random, n_students: int, total: int) -> list[int]:
    raw = [math.exp(rng.gauss(0, 0.6)) for _ in range(n_students)]
    scale = total / sum(raw)
    counts = [max(1, round(r * scale)) for r in raw]
    k = 0
    while sum(counts) != total and k < 100_000:
        j = k % n_students
        if sum(counts) > total and counts[j] > 1:
            counts[j] -= 1
        elif sum(counts) < total:
            counts[j] += 1
        k += 1
    return counts


def generate_interactions(
    world: g.DemoWorld,
    reference: g.Reference,
    *,
    sessions: int = SESSIONS,
    seed: int | None = None,
) -> InteractionSet:
    """Simulate logged recommendation sessions. Deterministic for (world, reference, seed)."""
    # Imported here: evaluation imports this package's generator (avoid an import cycle).
    from mealmind_api.modules.recommendations import evaluation as ev

    seed = world.seed if seed is None else seed
    rng = g.stage_rng(seed, "interactions:sessions")
    traits = _traits(world)
    area_xy = {a.slug: (a.latitude, a.longitude) for a in reference.areas}
    hubs = [a.slug for a in reference.areas if a.slug in g.HUB_SLUGS]
    places = {p.ref: p for p in world.places}
    prices = place_prices(world)
    agg = ev._aggregates(world)
    priors = ev._priors(agg)
    features = ev._features(world, agg, {})  # what the production engine sees (all reviews)
    best = sc.MODES["best_overall"]
    counts = _session_counts(rng, len(world.students), sessions)
    as_of = datetime.combine(world.as_of, time(6, 0), UTC)

    out_sessions: list[GSession] = []
    favorites: dict[tuple[str, str], GFavorite] = {}
    n = 0
    for student, n_sessions in zip(world.students, counts, strict=True):
        tr = traits[student.ref]
        offsets = sorted(rng.sample(range(WINDOW_DAYS * 24 * 6), n_sessions), reverse=True)
        for offset in offsets:
            n += 1
            created = as_of - timedelta(minutes=10 * offset)
            origin = student.home_area_slug if rng.random() < 0.7 else rng.choice(hubs)
            lat, lon = area_xy[origin]
            budget = student.budget_bdt
            if rng.random() < 0.25:
                budget = int(round(budget * rng.choice((0.75, 1.25, 1.5)) / 5) * 5)
            ctx = Context(
                origin, lat, lon, budget, student.max_walk_minutes, student.vegetarian_only
            )
            req = sc.Request(
                weights=dict(student.weights),
                budget_bdt=budget,
                max_walk_minutes=student.max_walk_minutes,
                vegetarian_only=student.vegetarian_only,
                has_origin=True,
            )
            distances: dict[str, float | None] = {
                f.key: g.distance_m(lat, lon, f.latitude, f.longitude)
                for f in features
                if f.latitude is not None and f.longitude is not None
            }
            ranking = sc.rank(features, req, best, priors, distances)
            ranked = [(s.place.key, s.score) for s in ranking.items]
            if not ranked:
                continue
            n_engine = min(len(ranked), SLATE_SIZE - EXPLORATION_SLOTS)
            slate = [(k, sc_, "engine") for k, sc_ in ranked[:n_engine]]
            rest = ranked[n_engine:]
            explore = rng.sample(rest, min(len(rest), SLATE_SIZE - n_engine))
            for k, sc_ in explore:
                # Uniformly random position (including the first): needed to estimate position
                # bias from these slots (mealmind_ml.evaluation.propensity).
                slate.insert(rng.randint(0, len(slate)), (k, sc_, "explore"))
            impressions: list[GImpression] = []
            for pos, (ref, score, source) in enumerate(slate, start=1):
                imp = GImpression(pos, ref, source, round(score, 5))
                place = places[ref]
                u = expected_utility(tr, place, ctx, prices.get(ref, ()))
                if (student.ref, ref) in favorites:
                    u += HABIT_SCALE * tr.habit
                examine = 0.95 / pos**0.6
                if rng.random() < examine:
                    margin = u - CLICK_PIVOT - tr.click_threshold
                    if rng.random() < _sigmoid(12 * margin):
                        imp.events.append("click")
                        if rng.random() < _sigmoid(14 * (margin - 0.06)):
                            imp.events.append("visit_intent")
                            if (student.ref, ref) not in favorites and rng.random() < _sigmoid(
                                16 * (margin - 0.14)
                            ):
                                imp.events.append("save")
                                favorites[(student.ref, ref)] = GFavorite(
                                    student.ref, ref, created + timedelta(minutes=pos)
                                )
                        if margin > 0.04 and rng.random() < 0.3:
                            imp.events.append("helpful")
                        elif (
                            margin < -0.02
                            and "visit_intent" not in imp.events
                            and rng.random() < 0.4
                        ):
                            imp.events.append("not_helpful")
                    elif rng.random() < 0.1:
                        t = typical_price(prices.get(ref, ()), budget) or budget
                        d = distances.get(ref) or 0.0
                        if t / budget > 0.9:
                            imp.events.append("too_expensive")
                        elif walk_minutes(d) > tr.walk_tolerance_min * 1.2:
                            imp.events.append("too_far")
                        else:
                            imp.events.append("dismiss")
                impressions.append(imp)
            out_sessions.append(GSession(f"DEMO-RS{n:04d}", student.ref, created, ctx, impressions))
    return InteractionSet(
        version=INTERACTIONS_VERSION,
        seed=seed,
        logging_policy=LOGGING_POLICY,
        traits=traits,
        sessions=out_sessions,
        favorites=sorted(favorites.values(), key=lambda f: (f.created_at, f.student_ref)),
    )


def summary(interactions: InteractionSet) -> dict[str, Any]:
    imps = [i for s in interactions.sessions for i in s.impressions]
    clicks = [i for i in imps if "click" in i.events]
    by_pos: dict[int, list[int]] = {}
    for i in imps:
        by_pos.setdefault(i.position, []).append(1 if "click" in i.events else 0)
    labels = {str(k): sum(1 for i in imps if i.label == k) for k in range(4)}
    explore = [i for i in imps if i.source == "explore"]
    return {
        "version": interactions.version,
        "seed": interactions.seed,
        "logging_policy": interactions.logging_policy,
        "counts": interactions.counts(),
        "students_with_sessions": len({s.student_ref for s in interactions.sessions}),
        "click_through_rate": round(len(clicks) / len(imps), 4) if imps else 0.0,
        "ctr_by_position": {str(p): round(sum(v) / len(v), 4) for p, v in sorted(by_pos.items())},
        "ctr_engine_vs_explore": {
            "engine": round(
                sum("click" in i.events for i in imps if i.source == "engine")
                / max(1, len(imps) - len(explore)),
                4,
            ),
            "explore": round(sum("click" in i.events for i in explore) / max(1, len(explore)), 4),
        },
        "label_distribution": labels,
    }
