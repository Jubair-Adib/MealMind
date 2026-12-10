"""Database-level integrity: constraints reject invalid states even if application code errs."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from mealmind_api.db.base import Base
from mealmind_api.db.enums import (
    DataSource,
    DuVerificationStatus,
    ModerationActionType,
    ModerationTargetType,
    RecommendationInteractionType,
    VerificationEvidenceType,
    VerificationRequestStatus,
)
from mealmind_api.modules.catalog.models import (
    FoodPlace,
    MenuItem,
    MenuItemPriceHistory,
    PlaceCategory,
    PlaceRatingSummary,
)
from mealmind_api.modules.engagement.models import (
    ModerationAction,
    Review,
    UserPreferenceProfile,
)
from mealmind_api.modules.identity.models import User, UserSession
from mealmind_api.modules.institutions.models import Institution
from mealmind_api.modules.organization.models import StudentProfile
from mealmind_api.modules.recommendations.models import (
    RecommendationInteraction,
    RecommendationRun,
    RecommendationRunItem,
)
from mealmind_api.modules.verification.models import StudentVerificationRequest

from .conftest import UserFactory

pytestmark = pytest.mark.db


def assert_rejected(db: Session, *objects: Any) -> None:
    # The objects must be added inside the savepoint so its rollback discards them.
    with pytest.raises(IntegrityError), db.begin_nested():  # noqa: PT012
        db.add_all(objects)
        db.flush()


@pytest.fixture
def place(db: Session) -> FoodPlace:
    category = PlaceCategory(slug=f"cat-{uuid.uuid4().hex[:6]}", name=f"Cat {uuid.uuid4().hex[:6]}")
    db.add(category)
    db.flush()
    p = FoodPlace(
        name="Test Canteen",
        slug=f"test-canteen-{uuid.uuid4().hex[:6]}",
        category_id=category.id,
        data_source=DataSource.SYNTHETIC_SEED,
        is_synthetic=True,
        synthetic_dataset="dev_fixture",
    )
    db.add(p)
    db.flush()
    return p


def test_all_model_tables_exist(db: Session) -> None:
    tables = set(inspect(db.connection()).get_table_names())
    assert set(Base.metadata.tables) <= tables
    # Phase 5: institutions, dataset runs; Phase 7: ml_model_activations;
    # canteen demand: academic_calendar_days, canteen_sales_records, canteen_pre_orders;
    # student meal plans: meal_intentions; canteen managers: canteen_manager_assignments;
    # healthy food mode: menu_item_nutrition.
    assert len(Base.metadata.tables) == 39


def test_spatial_columns_and_indexes(db: Session) -> None:
    columns = db.execute(
        text(
            "SELECT f_table_name, f_geography_column, srid, type FROM geography_columns ORDER BY 1"
        )
    ).all()
    assert [(c[0], c[2], c[3]) for c in columns] == [
        ("campus_areas", 4326, "Point"),
        ("food_places", 4326, "Point"),
        ("residential_halls", 4326, "Point"),
    ]
    gist = (
        db.execute(
            text(
                "SELECT indexname FROM pg_indexes WHERE indexdef ILIKE '%USING gist%' "
                "AND schemaname = 'public'"
            )
        )
        .scalars()
        .all()
    )
    assert {
        "ix_food_places_location",
        "ix_residential_halls_location",
        "ix_campus_areas_centroid",
    } <= set(gist)


def test_place_location_distance_in_meters(db: Session, place: FoodPlace) -> None:
    db.execute(
        text(
            "UPDATE food_places SET location = ST_SetSRID(ST_MakePoint(90.3960, 23.7330), 4326)"
            "::geography, location_method = 'synthetic' WHERE id = :id"
        ),
        {"id": place.id},
    )
    meters = db.execute(
        text(
            "SELECT ST_Distance(location, "
            "ST_SetSRID(ST_MakePoint(90.3860, 23.7330), 4326)::geography) "
            "FROM food_places WHERE id = :id"
        ),
        {"id": place.id},
    ).scalar_one()
    assert 950 < float(meters) < 1100


def test_user_constraints(db: Session, make_user: UserFactory) -> None:
    existing = make_user(email="taken@example.com")
    assert_rejected(db, User(email="Upper@Example.com", password_hash="x"))
    assert_rejected(db, User(email="no-at-sign", password_hash="x"))
    assert_rejected(db, User(email=existing.email, password_hash="x"))
    # The ORM already refuses unknown roles; prove the database CHECK does too.
    with pytest.raises(IntegrityError), db.begin_nested():
        db.execute(
            text(
                "INSERT INTO users (email, password_hash, role) "
                "VALUES ('role@example.com', 'x', 'superuser')"
            )
        )


def test_session_constraints(db: Session, make_user: UserFactory) -> None:
    user = make_user()
    now = datetime.now(UTC)
    base = {"user_id": user.id, "csrf_token_hash": b"c" * 32, "created_at": now}
    assert_rejected(
        db, UserSession(token_hash=b"a" * 32, expires_at=now, idle_expires_at=now, **base)
    )
    assert_rejected(
        db,
        UserSession(
            token_hash=b"b" * 32,
            expires_at=now + timedelta(hours=1),
            idle_expires_at=now + timedelta(hours=2),
            **base,
        ),
    )
    assert_rejected(
        db,
        UserSession(
            token_hash=b"d" * 32,
            expires_at=now + timedelta(hours=1),
            idle_expires_at=now + timedelta(minutes=5),
            revoked_at=now,
            revoked_reason=None,
            **base,
        ),
    )


def test_du_verified_requires_a_confirmed_institutional_email(
    db: Session, make_user: UserFactory
) -> None:
    user = make_user(complete_profile=True)
    profile = db.get(StudentProfile, user.id)
    assert profile is not None
    for verified_at, email in ((None, None), (datetime.now(UTC), None), (None, "a@du.ac.bd")):
        with db.begin_nested():
            profile.du_verification_status = DuVerificationStatus.VERIFIED
            profile.du_verified_at = verified_at
            profile.du_verified_email = email
            with pytest.raises(IntegrityError):
                db.flush()
        db.refresh(profile)
        assert profile.du_verification_status == DuVerificationStatus.UNVERIFIED
    # Retired statuses ('pending', 'rejected') are rejected by the database.
    with pytest.raises(IntegrityError), db.begin_nested():
        db.execute(
            text(
                "UPDATE student_profiles SET du_verification_status = 'pending' WHERE user_id = :u"
            ),
            {"u": user.id},
        )


def test_institution_email_domain_list_format(db: Session) -> None:
    du = db.get(Institution, 1)
    assert du is not None and du.student_email_domains == ["du.ac.bd"]
    too_many = [f"d{i}.bd" for i in range(21)]
    for bad in (["DU.AC.BD"], ["du"], ["-du.ac.bd"], ["du.ac.bd/"], too_many):
        with db.begin_nested():
            du.student_email_domains = bad
            with pytest.raises(IntegrityError):
                db.flush()
        db.refresh(du)


def test_legacy_verification_request_constraints(  # table kept, unused (ADR 0023)
    db: Session, make_user: UserFactory
) -> None:
    user, admin = make_user(), make_user()
    ok = {
        "user_id": user.id,
        "evidence_type": VerificationEvidenceType.STUDENT_ID_CARD,
        "evidence_description": "Showing DU ID card in person",
    }
    assert_rejected(db, StudentVerificationRequest(**ok, status=VerificationRequestStatus.APPROVED))
    assert_rejected(
        db,
        StudentVerificationRequest(
            **ok,
            status=VerificationRequestStatus.APPROVED,
            reviewed_by_id=user.id,
            reviewed_at=datetime.now(UTC),
            decision_note="self approve",
        ),
    )
    assert_rejected(db, StudentVerificationRequest(**{**ok, "evidence_description": "short"}))
    assert_rejected(
        db, StudentVerificationRequest(**ok, reviewed_by_id=admin.id, reviewed_at=datetime.now(UTC))
    )  # pending but reviewed
    db.add(StudentVerificationRequest(**ok))
    db.flush()
    assert_rejected(db, StudentVerificationRequest(**ok))  # second pending request


def test_review_and_rating_constraints(
    db: Session, make_user: UserFactory, place: FoodPlace
) -> None:
    author = make_user()
    ok = {
        "place_id": place.id,
        "author_id": author.id,
        "rating_overall": 4,
        "rating_food_quality": 4,
        "author_du_status": DuVerificationStatus.UNVERIFIED,
    }
    assert_rejected(db, Review(**{**ok, "rating_overall": 6}))
    assert_rejected(db, Review(**{**ok, "rating_food_quality": 0}))
    assert_rejected(db, Review(**ok, rating_hygiene=9))
    assert_rejected(db, Review(**ok, comment="x" * 1001))
    db.add(Review(**ok, visited_on=date(2026, 11, 1)))
    db.flush()
    assert_rejected(db, Review(**ok))  # one review per user per place
    assert_rejected(db, PlaceRatingSummary(place_id=place.id, review_count=1, overall_sum=6))
    assert_rejected(
        db,
        PlaceRatingSummary(
            place_id=place.id,
            review_count=1,
            overall_sum=4,
            food_quality_sum=4,
            hygiene_count=2,
            hygiene_sum=8,
        ),
    )


def test_price_constraints(db: Session, place: FoodPlace, make_user: UserFactory) -> None:
    item_ok = {"place_id": place.id, "name": "Khichuri", "data_source": DataSource.SYNTHETIC_SEED}
    assert_rejected(db, MenuItem(**item_ok, current_price_bdt=0))
    assert_rejected(db, MenuItem(**item_ok, current_price_bdt=100_001))
    assert_rejected(
        db, MenuItem(**item_ok, current_price_bdt=60, price_verification_status="verified")
    )
    item = MenuItem(**item_ok, current_price_bdt=60)
    db.add(item)
    db.flush()
    assert_rejected(db, MenuItem(**item_ok))  # duplicate name within a place
    history = {
        "menu_item_id": item.id,
        "observed_at": datetime.now(UTC),
        "data_source": DataSource.SYNTHETIC_SEED,
    }
    assert_rejected(db, MenuItemPriceHistory(**history, price_bdt=-5))
    assert_rejected(
        db, MenuItemPriceHistory(**history, price_bdt=60, verification_status="verified")
    )
    db.add(
        MenuItemPriceHistory(
            **history, price_bdt=60, verification_status="verified", verified_by_id=make_user().id
        )
    )
    db.flush()


def test_preference_weights_must_sum_to_one(db: Session, make_user: UserFactory) -> None:
    user = make_user()
    assert_rejected(db, UserPreferenceProfile(user_id=user.id, weight_price=Decimal("0.900")))
    assert_rejected(db, UserPreferenceProfile(user_id=user.id, max_budget_bdt=0))
    db.add(UserPreferenceProfile(user_id=user.id, max_budget_bdt=80))  # defaults sum to 1
    db.flush()


def test_moderation_action_needs_exactly_one_matching_target(
    db: Session, make_user: UserFactory, place: FoodPlace
) -> None:
    moderator, target = make_user(), make_user()
    base = {
        "moderator_id": moderator.id,
        "reason": "policy violation",
        "action": ModerationActionType.SUSPEND_USER,
    }
    assert_rejected(db, ModerationAction(**base, target_type=ModerationTargetType.USER))
    assert_rejected(
        db,
        ModerationAction(
            **base,
            target_type=ModerationTargetType.USER,
            target_user_id=target.id,
            place_id=place.id,
        ),
    )
    assert_rejected(
        db,
        ModerationAction(**base, target_type=ModerationTargetType.REVIEW, target_user_id=target.id),
    )
    db.add(
        ModerationAction(**base, target_type=ModerationTargetType.USER, target_user_id=target.id)
    )
    db.flush()


def test_recommendation_interaction_must_reference_a_shown_item(
    db: Session,
    make_user: UserFactory,
    place: FoodPlace,
) -> None:
    user = make_user()
    run = RecommendationRun(user_id=user.id, algorithm_version="test", weights={"w_p": 1})
    db.add(run)
    db.flush()
    db.add(
        RecommendationRunItem(
            run_id=run.id, rank=1, place_id=place.id, score=Decimal("0.5"), components={}
        )
    )
    db.flush()
    assert_rejected(
        db,
        RecommendationRunItem(
            run_id=run.id, rank=2, place_id=place.id, score=Decimal("0.4"), components={}
        ),
    )
    assert_rejected(
        db,
        RecommendationRunItem(
            run_id=run.id, rank=3, place_id=place.id, score=Decimal("1.5"), components={}
        ),
    )
    other = FoodPlace(
        name="Other",
        slug=f"other-{uuid.uuid4().hex[:6]}",
        category_id=place.category_id,
        data_source=DataSource.SYNTHETIC_SEED,
    )
    db.add(other)
    db.flush()
    assert_rejected(
        db,
        RecommendationInteraction(
            user_id=user.id,
            run_id=run.id,
            place_id=other.id,
            interaction=RecommendationInteractionType.CLICK,
        ),
    )
    db.add(
        RecommendationInteraction(
            user_id=user.id,
            run_id=run.id,
            place_id=place.id,
            interaction=RecommendationInteractionType.HELPFUL,
        )
    )
    db.flush()


def test_slug_and_verified_place_constraints(db: Session, place: FoodPlace) -> None:
    base = {
        "name": "Bad Slug",
        "category_id": place.category_id,
        "data_source": DataSource.SYNTHETIC_SEED,
    }
    assert_rejected(db, FoodPlace(**base, slug="Bad Slug!"))
    assert_rejected(db, FoodPlace(**base, slug="ok-slug", verification_status="verified"))


def test_coordinate_provenance_constraints(db: Session, place: FoodPlace) -> None:
    params = {"id": place.id, "lat": 23.7330, "lon": 90.3960}
    statements = [
        # Coordinates without a method are rejected.
        "UPDATE food_places SET location = "
        "ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography WHERE id = :id",
        # "synthetic" is reserved for synthetic rows.
        "UPDATE food_places SET location = ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography, "
        "location_method = 'synthetic', is_synthetic = false, synthetic_dataset = NULL "
        "WHERE id = :id",
        # Accuracy must be 1-500 m.
        "UPDATE food_places SET location = ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography, "
        "location_method = 'gps_phone', location_accuracy_m = 900 WHERE id = :id",
        "UPDATE food_places SET location_method = 'guessed' WHERE id = :id",
    ]
    for statement in statements:
        with pytest.raises(IntegrityError), db.begin_nested():
            db.execute(text(statement), params)
