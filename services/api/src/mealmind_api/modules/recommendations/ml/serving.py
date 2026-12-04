"""Serve the learned ranker inside the API, with verified loading and graceful fallback.

Flow for one request (``best_overall`` mode only):

1. ``resolve_model``: kill switch -> latest activation for the institution -> load the pinned
   artifact (SHA-256 must match the activation AND the manifest) -> compatibility checks
   (feature version and names, synthetic-trained models never serve staging/production).
   Any failure returns a ``fallback_reason`` and the weighted engine serves instead.
2. ``load_history`` / ``popularity``: the student's own earlier impressions and feedback (only
   with the active recommendation-history consent) and other students' logged interactions.
3. ``rank``: the Phase 6 hard filters and components stay authoritative; the model re-orders
   the eligible places. Explanations come from measured feature-group effects (occlusion:
   how much the model's score drops if that group had typical values), never from text that
   does not correspond to a model input.
"""

from __future__ import annotations

import logging
import threading
import time
import uuid
from dataclasses import dataclass
from typing import Any

import numpy as np
from numpy.typing import NDArray
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from mealmind_api.core.config import Settings
from mealmind_api.db.enums import RecommendationInteractionType
from mealmind_api.modules.catalog.models import CampusArea
from mealmind_api.modules.catalog.service import lat_of, lon_of
from mealmind_api.modules.engagement.models import UserFavorite
from mealmind_api.modules.geo.distance import haversine_m
from mealmind_api.modules.identity.models import User
from mealmind_api.modules.recommendations import scoring as sc
from mealmind_api.modules.recommendations.ml import features as F
from mealmind_api.modules.recommendations.ml.models import MLModelActivation
from mealmind_api.modules.recommendations.models import (
    RecommendationInteraction,
    RecommendationRun,
    RecommendationRunItem,
)
from mealmind_ml import registry
from mealmind_ml.features.contributions import group_occlusion

log = logging.getLogger(__name__)

ML_ALGORITHM_VERSION = "learned-v1"
HISTORY_RUNS = 60  # most recent sessions used for history features
POPULARITY_TTL_SECONDS = 60
SUPPORTED_MODES = frozenset({"best_overall"})
FALLBACK_MESSAGES = {
    "requested_weighted": "You chose the weighted formula.",
    "mode_uses_rules": "This mode follows its own documented formula, so the personalised model "
    "is not used.",
    "disabled_by_configuration": "Personalised ranking is switched off on this server.",
    "no_active_model": "No personalised model is active yet.",
    "deactivated": "Personalised ranking was turned off by an administrator.",
    "synthetic_model_not_allowed": "The available model was trained on synthetic data and is "
    "never used with real data.",
    "incompatible_features": "The active model does not match this server's features.",
    "artifact_missing": "The active model's files are missing.",
    "integrity_failed": "The active model failed its integrity check.",
    "manifest_invalid": "The active model's description is unreadable.",
    "invalid_version": "The active model's version is invalid.",
    "unsafe_path": "The active model's location is not allowed.",
    "unknown_model_type": "The active model is not a supported ranker.",
    "prediction_error": "The personalised model could not score these places.",
}


@dataclass(frozen=True)
class LoadedModel:
    version: str
    sha256: str
    manifest: dict[str, Any]
    model: Any
    reference: NDArray[np.float64]
    p01: NDArray[np.float64]
    p99: NDArray[np.float64]
    quantiles: NDArray[np.float64]

    @property
    def trained_on(self) -> str:
        return str(self.manifest.get("dataset", {}).get("kind", "unknown"))

    def predict(self, X: NDArray[np.float64]) -> NDArray[np.float64]:
        return np.asarray(self.model.predict(X), dtype=float)


@dataclass(frozen=True)
class ModelState:
    model: LoadedModel | None
    fallback_reason: str | None
    activation: MLModelActivation | None


_MODELS: dict[tuple[str, str, str], LoadedModel] = {}
_MODEL_LOCK = threading.Lock()


def clear_cache() -> None:
    with _MODEL_LOCK:
        _MODELS.clear()
    with _POP_LOCK:
        _POPULARITY.clear()


def current_activation(db: Session, institution_id: int) -> MLModelActivation | None:
    return db.execute(
        select(MLModelActivation)
        .where(MLModelActivation.institution_id == institution_id)
        .order_by(MLModelActivation.created_at.desc(), MLModelActivation.id.desc())
        .limit(1)
    ).scalar_one_or_none()


def load_model(settings: Settings, version: str, sha256: str) -> LoadedModel:
    """Load (and cache) a pinned artifact; raises registry.ArtifactError on any problem."""
    models_dir = settings.ml_models_path
    key = (str(models_dir), version, sha256)
    with _MODEL_LOCK:
        cached = _MODELS.get(key)
    if cached is not None:
        return cached
    model = registry.load_verified(models_dir, version, sha256)
    manifest = registry.read_manifest(models_dir, version)
    if manifest.get("feature_version") != F.FEATURE_VERSION or [
        f.get("name") for f in manifest.get("features", [])
    ] != list(F.FEATURE_NAMES):
        raise registry.ArtifactError("incompatible_features", "Feature schema mismatch.")
    serving = manifest.get("serving", {})
    loaded = LoadedModel(
        version=version,
        sha256=sha256,
        manifest=manifest,
        model=model,
        reference=np.asarray(serving["reference"], dtype=float),
        p01=np.asarray(serving["feature_p01"], dtype=float),
        p99=np.asarray(serving["feature_p99"], dtype=float),
        quantiles=np.asarray(serving["score_quantiles"], dtype=float),
    )
    with _MODEL_LOCK:
        _MODELS[key] = loaded
    return loaded


def resolve_model(db: Session, settings: Settings, institution_id: int) -> ModelState:
    if not settings.ml_ranking_enabled:
        return ModelState(None, "disabled_by_configuration", None)
    activation = current_activation(db, institution_id)
    if activation is None:
        return ModelState(None, "no_active_model", None)
    if activation.model_version is None or activation.artifact_sha256 is None:
        return ModelState(None, "deactivated", activation)
    try:
        model = load_model(settings, activation.model_version, activation.artifact_sha256)
    except registry.ArtifactError as exc:
        log.warning("ml_model_unavailable", extra={"reason": exc.code})
        return ModelState(None, exc.code, activation)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        log.warning("ml_model_unavailable", extra={"reason": type(exc).__name__})
        return ModelState(None, "manifest_invalid", activation)
    if model.trained_on != "real" and not settings.visible_synthetic_datasets:
        # Synthetic-trained models only ever rank synthetic/dev data (never staging/production).
        return ModelState(None, "synthetic_model_not_allowed", activation)
    return ModelState(model, None, activation)


# ---- Popularity (other students' logged interactions) ---------------------------------------

_POPULARITY: dict[tuple[int, tuple[str, ...]], tuple[float, dict[str, list[int]]]] = {}
_POP_LOCK = threading.Lock()
POSITIVE_TYPES = (
    RecommendationInteractionType.VISIT_INTENT,
    RecommendationInteractionType.SAVE,
    RecommendationInteractionType.HELPFUL,
)


def _visible(column: Any, datasets: tuple[str, ...]) -> Any:
    return or_(column.is_(None), column.in_(datasets)) if datasets else column.is_(None)


def _popularity_totals(
    db: Session, institution_id: int, datasets: tuple[str, ...], slugs: dict[uuid.UUID, str]
) -> dict[str, list[int]]:
    key = (institution_id, datasets)
    now = time.monotonic()
    with _POP_LOCK:
        cached = _POPULARITY.get(key)
        if cached is not None and now - cached[0] < POPULARITY_TTL_SECONDS:
            return cached[1]
    run_scope = (
        RecommendationRun.institution_id == institution_id,
        _visible(RecommendationRun.synthetic_dataset, datasets),
    )
    totals: dict[str, list[int]] = {}
    for place_id, seen in db.execute(
        select(RecommendationRunItem.place_id, func.count())
        .join(RecommendationRun, RecommendationRun.id == RecommendationRunItem.run_id)
        .where(*run_scope)
        .group_by(RecommendationRunItem.place_id)
    ).all():
        if place_id in slugs:
            totals[slugs[place_id]] = [int(seen), 0, 0]
    ri = RecommendationInteraction
    for place_id, clicks, positives in db.execute(
        select(
            ri.place_id,
            func.count(func.distinct(ri.run_id)).filter(
                ri.interaction == RecommendationInteractionType.CLICK
            ),
            func.count(func.distinct(ri.run_id)).filter(ri.interaction.in_(POSITIVE_TYPES)),
        )
        .join(RecommendationRun, RecommendationRun.id == ri.run_id)
        .where(*run_scope)
        .group_by(ri.place_id)
    ).all():
        slug = slugs.get(place_id)
        if slug and slug in totals:
            totals[slug][1] = int(clicks)
            totals[slug][2] = int(positives)
    with _POP_LOCK:
        _POPULARITY[key] = (now, totals)
    return totals


# ---- The student's own history ----------------------------------------------------------------


@dataclass(frozen=True)
class SnapshotView:
    """What serving needs from the recommendation snapshot."""

    features: dict[str, sc.PlaceFeatures]  # slug -> features
    slugs: dict[uuid.UUID, str]  # place id -> slug
    categories: dict[str, str | None]
    priors: sc.Priors


def load_history(
    db: Session,
    settings: Settings,
    user: User,
    view: SnapshotView,
) -> tuple[F.History, dict[str, list[int]]]:
    """Rebuild the student's History from stored runs/feedback/favourites (oldest first) and
    their own per-place [seen, clicks, positives] counts (excluded from popularity)."""
    runs = (
        db.execute(
            select(RecommendationRun)
            .where(RecommendationRun.user_id == user.id)
            .order_by(RecommendationRun.created_at.desc())
            .limit(HISTORY_RUNS)
        )
        .scalars()
        .all()
    )
    history = F.History()
    own: dict[str, list[int]] = {}
    if runs:
        run_ids = [r.id for r in runs]
        items: dict[uuid.UUID, list[tuple[int, uuid.UUID]]] = {}
        for run_id, rank, place_id in db.execute(
            select(
                RecommendationRunItem.run_id,
                RecommendationRunItem.rank,
                RecommendationRunItem.place_id,
            ).where(RecommendationRunItem.run_id.in_(run_ids))
        ).all():
            items.setdefault(run_id, []).append((rank, place_id))
        events: dict[tuple[uuid.UUID, uuid.UUID], set[str]] = {}
        for ev_run, place_id, kind in db.execute(
            select(
                RecommendationInteraction.run_id,
                RecommendationInteraction.place_id,
                RecommendationInteraction.interaction,
            ).where(RecommendationInteraction.run_id.in_(run_ids))
        ).all():
            if ev_run is not None:
                events.setdefault((ev_run, place_id), set()).add(
                    str(RecommendationInteractionType(kind).value)
                )
        area_ids = {r.campus_area_id for r in runs if r.campus_area_id is not None}
        centroids = {
            a_id: (lat, lon)
            for a_id, lat, lon in db.execute(
                select(
                    CampusArea.id, lat_of(CampusArea.centroid), lon_of(CampusArea.centroid)
                ).where(CampusArea.id.in_(area_ids), CampusArea.centroid.is_not(None))
            ).all()
        }
        best = sc.MODES["best_overall"]
        for run in reversed(runs):  # oldest first
            filters = run.filters or {}
            weights = {f: float((run.weights or {}).get(f, 0.0)) for f in sc.FACTORS}
            if sum(weights.values()) <= 0:
                weights = dict(sc.COHORT_DEFAULT_WEIGHTS)
            origin = centroids.get(run.campus_area_id) if run.campus_area_id else None
            req = sc.Request(
                weights=weights,
                budget_bdt=run.budget_bdt or sc.DEFAULT_BUDGET_BDT,
                max_walk_minutes=int(
                    filters.get("max_walk_minutes") or sc.DEFAULT_MAX_WALK_MINUTES
                ),
                has_origin=origin is not None,
                walking_speed_mps=settings.walking_speed_mps,
                detour_factor=settings.walk_detour_factor,
            )
            ctx = F.user_context(req)
            session: list[F.HistoryEvent] = []
            for _rank, place_id in sorted(items.get(run.id, [])):
                slug = view.slugs.get(place_id)
                feat = view.features.get(slug) if slug else None
                if slug is None or feat is None:
                    continue  # place no longer visible: skip, never invent
                dist = (
                    haversine_m(origin[0], origin[1], feat.latitude, feat.longitude)
                    if origin and feat.latitude is not None and feat.longitude is not None
                    else None
                )
                cand = F.Candidate(
                    feat,
                    view.categories.get(slug),
                    sc.score_place(feat, req, best, view.priors, dist),
                )
                evs = events.get((run.id, place_id), set())
                session.append(F.history_event(cand, ctx, evs))
                cell = own.setdefault(slug, [0, 0, 0])
                cell[0] += 1
                cell[1] += int("click" in evs)
                cell[2] += int(bool(evs & F.POSITIVE_EVENTS))
            if session:
                history.add_session(session)
    for (place_id,) in db.execute(
        select(UserFavorite.place_id).where(UserFavorite.user_id == user.id)
    ).all():
        slug = view.slugs.get(place_id)
        if slug:
            history.mark_saved(slug)
    return history, own


def popularity(
    db: Session,
    institution_id: int,
    datasets: tuple[str, ...],
    view: SnapshotView,
    user_key: str | None,
    own: dict[str, list[int]],
) -> F.Popularity:
    pop = F.Popularity(totals=_popularity_totals(db, institution_id, datasets, view.slugs))
    if user_key is not None and own:
        pop.by_student[user_key] = own
    return pop


# ---- Ranking and explanations ------------------------------------------------------------------


@dataclass
class MLScored:
    candidate: F.Candidate
    score: float
    match: float
    weighted_rank: int
    confidence: float
    in_distribution: float
    factors: list[dict[str, Any]]


def _factor_detail(
    group: str, c: F.Candidate, history: F.History, pop: F.Popularity, user_key: str | None
) -> str:
    comps = c.scored.components
    if group == "price":
        d = comps["price"].details
        if d.get("reason") == "no_known_prices":
            return "No confirmed prices yet."
        return (
            f"{d['items_within_budget']} of {d['known_price_items']} priced items within "
            f"Tk {d['budget_bdt']}; typical affordable item Tk {d['typical_price_bdt']}."
        )
    if group == "distance":
        d = comps["distance"].details
        if comps["distance"].status != "observed":
            return "No starting point, so distance is unknown."
        return f"About {d['estimated_walk_minutes']} min on foot (straight-line estimate)."
    if group in ("quality", "hygiene", "environment", "reviews"):
        key = "rating" if group == "reviews" else group
        d = comps[key].details
        n = d.get("student_count") or 0
        team = f"; team checklist {d['team_mean']}/5" if d.get("team_visits") else ""
        if not n and not d.get("team_visits"):
            return f"No ratings yet (typical value {d['typical_mean']}/5 used)."
        return (
            f"Adjusted {d['shrunk_mean']}/5 from {n} student rating{'s' if n != 1 else ''}{team}."
        )
    if group == "value":
        stat = c.place.value
        return (
            f"Value-for-money {stat.mean:.1f}/5 from {stat.count} ratings."
            if stat.count and stat.mean is not None
            else "No value-for-money ratings yet."
        )
    if group == "category":
        return f"It is a {(c.category or 'place').replace('-', ' ')}."
    if group == "menu":
        n = len(c.place.prices)
        veg = any(x.is_vegetarian for x in c.place.prices)
        return f"{n} priced items{'; vegetarian options' if veg else ''}."
    if group == "popularity":
        seen, clicks, _pos = pop.counts(c.place.key, user_key)
        if not seen:
            return "Not yet shown to other students."
        return f"Other students opened it {clicks} of {seen} times it was recommended."
    if group == "place_history":
        ph = history.places.get(c.place.key)
        if ph is None:
            return "You have not interacted with it yet."
        parts = [f"shown to you {ph.seen} time{'s' if ph.seen != 1 else ''}"]
        if ph.clicks:
            parts.append(f"opened {ph.clicks}")
        if ph.saved:
            parts.append("saved as a favourite")
        if ph.negative:
            parts.append("marked negatively before")
        return "You were " + ", ".join(parts) + "."
    if group == "category_history":
        seen, clicks = history.categories.get(c.category or "", [0, 0])
        name = (c.category or "this kind of place").replace("-", " ")
        return f"You opened {clicks} of {seen} {name} recommendations."
    if group == "behaviour":
        return f"Compared with the places you responded to in {history.sessions} earlier sessions."
    return ""


def rank(
    model: LoadedModel,
    candidates: list[F.Candidate],
    ctx: F.UserContext,
    history: F.History,
    pop: F.Popularity,
    priors: sc.Priors,
    *,
    user_key: str | None,
    limit: int,
) -> list[MLScored]:
    """Order eligible candidates by the model; explain the top ``limit``."""
    if not candidates:
        return []
    X = F.feature_matrix(candidates, ctx, history, pop, priors=priors, exclude_student=user_key)
    scores = model.predict(X)
    if not np.all(np.isfinite(scores)):
        raise ValueError("non-finite model scores")
    weighted_rank = {c.place.key: i for i, c in enumerate(candidates, 1)}
    baseline = np.asarray([c.scored.score for c in candidates])
    order = np.lexsort((np.arange(len(candidates)), -np.round(baseline, 9), -np.round(scores, 9)))
    top = order[:limit]
    groups = dict(F.GROUPS)
    _, effects = group_occlusion(model.predict, X[top], groups, model.reference)
    inside = ((X[top] >= model.p01 - 1e-9) & (X[top] <= model.p99 + 1e-9)).mean(axis=1)
    out: list[MLScored] = []
    for row, i in enumerate(top):
        c = candidates[int(i)]
        total = sum(abs(float(effects[g][row])) for g in groups) or 1.0
        factors: list[dict[str, Any]] = []
        for g in groups:
            effect = float(effects[g][row])
            if abs(effect) / total < 0.04:
                continue  # negligible for this place
            factors.append(
                {
                    "key": g,
                    "label": F.GROUP_LABELS[g],
                    "effect": round(effect, 4),
                    "share": round(abs(effect) / total, 3),
                    "direction": "up" if effect > 0 else "down",
                    "detail": _factor_detail(g, c, history, pop, user_key),
                }
            )
        factors.sort(key=lambda f: -abs(f["effect"]))
        evidence = c.scored.confidence
        in_dist = float(inside[row])
        out.append(
            MLScored(
                candidate=c,
                score=float(scores[i]),
                match=float(
                    np.interp(scores[i], model.quantiles, np.linspace(0, 1, len(model.quantiles)))
                ),
                weighted_rank=weighted_rank[c.place.key],
                confidence=round(evidence * in_dist, 3),
                in_distribution=round(in_dist, 3),
                factors=factors,
            )
        )
    return out


def summary_text(item: MLScored, personalized: bool) -> str:
    ups = [f["label"].lower() for f in item.factors if f["direction"] == "up"][:2]
    basis = "your preferences and past choices" if personalized else "your preferences"
    if not ups:
        return f"Ranked by the personalised model from {basis}, without one standout factor."
    return f"Ranked by the personalised model from {basis}, mainly for {' and '.join(ups)}."
