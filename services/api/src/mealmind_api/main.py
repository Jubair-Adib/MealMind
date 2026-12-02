"""FastAPI application factory."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

import mealmind_api.db.models  # noqa: F401  (register every ORM model)
from mealmind_api import __version__
from mealmind_api.api.v1.router import api_router
from mealmind_api.core.body_limit import BodySizeLimitMiddleware
from mealmind_api.core.config import Settings, get_settings
from mealmind_api.core.errors import register_exception_handlers
from mealmind_api.core.logging import configure_logging
from mealmind_api.core.middleware import REQUEST_ID_HEADER, RequestContextMiddleware
from mealmind_api.modules.routing.cache import TTLCache
from mealmind_api.modules.routing.providers import RoutedPath, build_provider

API_V1_PREFIX = "/api/v1"


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level, json_output=settings.log_json)

    docs_enabled = settings.enable_api_docs
    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        description=(
            "MealMind backend for University of Dhaka student food discovery. "
            "Phase 1 exposes health endpoints only."
        ),
        openapi_url=f"{API_V1_PREFIX}/openapi.json" if docs_enabled else None,
        docs_url="/api/docs" if docs_enabled else None,
        redoc_url="/api/redoc" if docs_enabled else None,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Accept", "Content-Type", "X-CSRF-Token", REQUEST_ID_HEADER],
        expose_headers=[REQUEST_ID_HEADER],
    )
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=settings.max_request_body_bytes)

    app.state.settings = settings
    app.state.routing_provider = build_provider(settings)
    app.state.route_cache = TTLCache[RoutedPath](
        settings.route_cache_ttl_seconds, settings.route_cache_max_entries
    )
    register_exception_handlers(app)
    app.include_router(api_router, prefix=API_V1_PREFIX)
    return app


app = create_app()
