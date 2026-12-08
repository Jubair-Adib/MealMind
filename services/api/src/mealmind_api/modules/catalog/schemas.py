"""Catalogue API schemas (public discovery + admin management)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Literal, Self

from pydantic import BaseModel, Field, model_validator

from mealmind_api.db.enums import (
    AreaKind,
    DataSource,
    LocationMethod,
    PlaceStatus,
    RecordVerificationStatus,
    SyntheticDataset,
)
from mealmind_api.modules.catalog.models import MAX_PRICE_BDT
from mealmind_api.modules.nutrition.schemas import NutritionOut
from mealmind_api.schemas.common import StrictModel
from mealmind_api.schemas.text import CleanLine, CleanText

Name = Annotated[str, Field(min_length=2, max_length=160), CleanLine]
Line300 = Annotated[str, Field(max_length=300), CleanLine]
Line500 = Annotated[str, Field(max_length=500), CleanLine]
Text2000 = Annotated[str, Field(max_length=2000), CleanText]
Text1000 = Annotated[str, Field(max_length=1000), CleanText]
Slug = Annotated[str, Field(min_length=1, max_length=64, pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")]
ExternalRef = Annotated[
    str, Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
]
Phone = Annotated[str, Field(min_length=6, max_length=32, pattern=r"^[0-9+() -]{6,32}$")]
PriceBdt = Annotated[int, Field(ge=1, le=MAX_PRICE_BDT, description="Whole taka")]
Latitude = Annotated[float, Field(ge=-90, le=90)]
Longitude = Annotated[float, Field(ge=-180, le=180)]
Rating = Annotated[int, Field(ge=1, le=5)]
CollectorCode = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,32}$")]

PriceStatus = Literal["verified", "unverified", "unknown"]
PlaceSort = Literal["name", "price_low", "recently_verified", "nearest"]
Accuracy = Annotated[int, Field(ge=1, le=500, description="GPS accuracy radius in meters")]
# Methods an admin may record for new coordinates (never "synthetic"/"unspecified").
AdminLocationMethod = Literal["gps_phone", "gps_device", "surveyed_other", "external_reference"]


# ---- Shared output pieces ----------------------------------------------------------------


class CategoryOut(BaseModel):
    slug: str
    name: str


class AreaOut(BaseModel):
    slug: str
    name: str
    kind: AreaKind


class AreaDetailOut(AreaOut):
    description: str | None
    latitude: float | None
    longitude: float | None
    has_coordinates: bool
    location_method: LocationMethod | None
    location_accuracy_m: int | None
    location_source: str | None = Field(
        default=None, description="Citation for externally sourced coordinates (e.g. OSM)."
    )
    data_source: DataSource
    is_synthetic: bool
    public_place_count: int


class PriceSummary(BaseModel):
    """Only available, non-archived items with a known price count as confirmed prices."""

    min_bdt: int | None
    max_bdt: int | None
    known_price_items: int
    unknown_price_items: int


# ---- Public discovery --------------------------------------------------------------------


class DistanceInfo(BaseModel):
    """Straight-line distance from the chosen origin plus a walking-time ESTIMATE.

    Not a routed walking distance; see LocationContext.estimation for the assumptions.
    """

    straight_line_m: int
    estimated_walk_m: int
    estimated_walk_minutes: int


class EstimationInfo(BaseModel):
    method: Literal["straight_line_estimate"] = "straight_line_estimate"
    distance_source: str = "PostGIS ST_Distance on geography (WGS84 spheroid), meters"
    walking_speed_mps: float
    detour_factor: float
    formula: str = (
        "estimated_walk_m = straight_line_m * detour_factor; "
        "estimated_walk_minutes = ceil(estimated_walk_m / walking_speed_mps / 60)"
    )
    note: str = (
        "Estimates only. Straight-line distance is a lower bound on walking distance; the "
        "actual route can be longer. Request a walking route for a routed distance."
    )


class LocationContext(BaseModel):
    origin_source: Literal["coordinates", "area"]
    area: AreaOut | None
    latitude: float
    longitude: float
    requested_radius_m: int
    effective_radius_m: int = Field(
        description="min(radius_m, straight-line distance allowed by max_walk_minutes)"
    )
    max_walk_minutes: int | None
    places_without_location: int = Field(
        description="Matching published places excluded because their coordinates are unknown"
    )
    estimation: EstimationInfo


class RatingBrief(BaseModel):
    """Mean of published student overall ratings (1-5) with the number of reviews."""

    overall_mean: float
    review_count: int


class PlaceListItem(BaseModel):
    id: uuid.UUID
    slug: str
    name: str
    category: CategoryOut
    area: AreaOut | None
    status: PlaceStatus
    address: str | None
    prices: PriceSummary
    within_budget_items: int | None = Field(
        description="Confirmed items (available, known price) matching the price/budget filter; "
        "null when no price filter was given."
    )
    verification_status: RecordVerificationStatus
    last_verified_at: datetime | None
    data_source: DataSource
    is_synthetic: bool
    synthetic_dataset: SyntheticDataset | None = None
    has_location: bool
    latitude: float | None = None
    longitude: float | None = None
    distance: DistanceInfo | None = None
    rating: RatingBrief | None = Field(
        default=None, description="Published student reviews; null when there are none."
    )


class PlaceListResponse(BaseModel):
    items: list[PlaceListItem]
    total: int
    limit: int
    offset: int
    sort: PlaceSort
    location: LocationContext | None = None


class PlaceMapResponse(BaseModel):
    """Every matching place with coordinates (capped), for the map view."""

    items: list[PlaceListItem]
    total: int
    truncated: bool
    places_without_location: int
    location: LocationContext | None = None


class ObservationOut(BaseModel):
    observed_at: datetime
    hygiene_rating: int | None
    environment_rating: int | None
    handwashing_available: bool | None
    drinking_water_visible: bool | None
    seating_available: bool | None
    shaded_or_indoor: bool | None
    notes: str | None
    data_source: DataSource
    is_synthetic: bool


class ObservationSummary(BaseModel):
    """Field observations by the data team — NOT student ratings, NOT an official inspection."""

    count: int
    latest_observed_at: datetime | None
    hygiene_rating_count: int
    hygiene_rating_mean: float | None
    environment_rating_count: int
    environment_rating_mean: float | None
    recent: list[ObservationOut]


class PlaceDetail(PlaceListItem):
    description: str | None
    opening_hours_note: str | None
    contact_phone: str | None
    location_method: LocationMethod | None
    location_accuracy_m: int | None
    location_observed_at: datetime | None
    source_note: str | None
    updated_at: datetime
    observations: ObservationSummary


class MenuItemOut(BaseModel):
    id: uuid.UUID
    name: str
    description: str | None
    meal_category: CategoryOut | None
    price_bdt: int | None = Field(description="null = price unknown")
    price_status: PriceStatus
    price_last_verified_at: datetime | None
    price_observed_at: datetime | None = Field(description="Date of the latest price observation")
    is_available: bool
    is_vegetarian: bool | None = Field(description="null = unknown")
    dietary_notes: str | None
    dietary_info_source: DataSource | None
    data_source: DataSource
    is_synthetic: bool
    updated_at: datetime
    nutrition: NutritionOut | None = Field(
        default=None, description="Per serving, with basis and source; null = not recorded."
    )


class MenuResponse(BaseModel):
    place_slug: str
    items: list[MenuItemOut]


# ---- Admin: places -----------------------------------------------------------------------


class _Coordinates(StrictModel):
    latitude: Latitude | None = None
    longitude: Longitude | None = None
    location_method: AdminLocationMethod | None = None
    location_accuracy_m: Accuracy | None = None
    location_observed_at: datetime | None = None

    @model_validator(mode="after")
    def _both_or_neither(self) -> Self:
        fields = self.model_fields_set
        if ("latitude" in fields) != ("longitude" in fields):
            raise ValueError("Provide latitude and longitude together.")
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Latitude and longitude must both be set or both be null.")
        if self.latitude is not None and self.location_method is None:
            raise ValueError("Say how the coordinates were obtained (location_method).")
        return self


class PlaceCreate(_Coordinates):
    name: Name
    slug: Slug | None = None
    category_slug: Slug
    area_slug: Slug | None = None
    description: Text2000 | None = None
    address_text: Line300 | None = None
    opening_hours_note: Line300 | None = None
    contact_phone: Phone | None = None
    status: PlaceStatus = PlaceStatus.ACTIVE
    data_source: DataSource
    source_note: Line500 | None = None
    external_ref: ExternalRef | None = None


class PlaceUpdate(_Coordinates):
    """PATCH: only provided fields change. Verification uses the dedicated endpoints."""

    name: Name | None = None
    category_slug: Slug | None = None
    area_slug: Slug | None = None
    description: Text2000 | None = None
    address_text: Line300 | None = None
    opening_hours_note: Line300 | None = None
    contact_phone: Phone | None = None
    status: PlaceStatus | None = None
    data_source: DataSource | None = None
    source_note: Line500 | None = None
    external_ref: ExternalRef | None = None
    verification_status: Literal["unverified", "disputed"] | None = None


class VerifyRequest(StrictModel):
    note: Annotated[str, Field(min_length=3, max_length=300), CleanLine]


class AdminPlaceOut(PlaceDetail):
    external_ref: str | None
    published_at: datetime | None
    archived_at: datetime | None
    visibility: Literal["draft", "published", "archived"]
    created_at: datetime


class AdminPlaceListItem(BaseModel):
    id: uuid.UUID
    slug: str
    name: str
    category: CategoryOut
    area: AreaOut | None
    status: PlaceStatus
    visibility: Literal["draft", "published", "archived"]
    verification_status: RecordVerificationStatus
    data_source: DataSource
    is_synthetic: bool
    synthetic_dataset: SyntheticDataset | None = None
    external_ref: str | None
    updated_at: datetime
    menu_item_count: int


# ---- Admin: menu items & prices ----------------------------------------------------------


class _Dietary(StrictModel):
    is_vegetarian: bool | None = None
    dietary_notes: Line300 | None = None
    dietary_info_source: DataSource | None = None

    @model_validator(mode="after")
    def _source_required(self) -> Self:
        if (self.is_vegetarian is not None or self.dietary_notes) and not self.dietary_info_source:
            raise ValueError("Dietary information needs a source (dietary_info_source).")
        return self


class InitialPrice(StrictModel):
    price_bdt: PriceBdt
    observed_at: datetime
    verified: bool = False
    note: Line300 | None = None


class MenuItemCreate(_Dietary):
    name: Name
    description: Line500 | None = None
    meal_category_slug: Slug | None = None
    is_available: bool = True
    data_source: DataSource
    external_ref: ExternalRef | None = None
    price: InitialPrice | None = None


class MenuItemUpdate(_Dietary):
    name: Name | None = None
    description: Line500 | None = None
    meal_category_slug: Slug | None = None
    is_available: bool | None = None
    data_source: DataSource | None = None
    external_ref: ExternalRef | None = None


class PriceObservationCreate(StrictModel):
    price_bdt: PriceBdt
    observed_at: datetime
    data_source: DataSource
    verified: bool = Field(
        default=False,
        description="True only if the price was checked first-hand (e.g. menu board, receipt).",
    )
    note: Line300 | None = None


class ClearPriceRequest(StrictModel):
    reason: Annotated[str, Field(min_length=3, max_length=300), CleanLine]


class PriceHistoryOut(BaseModel):
    id: int
    price_bdt: int
    observed_at: datetime
    recorded_at: datetime
    data_source: DataSource
    verification_status: RecordVerificationStatus
    note: str | None
    is_current: bool


class PublicPriceOut(BaseModel):
    """One dated price observation as shown to students (no internal notes or recorder)."""

    price_bdt: int
    observed_at: datetime
    verification_status: RecordVerificationStatus
    is_current: bool


class PublicPriceHistory(BaseModel):
    item_id: uuid.UUID
    item_name: str
    prices: list[PublicPriceOut]


class AdminMenuItemOut(MenuItemOut):
    place_id: uuid.UUID
    external_ref: str | None
    archived_at: datetime | None
    price_history_count: int


# ---- Admin: observations & areas ---------------------------------------------------------


class ObservationCreate(StrictModel):
    observed_at: datetime
    collector_code: CollectorCode | None = None
    hygiene_rating: Rating | None = None
    environment_rating: Rating | None = None
    handwashing_available: bool | None = None
    drinking_water_visible: bool | None = None
    seating_available: bool | None = None
    shaded_or_indoor: bool | None = None
    notes: Text1000 | None = None
    data_source: DataSource = DataSource.FIELD_SURVEY
    external_ref: ExternalRef | None = None

    @model_validator(mode="after")
    def _something_observed(self) -> Self:
        values = (
            self.hygiene_rating,
            self.environment_rating,
            self.handwashing_available,
            self.drinking_water_visible,
            self.seating_available,
            self.shaded_or_indoor,
        )
        if all(v is None for v in values):
            raise ValueError("Record at least one observation value.")
        return self


class AdminObservationOut(ObservationOut):
    id: uuid.UUID
    collector_code: str | None
    external_ref: str | None
    created_at: datetime


class AreaCreate(_Coordinates):
    slug: Slug
    name: Annotated[str, Field(min_length=2, max_length=120), CleanLine]
    kind: AreaKind
    description: Line300 | None = None
    academic_unit_id: int | None = Field(default=None, ge=1)
    residential_hall_id: int | None = Field(default=None, ge=1)
    data_source: DataSource


class AreaUpdate(_Coordinates):
    name: Annotated[str, Field(min_length=2, max_length=120), CleanLine] | None = None
    kind: AreaKind | None = None
    description: Line300 | None = None
    academic_unit_id: int | None = Field(default=None, ge=1)
    residential_hall_id: int | None = Field(default=None, ge=1)
    data_source: DataSource | None = None
