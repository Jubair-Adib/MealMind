"""AI Food Assistant endpoint (docs/adr/0021)."""

from __future__ import annotations

from fastapi import APIRouter, Request, Response

from mealmind_api.modules.assistant import schemas as s
from mealmind_api.modules.assistant import service
from mealmind_api.modules.catalog.router import PublicScope
from mealmind_api.modules.identity.deps import (
    CsrfProtected,
    DbDep,
    OptionalAuth,
    SettingsDep,
    client_ip,
)
from mealmind_api.modules.identity.rate_limit import enforce_rate_limit
from mealmind_api.schemas.errors import error_responses

router = APIRouter(tags=["assistant"])


@router.post(
    "/assistant/search",
    response_model=s.AssistantResponse,
    dependencies=[CsrfProtected],
    responses=error_responses(403, 422, 429),
    summary="Ask in Bangla, English or Banglish; get database-backed food suggestions",
    description=(
        "The question is turned into search filters only (budget, walking limit, start area "
        "or department, dish, healthy-food tags, vegetarian, priority) by deterministic rules, "
        "or by Claude when ASSISTANT_LLM_PROVIDER=anthropic (rules on any failure). Results "
        "come from the recommendation engine, the healthy-food list or a menu-item search: "
        "the assistant never invents places, dishes or prices. The question is not stored and "
        "is sent in the body so it stays out of URLs and access logs."
    ),
)
def search(
    body: s.AssistantQueryIn,
    request: Request,
    response: Response,
    db: DbDep,
    settings: SettingsDep,
    scope: PublicScope,
    ctx: OptionalAuth,
) -> s.AssistantResponse:
    enforce_rate_limit(
        db,
        settings,
        scope="assistant:ip",
        key=client_ip(request, settings),
        limit=settings.assistant_queries_per_ip,
    )
    result = service.ask(db, settings, scope, ctx.user if ctx else None, body)
    db.commit()
    response.headers["Cache-Control"] = "private, no-store"
    return result
