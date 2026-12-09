"""Environment-driven application settings (12-factor)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Request
from pydantic import Field, PostgresDsn, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

Environment = Literal["development", "test", "staging", "production"]

# services/api/src/mealmind_api/core/config.py -> repository root
REPO_ROOT = Path(__file__).resolve().parents[5]


class Settings(BaseSettings):
    """Settings read from environment variables, then the repo-root `.env` file.

    `.env` is looked up relative to the working directory: `.env` (repo root) or
    `../../.env` (when running from `services/api`). Real environment variables
    always take precedence.
    """

    model_config = SettingsConfigDict(
        env_file=(".env", "../../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "MealMind API"
    environment: Environment = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    log_json: bool = False

    database_url: SecretStr = Field(
        default=SecretStr(
            "postgresql+psycopg://mealmind:mealmind_dev_password@127.0.0.1:5433/mealmind"
        ),
        description="SQLAlchemy URL; must use the postgresql+psycopg driver.",
    )
    database_connect_timeout_seconds: int = Field(default=3, ge=1, le=30)
    database_echo: bool = False

    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://127.0.0.1:3000", "http://localhost:3000"]
    )
    enable_api_docs: bool = True

    # ---- Authentication & sessions -----------------------------------------------------------
    # HMAC key for CSRF token signatures and rate-limit bucket keys. Generated into .env by
    # `make env`; a random per-process key is used in development/test if unset (tokens then
    # become invalid on restart). Required outside development/test.
    auth_secret_key: SecretStr | None = None
    # None = automatic: Secure cookies (with the __Host- prefix) outside development/test.
    cookie_secure: bool | None = None
    session_idle_timeout_minutes: int = Field(default=60 * 24 * 2, ge=5, le=60 * 24 * 30)
    session_absolute_timeout_hours: int = Field(default=24 * 14, ge=1, le=24 * 90)
    session_touch_interval_seconds: int = Field(default=300, ge=0, le=3600)
    password_min_length: int = Field(default=10, ge=8, le=64)
    # "rfc9106_low_memory" = Argon2id t=3, m=64 MiB, p=4. "test_cheap" only for automated tests.
    password_hash_profile: Literal["rfc9106_low_memory", "test_cheap"] = "rfc9106_low_memory"  # noqa: S105
    email_verification_ttl_hours: int = Field(default=24, ge=1, le=24 * 7)
    # Fixed-window rate limits (attempts per window).
    rate_limit_window_seconds: int = Field(default=900, ge=10, le=86400)
    login_attempts_per_account: int = Field(default=10, ge=1)
    login_attempts_per_ip: int = Field(default=100, ge=1)
    registrations_per_ip: int = Field(default=20, ge=1)
    email_verification_requests_per_user: int = Field(default=5, ge=1)
    # Peers whose X-Forwarded-For is trusted (the local Next.js server).
    trusted_proxy_ips: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["127.0.0.1", "::1"]
    )
    # Email delivery. "dev_outbox" writes messages as files (development/test only).
    # ---- Catalogue & imports -------------------------------------------------------------
    # Coordinates outside this box (University of Dhaka and surroundings) are rejected by
    # the API; the database separately enforces coarse Bangladesh bounds.
    geo_lat_min: float = 23.66
    geo_lat_max: float = 23.80
    geo_lon_min: float = 90.33
    geo_lon_max: float = 90.46
    import_max_bytes: int = Field(default=1_000_000, ge=1_000, le=10_000_000)
    import_max_rows: int = Field(default=5_000, ge=1, le=100_000)
    # ---- Location, distance & walking (Phase 4) ------------------------------------------
    # Straight-line distances come from PostGIS geography (meters). Walking-time ESTIMATES use
    # estimated_walk_m = straight_line_m * walk_detour_factor and minutes = that / speed / 60.
    walking_speed_mps: float = Field(default=1.25, ge=0.5, le=2.5)  # 4.5 km/h
    walk_detour_factor: float = Field(default=1.3, ge=1.0, le=3.0)
    nearby_default_radius_m: int = Field(default=1500, ge=50, le=20_000)
    nearby_max_radius_m: int = Field(default=5000, ge=100, le=50_000)
    # Origins are rounded (4 dp ~= 11 m) before use in caches/providers (privacy).
    location_round_decimals: int = Field(default=4, ge=3, le=6)

    # ---- Pedestrian routing --------------------------------------------------------------
    # "none" = straight-line estimates only; "openrouteservice" needs ROUTING_API_KEY;
    # "test_fixture" = deterministic fake for automated tests (test environment only).
    routing_provider: Literal["none", "openrouteservice", "test_fixture"] = "none"
    routing_api_key: SecretStr | None = None
    routing_base_url: str = "https://api.heigit.org/openrouteservice"
    routing_allowed_hosts: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["api.heigit.org", "api.openrouteservice.org"]
    )
    routing_timeout_seconds: float = Field(default=5.0, ge=0.5, le=30)
    routing_max_retries: int = Field(default=1, ge=0, le=3)
    routing_max_straight_line_m: int = Field(default=5000, ge=100, le=50_000)
    routing_calls_per_minute: int = Field(default=20, ge=1, le=1000)
    routing_calls_per_day: int = Field(default=1500, ge=1, le=1_000_000)
    route_requests_per_ip: int = Field(default=60, ge=1)  # per RATE_LIMIT_WINDOW_SECONDS
    route_cache_ttl_seconds: int = Field(default=3600, ge=0, le=7 * 86400)
    route_cache_max_entries: int = Field(default=1000, ge=0, le=100_000)

    @field_validator("routing_allowed_hosts", mode="before")
    @classmethod
    def _split_hosts(cls, value: object) -> object:
        if isinstance(value, str):
            return [h.strip().lower() for h in value.split(",") if h.strip()]
        return value

    @model_validator(mode="after")
    def _routing_safety(self) -> Settings:
        from urllib.parse import urlsplit

        url = urlsplit(self.routing_base_url)
        if url.scheme != "https" or not url.hostname:
            raise ValueError("ROUTING_BASE_URL must be an https:// URL")
        if url.username or url.password or url.query or url.fragment:
            raise ValueError("ROUTING_BASE_URL must not contain credentials, query or fragment")
        if url.hostname.lower() not in self.routing_allowed_hosts:
            raise ValueError("ROUTING_BASE_URL host is not in ROUTING_ALLOWED_HOSTS")
        if self.routing_provider == "openrouteservice" and not self.routing_api_key:
            raise ValueError("ROUTING_PROVIDER=openrouteservice requires ROUTING_API_KEY")
        if self.routing_provider == "test_fixture" and self.environment != "test":
            raise ValueError("ROUTING_PROVIDER=test_fixture is only allowed when ENVIRONMENT=test")
        return self

    # ---- AI Food Assistant (docs/adr/0021) -------------------------------------------------
    # The rule-based parser always works. "anthropic" lets Claude extract the SEARCH FILTERS
    # only (never places or prices); it needs ANTHROPIC_API_KEY and the `anthropic` package,
    # and falls back to the rules on any error.
    assistant_llm_provider: Literal["none", "anthropic"] = "none"
    anthropic_api_key: SecretStr | None = None
    assistant_llm_model: str = Field(default="claude-opus-5-5", pattern=r"^[a-z0-9.-]{3,64}$")
    assistant_llm_timeout_seconds: float = Field(default=10.0, ge=1, le=60)
    assistant_queries_per_ip: int = Field(default=60, ge=1)  # per RATE_LIMIT_WINDOW_SECONDS

    @model_validator(mode="after")
    def _assistant_llm(self) -> Settings:
        key = self.anthropic_api_key.get_secret_value() if self.anthropic_api_key else ""
        if self.assistant_llm_provider == "anthropic" and not key.strip():
            raise ValueError("ASSISTANT_LLM_PROVIDER=anthropic requires ANTHROPIC_API_KEY")
        return self

    # ---- Institutions, demo mode and reviews (Phase 5) ----------------------------------
    # The institution this deployment serves (University of Dhaka). Multi-institution
    # switching is not exposed yet; every query is still scoped by institution.
    institution_slug: str = Field(default="du", pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")
    # Demo mode shows the generated demonstration dataset (`make seed-demo`) with a visible
    # "Synthetic demonstration data" indicator. Never allowed in staging/production.
    demo_mode: bool = False
    reviews_per_hour: int = Field(default=6, ge=1)
    reviews_per_day: int = Field(default=20, ge=1)
    review_reports_per_hour: int = Field(default=20, ge=1)
    # Only accounts with a confirmed email address may review (anti-spam).
    review_requires_verified_email: bool = True

    @model_validator(mode="after")
    def _demo_isolation(self) -> Settings:
        if self.demo_mode and self.environment in ("staging", "production"):
            raise ValueError("DEMO_MODE is only allowed in development and test environments")
        return self

    @property
    def visible_synthetic_datasets(self) -> tuple[str, ...]:
        """Synthetic datasets public pages may show (real data is always visible).

        production/staging: none -- synthetic rows can never leak into a live deployment;
        demo mode: only the demonstration dataset; otherwise: only the dev test fixtures.
        """
        if self.environment in ("staging", "production"):
            return ()
        return ("demo",) if self.demo_mode else ("dev_fixture",)

    # ---- Learned ranking (Phase 7, docs/ML_ARCHITECTURE.md) ----
    # Kill switch: false = always use the weighted engine (fallback is always available).
    ml_ranking_enabled: bool = True
    # Where versioned model artifacts live; must stay inside the repository.
    ml_models_dir: str = "artifacts/models"

    @property
    def ml_models_path(self) -> Path:
        path = (REPO_ROOT / self.ml_models_dir).resolve()
        if not path.is_relative_to(REPO_ROOT):
            raise ValueError("ML_MODELS_DIR must be inside the repository")
        return path

    @field_validator("ml_models_dir")
    @classmethod
    def _models_dir_inside_repo(cls, value: str) -> str:
        if not (REPO_ROOT / value).resolve().is_relative_to(REPO_ROOT):
            raise ValueError("ML_MODELS_DIR must be inside the repository")
        return value

    # Hard cap on any request body (413 above it); must exceed the import size + JSON overhead.
    max_request_body_bytes: int = Field(default=2_500_000, ge=10_000, le=50_000_000)

    email_backend: Literal["dev_outbox", "smtp", "disabled"] = "dev_outbox"
    dev_mail_outbox_dir: str = ".tmp/mail"
    # SMTP delivery (EMAIL_BACKEND=smtp), e.g. Gmail: smtp.gmail.com, port 587, STARTTLS, an
    # App Password (not the account password). Port 465 uses implicit TLS instead.
    smtp_host: str | None = None
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    smtp_from: str | None = None
    smtp_timeout_seconds: float = Field(default=15.0, gt=0, le=120)
    public_web_url: str = "http://127.0.0.1:3000"

    @property
    def is_dev_like(self) -> bool:
        return self.environment in ("development", "test")

    @property
    def secure_cookies(self) -> bool:
        return (not self.is_dev_like) if self.cookie_secure is None else self.cookie_secure

    @property
    def session_cookie_name(self) -> str:
        return "__Host-mm_session" if self.secure_cookies else "mm_session"

    @property
    def csrf_cookie_name(self) -> str:
        return "__Host-mm_csrf" if self.secure_cookies else "mm_csrf"

    @field_validator("trusted_proxy_ips", mode="before")
    @classmethod
    def _split_proxies(cls, value: object) -> object:
        if isinstance(value, str):
            return [ip.strip() for ip in value.split(",") if ip.strip()]
        return value

    @model_validator(mode="after")
    def _smtp_complete(self) -> Settings:
        if self.email_backend == "smtp":
            missing = [
                name
                for name, value in (
                    ("SMTP_HOST", self.smtp_host),
                    ("SMTP_FROM", self.smtp_from),
                )
                if not value
            ]
            if bool(self.smtp_username) != bool(self.smtp_password):
                missing.append("both SMTP_USERNAME and SMTP_PASSWORD (or neither)")
            if missing:
                raise ValueError("EMAIL_BACKEND=smtp needs " + ", ".join(missing))
        return self

    @model_validator(mode="after")
    def _production_safety(self) -> Settings:
        if not self.is_dev_like:
            problems = []
            if self.auth_secret_key is None or len(self.auth_secret_key.get_secret_value()) < 32:
                problems.append("AUTH_SECRET_KEY (>= 32 chars) is required")
            if not self.secure_cookies:
                problems.append("COOKIE_SECURE must not be false")
            if self.password_hash_profile == "test_cheap":  # noqa: S105
                problems.append("PASSWORD_HASH_PROFILE=test_cheap is for tests only")
            if self.email_backend == "dev_outbox":
                problems.append("EMAIL_BACKEND=dev_outbox is for development only")
            if problems:
                raise ValueError(f"Unsafe {self.environment} settings: " + "; ".join(problems))
        return self

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("cors_origins")
    @classmethod
    def _reject_wildcard_origins(cls, value: list[str]) -> list[str]:
        # Credentials are allowed (future session cookies). Starlette answers a "*" origin list
        # with credentials by reflecting ANY origin, so wildcards are refused outright.
        if any("*" in origin for origin in value):
            raise ValueError("CORS_ORIGINS must list explicit origins; '*' is not allowed")
        return value

    @field_validator("database_url")
    @classmethod
    def _validate_database_url(cls, value: SecretStr) -> SecretStr:
        url = PostgresDsn(value.get_secret_value())
        if url.scheme != "postgresql+psycopg":
            raise ValueError("DATABASE_URL must use the 'postgresql+psycopg' scheme")
        return value


@lru_cache
def get_settings() -> Settings:
    """Process-wide settings loaded from the environment (used at startup)."""
    return Settings()


def get_app_settings(request: Request) -> Settings:
    """FastAPI dependency: the settings the running app was created with."""
    settings = request.app.state.settings
    assert isinstance(settings, Settings)  # noqa: S101 - set by create_app
    return settings
