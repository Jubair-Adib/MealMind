"""Recommendation endpoints (Phase 6). Rules: docs/RECOMMENDATIONS.md."""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import select

from mealmind_api.modules.catalog.models import CampusArea
from mealmind_api.modules.catalog.router import PublicScope, resolve_origin
from mealmind_api.modules.catalog.schemas import PlaceListItem
from mealmind_api.modules.catalog.service import PlaceFilters, list_favorite_places
from mealmind_api.modules.identity.deps import (
    CsrfProtected,
    CurrentAuth,
    DbDep,
    OptionalAuth,
    SettingsDep,
)
from mealmind_api.modules.identity.rate_limit import enforce_rate_limit
from mealmind_api.modules.recommendations import campus, service
from mealmind_api.modules.recommendations import schemas as s
from mealmind_api.modules.recommendations import scoring as sc
from mealmind_api.modules.recommendations.ml import admin as ml_admin
from mealmind_api.schemas.errors import error_responses

router = APIRouter(tags=["recommendations"])
ERRORS = error_responses(401, 404, 409, 422)
PRIVATE = "private, no-store"

Imp = Annotated[int | None, Query(ge=0, le=5)]


class QueryParams:
    """Shared query parameters for ranked lists and single-place scores."""

    def __init__(
        self,
        mode: s.ModeKey = "best_overall",
        near_lat: Annotated[float | None, Query(ge=-90, le=90)] = None,
        near_lon: Annotated[float | None, Query(ge=-180, le=180)] = None,
        near_area: Annotated[
            str | None, Query(max_length=64, pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")
        ] = None,
        budget_bdt: Annotated[int | None, Query(ge=10, le=5000)] = None,
        max_walk_minutes: Annotated[int | None, Query(ge=1, le=60)] = None,
        vegetarian_only: bool | None = None,
        include_unknown_prices: bool = False,
        use_saved_area: bool = True,
        imp_price: Imp = None,
        imp_distance: Imp = None,
        imp_quality: Imp = None,
        imp_hygiene: Imp = None,
        imp_environment: Imp = None,
        imp_rating: Imp = None,
        limit: Annotated[int, Query(ge=1, le=20)] = 10,
        ranker: Annotated[
            s.RankerKey,
            Query(
                description="auto = learned ranker when available (best overall mode), else the "
                "weighted engine; ml = prefer the learned ranker; weighted = Phase 6 formula."
            ),
        ] = "auto",
    ) -> None:
        self.mode = mode
        self.near_lat, self.near_lon, self.near_area = near_lat, near_lon, near_area
        self.budget_bdt = budget_bdt
        self.max_walk_minutes = max_walk_minutes
        self.vegetarian_only = vegetarian_only
        self.include_unknown_prices = include_unknown_prices
        self.use_saved_area = use_saved_area
        values = [imp_price, imp_distance, imp_quality, imp_hygiene, imp_environment, imp_rating]
        if any(v is not None for v in values) and any(v is None for v in values):
            raise service.RecommendationError(
                "Give all six importance values (imp_price … imp_rating) or none.",
                details=[{"loc": ["query", "imp_price"], "msg": "Incomplete importances."}],
            )
        self.importance = (
            {f: int(v or 0) for f, v in zip(sc.FACTORS, values, strict=True)}
            if values[0] is not None
            else None
        )
        self.limit = limit
        self.ranker = ranker


Q = Annotated[QueryParams, Depends()]


def _params(
    db: DbDep, settings: Any, q: QueryParams, scope: PlaceFilters, ctx: Any
) -> service.Params:
    area_slug = q.near_area
    if area_slug is None and q.near_lat is None and q.use_saved_area and ctx is not None:
        saved = service.preferences_out(db, ctx.user).default_area_slug
        area_slug = saved
    origin = resolve_origin(db, settings, q.near_lat, q.near_lon, area_slug, scope)
    resolved = None
    if origin is not None:
        area_id = None
        if origin.area is not None:
            area_id = db.execute(
                select(CampusArea.id).where(CampusArea.slug == origin.area.slug)
            ).scalar_one()
        resolved = service.Origin(
            origin.latitude, origin.longitude, origin.source, origin.area, area_id
        )
    return service.Params(
        mode=q.mode,
        origin=resolved,
        budget_bdt=q.budget_bdt,
        max_walk_minutes=q.max_walk_minutes,
        vegetarian_only=q.vegetarian_only,
        include_unknown_prices=q.include_unknown_prices,
        importance=q.importance,
        limit=q.limit,
        ranker=q.ranker,
    )


@router.get(
    "/recommendation-modes",
    response_model=list[s.ModeOut],
    summary="Recommendation modes and their documented scoring rules",
)
def modes(response: Response) -> list[s.ModeOut]:
    response.headers["Cache-Control"] = "public, max-age=3600"
    return [service.mode_out(m) for m in service.modes_in_survey_order()]


@router.get(
    "/recommendations",
    response_model=s.RecommendationResponse,
    responses=ERRORS,
    summary="Ranked, explained recommendations (personalised when signed in)",
    description=(
        "Hard filters first (open, published, institution, visible dataset, budget, optional "
        "vegetarian/walking limits, mode rules), then the weighted score "
        "S = w_p·P + w_d·D + w_q·Q + w_h·H + w_e·E + w_r·R with every component in [0,1]. "
        "Without a starting point the distance weight is redistributed. Signed-in students use "
        "their saved preferences (cohort defaults otherwise); imp_* overrides them for this "
        "request. Runs are stored only with the recommendation-history consent."
    ),
)
def recommendations(
    q: Q,
    response: Response,
    db: DbDep,
    settings: SettingsDep,
    scope: PublicScope,
    ctx: OptionalAuth,
) -> s.RecommendationResponse:
    params = _params(db, settings, q, scope, ctx)
    result = service.recommend(
        db, settings, ctx.user if ctx else None, scope.institution_id or 1, params
    )
    db.commit()
    response.headers["Cache-Control"] = PRIVATE
    return result


@router.get(
    "/recommendations/campus",
    response_model=s.CampusPicksResponse,
    responses=ERRORS,
    summary="Hall and department picks: popular with your department, hall and area",
    description=(
        "Five sections (department, hall, near your department, trending near your start, "
        "hidden gems near your department). Hard filters (budget, walking limit from each "
        "section's anchor) come first; popularity, from published reviews of 4★ or more by at "
        "least 3 other students of the group, is then an extra 30 % factor on the usual score."
    ),
)
def campus_picks(
    q: Q,
    response: Response,
    db: DbDep,
    settings: SettingsDep,
    scope: PublicScope,
    ctx: CurrentAuth,
) -> s.CampusPicksResponse:
    params = _params(db, settings, q, scope, ctx)
    response.headers["Cache-Control"] = PRIVATE
    return campus.campus_picks(db, settings, ctx.user, scope.institution_id or 1, params)


@router.get(
    "/recommendations/model",
    response_model=s.ModelInfoOut,
    summary="Which ranker serves recommendations (learned model version or weighted fallback)",
    description=(
        "Public, non-sensitive model information: availability, version, model family, "
        "training-data kind (synthetic or real), feature count and headline evaluation numbers "
        "with confidence intervals. Never exposes files, hashes, feature statistics or training "
        "records."
    ),
)
def model_info(
    response: Response, db: DbDep, settings: SettingsDep, scope: PublicScope
) -> s.ModelInfoOut:
    response.headers["Cache-Control"] = "no-store"
    return ml_admin.model_info(db, settings, scope.institution_id or 1)


@router.get(
    "/recommendations/places/{slug}",
    response_model=s.PlaceScoreResponse,
    responses=ERRORS,
    summary="Score breakdown for one place (also explains why it is not eligible)",
)
def place_score(
    slug: str,
    q: Q,
    response: Response,
    db: DbDep,
    settings: SettingsDep,
    scope: PublicScope,
    ctx: OptionalAuth,
) -> s.PlaceScoreResponse:
    params = _params(db, settings, q, scope, ctx)
    response.headers["Cache-Control"] = PRIVATE
    return service.place_score(
        db, settings, ctx.user if ctx else None, scope.institution_id or 1, slug, params
    )


@router.get(
    "/recommendations/compare",
    response_model=s.CompareResponse,
    responses=ERRORS,
    summary="Compare two or three places side by side (same preferences, budget and start)",
    description=(
        "Each place gets the same score and breakdown as `/recommendations/places/{slug}`; "
        "`best` names the best place per row (price, walk, quality, hygiene, environment, "
        "reviews, match) when at least two places have evidence for it."
    ),
)
def compare_places(
    q: Q,
    response: Response,
    db: DbDep,
    settings: SettingsDep,
    scope: PublicScope,
    ctx: OptionalAuth,
    places: Annotated[
        list[str],
        Query(min_length=2, max_length=3, description="Two or three place slugs, in order."),
    ],
) -> s.CompareResponse:
    for slug in places:
        if len(slug) > 180:
            raise service.RecommendationError("Unknown place.")
    params = _params(db, settings, q, scope, ctx)
    response.headers["Cache-Control"] = PRIVATE
    return service.compare(
        db, settings, ctx.user if ctx else None, scope.institution_id or 1, places, params
    )


@router.get(
    "/recommendations/runs/{run_id}",
    response_model=s.RunOut,
    responses=ERRORS,
    summary="A stored recommendation run (your own only)",
)
def get_run(run_id: uuid.UUID, db: DbDep, ctx: CurrentAuth) -> s.RunOut:
    return service.run_out(db, service.get_run(db, ctx.user, run_id))


@router.get(
    "/recommendations/runs/{run_id}/places/{slug}/explanation",
    response_model=dict[str, Any],
    responses=ERRORS,
    summary="Stored explanation and factor breakdown of one recommended place",
)
def run_explanation(run_id: uuid.UUID, slug: str, db: DbDep, ctx: CurrentAuth) -> dict[str, Any]:
    run = service.get_run(db, ctx.user, run_id)
    item = service.run_item(db, run, slug)
    return {"rank": item.rank, "score": float(item.score), **item.components}


@router.post(
    "/recommendations/runs/{run_id}/feedback",
    response_model=s.FeedbackOut,
    status_code=status.HTTP_201_CREATED,
    responses=error_responses(401, 404, 409, 422, 429),
    dependencies=[CsrfProtected],
    summary="Feedback on a recommended place (needs the recommendation-history consent)",
)
def feedback(
    run_id: uuid.UUID, body: s.FeedbackInput, db: DbDep, settings: SettingsDep, ctx: CurrentAuth
) -> s.FeedbackOut:
    enforce_rate_limit(db, settings, scope="rec:feedback", key=str(ctx.user.id), limit=60)
    run = service.get_run(db, ctx.user, run_id)
    interaction = service.add_feedback(db, ctx.user, run, body)
    db.commit()
    return s.FeedbackOut(
        id=interaction.id,
        interaction=interaction.interaction.value,
        created_at=interaction.created_at,
    )


@router.get(
    "/me/preferences",
    response_model=s.PreferencesOut,
    responses=error_responses(401),
    summary="Your recommendation preferences (cohort defaults until saved)",
)
def get_preferences(db: DbDep, ctx: CurrentAuth) -> s.PreferencesOut:
    return service.preferences_out(db, ctx.user)


@router.put(
    "/me/preferences",
    response_model=s.PreferencesOut,
    responses=error_responses(401, 422),
    dependencies=[CsrfProtected],
    summary="Update importance sliders (0-5, normalized to weights summing to 1) and limits",
)
def put_preferences(
    body: s.PreferencesInput, db: DbDep, settings: SettingsDep, scope: PublicScope, ctx: CurrentAuth
) -> s.PreferencesOut:
    service.update_preferences(db, settings, ctx.user, body, ctx.user.institution_id)
    db.commit()
    del scope
    return service.preferences_out(db, ctx.user)


@router.get(
    "/me/recommendation-consent",
    response_model=s.ConsentOut,
    responses=error_responses(401),
    summary="Whether your recommendation history and feedback may be saved",
)
def get_consent(db: DbDep, ctx: CurrentAuth) -> s.ConsentOut:
    return service.consent_out(service.active_consent(db, ctx.user))


@router.put(
    "/me/recommendation-consent",
    response_model=s.ConsentOut,
    responses=error_responses(401, 422),
    dependencies=[CsrfProtected],
    summary="Grant or revoke the recommendation-history consent",
)
def put_consent(body: s.ConsentInput, db: DbDep, ctx: CurrentAuth) -> s.ConsentOut:
    consent = service.set_consent(db, ctx.user, body.granted)
    db.commit()
    return service.consent_out(consent)


# ---- Saved places (favourites) ------------------------------------------------------------


@router.get(
    "/me/favorites",
    response_model=list[PlaceListItem],
    responses=error_responses(401),
    summary="Your saved places that are still published (newest first)",
)
def list_favorites(
    response: Response, db: DbDep, scope: PublicScope, ctx: CurrentAuth
) -> list[PlaceListItem]:
    response.headers["Cache-Control"] = PRIVATE
    return list_favorite_places(db, ctx.user.id, scope)


@router.put(
    "/me/favorites/{slug}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=error_responses(401, 404),
    dependencies=[CsrfProtected],
    summary="Save a place (idempotent)",
)
def put_favorite(slug: str, db: DbDep, scope: PublicScope, ctx: CurrentAuth) -> Response:
    service.save_favorite(db, ctx.user, slug, scope)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete(
    "/me/favorites/{slug}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=error_responses(401, 404),
    dependencies=[CsrfProtected],
    summary="Remove a saved place",
)
def delete_favorite(slug: str, db: DbDep, ctx: CurrentAuth) -> Response:
    service.remove_favorite(db, ctx.user, slug)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
