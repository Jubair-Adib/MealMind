"""Recommendation runs, ranked items and consented interaction/feedback records.

Ranking is implemented in Phase 6 (scoring.py / service.py). Runs, items and interactions are
only written for users with an active ``interaction_logging`` consent (service layer).
"""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    PrimaryKeyConstraint,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from mealmind_api.db.base import Base
from mealmind_api.db.enums import RecommendationInteractionType, SyntheticDataset
from mealmind_api.db.types import (
    SYNTHETIC_DATASET_CHECK,
    CreatedAtMixin,
    institution_fk,
    str_enum,
    synthetic_dataset_column,
    uuid_pk,
)


class RecommendationRun(CreatedAtMixin, Base):
    """One ranking request: inputs (budget, area, weights) and algorithm version."""

    __tablename__ = "recommendation_runs"
    __table_args__ = (
        CheckConstraint(
            "budget_bdt IS NULL OR budget_bdt BETWEEN 1 AND 100000", name="budget_range"
        ),
        Index("ix_recommendation_runs_user_created", "user_id", "created_at"),
        CheckConstraint(
            "mode IN ('best_overall', 'cheapest_acceptable', 'best_value', "
            "'closest_acceptable', 'best_quality_within_budget', 'hygiene_focused')",
            name="mode_known",
        ),
        CheckConstraint("origin_kind IN ('none', 'area', 'coordinates')", name="origin_kind"),
        CheckConstraint("ranker IN ('weighted', 'ml')", name="ranker_known"),
        CheckConstraint(
            "(ranker = 'ml') = (model_version IS NOT NULL)", name="model_version_iff_ml"
        ),
        CheckConstraint(SYNTHETIC_DATASET_CHECK, name="synthetic_dataset_consistent"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    institution_id: Mapped[int] = institution_fk()
    mode: Mapped[str] = mapped_column(
        String(32), nullable=False, default="best_overall", server_default="best_overall"
    )
    # How distances were measured: none | area | coordinates. Coordinates are never stored.
    origin_kind: Mapped[str] = mapped_column(
        String(16), nullable=False, default="none", server_default="none"
    )
    algorithm_version: Mapped[str] = mapped_column(String(32), nullable=False)
    budget_bdt: Mapped[int | None] = mapped_column(Integer)
    campus_area_id: Mapped[int | None] = mapped_column(
        ForeignKey("campus_areas.id", ondelete="SET NULL")
    )
    weights: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    filters: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    # Which ranker ordered the results (Phase 7) and, for 'ml', the exact model version.
    ranker: Mapped[str] = mapped_column(
        String(16), nullable=False, default="weighted", server_default="weighted"
    )
    model_version: Mapped[str | None] = mapped_column(String(64))
    is_synthetic: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    synthetic_dataset: Mapped[SyntheticDataset | None] = synthetic_dataset_column(
        "recommendation_run"
    )


class RecommendationRunItem(Base):
    """A ranked result with its score and per-component breakdown (for explanations)."""

    __tablename__ = "recommendation_run_items"
    __table_args__ = (
        PrimaryKeyConstraint("run_id", "rank"),
        UniqueConstraint("run_id", "place_id"),
        CheckConstraint("rank >= 1", name="rank_positive"),
        CheckConstraint("score >= 0 AND score <= 1", name="score_range"),
    )

    run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("recommendation_runs.id", ondelete="CASCADE"), nullable=False
    )
    rank: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    place_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("food_places.id", ondelete="CASCADE"), nullable=False, index=True
    )
    score: Mapped[Decimal] = mapped_column(Numeric(6, 5), nullable=False)
    components: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)


class RecommendationInteraction(CreatedAtMixin, Base):
    """Click/save/dismiss/feedback on a place, optionally tied to the run that showed it."""

    __tablename__ = "recommendation_interactions"
    __table_args__ = (
        # If run_id is set, the place must be one of that run's results.
        ForeignKeyConstraint(
            ["run_id", "place_id"],
            ["recommendation_run_items.run_id", "recommendation_run_items.place_id"],
            ondelete="CASCADE",
            name="fk_recommendation_interactions_run_item",
        ),
        CheckConstraint("comment IS NULL OR char_length(comment) <= 500", name="comment_length"),
        CheckConstraint(SYNTHETIC_DATASET_CHECK, name="synthetic_dataset_consistent"),
        Index("ix_recommendation_interactions_user_created", "user_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    run_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("recommendation_runs.id", ondelete="CASCADE"), index=True
    )
    place_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("food_places.id", ondelete="CASCADE"), nullable=False, index=True
    )
    interaction: Mapped[RecommendationInteractionType] = mapped_column(
        str_enum(RecommendationInteractionType, "recommendation_interaction_type"),
        nullable=False,
    )
    comment: Mapped[str | None] = mapped_column(Text)
    is_synthetic: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    synthetic_dataset: Mapped[SyntheticDataset | None] = synthetic_dataset_column(
        "recommendation_interaction"
    )
