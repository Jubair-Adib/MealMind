"""Food-place catalogue: areas, categories, places, rating summaries, menus and prices.

Schema only in Phase 2 — no CRUD endpoints yet. Prices are whole Bangladeshi taka (BDT).
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from mealmind_api.db.base import Base
from mealmind_api.db.enums import (
    AreaKind,
    DataSource,
    LocationMethod,
    PlaceStatus,
    RecordVerificationStatus,
    SyntheticDataset,
)
from mealmind_api.db.types import (
    SYNTHETIC_DATASET_CHECK,
    GeographyPoint,
    TimestampMixin,
    institution_fk,
    str_enum,
    synthetic_dataset_column,
    uuid_pk,
)

MAX_PRICE_BDT = 100_000
SLUG_CHECK = "slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'"
# Coarse sanity bounds (Bangladesh) enforced by the database; the API applies a tighter
# configurable Dhaka bounding box. Catches swapped latitude/longitude and typos.
BANGLADESH_BOUNDS_CHECK = (
    "{col} IS NULL OR (ST_Y({col}::geometry) BETWEEN 20.5 AND 26.7 "
    "AND ST_X({col}::geometry) BETWEEN 88.0 AND 92.7)"
)
LOCATION_PROVENANCE_CHECKS = (
    ("{col} IS NULL OR location_method IS NOT NULL", "location_has_method"),
    (
        "location_method IS DISTINCT FROM 'synthetic' OR is_synthetic",
        "synthetic_method_only_synthetic",
    ),
    (
        "location_accuracy_m IS NULL OR location_accuracy_m BETWEEN 1 AND 500",
        "location_accuracy_range",
    ),
)
EXTERNAL_REF_CHECK = "external_ref IS NULL OR external_ref ~ '^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$'"


class CampusArea(TimestampMixin, Base):
    """Named area for manual location selection (e.g. TSC, Nilkhet, Palashi, Shahbagh)."""

    __tablename__ = "campus_areas"
    __table_args__ = (
        CheckConstraint(SLUG_CHECK, name="slug_format"),
        CheckConstraint(BANGLADESH_BOUNDS_CHECK.format(col="centroid"), name="centroid_bounds"),
        *(CheckConstraint(c.format(col="centroid"), name=n) for c, n in LOCATION_PROVENANCE_CHECKS),
        Index("ix_campus_areas_centroid", "centroid", postgresql_using="gist"),
        UniqueConstraint("institution_id", "name", name="uq_campus_areas_institution_name"),
        UniqueConstraint("id", "institution_id", name="uq_campus_areas_id_institution"),
        CheckConstraint(SYNTHETIC_DATASET_CHECK, name="synthetic_dataset_consistent"),
        ForeignKeyConstraint(
            ["academic_unit_id", "institution_id"],
            ["academic_units.id", "academic_units.institution_id"],
            name="fk_campus_areas_unit_institution",
        ),
        ForeignKeyConstraint(
            ["residential_hall_id", "institution_id"],
            ["residential_halls.id", "residential_halls.institution_id"],
            name="fk_campus_areas_hall_institution",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, Identity(), primary_key=True)
    institution_id: Mapped[int] = institution_fk()
    # Slugs stay globally unique: they appear in URLs.
    slug: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    kind: Mapped[AreaKind] = mapped_column(
        str_enum(AreaKind, "area_kind"),
        nullable=False,
        default=AreaKind.OTHER,
        server_default=AreaKind.OTHER.value,
    )
    description: Mapped[str | None] = mapped_column(String(300))
    academic_unit_id: Mapped[int | None] = mapped_column(
        ForeignKey("academic_units.id", ondelete="SET NULL")
    )
    residential_hall_id: Mapped[int | None] = mapped_column(
        ForeignKey("residential_halls.id", ondelete="SET NULL")
    )
    centroid: Mapped[object | None] = mapped_column(GeographyPoint())
    # Geographic provenance (Phase 4): how/when/how accurately the coordinate was taken.
    location_method: Mapped[LocationMethod | None] = mapped_column(
        str_enum(LocationMethod, "campus_area_location_method")
    )
    location_accuracy_m: Mapped[int | None] = mapped_column(SmallInteger)
    location_observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Citation for externally sourced coordinates, e.g. "OpenStreetMap node 9034519817".
    location_source: Mapped[str | None] = mapped_column(String(200))
    data_source: Mapped[DataSource] = mapped_column(
        str_enum(DataSource, "campus_area_data_source"), nullable=False
    )
    is_synthetic: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    synthetic_dataset: Mapped[SyntheticDataset | None] = synthetic_dataset_column("campus_area")


class PlaceCategory(Base):
    __tablename__ = "place_categories"
    __table_args__ = (CheckConstraint(SLUG_CHECK, name="slug_format"),)

    id: Mapped[int] = mapped_column(Integer, Identity(), primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)


class MealCategory(Base):
    __tablename__ = "meal_categories"
    __table_args__ = (CheckConstraint(SLUG_CHECK, name="slug_format"),)

    id: Mapped[int] = mapped_column(Integer, Identity(), primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)


class FoodPlace(TimestampMixin, Base):
    __tablename__ = "food_places"
    __table_args__ = (
        CheckConstraint(SLUG_CHECK, name="slug_format"),
        CheckConstraint("char_length(btrim(name)) >= 2", name="name_min"),
        CheckConstraint(
            "verification_status <> 'verified' OR last_verified_at IS NOT NULL",
            name="verified_has_timestamp",
        ),
        CheckConstraint(BANGLADESH_BOUNDS_CHECK.format(col="location"), name="location_bounds"),
        *(CheckConstraint(c.format(col="location"), name=n) for c, n in LOCATION_PROVENANCE_CHECKS),
        CheckConstraint(EXTERNAL_REF_CHECK, name="external_ref_format"),
        CheckConstraint(
            "contact_phone IS NULL OR contact_phone ~ '^[0-9+() -]{6,32}$'",
            name="contact_phone_format",
        ),
        CheckConstraint(
            "archived_at IS NULL OR archived_at >= created_at", name="archived_after_created"
        ),
        Index("ix_food_places_location", "location", postgresql_using="gist"),
        Index("ix_food_places_status_area", "status", "campus_area_id"),
        # Public discovery reads only published, non-archived rows.
        Index(
            "ix_food_places_public",
            "name",
            "id",
            postgresql_where=text("published_at IS NOT NULL AND archived_at IS NULL"),
        ),
        Index(
            "ix_food_places_name_trgm",
            "name",
            postgresql_using="gin",
            postgresql_ops={"name": "gin_trgm_ops"},
        ),
        CheckConstraint(SYNTHETIC_DATASET_CHECK, name="synthetic_dataset_consistent"),
        # A place's area belongs to the place's institution.
        ForeignKeyConstraint(
            ["campus_area_id", "institution_id"],
            ["campus_areas.id", "campus_areas.institution_id"],
            name="fk_food_places_area_institution",
        ),
        # Target of composite keys that keep dependent rows in the place's institution.
        UniqueConstraint("id", "institution_id", name="uq_food_places_id_institution"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    institution_id: Mapped[int] = institution_fk()
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    slug: Mapped[str] = mapped_column(String(180), nullable=False, unique=True)
    description: Mapped[str | None] = mapped_column(Text)
    category_id: Mapped[int] = mapped_column(
        ForeignKey("place_categories.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    campus_area_id: Mapped[int | None] = mapped_column(
        ForeignKey("campus_areas.id", ondelete="RESTRICT"), index=True
    )
    # WGS84 point; distances via ST_Distance(geography) are in meters.
    location: Mapped[object | None] = mapped_column(GeographyPoint())
    # Geographic provenance (Phase 4): how/when/how accurately the coordinate was taken.
    location_method: Mapped[LocationMethod | None] = mapped_column(
        str_enum(LocationMethod, "food_place_location_method")
    )
    location_accuracy_m: Mapped[int | None] = mapped_column(SmallInteger)
    location_observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    address_text: Mapped[str | None] = mapped_column(String(300))
    opening_hours_note: Mapped[str | None] = mapped_column(String(300))
    contact_phone: Mapped[str | None] = mapped_column(String(32))
    # Stable identifier from the source dataset (CSV `place_ref`); enables idempotent imports.
    external_ref: Mapped[str | None] = mapped_column(String(64), unique=True)
    # Visibility lifecycle: draft (published_at NULL) -> published -> archived (never deleted).
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[PlaceStatus] = mapped_column(
        str_enum(PlaceStatus, "place_status"),
        nullable=False,
        default=PlaceStatus.ACTIVE,
        server_default=PlaceStatus.ACTIVE.value,
    )
    verification_status: Mapped[RecordVerificationStatus] = mapped_column(
        str_enum(RecordVerificationStatus, "food_place_verification_status"),
        nullable=False,
        default=RecordVerificationStatus.UNVERIFIED,
        server_default=RecordVerificationStatus.UNVERIFIED.value,
    )
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    data_source: Mapped[DataSource] = mapped_column(
        str_enum(DataSource, "food_place_data_source"), nullable=False
    )
    source_note: Mapped[str | None] = mapped_column(String(500))
    is_synthetic: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    synthetic_dataset: Mapped[SyntheticDataset | None] = synthetic_dataset_column("food_place")
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    last_verified_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    import_batch_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("import_batches.id", ondelete="SET NULL")
    )


class PlaceRatingSummary(Base):
    """Per-place aggregate of published reviews (counts disclosed with every score).

    Optional dimensions keep their own counts so missing hygiene ratings are never
    treated as good hygiene.
    """

    __tablename__ = "place_rating_summaries"
    __table_args__ = (
        *(
            CheckConstraint(
                f"{count} >= 0 AND {total} BETWEEN {count} AND 5 * {count}",
                name=f"{dim}_sum_in_range",
            )
            for dim, total, count in (
                ("overall", "overall_sum", "review_count"),
                ("food_quality", "food_quality_sum", "review_count"),
                ("taste", "taste_sum", "taste_count"),
                ("hygiene", "hygiene_sum", "hygiene_count"),
                ("environment", "environment_sum", "environment_count"),
                ("value", "value_sum", "value_count"),
            )
        ),
        CheckConstraint(
            "hygiene_count <= review_count AND environment_count <= review_count "
            "AND value_count <= review_count AND taste_count <= review_count",
            name="dimension_counts_bounded",
        ),
    )

    place_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("food_places.id", ondelete="CASCADE"), primary_key=True
    )
    review_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    overall_sum: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    food_quality_sum: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    taste_sum: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    taste_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    hygiene_sum: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    hygiene_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    environment_sum: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    environment_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    value_sum: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    value_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    last_review_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class MenuItem(TimestampMixin, Base):
    __tablename__ = "menu_items"
    __table_args__ = (
        UniqueConstraint("place_id", "name"),
        # Target of composite keys that tie a record's item to the record's place.
        UniqueConstraint("id", "place_id", name="uq_menu_items_id_place"),
        CheckConstraint(
            f"current_price_bdt IS NULL OR current_price_bdt BETWEEN 1 AND {MAX_PRICE_BDT}",
            name="price_range",
        ),
        CheckConstraint(
            "current_price_bdt IS NULL OR price_last_verified_at IS NOT NULL "
            "OR price_verification_status <> 'verified'",
            name="verified_price_has_timestamp",
        ),
        CheckConstraint("char_length(btrim(name)) >= 1", name="name_not_blank"),
        CheckConstraint(EXTERNAL_REF_CHECK, name="external_ref_format"),
        # Dietary facts are never shown without saying where they came from.
        CheckConstraint(
            "(is_vegetarian IS NULL AND dietary_notes IS NULL) OR dietary_info_source IS NOT NULL",
            name="dietary_info_has_source",
        ),
        UniqueConstraint("place_id", "external_ref", name="uq_menu_items_place_id_external_ref"),
        Index(
            "ix_menu_items_name_trgm",
            "name",
            postgresql_using="gin",
            postgresql_ops={"name": "gin_trgm_ops"},
        ),
        # Budget filters scan available, non-archived, priced items per place.
        Index(
            "ix_menu_items_place_known_price",
            "place_id",
            "current_price_bdt",
            postgresql_where=text(
                "archived_at IS NULL AND is_available AND current_price_bdt IS NOT NULL"
            ),
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    place_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("food_places.id", ondelete="CASCADE"), nullable=False, index=True
    )
    meal_category_id: Mapped[int | None] = mapped_column(
        ForeignKey("meal_categories.id", ondelete="RESTRICT"), index=True
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(String(500))
    # Whole taka; NULL = price unknown (never guessed).
    current_price_bdt: Mapped[int | None] = mapped_column(Integer)
    price_last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    price_verification_status: Mapped[RecordVerificationStatus] = mapped_column(
        str_enum(RecordVerificationStatus, "menu_price_verification_status"),
        nullable=False,
        default=RecordVerificationStatus.UNVERIFIED,
        server_default=RecordVerificationStatus.UNVERIFIED.value,
    )
    is_available: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    # NULL = unknown (not "no"). Shown only together with its source.
    is_vegetarian: Mapped[bool | None] = mapped_column(Boolean)
    dietary_notes: Mapped[str | None] = mapped_column(String(300))
    dietary_info_source: Mapped[DataSource | None] = mapped_column(
        str_enum(DataSource, "menu_item_dietary_source")
    )
    external_ref: Mapped[str | None] = mapped_column(String(64))
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    data_source: Mapped[DataSource] = mapped_column(
        str_enum(DataSource, "menu_item_data_source"), nullable=False
    )
    is_synthetic: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    import_batch_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("import_batches.id", ondelete="SET NULL")
    )


class MenuItemPriceHistory(Base):
    """Every observed price, with who reported it, when, and whether it was verified."""

    __tablename__ = "menu_item_price_history"
    __table_args__ = (
        CheckConstraint(f"price_bdt BETWEEN 1 AND {MAX_PRICE_BDT}", name="price_range"),
        CheckConstraint(
            "verification_status <> 'verified' OR verified_by_id IS NOT NULL",
            name="verified_has_verifier",
        ),
        Index("ix_menu_item_price_history_item_observed", "menu_item_id", "observed_at"),
        # The same observation (item, time, price) is stored once: re-imports are no-ops.
        UniqueConstraint(
            "menu_item_id",
            "observed_at",
            "price_bdt",
            name="uq_menu_item_price_history_observation",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    menu_item_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("menu_items.id", ondelete="CASCADE"), nullable=False
    )
    price_bdt: Mapped[int] = mapped_column(Integer, nullable=False)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    data_source: Mapped[DataSource] = mapped_column(
        str_enum(DataSource, "price_history_data_source"), nullable=False
    )
    verification_status: Mapped[RecordVerificationStatus] = mapped_column(
        str_enum(RecordVerificationStatus, "price_history_verification_status"),
        nullable=False,
        default=RecordVerificationStatus.UNVERIFIED,
        server_default=RecordVerificationStatus.UNVERIFIED.value,
    )
    reported_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    verified_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    note: Mapped[str | None] = mapped_column(String(300))
    import_batch_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("import_batches.id", ondelete="SET NULL")
    )


class FieldObservation(Base):
    """A structured on-site observation by the project's data-collection team.

    Distinct from student reviews/ratings: recorded by trained collectors following
    docs/DATA_COLLECTION.md, never an official hygiene inspection or certification.
    """

    __tablename__ = "field_observations"
    __table_args__ = (
        CheckConstraint(EXTERNAL_REF_CHECK, name="external_ref_format"),
        CheckConstraint(
            "hygiene_rating IS NULL OR hygiene_rating BETWEEN 1 AND 5", name="hygiene_rating_range"
        ),
        CheckConstraint(
            "environment_rating IS NULL OR environment_rating BETWEEN 1 AND 5",
            name="environment_rating_range",
        ),
        CheckConstraint(
            "num_nonnulls(hygiene_rating, environment_rating, handwashing_available, "
            "drinking_water_visible, seating_available, shaded_or_indoor) >= 1",
            name="has_at_least_one_observation",
        ),
        CheckConstraint("notes IS NULL OR char_length(notes) <= 1000", name="notes_length"),
        CheckConstraint(
            "collector_code IS NULL OR collector_code ~ '^[A-Za-z0-9_-]{1,32}$'",
            name="collector_code_format",
        ),
        Index("ix_field_observations_place_observed", "place_id", "observed_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    place_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("food_places.id", ondelete="CASCADE"), nullable=False
    )
    external_ref: Mapped[str | None] = mapped_column(String(64), unique=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # Pseudonymous collector code (e.g. "C07"), never a name or student ID.
    collector_code: Mapped[str | None] = mapped_column(String(32))
    recorded_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    hygiene_rating: Mapped[int | None] = mapped_column(SmallInteger)
    environment_rating: Mapped[int | None] = mapped_column(SmallInteger)
    handwashing_available: Mapped[bool | None] = mapped_column(Boolean)
    drinking_water_visible: Mapped[bool | None] = mapped_column(Boolean)
    seating_available: Mapped[bool | None] = mapped_column(Boolean)
    shaded_or_indoor: Mapped[bool | None] = mapped_column(Boolean)
    notes: Mapped[str | None] = mapped_column(Text)
    data_source: Mapped[DataSource] = mapped_column(
        str_enum(DataSource, "field_observation_data_source"), nullable=False
    )
    is_synthetic: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    import_batch_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("import_batches.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
