"""Recommendation service: preferences, consent, feature snapshots, ranking and persistence.

The scoring itself lives in ``scoring.py`` (pure). This module turns stored data into
``PlaceFeatures`` for one institution and the synthetic datasets visible in the current mode,
caches that snapshot until any underlying data changes, applies the student's preferences and
stores runs/feedback only with the ``interaction_logging`` consent.
"""

from __future__ import annotations

import logging
import threading
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from mealmind_api.core.config import Settings
from mealmind_api.core.errors import AppError, NotFoundError
from mealmind_api.db.enums import ConsentType, PlaceStatus, RecommendationInteractionType
from mealmind_api.modules.audit.service import record_audit
from mealmind_api.modules.catalog import schemas as cs
from mealmind_api.modules.catalog.models import (
    CampusArea,
    FieldObservation,
    FoodPlace,
    MenuItem,
    PlaceCategory,
    PlaceRatingSummary,
)
from mealmind_api.modules.catalog.service import is_public, lat_of, lon_of
from mealmind_api.modules.engagement.models import UserFavorite, UserPreferenceProfile
from mealmind_api.modules.geo.distance import estimate_walk, haversine_m, minutes_label
from mealmind_api.modules.identity.models import User, UserConsent
from mealmind_api.modules.recommendations import compare as cmp
from mealmind_api.modules.recommendations import schemas as s
from mealmind_api.modules.recommendations import scoring as sc
from mealmind_api.modules.recommendations.ml import features as mlf
from mealmind_api.modules.recommendations.ml import serving
from mealmind_api.modules.recommendations.models import (
    RecommendationInteraction,
    RecommendationRun,
    RecommendationRunItem,
)
from mealmind_api.modules.survey import summary as survey

log = logging.getLogger(__name__)

CONSENT_POLICY_VERSION = "recommendations-v1"
CONSENT_DESCRIPTION = (
    "Save the recommendations you are shown and your feedback on them, so MealMind can be "
    "evaluated and improved. Your precise location is never stored (only a chosen area). "
    "You can turn this off at any time."
)
COHORT_NOTE = (
    "Default weights are cohort-level: they average how important 51 University of Dhaka "
    "students rated price, distance, food quality, hygiene, environment and reviews in the "
    "MealMind survey (convenience sample, not representative of all DU students). The default "
    "budget (Tk 80), budget flexibility (25 %) and comfortable walk (15 min) are survey medians. "
    "They are not anyone's personal answers."
)


class RecommendationError(AppError):
    status_code = 422
    code = "validation_error"


class ConsentRequiredError(AppError):
    status_code = 409
    code = "consent_required"


# ---- Consent ------------------------------------------------------------------------------------


def active_consent(db: Session, user: User) -> UserConsent | None:
    return db.execute(
        select(UserConsent).where(
            UserConsent.user_id == user.id,
            UserConsent.consent_type == ConsentType.INTERACTION_LOGGING,
            UserConsent.revoked_at.is_(None),
        )
    ).scalar_one_or_none()


def consent_out(consent: UserConsent | None) -> s.ConsentOut:
    return s.ConsentOut(
        granted=consent is not None,
        granted_at=consent.granted_at if consent else None,
        policy_version=CONSENT_POLICY_VERSION,
        description=CONSENT_DESCRIPTION,
    )


def set_consent(db: Session, user: User, granted: bool) -> UserConsent | None:
    current = active_consent(db, user)
    if granted and current is None:
        current = UserConsent(
            user_id=user.id,
            consent_type=ConsentType.INTERACTION_LOGGING,
            policy_version=CONSENT_POLICY_VERSION,
        )
        db.add(current)
        db.flush()
        record_audit(
            db, "consent.granted", actor_id=user.id, details={"type": "interaction_logging"}
        )
    elif not granted and current is not None:
        current.revoked_at = datetime.now(UTC)
        record_audit(
            db, "consent.revoked", actor_id=user.id, details={"type": "interaction_logging"}
        )
        current = None
    return current


# ---- Preferences --------------------------------------------------------------------------------


def _profile_weights(profile: UserPreferenceProfile) -> dict[str, float]:
    return {f: float(getattr(profile, f"weight_{f}")) for f in sc.FACTORS}


def preferences_out(db: Session, user: User | None) -> s.PreferencesOut:
    profile = db.get(UserPreferenceProfile, user.id) if user else None
    custom = profile is not None and not profile.uses_default_weights
    weights = _profile_weights(profile) if custom and profile else dict(sc.COHORT_DEFAULT_WEIGHTS)
    area = (
        db.get(CampusArea, profile.default_campus_area_id)
        if profile and profile.default_campus_area_id
        else None
    )
    return s.PreferencesOut(
        weights=s.FactorWeights(**weights),
        importance=sc.importance_from_weights(weights),
        weights_source="custom" if custom else "cohort_default",
        max_budget_bdt=(
            profile.max_budget_bdt if profile and profile.max_budget_bdt else sc.DEFAULT_BUDGET_BDT
        ),
        budget_flexibility_pct=profile.budget_flexibility_pct
        if profile
        else sc.DEFAULT_FLEXIBILITY_PCT,
        max_walk_minutes=(
            profile.max_walk_minutes
            if profile and profile.max_walk_minutes
            else sc.DEFAULT_MAX_WALK_MINUTES
        ),
        default_area_slug=area.slug if area else None,
        vegetarian_only=profile.vegetarian_only if profile else False,
        saved=profile is not None,
        cohort_default_note=COHORT_NOTE,
    )


def update_preferences(
    db: Session, settings: Settings, user: User, data: s.PreferencesInput, institution_id: int
) -> UserPreferenceProfile:
    profile = db.get(UserPreferenceProfile, user.id)
    if profile is None:
        profile = UserPreferenceProfile(user_id=user.id)
        for f, w in sc.COHORT_DEFAULT_WEIGHTS.items():
            setattr(profile, f"weight_{f}", Decimal(str(w)))
        profile.uses_default_weights = True
        profile.budget_flexibility_pct = sc.DEFAULT_FLEXIBILITY_PCT
        db.add(profile)
    if data.reset_weights:
        for f, w in sc.COHORT_DEFAULT_WEIGHTS.items():
            setattr(profile, f"weight_{f}", Decimal(str(w)))
        profile.uses_default_weights = True
    elif data.importance is not None:
        weights = sc.weights_from_importance(data.importance.model_dump())
        for f, w in weights.items():
            setattr(profile, f"weight_{f}", Decimal(str(w)))
        profile.uses_default_weights = False
    if data.max_budget_bdt is not None:
        profile.max_budget_bdt = data.max_budget_bdt
    if data.budget_flexibility_pct is not None:
        profile.budget_flexibility_pct = data.budget_flexibility_pct
    if data.max_walk_minutes is not None:
        profile.max_walk_minutes = data.max_walk_minutes
    if data.vegetarian_only is not None:
        profile.vegetarian_only = data.vegetarian_only
    if data.clear_default_area:
        profile.default_campus_area_id = None
    elif data.default_area_slug is not None:
        area = db.execute(
            select(CampusArea).where(
                CampusArea.slug == data.default_area_slug,
                CampusArea.institution_id == institution_id,
                CampusArea.centroid.is_not(None),
            )
        ).scalar_one_or_none()
        if area is None:
            raise RecommendationError(
                "Choose an area with a known location.",
                details=[{"loc": ["body", "default_area_slug"], "msg": "Unknown area."}],
            )
        profile.default_campus_area_id = area.id
    db.flush()
    record_audit(db, "preferences.updated", actor_id=user.id, details={"reset": data.reset_weights})
    return profile


# ---- Feature snapshot (cached until the data changes) --------------------------------------------


@dataclass(frozen=True)
class PlaceMeta:
    id: uuid.UUID
    slug: str
    name: str
    category: cs.CategoryOut
    area: cs.AreaOut | None
    prices: cs.PriceSummary
    rating: cs.RatingBrief | None
    is_synthetic: bool
    synthetic_dataset: Any


@dataclass(frozen=True)
class Snapshot:
    token: tuple[Any, ...]
    features: tuple[sc.PlaceFeatures, ...]
    meta: dict[str, PlaceMeta]
    priors: sc.Priors


_SNAPSHOTS: dict[tuple[int, tuple[str, ...]], Snapshot] = {}
_LOCK = threading.Lock()


def _visible(column: Any, datasets: tuple[str, ...]) -> Any:
    return or_(column.is_(None), column.in_(datasets)) if datasets else column.is_(None)


def _token(db: Session, institution_id: int) -> tuple[Any, ...]:
    """Cheap change detector over places, menus, rating summaries and observations.

    Timestamps alone are not enough (``now()`` is constant inside one transaction), so the
    token also includes counts and rating/price sums: any edit, moderation decision or price
    change produces a different token and rebuilds the snapshot.
    """
    p, m, r, o = FoodPlace, MenuItem, PlaceRatingSummary, FieldObservation
    parts = (
        select(func.max(p.updated_at)).where(p.institution_id == institution_id),
        select(func.count()).select_from(p).where(p.institution_id == institution_id),
        select(func.max(m.updated_at)),
        select(func.count()).select_from(m).where(m.is_available, m.archived_at.is_(None)),
        select(func.coalesce(func.sum(m.current_price_bdt), 0)).where(
            m.is_available, m.archived_at.is_(None)
        ),
        select(func.max(r.updated_at)),
        select(
            func.coalesce(
                func.sum(
                    r.review_count * 7
                    + r.overall_sum * 5
                    + r.food_quality_sum * 3
                    + r.taste_sum
                    + r.hygiene_sum * 11
                    + r.environment_sum * 13
                    + r.value_sum * 17
                ),
                0,
            )
        ),
        select(func.count()).select_from(o),
    )
    return tuple(db.execute(select(*(q.scalar_subquery() for q in parts))).one())


def snapshot(db: Session, institution_id: int, datasets: tuple[str, ...]) -> Snapshot:
    key = (institution_id, datasets)
    token = _token(db, institution_id)
    with _LOCK:
        cached = _SNAPSHOTS.get(key)
        if cached is not None and cached.token == token:
            return cached
    built = _build(db, institution_id, datasets, token)
    with _LOCK:
        _SNAPSHOTS[key] = built
    return built


def clear_cache() -> None:
    with _LOCK:
        _SNAPSHOTS.clear()


def _stat(total: Any, count: Any) -> sc.RatingStat:
    return sc.RatingStat(float(total or 0), int(count or 0))


def _build(
    db: Session, institution_id: int, datasets: tuple[str, ...], token: tuple[Any, ...]
) -> Snapshot:
    rows = db.execute(
        select(
            FoodPlace,
            PlaceCategory,
            CampusArea,
            lat_of(FoodPlace.location).label("lat"),
            lon_of(FoodPlace.location).label("lon"),
            PlaceRatingSummary,
        )
        .join(PlaceCategory, PlaceCategory.id == FoodPlace.category_id)
        .outerjoin(CampusArea, CampusArea.id == FoodPlace.campus_area_id)
        .outerjoin(PlaceRatingSummary, PlaceRatingSummary.place_id == FoodPlace.id)
        .where(
            is_public(),
            FoodPlace.institution_id == institution_id,
            FoodPlace.status != PlaceStatus.PERMANENTLY_CLOSED,
            _visible(FoodPlace.synthetic_dataset, datasets),
        )
    ).all()
    ids = [r.FoodPlace.id for r in rows]
    prices: dict[uuid.UUID, list[sc.MenuPrice]] = {i: [] for i in ids}
    unknown: dict[uuid.UUID, int] = dict.fromkeys(ids, 0)
    for place_id, price, veg in db.execute(
        select(MenuItem.place_id, MenuItem.current_price_bdt, MenuItem.is_vegetarian).where(
            MenuItem.place_id.in_(ids),
            MenuItem.archived_at.is_(None),
            MenuItem.is_available.is_(True),
        )
    ).all():
        if price is None:
            unknown[place_id] += 1
        else:
            prices[place_id].append(sc.MenuPrice(int(price), veg))
    obs = {
        place_id: (_stat(hs, hc), _stat(es, ec))
        for place_id, hs, hc, es, ec in db.execute(
            select(
                FieldObservation.place_id,
                func.sum(FieldObservation.hygiene_rating),
                func.count(FieldObservation.hygiene_rating),
                func.sum(FieldObservation.environment_rating),
                func.count(FieldObservation.environment_rating),
            )
            .where(FieldObservation.place_id.in_(ids))
            .group_by(FieldObservation.place_id)
        ).all()
    }
    features: list[sc.PlaceFeatures] = []
    meta: dict[str, PlaceMeta] = {}
    totals = {k: [0.0, 0] for k in ("overall", "food_quality", "hygiene", "environment", "value")}
    for r in rows:
        p: FoodPlace = r.FoodPlace
        summ: PlaceRatingSummary | None = r.PlaceRatingSummary
        rc = summ.review_count if summ else 0
        stats = {
            "overall": _stat(summ.overall_sum if summ else 0, rc),
            "food_quality": _stat(summ.food_quality_sum if summ else 0, rc),
            "taste": _stat(summ.taste_sum if summ else 0, summ.taste_count if summ else 0),
            "hygiene": _stat(summ.hygiene_sum if summ else 0, summ.hygiene_count if summ else 0),
            "environment": _stat(
                summ.environment_sum if summ else 0, summ.environment_count if summ else 0
            ),
            "value": _stat(summ.value_sum if summ else 0, summ.value_count if summ else 0),
        }
        for k in totals:
            totals[k][0] += stats[k].total
            totals[k][1] += stats[k].count
        totals["food_quality"][0] += stats["taste"].total
        totals["food_quality"][1] += stats["taste"].count
        o_h, o_e = obs.get(p.id, (sc.NO_RATINGS, sc.NO_RATINGS))
        place_prices = tuple(sorted(prices[p.id], key=lambda x: x.price_bdt))
        features.append(
            sc.PlaceFeatures(
                key=p.slug,
                name=p.name,
                prices=place_prices,
                unknown_price_items=unknown[p.id],
                latitude=r.lat,
                longitude=r.lon,
                overall=stats["overall"],
                food_quality=stats["food_quality"],
                taste=stats["taste"],
                hygiene=stats["hygiene"],
                environment=stats["environment"],
                value=stats["value"],
                obs_hygiene=o_h,
                obs_environment=o_e,
                temporarily_closed=p.status == PlaceStatus.TEMPORARILY_CLOSED,
            )
        )
        area: CampusArea | None = r.CampusArea
        meta[p.slug] = PlaceMeta(
            id=p.id,
            slug=p.slug,
            name=p.name,
            category=cs.CategoryOut(slug=r.PlaceCategory.slug, name=r.PlaceCategory.name),
            area=cs.AreaOut(slug=area.slug, name=area.name, kind=area.kind) if area else None,
            prices=cs.PriceSummary(
                min_bdt=place_prices[0].price_bdt if place_prices else None,
                max_bdt=place_prices[-1].price_bdt if place_prices else None,
                known_price_items=len(place_prices),
                unknown_price_items=unknown[p.id],
            ),
            rating=cs.RatingBrief(
                overall_mean=round(stats["overall"].total / rc, 2), review_count=rc
            )
            if rc
            else None,
            is_synthetic=p.is_synthetic,
            synthetic_dataset=p.synthetic_dataset,
        )

    def prior(key: str) -> float:
        total, n = totals[key]
        return sc.prior_mean(total, int(n))

    priors = sc.Priors(
        overall=prior("overall"),
        food_quality=prior("food_quality"),
        hygiene=prior("hygiene"),
        environment=prior("environment"),
        value=prior("value"),
    )
    features.sort(key=lambda f: f.key)
    return Snapshot(token, tuple(features), meta, priors)


# ---- Requests ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class Origin:
    latitude: float
    longitude: float
    source: str  # "area" | "coordinates"
    area: cs.AreaOut | None
    area_id: int | None


@dataclass(frozen=True)
class Params:
    mode: str
    origin: Origin | None
    budget_bdt: int | None = None
    max_walk_minutes: int | None = None  # explicit -> hard walking limit
    vegetarian_only: bool | None = None
    include_unknown_prices: bool = False
    importance: dict[str, int] | None = None
    limit: int = 10
    ranker: str = "auto"  # auto | ml | weighted (Phase 7)


def build_request(
    settings: Settings, prefs: s.PreferencesOut, params: Params
) -> tuple[sc.Request, str]:
    if params.importance is not None:
        if not any(params.importance.values()):
            raise RecommendationError(
                "At least one factor must matter.",
                details=[{"loc": ["query", "imp_price"], "msg": "All importances are 0."}],
            )
        weights = sc.weights_from_importance(params.importance)
        source = "request"
    else:
        weights = prefs.weights.model_dump()
        source = prefs.weights_source
    req = sc.Request(
        weights=weights,
        budget_bdt=params.budget_bdt or prefs.max_budget_bdt,
        flexibility_pct=prefs.budget_flexibility_pct,
        max_walk_minutes=params.max_walk_minutes or prefs.max_walk_minutes,
        strict_walk_limit=params.max_walk_minutes is not None,
        vegetarian_only=prefs.vegetarian_only
        if params.vegetarian_only is None
        else params.vegetarian_only,
        include_unknown_prices=params.include_unknown_prices,
        has_origin=params.origin is not None,
        walking_speed_mps=settings.walking_speed_mps,
        detour_factor=settings.walk_detour_factor,
    )
    return req, source


def _mode(key: str) -> sc.Mode:
    mode = sc.MODES.get(key)
    if mode is None:  # pragma: no cover - validated by the router Literal
        raise RecommendationError(f"Unknown mode '{key}'.")
    return mode


def mode_out(mode: sc.Mode) -> s.ModeOut:
    share = {m["mode"]: m["share"] for m in survey.load()["mode_preference"]}
    return s.ModeOut(
        key=mode.key,
        label=mode.label,
        description=mode.description,
        rule=mode.rule,
        requires_origin=mode.requires_origin,
        survey_share=share.get(mode.key),
    )


def modes_in_survey_order() -> list[sc.Mode]:
    """Best overall first, then modes by how many survey respondents chose the matching
    "when my budget is limited" priority (Q25); unmatched modes keep their documented order."""
    order = survey.mode_order()
    rest = [m for k, m in sc.MODES.items() if k != "best_overall"]
    rest.sort(key=lambda m: order.index(m.key) if m.key in order else len(order))
    return [sc.MODES["best_overall"], *rest]


def _distances(snap: Snapshot, origin: Origin | None) -> dict[str, float | None]:
    if origin is None:
        return {}
    return {
        f.key: haversine_m(origin.latitude, origin.longitude, f.latitude, f.longitude)
        if f.latitude is not None and f.longitude is not None
        else None
        for f in snap.features
    }


def _context(
    req: sc.Request,
    mode: sc.Mode,
    origin: Origin | None,
    source: str,
    ranking_weights: dict[str, float],
) -> s.RecommendationContext:
    return s.RecommendationContext(
        budget_bdt=req.budget_bdt,
        budget_flexibility_pct=0 if mode.strict_budget else req.flexibility_pct,
        budget_cap_bdt=int(sc.budget_cap(req, mode)),
        max_walk_minutes=req.max_walk_minutes,
        strict_walk_limit=req.strict_walk_limit,
        vegetarian_only=req.vegetarian_only,
        include_unknown_prices=req.include_unknown_prices,
        origin=s.OriginOut(source=origin.source, area=origin.area)
        if origin
        else s.OriginOut(source="none"),
        weights_source=source,
        weights=s.FactorWeights(**req.weights),
        effective_weights={k: round(v, 4) for k, v in ranking_weights.items()},
        distance_method="straight_line_estimate" if origin else "none",
    )


def _item(
    rank: int,
    scored: sc.Scored,
    meta: PlaceMeta,
    settings: Settings,
    ml: s.MLItemOut | None = None,
) -> s.RecommendationItem:
    dist = scored.components["distance"]
    distance = None
    if dist.status == "observed":
        est = estimate_walk(float(dist.details["straight_line_m"]), settings)  # type: ignore[arg-type]
        distance = cs.DistanceInfo(
            straight_line_m=round(est.straight_line_m),
            estimated_walk_m=round(est.estimated_walk_m),
            estimated_walk_minutes=minutes_label(est.estimated_minutes),
        )
    return s.RecommendationItem(
        rank=rank,
        place=s.RecommendedPlace(
            slug=meta.slug,
            name=meta.name,
            category=meta.category,
            area=meta.area,
            prices=meta.prices,
            rating=meta.rating,
            distance=distance,
            is_synthetic=meta.is_synthetic,
            synthetic_dataset=meta.synthetic_dataset,
        ),
        score=round(scored.score, 4),
        confidence=round(scored.confidence, 3),
        confidence_label=sc.confidence_label(scored.confidence),
        components=[
            s.ComponentOut(
                key=c.key,
                label=sc.LABELS[c.key],
                value=round(c.value, 4),
                weight=round(c.weight, 4),
                contribution=round(c.contribution, 4),
                status=c.status,
                confidence=round(c.confidence, 3),
                details=c.details,
            )
            for c in scored.components.values()
        ],
        explanation=s.Explanation(**scored.explanation),
        ml=ml,
    )


# ---- Learned ranking (Phase 7) -------------------------------------------------------------------


def snapshot_view(snap: Snapshot) -> serving.SnapshotView:
    return serving.SnapshotView(
        features={f.key: f for f in snap.features},
        slugs={m.id: slug for slug, m in snap.meta.items()},
        categories={slug: m.category.slug for slug, m in snap.meta.items()},
        priors=snap.priors,
    )


@dataclass
class _MLResult:
    ordered: list[tuple[sc.Scored, s.MLItemOut | None]]
    ranker: s.RankerOut


def _apply_ranker(
    db: Session,
    settings: Settings,
    user: User | None,
    institution_id: int,
    snap: Snapshot,
    req: sc.Request,
    mode: sc.Mode,
    ranking: sc.Ranking,
    params: Params,
) -> _MLResult:
    """Order with the learned ranker when it is usable, else keep the weighted order."""
    weighted = _MLResult(
        [(x, None) for x in ranking.items[: params.limit]],
        s.RankerOut(kind="weighted", requested=params.ranker),
    )
    if params.ranker == "weighted":
        reason: str | None = "requested_weighted"
    elif mode.key not in serving.SUPPORTED_MODES:
        reason = "mode_uses_rules" if params.ranker == "ml" else None
    else:
        reason = None
    state = None
    if reason is None and mode.key in serving.SUPPORTED_MODES:
        state = serving.resolve_model(db, settings, institution_id)
        reason = state.fallback_reason
    if state is None or state.model is None:
        weighted.ranker.fallback_reason = reason
        weighted.ranker.fallback_message = serving.FALLBACK_MESSAGES.get(reason or "")
        return weighted
    model = state.model
    view = snapshot_view(snap)
    history = mlf.History()
    own: dict[str, list[int]] = {}
    user_key = str(user.id) if user is not None else None
    if user is not None and active_consent(db, user) is not None:
        history, own = serving.load_history(db, settings, user, view)
    pop = serving.popularity(
        db, institution_id, settings.visible_synthetic_datasets, view, user_key, own
    )
    candidates = [
        mlf.Candidate(x.place, view.categories.get(x.place.key), x) for x in ranking.items
    ]
    try:
        ranked = serving.rank(
            model,
            candidates,
            mlf.user_context(req),
            history,
            pop,
            snap.priors,
            user_key=user_key,
            limit=params.limit,
        )
    except Exception:
        log.exception("ml_prediction_failed")
        weighted.ranker.fallback_reason = "prediction_error"
        weighted.ranker.fallback_message = serving.FALLBACK_MESSAGES["prediction_error"]
        return weighted
    personalized = history.sessions > 0
    ordered: list[tuple[sc.Scored, s.MLItemOut | None]] = []
    for item in ranked:
        ordered.append(
            (
                item.candidate.scored,
                s.MLItemOut(
                    score=round(item.score, 5),
                    match=round(item.match, 4),
                    confidence=item.confidence,
                    confidence_label=sc.confidence_label(item.confidence),
                    in_distribution=item.in_distribution,
                    weighted_rank=item.weighted_rank,
                    personalized=personalized,
                    summary=serving.summary_text(item, personalized),
                    factors=[s.MLFactorOut(**f) for f in item.factors],
                ),
            )
        )
    trained_on = model.trained_on if model.trained_on in ("synthetic", "real") else "unknown"
    return _MLResult(
        ordered,
        s.RankerOut(
            kind="ml",
            requested=params.ranker,
            model_version=model.version,
            model_label=str(model.manifest.get("model_label", "")),
            trained_on=trained_on,
            personalization="history" if personalized else "preferences",
            history_sessions=history.sessions,
            notice=(
                "Personalised model trained on SYNTHETIC demonstration data; its measured "
                "improvement is a synthetic-data result, not real-world accuracy."
                if trained_on != "real"
                else None
            ),
        ),
    )


def recommend(
    db: Session,
    settings: Settings,
    user: User | None,
    institution_id: int,
    params: Params,
) -> s.RecommendationResponse:
    mode = _mode(params.mode)
    if mode.requires_origin and params.origin is None:
        raise RecommendationError(
            f"“{mode.label}” needs a starting point: choose your location or an area.",
            code="location_required",
            details=[{"loc": ["query", "near_area"], "msg": "Starting point required."}],
        )
    prefs = preferences_out(db, user)
    req, source = build_request(settings, prefs, params)
    snap = snapshot(db, institution_id, settings.visible_synthetic_datasets)
    ranking = sc.rank(list(snap.features), req, mode, snap.priors, _distances(snap, params.origin))
    applied = _apply_ranker(db, settings, user, institution_id, snap, req, mode, ranking, params)
    top = [scored for scored, _ml in applied.ordered]
    items = [
        _item(i, scored, snap.meta[scored.place.key], settings, ml)
        for i, (scored, ml) in enumerate(applied.ordered, 1)
    ]
    effective = top[0].weights if top else _effective_weights(req, mode)
    notes = _notes(req, mode, ranking)
    if applied.ranker.kind == "ml":
        notes.insert(
            0,
            "Ordered by a learned ranking model that re-ranks the places passing your hard "
            "filters, using the same stored facts plus your preferences"
            + (" and earlier choices" if applied.ranker.personalization == "history" else "")
            + ". Factor effects are measured model behaviour, not certainties.",
        )
    run_id = None
    if user is not None and active_consent(db, user) is not None and items:
        run_id = _persist(
            db, user, institution_id, mode, req, params, items, ranking, applied.ranker
        )
    return s.RecommendationResponse(
        run_id=run_id,
        algorithm_version=serving.ML_ALGORITHM_VERSION
        if applied.ranker.kind == "ml"
        else sc.ALGORITHM_VERSION,
        ranker=applied.ranker,
        mode=mode_out(mode),
        context=_context(req, mode, params.origin, source, effective),
        candidates=ranking.candidates,
        eligible=len(ranking.items),
        excluded={k: v for k, v in ranking.excluded.items() if v},
        items=items,
        insufficient_evidence=bool(items) and all(i.confidence_label == "low" for i in items),
        notes=notes,
    )


def _effective_weights(req: sc.Request, mode: sc.Mode) -> dict[str, float]:
    weights = sc.mode_weights(mode, req.weights)
    if not mode.uses_value_component:
        weights.pop("value", None)
    if not req.has_origin:
        weights = sc._redistribute(weights, "distance")
    return weights


def _notes(req: sc.Request, mode: sc.Mode, ranking: sc.Ranking) -> list[str]:
    notes = [
        "Scores combine stored prices, straight-line distance estimates, published student "
        "ratings and team checklist observations. Ratings with few reviews are pulled toward a "
        "typical place, so new places are neither boosted nor penalised.",
    ]
    if not req.has_origin:
        notes.append("Distance is not part of the score until you choose a starting point.")
    if ranking.excluded.get("no_known_price"):
        notes.append(
            f"{ranking.excluded['no_known_price']} places have no confirmed prices yet and are "
            "left out of budget-based recommendations."
        )
    if mode.key == "hygiene_focused":
        notes.append(
            "Hygiene evidence is student impressions and our team's checklist — "
            "not an official food-safety inspection."
        )
    return notes


def _persist(
    db: Session,
    user: User,
    institution_id: int,
    mode: sc.Mode,
    req: sc.Request,
    params: Params,
    items: list[s.RecommendationItem],
    ranking: sc.Ranking,
    ranker: s.RankerOut,
) -> uuid.UUID:
    origin = params.origin
    run = RecommendationRun(
        user_id=user.id,
        institution_id=institution_id,
        mode=mode.key,
        origin_kind=origin.source if origin else "none",
        algorithm_version=serving.ML_ALGORITHM_VERSION
        if ranker.kind == "ml"
        else sc.ALGORITHM_VERSION,
        ranker=ranker.kind,
        model_version=ranker.model_version if ranker.kind == "ml" else None,
        is_synthetic=user.is_synthetic,
        synthetic_dataset=user.synthetic_dataset,
        budget_bdt=req.budget_bdt,
        campus_area_id=origin.area_id if origin and origin.source == "area" else None,
        weights=req.weights,
        filters={
            "flexibility_pct": req.flexibility_pct,
            "max_walk_minutes": req.max_walk_minutes,
            "strict_walk_limit": req.strict_walk_limit,
            "vegetarian_only": req.vegetarian_only,
            "include_unknown_prices": req.include_unknown_prices,
            "excluded": {k: v for k, v in ranking.excluded.items() if v},
        },
    )
    db.add(run)
    db.flush()
    for item in items:
        place_id = db.execute(
            select(FoodPlace.id).where(FoodPlace.slug == item.place.slug)
        ).scalar_one()
        db.add(
            RecommendationRunItem(
                run_id=run.id,
                rank=item.rank,
                place_id=place_id,
                score=Decimal(str(round(item.score, 5))),
                components={
                    "components": [c.model_dump() for c in item.components],
                    "explanation": item.explanation.model_dump(),
                    "ml": item.ml.model_dump() if item.ml else None,
                    "confidence": item.confidence,
                    "place_slug": item.place.slug,
                    "place_name": item.place.name,
                },
            )
        )
    db.flush()
    return run.id


def place_score(
    db: Session,
    settings: Settings,
    user: User | None,
    institution_id: int,
    slug: str,
    params: Params,
) -> s.PlaceScoreResponse:
    mode = _mode(params.mode)
    if mode.requires_origin and params.origin is None:
        raise RecommendationError(
            f"“{mode.label}” needs a starting point.", code="location_required"
        )
    prefs = preferences_out(db, user)
    req, source = build_request(settings, prefs, params)
    snap = snapshot(db, institution_id, settings.visible_synthetic_datasets)
    feature = next((f for f in snap.features if f.key == slug), None)
    if feature is None:
        raise NotFoundError("Food place not found.")
    distances = _distances(snap, params.origin)
    reason = sc.eligibility(feature, req, mode, distances.get(slug), snap.priors)
    scored = sc.score_place(feature, req, mode, snap.priors, distances.get(slug))
    scored.explanation = sc.explain(scored, req, mode)
    rank = None
    if reason is None:
        ranking = sc.rank(list(snap.features), req, mode, snap.priors, distances)
        rank = next((i for i, x in enumerate(ranking.items, 1) if x.place.key == slug), None)
    return s.PlaceScoreResponse(
        mode=mode_out(mode),
        context=_context(req, mode, params.origin, source, scored.weights),
        eligible=reason is None,
        excluded_reason=reason,
        rank=rank,
        item=_item(rank or 0, scored, snap.meta[slug], settings),
    )


def compare(
    db: Session,
    settings: Settings,
    user: User | None,
    institution_id: int,
    slugs: list[str],
    params: Params,
) -> s.CompareResponse:
    """Score 2-3 places side by side with one snapshot, preferences and starting point."""
    if len(set(slugs)) != len(slugs) or not 2 <= len(slugs) <= 3:
        raise RecommendationError("Choose two or three different places to compare.")
    mode = _mode(params.mode)
    if mode.requires_origin and params.origin is None:
        raise RecommendationError(
            f"“{mode.label}” needs a starting point.", code="location_required"
        )
    prefs = preferences_out(db, user)
    req, source = build_request(settings, prefs, params)
    snap = snapshot(db, institution_id, settings.visible_synthetic_datasets)
    features = {f.key: f for f in snap.features}
    if any(slug not in features for slug in slugs):
        raise NotFoundError("Food place not found.")
    distances = _distances(snap, params.origin)
    ranking = sc.rank(list(snap.features), req, mode, snap.priors, distances)
    ranks = {x.place.key: i for i, x in enumerate(ranking.items, 1)}
    entries: list[s.CompareEntryOut] = []
    weights: dict[str, float] = {}
    for slug in slugs:
        feature = features[slug]
        reason = sc.eligibility(feature, req, mode, distances.get(slug), snap.priors)
        scored = sc.score_place(feature, req, mode, snap.priors, distances.get(slug))
        scored.explanation = sc.explain(scored, req, mode)
        weights = scored.weights
        rank = ranks.get(slug) if reason is None else None
        entries.append(
            s.CompareEntryOut(
                eligible=reason is None,
                excluded_reason=reason,
                rank=rank,
                item=_item(rank or 0, scored, snap.meta[slug], settings),
            )
        )
    return s.CompareResponse(
        mode=mode_out(mode),
        context=_context(req, mode, params.origin, source, weights),
        places=entries,
        best=cmp.best_by_row([cmp.Entry(e.eligible, e.item) for e in entries]),
    )


# ---- Stored runs and feedback ------------------------------------------------------------


def get_run(db: Session, user: User, run_id: uuid.UUID) -> RecommendationRun:
    run = db.get(RecommendationRun, run_id)
    if run is None or run.user_id != user.id:
        raise NotFoundError("Recommendation run not found.")
    return run


def run_out(db: Session, run: RecommendationRun) -> s.RunOut:
    items = db.execute(
        select(RecommendationRunItem)
        .where(RecommendationRunItem.run_id == run.id)
        .order_by(RecommendationRunItem.rank)
    ).scalars()
    return s.RunOut(
        run_id=run.id,
        created_at=run.created_at,
        algorithm_version=run.algorithm_version,
        mode=run.mode,
        origin_kind=run.origin_kind,
        budget_bdt=run.budget_bdt,
        weights=run.weights,
        filters=run.filters,
        items=[{"rank": i.rank, "score": float(i.score), **i.components} for i in items],
    )


def run_item(db: Session, run: RecommendationRun, slug: str) -> RecommendationRunItem:
    item = db.execute(
        select(RecommendationRunItem)
        .join(FoodPlace, FoodPlace.id == RecommendationRunItem.place_id)
        .where(RecommendationRunItem.run_id == run.id, FoodPlace.slug == slug)
    ).scalar_one_or_none()
    if item is None:
        raise NotFoundError("That place was not part of this recommendation run.")
    return item


def add_feedback(
    db: Session, user: User, run: RecommendationRun, data: s.FeedbackInput
) -> RecommendationInteraction:
    if active_consent(db, user) is None:
        raise ConsentRequiredError("Turn on “Save my recommendation history” to send feedback.")
    item = run_item(db, run, data.place_slug)
    interaction = RecommendationInteraction(
        user_id=user.id,
        run_id=run.id,
        place_id=item.place_id,
        interaction=RecommendationInteractionType(data.interaction),
        comment=data.comment,
        is_synthetic=user.is_synthetic,
        synthetic_dataset=user.synthetic_dataset,
    )
    db.add(interaction)
    if interaction.interaction == RecommendationInteractionType.SAVE and (
        db.get(UserFavorite, (user.id, item.place_id)) is None
    ):
        db.add(
            UserFavorite(
                user_id=user.id,
                place_id=item.place_id,
                is_synthetic=user.is_synthetic,
                synthetic_dataset=user.synthetic_dataset,
            )
        )
    db.flush()
    return interaction


# ---- Favourites (Phase 8 account page) --------------------------------------------------------


def save_favorite(db: Session, user: User, slug: str, scope: Any) -> None:
    from mealmind_api.modules.catalog.service import public_place_by_slug

    place = public_place_by_slug(db, slug, scope)
    if place is None:
        raise NotFoundError("Food place not found.")
    if db.get(UserFavorite, (user.id, place.id)) is None:
        db.add(
            UserFavorite(
                user_id=user.id,
                place_id=place.id,
                is_synthetic=user.is_synthetic,
                synthetic_dataset=user.synthetic_dataset,
            )
        )
        db.flush()


def remove_favorite(db: Session, user: User, slug: str) -> None:
    place_id = db.execute(select(FoodPlace.id).where(FoodPlace.slug == slug)).scalar_one_or_none()
    favorite = db.get(UserFavorite, (user.id, place_id)) if place_id else None
    if favorite is None:
        raise NotFoundError("That place is not in your saved places.")
    db.delete(favorite)
    db.flush()
