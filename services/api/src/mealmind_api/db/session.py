"""Database engine and session management (SQLAlchemy 2.x, psycopg 3)."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from functools import lru_cache

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from mealmind_api.core.config import get_settings


@lru_cache
def get_engine() -> Engine:
    settings = get_settings()
    return create_engine(
        settings.database_url.get_secret_value(),
        echo=settings.database_echo,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
        connect_args={
            "connect_timeout": settings.database_connect_timeout_seconds,
            # Sessions run in UTC; display conversion to Asia/Dhaka happens at the edge.
            "options": "-c timezone=UTC",
        },
    )


@lru_cache
def get_sessionmaker() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """FastAPI dependency yielding a request-scoped session."""
    session = get_sessionmaker()()
    try:
        yield session
    finally:
        session.close()


@dataclass(frozen=True)
class DatabaseStatus:
    reachable: bool
    postgis_version: str | None


def check_database(engine: Engine | None = None) -> DatabaseStatus:
    """Probe connectivity and PostGIS availability. Never raises."""
    engine = engine or get_engine()
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
            try:
                version = connection.execute(text("SELECT postgis_lib_version()")).scalar_one()
            except SQLAlchemyError:
                return DatabaseStatus(reachable=True, postgis_version=None)
            return DatabaseStatus(reachable=True, postgis_version=str(version))
    except SQLAlchemyError:
        return DatabaseStatus(reachable=False, postgis_version=None)
