"""Offline evaluation of the weighted engine on the SYNTHETIC demo world (no database writes).

Protocol (docs/RECOMMENDATIONS.md §9):

* World: ``demo.generator.generate(reference, seed)`` -- the same deterministic world as
  ``make seed-demo``. Its latent appeal of each place to each student
  (``generator.latent_utility``) is the ground truth; the engine never sees it.
* What every method sees: menu prices, coordinates, published reviews and team observations,
  as stored. For each evaluated student, their OWN reviews are removed from the aggregates
  (leave-one-student-out) so the method cannot read the answer from the student's ratings.
* Candidate set: identical for every method -- the hard filters of ``best_overall`` (open,
  budget, etc.) for that student, so methods differ only in ordering.
* Relevance: places in the top 10 % (at least 3) of the student's true appeal are relevant;
  graded gains for NDCG are appeal quartiles within the candidate set (0-3).
* Methods: weighted engine with the student's own preference weights ("personalised"), with
  cohort default weights ("cold start", no personal weights), nearest, cheapest,
  highest-rated (raw mean, then count), and a seeded random order.
* Metrics @5 and @10: Precision, Recall, NDCG, plus MRR; means with 95 % bootstrap intervals
  over students (seeded).

Results are SYNTHETIC: they check that the pipeline behaves sensibly; they are not evidence of
real-world recommendation quality (the ground truth comes from the same generator family as the
data, which favours methods that use similar signals).
"""

from __future__ import annotations

import math
import random
from collections.abc import Mapping
from typing import Any

from mealmind_api.modules.demo import generator as g
from mealmind_api.modules.recommendations import scoring as sc

KS = (5, 10)
METHODS = ("weighted_personal", "weighted_cohort", "nearest", "cheapest", "highest_rated", "random")


def _aggregates(world: g.DemoWorld) -> dict[str, dict[str, list[float]]]:
    agg: dict[str, dict[str, list[float]]] = {}
    for r in world.reviews:
        if r.status != "published":
            continue
        dims = agg.setdefault(r.place_ref, {})
        for dim, value in (
            ("overall", r.rating_overall),
            ("food_quality", r.rating_food_quality),
            ("taste", r.rating_taste),
            ("hygiene", r.rating_hygiene),
            ("environment", r.rating_environment),
            ("value", r.rating_value),
        ):
            if value is not None:
                cell = dims.setdefault(dim, [0.0, 0])
                cell[0] += value
                cell[1] += 1
    return agg


def _features(
    world: g.DemoWorld,
    agg: dict[str, dict[str, list[float]]],
    own: dict[str, dict[str, int | None]],
) -> list[sc.PlaceFeatures]:
    prices: dict[str, list[sc.MenuPrice]] = {}
    for item in world.menu_items:
        if item.is_available and item.current_price_bdt is not None:
            prices.setdefault(item.place_ref, []).append(
                sc.MenuPrice(item.current_price_bdt, item.is_vegetarian)
            )
    obs: dict[str, list[list[float]]] = {}
    for o in world.observations:
        cell = obs.setdefault(o.place_ref, [[0.0, 0], [0.0, 0]])
        cell[0][0] += o.hygiene_rating
        cell[0][1] += 1
        cell[1][0] += o.environment_rating
        cell[1][1] += 1
    out = []
    for p in world.places:
        dims = agg.get(p.ref, {})
        mine = own.get(p.ref, {})

        def stat(
            dim: str, dims: dict[str, list[float]] = dims, mine: dict[str, Any] = mine
        ) -> sc.RatingStat:
            total, count = dims.get(dim, [0.0, 0])
            if mine.get(dim) is not None:  # leave-one-student-out
                total -= float(mine[dim])
                count -= 1
            return sc.RatingStat(total, int(count))

        (hs, hc), (es, ec) = obs.get(p.ref, [[0.0, 0], [0.0, 0]])
        out.append(
            sc.PlaceFeatures(
                key=p.ref,
                name=p.name,
                prices=tuple(sorted(prices.get(p.ref, []), key=lambda x: x.price_bdt)),
                unknown_price_items=0,
                latitude=p.latitude,
                longitude=p.longitude,
                overall=stat("overall"),
                food_quality=stat("food_quality"),
                taste=stat("taste"),
                hygiene=stat("hygiene"),
                environment=stat("environment"),
                value=stat("value"),
                obs_hygiene=sc.RatingStat(hs, int(hc)),
                obs_environment=sc.RatingStat(es, int(ec)),
                temporarily_closed=p.status != "active",
            )
        )
    return out


def _priors(agg: dict[str, dict[str, list[float]]]) -> sc.Priors:
    def mean(*dims: str) -> float:
        total = sum(agg[p][d][0] for p in agg for d in dims if d in agg[p])
        count = sum(agg[p][d][1] for p in agg for d in dims if d in agg[p])
        return sc.prior_mean(total, int(count))

    return sc.Priors(
        overall=mean("overall"),
        food_quality=mean("food_quality", "taste"),
        hygiene=mean("hygiene"),
        environment=mean("environment"),
        value=mean("value"),
    )


def ndcg(ranked: list[str], gains: Mapping[str, float], k: int) -> float:
    dcg = sum((2 ** gains.get(x, 0) - 1) / math.log2(i + 2) for i, x in enumerate(ranked[:k]))
    ideal = sorted(gains.values(), reverse=True)[:k]
    idcg = sum((2**gn - 1) / math.log2(i + 2) for i, gn in enumerate(ideal))
    return dcg / idcg if idcg else 0.0


def _bootstrap(values: list[float], rng: random.Random, n: int = 1000) -> tuple[float, float]:
    means = sorted(sum(rng.choice(values) for _ in values) / len(values) for _ in range(n))
    return means[int(0.025 * n)], means[int(0.975 * n) - 1]


def typical(f: sc.PlaceFeatures, budget: int) -> float:
    affordable = [x.price_bdt for x in f.prices if x.price_bdt <= budget]
    return affordable[len(affordable) // 2] if affordable else 1e9


def evaluate(world: g.DemoWorld, reference: g.Reference, *, seed: int = 7) -> dict[str, Any]:
    area_xy = {a.slug: (a.latitude, a.longitude) for a in reference.areas}
    medians = g.place_median_price(world)
    agg = _aggregates(world)
    priors = _priors(agg)
    places = {p.ref: p for p in world.places}
    own_reviews: dict[str, dict[str, dict[str, int | None]]] = {}
    for r in world.reviews:
        if r.status == "published":
            own_reviews.setdefault(r.student_ref, {})[r.place_ref] = {
                "overall": r.rating_overall,
                "food_quality": r.rating_food_quality,
                "taste": r.rating_taste,
                "hygiene": r.rating_hygiene,
                "environment": r.rating_environment,
                "value": r.rating_value,
            }
    rng = random.Random(seed)  # noqa: S311 - evaluation, not security
    best = sc.MODES["best_overall"]
    scores: dict[str, dict[str, list[float]]] = {m: {} for m in METHODS}
    evaluated = 0
    candidate_sizes: list[int] = []
    for student in world.students:
        home = area_xy[student.home_area_slug]
        features = _features(world, agg, own_reviews.get(student.ref, {}))
        distances = {
            f.key: g.distance_m(home[0], home[1], f.latitude, f.longitude)
            for f in features
            if f.latitude is not None and f.longitude is not None
        }
        base: dict[str, Any] = {
            "budget_bdt": student.budget_bdt,
            "flexibility_pct": sc.DEFAULT_FLEXIBILITY_PCT,
            "max_walk_minutes": student.max_walk_minutes,
            "vegetarian_only": False,
            "has_origin": True,
        }
        personal = sc.Request(weights=dict(student.weights), **base)
        cohort = sc.Request(weights=dict(sc.COHORT_DEFAULT_WEIGHTS), **base)
        eligible = [
            f
            for f in features
            if sc.eligibility(f, personal, best, distances.get(f.key), priors) is None
        ]
        if len(eligible) < 10:
            continue
        evaluated += 1
        candidate_sizes.append(len(eligible))
        utility = {
            f.key: g.latent_utility(
                student, places[f.key], distances[f.key], medians.get(f.key, 60.0)
            )
            for f in eligible
        }
        order = sorted(utility, key=lambda k: -utility[k])
        n_rel = max(3, round(0.1 * len(order)))
        relevant = set(order[:n_rel])
        gains = {k: 3 - min(3, 4 * i // len(order)) for i, k in enumerate(order)}

        rankings: dict[str, list[str]] = {
            "weighted_personal": [
                x.place.key for x in sc.rank(eligible, personal, best, priors, distances).items
            ],
            "weighted_cohort": [
                x.place.key for x in sc.rank(eligible, cohort, best, priors, distances).items
            ],
            "nearest": [f.key for f in sorted(eligible, key=lambda f: (distances[f.key], f.key))],
            "cheapest": [
                f.key
                for f in sorted(eligible, key=lambda f: (typical(f, student.budget_bdt), f.key))
            ],
            "highest_rated": [
                f.key
                for f in sorted(
                    eligible, key=lambda f: (-(f.overall.mean or 0), -f.overall.count, f.key)
                )
            ],
            "random": rng.sample([f.key for f in eligible], len(eligible)),
        }
        for method, ranked in rankings.items():
            cell = scores[method]
            for k in KS:
                hits = sum(1 for x in ranked[:k] if x in relevant)
                cell.setdefault(f"precision@{k}", []).append(hits / k)
                cell.setdefault(f"recall@{k}", []).append(hits / len(relevant))
                cell.setdefault(f"ndcg@{k}", []).append(ndcg(ranked, gains, k))
            first = next((i for i, x in enumerate(ranked, 1) if x in relevant), None)
            cell.setdefault("mrr", []).append(1 / first if first else 0.0)
    boot = random.Random(seed + 1)  # noqa: S311
    results = {
        method: {
            metric: {
                "mean": round(sum(vals) / len(vals), 4),
                "ci95": [round(v, 4) for v in _bootstrap(vals, boot)],
            }
            for metric, vals in cell.items()
        }
        for method, cell in scores.items()
    }
    return {
        "dataset": "synthetic demo world (NOT real students)",
        "generator_version": world.version,
        "seed": world.seed,
        "algorithm_version": sc.ALGORITHM_VERSION,
        "students_evaluated": evaluated,
        "students_total": len(world.students),
        "median_candidates": sorted(candidate_sizes)[len(candidate_sizes) // 2]
        if candidate_sizes
        else 0,
        "relevance": "top 10% (min 3) of latent appeal among eligible places",
        "metrics": results,
    }


def markdown(report: dict[str, Any]) -> str:
    metrics = ("ndcg@5", "ndcg@10", "precision@5", "precision@10", "recall@10", "mrr")
    lines = [
        "# Recommendation evaluation — SYNTHETIC data",
        "",
        f"Generator {report['generator_version']} (seed {report['seed']}), engine "
        f"{report['algorithm_version']}; {report['students_evaluated']} of "
        f"{report['students_total']} synthetic students with at least 10 eligible places "
        f"(median {report['median_candidates']} candidates). Relevance: {report['relevance']}.",
        "",
        "**Not evidence of real-world accuracy** — see docs/RECOMMENDATIONS.md §9.",
        "",
        "| Method | " + " | ".join(metrics) + " |",
        "| --- | " + " | ".join("---" for _ in metrics) + " |",
    ]
    for method, cell in report["metrics"].items():
        row = []
        for m in metrics:
            v = cell[m]
            row.append(f"{v['mean']:.3f} [{v['ci95'][0]:.3f}, {v['ci95'][1]:.3f}]")
        lines.append(f"| {method} | " + " | ".join(row) + " |")
    return "\n".join(lines) + "\n"
