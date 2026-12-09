"""Survey endpoints: public aggregates and the admin field-survey priority list."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Response
from pydantic import BaseModel, Field

from mealmind_api.core.errors import NotFoundError
from mealmind_api.modules.identity.deps import AdminAuth, SettingsDep
from mealmind_api.modules.survey import summary
from mealmind_api.schemas.errors import error_responses

# The survey was run at the University of Dhaka; other institutions have no survey yet.
SURVEY_INSTITUTION_SLUG = "du"
SURVEY_INSTITUTION_ID = 1

router = APIRouter(tags=["survey"])
admin_router = APIRouter(prefix="/admin/survey", tags=["admin: survey"])


class FieldSurveyPlace(BaseModel):
    label: str = Field(description="Canonical name built from free-text answers.")
    area_hint: str | None
    respondents: int = Field(description="Respondents who named the place in Q7 or Q8.")
    as_go_to: int | None = Field(description="Null when fewer than 5 (not shown).")
    as_nearest: int | None = Field(description="Null when fewer than 5 (not shown).")


class FieldSurveyCandidates(BaseModel):
    n: int
    places: list[FieldSurveyPlace]
    unmatched_answers: int
    suppressed_places: int = Field(
        description="Places named by fewer than 5 respondents, left out to protect respondents."
    )
    note: str


def _require_survey(slug: str) -> None:
    if slug != SURVEY_INSTITUTION_SLUG:
        raise NotFoundError("No student survey is available for this institution.")


@router.get(
    "/survey/summary",
    response_model=dict[str, Any],
    responses=error_responses(404),
    summary="Aggregate results of the DU student food-preference survey (no individual data)",
    description=(
        "Counts, shares, means with bootstrap 95 % intervals and the recommendation defaults "
        "derived from them. Convenience sample (51 respondents): cohort-level evidence, not "
        "representative of all DU students. Method: docs/SURVEY.md."
    ),
)
def survey_summary(response: Response, settings: SettingsDep) -> dict[str, Any]:
    _require_survey(settings.institution_slug)
    response.headers["Cache-Control"] = "public, max-age=3600"
    return summary.public()


@admin_router.get(
    "/field-survey-candidates",
    response_model=FieldSurveyCandidates,
    responses=error_responses(401, 403, 404),
    summary="Places students named most often: priority list for the team's field data collection",
)
def field_survey_candidates(response: Response, ctx: AdminAuth) -> FieldSurveyCandidates:
    if ctx.user.institution_id != SURVEY_INSTITUTION_ID:
        raise NotFoundError("No student survey is available for this institution.")
    response.headers["Cache-Control"] = "private, no-store"
    data = summary.load()
    block = data["field_survey_candidates"]
    return FieldSurveyCandidates(
        n=data["n"],
        places=[FieldSurveyPlace(**p) for p in block["places"]],
        unmatched_answers=block["unmatched_answers"],
        suppressed_places=block.get("suppressed_places", 0),
        note=(
            "Mentions only: where students say they eat. Survey answers are never turned into "
            "ratings, reviews or hygiene values for these real places; collect real data with "
            "the field guide (docs/DATA_COLLECTION.md) before publishing any of them."
        ),
    )
