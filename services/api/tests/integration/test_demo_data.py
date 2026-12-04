"""Demo dataset seeding, provenance, idempotency, safe reset and production isolation."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from mealmind_api.core.config import Settings
from mealmind_api.db.enums import DataSource, DuVerificationStatus, SyntheticDataset
from mealmind_api.modules.catalog.models import CampusArea, FoodPlace, PlaceCategory
from mealmind_api.modules.catalog.service import PlaceFilters, list_public_places
from mealmind_api.modules.demo import seeding
from mealmind_api.modules.demo.models import SyntheticDatasetRun
from mealmind_api.modules.engagement.models import Review, UserFavorite, UserPreferenceProfile
from mealmind_api.modules.identity.models import User
from mealmind_api.modules.identity.security import verify_password
from mealmind_api.modules.recommendations.models import (
    RecommendationInteraction,
    RecommendationRun,
    RecommendationRunItem,
)

from .conftest import Api, UserFactory

pytestmark = pytest.mark.db
DEMO = SyntheticDataset.DEMO


def count(db: Session, model: Any, *where: Any) -> int:
    return int(db.execute(select(func.count()).select_from(model).where(*where)).scalar_one())


@pytest.fixture
def seeded(db: Session, auth_settings: Settings) -> seeding.SeedResult:
    return seeding.seed_demo(db, auth_settings)


def dev_fixture_place(db: Session) -> FoodPlace:
    category = db.execute(select(PlaceCategory).where(PlaceCategory.slug == "cafe")).scalar_one()
    place = FoodPlace(
        name="[DEV] Fixture Café",
        slug=f"dev-fixture-{uuid.uuid4().hex[:6]}",
        category_id=category.id,
        data_source=DataSource.SYNTHETIC_SEED,
        is_synthetic=True,
        synthetic_dataset=SyntheticDataset.DEV_FIXTURE,
        published_at=datetime.now(UTC),
    )
    db.add(place)
    db.commit()
    return place


def test_seed_counts_provenance_and_constraints(
    db: Session, seeded: seeding.SeedResult, auth_settings: Settings
) -> None:
    assert seeded.action == "generated"
    assert count(db, FoodPlace, FoodPlace.synthetic_dataset == DEMO) == 80
    assert count(db, Review, Review.synthetic_dataset == DEMO) == 2000
    demo_students = select(User.id).where(User.synthetic_dataset == DEMO)
    assert count(db, UserPreferenceProfile, UserPreferenceProfile.user_id.in_(demo_students)) == 250
    # Provenance on every demo row.
    assert count(db, FoodPlace, FoodPlace.synthetic_dataset == DEMO, ~FoodPlace.is_synthetic) == 0
    assert count(db, User, User.synthetic_dataset == DEMO, ~User.is_synthetic) == 0
    assert (
        count(
            db,
            FoodPlace,
            FoodPlace.synthetic_dataset == DEMO,
            FoodPlace.data_source != DataSource.SYNTHETIC_SEED,
        )
        == 0
    )
    # No synthetic reviewer is ever presented as a genuinely verified DU student.
    assert (
        count(
            db,
            Review,
            Review.is_synthetic,
            Review.author_du_status == DuVerificationStatus.VERIFIED,
        )
        == 0
    )
    assert count(db, Review, Review.simulated_du_verified, ~Review.is_synthetic) == 0
    # Demo reviews only on demo places; real reference areas stay real.
    assert (
        count(
            db,
            Review,
            Review.synthetic_dataset == DEMO,
            Review.place_id.not_in(select(FoodPlace.id).where(FoodPlace.synthetic_dataset == DEMO)),
        )
        == 0
    )
    assert count(db, CampusArea, CampusArea.synthetic_dataset == DEMO) == 0
    # Demo accounts cannot sign in.
    user = db.execute(select(User).where(User.synthetic_dataset == DEMO).limit(1)).scalar_one()
    assert not verify_password(user.password_hash, "anything", auth_settings)
    run = db.execute(select(SyntheticDatasetRun)).scalar_one()
    assert run.content_sha256 == seeded.content_sha256 and run.counts["reviews"] == 2000


def test_seeded_interactions_carry_provenance(db: Session, seeded: seeding.SeedResult) -> None:
    """Phase 7: ~10,000 simulated impressions stored as demo rows of demo students only."""
    assert count(db, RecommendationRun, RecommendationRun.synthetic_dataset == DEMO) == 1000
    demo_runs = select(RecommendationRun.id).where(RecommendationRun.synthetic_dataset == DEMO)
    assert count(db, RecommendationRunItem, RecommendationRunItem.run_id.in_(demo_runs)) == 10_000
    assert seeded.counts["impressions"] == 10_000 and seeded.counts["interactions"] == 10_000
    demo_users = select(User.id).where(User.synthetic_dataset == DEMO)
    demo_places = select(FoodPlace.id).where(FoodPlace.synthetic_dataset == DEMO)
    for model in (RecommendationRun, RecommendationInteraction, UserFavorite):
        assert count(db, model, model.synthetic_dataset == DEMO, ~model.is_synthetic) == 0
        assert (
            count(db, model, model.synthetic_dataset == DEMO, model.user_id.not_in(demo_users)) == 0
        )
    assert (
        count(db, RecommendationInteraction, RecommendationInteraction.synthetic_dataset == DEMO)
        > 2000
    )
    assert (
        count(db, UserFavorite, UserFavorite.synthetic_dataset == DEMO)
        == seeded.counts["favorites"]
    )
    assert (
        count(db, RecommendationRunItem, RecommendationRunItem.run_id.in_(demo_runs),
              RecommendationRunItem.place_id.not_in(demo_places))
        == 0
    )  # fmt: skip
    assert count(db, RecommendationRun, RecommendationRun.synthetic_dataset == DEMO,
                 RecommendationRun.ranker != "weighted") == 0  # fmt: skip
    # Hidden simulator traits are never stored anywhere.
    run = db.execute(select(SyntheticDatasetRun)).scalar_one()
    assert "true_weights" not in str(run.parameters) and "category_affinity" not in str(run.counts)


def test_seeding_is_idempotent_and_deterministic(
    db: Session, seeded: seeding.SeedResult, auth_settings: Settings
) -> None:
    again = seeding.seed_demo(db, auth_settings)
    assert again.action == "unchanged" and again.content_sha256 == seeded.content_sha256
    forced = seeding.seed_demo(db, auth_settings, force=True)
    assert forced.action == "generated" and forced.content_sha256 == seeded.content_sha256
    assert forced.removed["food_places"] == 80
    assert count(db, FoodPlace, FoodPlace.synthetic_dataset == DEMO) == 80
    assert count(db, SyntheticDatasetRun) == 1


def test_reset_removes_only_demo_rows(
    db: Session, seeded: seeding.SeedResult, auth_settings: Settings, make_user: UserFactory
) -> None:
    fixture = dev_fixture_place(db)
    real_user = make_user()
    removed = seeding.reset_and_commit(db, auth_settings)
    assert removed["food_places"] == 80 and removed["reviews"] == 2000
    assert count(db, FoodPlace, FoodPlace.synthetic_dataset == DEMO) == 0
    assert count(db, User, User.synthetic_dataset == DEMO) == 0
    assert db.get(FoodPlace, fixture.id) is not None
    assert db.get(User, real_user.id) is not None
    assert count(db, CampusArea, CampusArea.slug == "tsc") == 1  # reference data kept
    assert count(db, RecommendationRun, RecommendationRun.synthetic_dataset == DEMO) == 0
    assert count(db, UserFavorite, UserFavorite.synthetic_dataset == DEMO) == 0


def test_reset_refuses_when_real_records_depend_on_demo_data(
    db: Session, seeded: seeding.SeedResult, auth_settings: Settings, make_user: UserFactory
) -> None:
    real = make_user()
    place = db.execute(
        select(FoodPlace).where(FoodPlace.synthetic_dataset == DEMO).limit(1)
    ).scalar_one()
    db.add(
        Review(
            place_id=place.id,
            author_id=real.id,
            rating_overall=4,
            rating_food_quality=4,
            author_du_status=DuVerificationStatus.UNVERIFIED,
        )
    )
    db.commit()
    with pytest.raises(seeding.DemoSeedError, match="real reviews on demo places"):
        seeding.reset_and_commit(db, auth_settings)
    assert count(db, FoodPlace, FoodPlace.synthetic_dataset == DEMO) == 80  # nothing deleted


def test_never_runs_in_production(db: Session, auth_settings: Settings) -> None:
    production = auth_settings.model_copy(update={"environment": "production"})
    with pytest.raises(seeding.DemoSeedError):
        seeding.seed_demo(db, production)
    with pytest.raises(seeding.DemoSeedError):
        seeding.reset_and_commit(db, production)
    with pytest.raises(ValueError, match="DEMO_MODE"):
        Settings(
            _env_file=None,
            environment="production",
            demo_mode=True,
            auth_secret_key="x" * 40,
        )


def test_dataset_visibility_by_mode(
    db: Session, seeded: seeding.SeedResult, auth_settings: Settings, api: Api
) -> None:
    fixture = dev_fixture_place(db)

    def visible(datasets: tuple[str, ...]) -> set[str | None]:
        items, _ = list_public_places(
            db, PlaceFilters(institution_id=1, datasets=datasets), limit=50, offset=0
        )
        rows = db.execute(
            select(FoodPlace.synthetic_dataset).where(FoodPlace.id.in_([i.id for i in items]))
        ).scalars()
        return set(rows)

    # Production shows no synthetic rows at all.
    production = auth_settings.model_copy(update={"environment": "production"})
    assert production.visible_synthetic_datasets == ()
    assert visible(()) <= {None}
    # Development without demo mode: dev fixtures, never demo data.
    assert auth_settings.visible_synthetic_datasets == ("dev_fixture",)
    body = api.get("/places", params={"limit": 50}).json()
    assert all(item["synthetic_dataset"] != "demo" for item in body["items"])
    assert any(item["slug"] == fixture.slug for item in body["items"])
    assert api.get("/deployment").json()["demo_mode"] is False
    # Demo mode: demo data (natural names, no [DEV]), dev fixtures hidden.
    auth_settings.demo_mode = True
    try:
        body = api.get("/places", params={"limit": 50, "sort": "name"}).json()
        assert body["total"] >= 70
        assert all(item["synthetic_dataset"] == "demo" for item in body["items"])
        assert all("[DEV]" not in item["name"] for item in body["items"])
        assert api.get(f"/places/{fixture.slug}").status_code == 404
        first = body["items"][0]
        reviews = api.get(f"/places/{first['slug']}/reviews").json()
        assert reviews["summary"]["synthetic_review_count"] == reviews["summary"]["review_count"]
        meta = api.get("/deployment").json()
        assert meta["demo_mode"] is True and meta["institution"]["short_name"] == "DU"
    finally:
        auth_settings.demo_mode = False
