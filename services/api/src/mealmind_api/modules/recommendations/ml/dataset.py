"""Learning-to-rank datasets from the SYNTHETIC demo world and its logged interactions.

Two kinds of evaluation instances are built (docs/ML_EVALUATION.md §2):

* ``SessionInstance`` -- one logged recommendation session: the 10 places a student was shown,
  their observed graded labels (0 ignored/negative, 1 click, 2 visit intention or helpful,
  3 saved) and features computed from the student's history BEFORE that session. Training
  uses these rows; "logged-session" evaluation re-ranks held-out slates. This protocol also
  works on real data.
* ``RankInstance`` -- one student and ALL places eligible for their usual request (home area,
  own budget), with ground-truth relevance from the simulator's hidden expected utility.
  Possible only on synthetic data (real students have no observable "true appeal").

Leakage controls (tested in tests/test_ml_pipeline.py):

* students are split train / validation / test; validation and test students contribute no
  training rows and no popularity counts;
* review aggregates exclude the scored student's own reviews (leave-one-student-out);
* history features only use sessions strictly earlier than the scored session;
* warm-start ranking instances exclude every place the student interacted with in the history
  window, so no student-place pair is both an input and an evaluation target.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from numpy.typing import NDArray

from mealmind_api.modules.demo import generator as g
from mealmind_api.modules.demo import interactions as gi
from mealmind_api.modules.recommendations import evaluation as ev
from mealmind_api.modules.recommendations import scoring as sc
from mealmind_api.modules.recommendations.ml import features as F

MIN_CANDIDATES = 10


@dataclass
class SessionInstance:
    student: str
    session_ref: str
    has_history: bool
    keys: list[str]
    categories: list[str | None]
    X: NDArray[np.float64]
    labels: NDArray[np.float64]
    positions: NDArray[np.int64]
    explore: NDArray[np.bool_]  # True = randomized exploration slot
    baseline: NDArray[np.float64]  # Phase 6 weighted score with the student's weights
    cohort: NDArray[np.float64]  # Phase 6 weighted score with cohort default weights
    # Hidden simulator utility of each shown place (synthetic diagnostics only; never a feature).
    utility: NDArray[np.float64] | None = None


@dataclass
class RankInstance:
    student: str
    archetype: str
    kind: str  # "cold" | "warm"
    keys: list[str]
    categories: list[str | None]
    X: NDArray[np.float64]
    utility: NDArray[np.float64]
    gains: dict[str, float]
    relevant: set[str]
    baseline: NDArray[np.float64]
    cohort: NDArray[np.float64]
    popularity: NDArray[np.float64]


@dataclass
class SyntheticSource:
    """Everything derived from one (world, reference, interactions) triple."""

    world: g.DemoWorld
    reference: g.Reference
    interactions: gi.InteractionSet
    places: dict[str, g.GPlace] = field(init=False)
    categories: dict[str, str | None] = field(init=False)
    prices: dict[str, tuple[sc.MenuPrice, ...]] = field(init=False)
    priors: sc.Priors = field(init=False)
    _agg: dict[str, dict[str, list[float]]] = field(init=False)
    _own: dict[str, dict[str, dict[str, int | None]]] = field(init=False)
    _features: dict[str, list[sc.PlaceFeatures]] = field(init=False, default_factory=dict)
    students: dict[str, g.GStudent] = field(init=False)
    sessions_by_student: dict[str, list[gi.GSession]] = field(init=False)

    def __post_init__(self) -> None:
        self.places = {p.ref: p for p in self.world.places}
        self.categories = {p.ref: p.category for p in self.world.places}
        self.prices = gi.place_prices(self.world)
        self._agg = ev._aggregates(self.world)
        self.priors = ev._priors(self._agg)
        self._own = {}
        for r in self.world.reviews:
            if r.status == "published":
                self._own.setdefault(r.student_ref, {})[r.place_ref] = {
                    "overall": r.rating_overall,
                    "food_quality": r.rating_food_quality,
                    "taste": r.rating_taste,
                    "hygiene": r.rating_hygiene,
                    "environment": r.rating_environment,
                    "value": r.rating_value,
                }
        self.students = {s.ref: s for s in self.world.students}
        self.sessions_by_student = {}
        for s in sorted(self.interactions.sessions, key=lambda s: (s.created_at, s.ref)):
            self.sessions_by_student.setdefault(s.student_ref, []).append(s)

    def place_features(self, student: str) -> list[sc.PlaceFeatures]:
        """Review aggregates WITHOUT this student's own reviews (leave-one-student-out)."""
        if student not in self._features:
            self._features[student] = ev._features(
                self.world, self._agg, self._own.get(student, {})
            )
        return self._features[student]

    def request(
        self, student: g.GStudent, ctx: gi.Context, weights: dict[str, float] | None = None
    ) -> sc.Request:
        return sc.Request(
            weights=dict(weights if weights is not None else student.weights),
            budget_bdt=ctx.budget_bdt,
            max_walk_minutes=ctx.max_walk_minutes,
            vegetarian_only=ctx.vegetarian_only,
            has_origin=True,
        )

    def distances(self, ctx: gi.Context) -> dict[str, float | None]:
        return {
            p.ref: g.distance_m(ctx.latitude, ctx.longitude, p.latitude, p.longitude)
            for p in self.world.places
        }

    def home_context(self, student: g.GStudent) -> gi.Context:
        lat, lon = {a.slug: (a.latitude, a.longitude) for a in self.reference.areas}[
            student.home_area_slug
        ]
        return gi.Context(
            student.home_area_slug,
            lat,
            lon,
            student.budget_bdt,
            student.max_walk_minutes,
            student.vegetarian_only,
        )


def popularity_from(source: SyntheticSource, students: Iterable[str]) -> F.Popularity:
    pop = F.Popularity()
    for st in students:
        for session in source.sessions_by_student.get(st, []):
            for imp in session.impressions:
                pop.add(st, imp.place_ref, frozenset(imp.events))
    return pop


def session_instances(
    source: SyntheticSource,
    students: Iterable[str],
    popularity: F.Popularity,
    *,
    leave_one_out: bool,
    max_sessions: int | None = None,
) -> tuple[list[SessionInstance], dict[str, F.History]]:
    """Logged sessions in time order with prefix-only history. Returns the instances and each
    student's history after the processed sessions."""
    out: list[SessionInstance] = []
    final: dict[str, F.History] = {}
    best = sc.MODES["best_overall"]
    for st in students:
        student = source.students[st]
        feats = {f.key: f for f in source.place_features(st)}
        history = F.History()
        sessions = source.sessions_by_student.get(st, [])
        if max_sessions is not None:
            sessions = sessions[:max_sessions]
        for session in sessions:
            req = source.request(student, session.context)
            cohort_req = source.request(student, session.context, sc.COHORT_DEFAULT_WEIGHTS)
            ctx = F.user_context(req)
            dist = source.distances(session.context)
            cands = [
                F.Candidate(
                    feats[imp.place_ref],
                    source.categories.get(imp.place_ref),
                    sc.score_place(
                        feats[imp.place_ref], req, best, source.priors, dist.get(imp.place_ref)
                    ),
                )
                for imp in session.impressions
            ]
            X = F.feature_matrix(
                cands,
                ctx,
                history,
                popularity,
                priors=source.priors,
                exclude_student=st if leave_one_out else None,
            )
            out.append(
                SessionInstance(
                    student=st,
                    session_ref=session.ref,
                    has_history=not history.is_empty,
                    keys=[c.place.key for c in cands],
                    categories=[c.category for c in cands],
                    X=X,
                    labels=np.asarray([imp.label for imp in session.impressions], dtype=float),
                    positions=np.asarray(
                        [imp.position for imp in session.impressions], dtype=np.int64
                    ),
                    explore=np.asarray(
                        [imp.source == "explore" for imp in session.impressions], dtype=np.bool_
                    ),
                    baseline=np.asarray([c.scored.score for c in cands]),
                    cohort=np.asarray(
                        [
                            sc.score_place(
                                c.place, cohort_req, best, source.priors, dist.get(c.place.key)
                            ).score
                            for c in cands
                        ]
                    ),
                    utility=np.asarray(
                        [
                            gi.expected_utility(
                                source.interactions.traits[st],
                                source.places[c.place.key],
                                session.context,
                                c.place.prices,
                            )
                            for c in cands
                        ]
                    ),
                )
            )
            history.add_session(
                F.history_event(c, ctx, imp.events)
                for c, imp in zip(cands, session.impressions, strict=True)
            )
        final[st] = history
    return out, final


def rank_instance(
    source: SyntheticSource,
    st: str,
    history: F.History,
    popularity: F.Popularity,
    kind: str,
) -> RankInstance | None:
    """All eligible places for the student's usual request, labelled by hidden utility."""
    student = source.students[st]
    ctx = source.home_context(student)
    feats = source.place_features(st)
    req = source.request(student, ctx)
    dist = source.distances(ctx)
    cands = F.score_candidates(feats, source.categories, req, source.priors, dist)
    if kind == "warm":
        cands = [c for c in cands if c.place.key not in history.places]
    if len(cands) < MIN_CANDIDATES:
        return None
    traits = source.interactions.traits[st]
    utility = np.asarray(
        [
            gi.expected_utility(traits, source.places[c.place.key], ctx, c.place.prices)
            for c in cands
        ]
    )
    keys = [c.place.key for c in cands]
    order = np.argsort(-utility, kind="stable")
    n_rel = max(3, round(0.1 * len(keys)))
    relevant = {keys[i] for i in order[:n_rel]}
    gains = {keys[i]: float(3 - min(3, 4 * r // len(keys))) for r, i in enumerate(order)}
    cohort_req = source.request(student, ctx, weights=sc.COHORT_DEFAULT_WEIGHTS)
    best = sc.MODES["best_overall"]
    cohort = np.asarray(
        [
            sc.score_place(c.place, cohort_req, best, source.priors, dist.get(c.place.key)).score
            for c in cands
        ]
    )
    X = F.feature_matrix(cands, F.user_context(req), history, popularity, priors=source.priors)
    return RankInstance(
        student=st,
        archetype=student.archetype,
        kind=kind,
        keys=keys,
        categories=[c.category for c in cands],
        X=X,
        utility=utility,
        gains=gains,
        relevant=relevant,
        baseline=np.asarray([c.scored.score for c in cands]),
        cohort=cohort,
        popularity=X[:, F.INDEX["pop_click_rate"]].copy(),
    )


def rank_instances(
    source: SyntheticSource, students: Iterable[str], popularity: F.Popularity
) -> dict[str, list[RankInstance]]:
    """Cold start (empty history) and warm start (history = all of the student's logged
    sessions, which are never used for training) instances for unseen students."""
    out: dict[str, list[RankInstance]] = {"cold": [], "warm": []}
    for st in students:
        cold = rank_instance(source, st, F.History(), popularity, "cold")
        if cold:
            out["cold"].append(cold)
        if source.sessions_by_student.get(st):
            _, hist = session_instances(source, [st], popularity, leave_one_out=False)
            warm = rank_instance(source, st, hist[st], popularity, "warm")
            if warm:
                out["warm"].append(warm)
    return out


def stack(
    instances: Iterable[SessionInstance],
) -> tuple[NDArray[np.float64], NDArray[np.float64], NDArray[Any], NDArray[np.int64]]:
    """Training matrix from session instances: X, labels, group ids, display positions."""
    xs, ys, groups, positions = [], [], [], []
    for gid, inst in enumerate(instances):
        xs.append(inst.X)
        ys.append(inst.labels)
        groups.append(np.full(len(inst.labels), gid))
        positions.append(inst.positions)
    return np.vstack(xs), np.concatenate(ys), np.concatenate(groups), np.concatenate(positions)
