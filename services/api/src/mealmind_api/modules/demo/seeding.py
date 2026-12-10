"""Write the generated demonstration dataset to PostgreSQL; safe, transactional reset.

* Idempotent: if the latest recorded run has the same content hash and the rows are still
  present, nothing is written. Otherwise the previous demo rows are removed and the new world
  is inserted -- in ONE transaction (all or nothing).
* Isolation: every row carries ``is_synthetic = true`` and ``synthetic_dataset = 'demo'``; the
  ``make seed`` dev fixtures (``dev_fixture``) and real data are never touched.
* Phase 7: the simulated recommendation logs (``interactions.py``: ~1,000 sessions / 10,000
  impressions, clicks, visit intentions, favourites, feedback) are stored as demo
  ``recommendation_runs`` / ``recommendation_run_items`` / ``recommendation_interactions`` /
  ``user_favorites`` rows of the demo students; they disappear with them on reset.
* Canteen demand (``canteen_demand/demo.py``): ~300 days of simulated sales, pre-orders and a
  synthetic academic calendar for the demo canteens and hall dining rooms; sales/pre-orders go
  with their places on reset, the demo calendar is deleted explicitly.
* The reset refuses to run if real accounts interacted with demo content (reviews, reports,
  moderation, favourites, visits, recommendation records): deleting the demo rows would then
  delete or orphan real records.
* Refuses to run in staging/production.
"""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import Select, delete, func, insert, or_, select
from sqlalchemy.orm import Session

from mealmind_api.core.config import Settings
from mealmind_api.db.enums import (
    DataSource,
    DuVerificationStatus,
    LocationMethod,
    ModerationActionType,
    ModerationTargetType,
    PlaceStatus,
    RecommendationInteractionType,
    RecordVerificationStatus,
    ReportReason,
    ReportStatus,
    Residency,
    ReviewStatus,
    SyntheticDataset,
    UserRole,
)
from mealmind_api.modules.canteen_demand import demo as canteen_demo
from mealmind_api.modules.canteen_demand.models import (
    AcademicCalendarDay,
    CanteenManagerAssignment,
    CanteenPreOrder,
    CanteenSalesRecord,
    MealIntention,
)
from mealmind_api.modules.catalog.models import (
    CampusArea,
    FieldObservation,
    FoodPlace,
    MealCategory,
    MenuItem,
    MenuItemPriceHistory,
    PlaceCategory,
)
from mealmind_api.modules.catalog.service import lat_of, lon_of, point, slugify, unique_slug
from mealmind_api.modules.crowd.models import CrowdReport
from mealmind_api.modules.demo import generator as g
from mealmind_api.modules.demo import interactions as gi
from mealmind_api.modules.demo.models import SyntheticDatasetRun
from mealmind_api.modules.engagement.models import (
    ModerationAction,
    PlaceVisit,
    Review,
    ReviewReport,
    UserFavorite,
    UserPreferenceProfile,
)
from mealmind_api.modules.engagement.service import recalculate_summary
from mealmind_api.modules.identity.models import User
from mealmind_api.modules.institutions.service import active_institution_id
from mealmind_api.modules.nutrition.synthetic import synthetic_nutrition
from mealmind_api.modules.organization.models import (
    AcademicUnit,
    ResidentialHall,
    StudentProfile,
)
from mealmind_api.modules.recommendations import scoring as sc
from mealmind_api.modules.recommendations.models import (
    RecommendationInteraction,
    RecommendationRun,
    RecommendationRunItem,
)

DEMO = SyntheticDataset.DEMO
# Not an Argon2 hash: these accounts can never sign in.
NO_LOGIN_HASH = "!synthetic-demo-account-no-login"
DEMO_STAFF = (
    ("demo-collector@demo.mealmind.test", UserRole.ADMIN, "Demo Data Team"),
    ("demo-moderator@demo.mealmind.test", UserRole.MODERATOR, "Demo Moderator"),
)


class DemoSeedError(RuntimeError):
    pass


@dataclass
class SeedResult:
    action: str  # "unchanged" | "generated"
    counts: dict[str, int]
    content_sha256: str
    removed: dict[str, int]


def _guard(settings: Settings) -> None:
    if settings.environment in ("staging", "production"):
        raise DemoSeedError("Demo data is never written to staging or production databases.")


# ---- Reference ------------------------------------------------------------------------------


def load_reference(db: Session, institution_id: int) -> g.Reference:
    """Real reference geography (non-synthetic rows only), in a stable order."""
    rows = db.execute(
        select(
            CampusArea.slug,
            CampusArea.name,
            CampusArea.kind,
            lat_of(CampusArea.centroid),
            lon_of(CampusArea.centroid),
            ResidentialHall.name,
        )
        .outerjoin(ResidentialHall, ResidentialHall.id == CampusArea.residential_hall_id)
        .where(
            CampusArea.institution_id == institution_id,
            CampusArea.is_synthetic.is_(False),
            CampusArea.centroid.is_not(None),
        )
        .order_by(CampusArea.slug)
    ).all()
    areas = tuple(
        g.RefArea(slug, name, str(kind), float(lat), float(lon), hall)
        for slug, name, kind, lat, lon, hall in rows
    )
    hall_area = {a.hall_name: a.slug for a in areas if a.hall_name}
    units = tuple(
        g.RefUnit(u.short_name or u.name, u.name)
        for u in db.execute(
            select(AcademicUnit)
            .where(
                AcademicUnit.institution_id == institution_id,
                AcademicUnit.is_synthetic.is_(False),
                AcademicUnit.short_name.is_not(None),
            )
            .order_by(AcademicUnit.short_name)
        ).scalars()
    )
    halls = tuple(
        g.RefHall(h.name, h.short_name or h.name, hall_area.get(h.name), h.name in g.WOMEN_HALLS)
        for h in db.execute(
            select(ResidentialHall)
            .where(
                ResidentialHall.institution_id == institution_id,
                ResidentialHall.is_synthetic.is_(False),
            )
            .order_by(ResidentialHall.name)
        ).scalars()
    )
    if not units or not halls:
        raise DemoSeedError("DU reference data is missing; run `make migrate` first.")
    return g.Reference(areas=areas, units=units, halls=halls)


# ---- Reset ----------------------------------------------------------------------------------


def _demo_users() -> Select[Any]:
    return select(User.id).where(User.synthetic_dataset == DEMO)


def _demo_places() -> Select[Any]:
    return select(FoodPlace.id).where(FoodPlace.synthetic_dataset == DEMO)


def _real_dependencies(db: Session) -> dict[str, int]:
    """Real records that reference demo content (each must be 0 for a safe reset)."""
    demo_reviews = select(Review.id).where(Review.place_id.in_(_demo_places()))
    real = User.is_synthetic.is_(False)
    checks: dict[str, Any] = {
        "real reviews on demo places": select(func.count())
        .select_from(Review)
        .join(User, User.id == Review.author_id)
        .where(Review.place_id.in_(_demo_places()), real),
        "real reports on demo reviews": select(func.count())
        .select_from(ReviewReport)
        .join(User, User.id == ReviewReport.reporter_id)
        .where(ReviewReport.review_id.in_(demo_reviews), real),
        "real moderation of demo content": select(func.count())
        .select_from(ModerationAction)
        .join(User, User.id == ModerationAction.moderator_id)
        .where(
            or_(
                ModerationAction.review_id.in_(demo_reviews),
                ModerationAction.place_id.in_(_demo_places()),
                ModerationAction.target_user_id.in_(_demo_users()),
            ),
            real,
        ),
        "real favourites of demo places": select(func.count())
        .select_from(UserFavorite)
        .join(User, User.id == UserFavorite.user_id)
        .where(UserFavorite.place_id.in_(_demo_places()), real),
        "real visits to demo places": select(func.count())
        .select_from(PlaceVisit)
        .join(User, User.id == PlaceVisit.user_id)
        .where(PlaceVisit.place_id.in_(_demo_places()), real),
        "real recommendation records with demo places": select(func.count())
        .select_from(RecommendationRunItem)
        .join(RecommendationRun, RecommendationRun.id == RecommendationRunItem.run_id)
        .join(User, User.id == RecommendationRun.user_id)
        .where(RecommendationRunItem.place_id.in_(_demo_places()), real),
        "real interactions with demo places": select(func.count())
        .select_from(RecommendationInteraction)
        .join(User, User.id == RecommendationInteraction.user_id)
        .where(RecommendationInteraction.place_id.in_(_demo_places()), real),
        "real canteen sales on demo places": select(func.count())
        .select_from(CanteenSalesRecord)
        .where(
            CanteenSalesRecord.place_id.in_(_demo_places()),
            CanteenSalesRecord.synthetic_dataset.is_distinct_from(DEMO),
        ),
        "real pre-orders on demo places": select(func.count())
        .select_from(CanteenPreOrder)
        .where(
            CanteenPreOrder.place_id.in_(_demo_places()),
            CanteenPreOrder.synthetic_dataset.is_distinct_from(DEMO),
        ),
        "real canteen managers of demo canteens": select(func.count())
        .select_from(CanteenManagerAssignment)
        .where(
            CanteenManagerAssignment.place_id.in_(_demo_places()),
            CanteenManagerAssignment.synthetic_dataset.is_distinct_from(DEMO),
        ),
        "real meal plans at demo canteens": select(func.count())
        .select_from(MealIntention)
        .where(
            MealIntention.place_id.in_(_demo_places()),
            MealIntention.synthetic_dataset.is_distinct_from(DEMO),
        ),
        "real crowd reports on demo places": select(func.count())
        .select_from(CrowdReport)
        .where(
            CrowdReport.place_id.in_(_demo_places()),
            CrowdReport.synthetic_dataset.is_distinct_from(DEMO),
        ),
        "demo accounts that reviewed real places": select(func.count())
        .select_from(Review)
        .where(Review.author_id.in_(_demo_users()), Review.place_id.not_in(_demo_places())),
    }
    return {name: int(db.execute(q).scalar_one()) for name, q in checks.items()}


def _rows(db: Session, stmt: Any) -> int:
    return int(getattr(db.execute(stmt), "rowcount", 0) or 0)


def reset_demo(db: Session, settings: Settings) -> dict[str, int]:
    """Delete every demo row (and nothing else). Does not commit."""
    _guard(settings)
    blockers = {k: v for k, v in _real_dependencies(db).items() if v}
    if blockers:
        detail = ", ".join(f"{k}: {v}" for k, v in blockers.items())
        raise DemoSeedError(
            f"Refusing to reset demo data because real records depend on it ({detail}). "
            "Remove or migrate those records first."
        )
    demo_reviews = select(Review.id).where(Review.place_id.in_(_demo_places()))
    removed: dict[str, int] = {}
    # moderation_actions reference users/reviews/places with ON DELETE RESTRICT.
    removed["moderation_actions"] = _rows(
        db,
        delete(ModerationAction).where(
            or_(
                ModerationAction.moderator_id.in_(_demo_users()),
                ModerationAction.review_id.in_(demo_reviews),
                ModerationAction.place_id.in_(_demo_places()),
            )
        ),
    )
    removed["reviews"] = _rows(db, delete(Review).where(Review.synthetic_dataset == DEMO))
    removed["crowd_reports"] = _rows(
        db, delete(CrowdReport).where(CrowdReport.synthetic_dataset == DEMO)
    )
    removed["canteen_sales_records"] = _rows(
        db, delete(CanteenSalesRecord).where(CanteenSalesRecord.synthetic_dataset == DEMO)
    )
    removed["canteen_pre_orders"] = _rows(
        db, delete(CanteenPreOrder).where(CanteenPreOrder.synthetic_dataset == DEMO)
    )
    removed["canteen_calendar_days"] = _rows(
        db, delete(AcademicCalendarDay).where(AcademicCalendarDay.synthetic_dataset == DEMO)
    )
    removed["food_places"] = _rows(
        db, delete(FoodPlace).where(FoodPlace.synthetic_dataset == DEMO, FoodPlace.is_synthetic)
    )  # cascades: menu items, prices, observations, summaries, reports
    removed["users"] = _rows(
        db, delete(User).where(User.synthetic_dataset == DEMO, User.is_synthetic)
    )  # cascades: profiles, preferences, sessions
    removed["dataset_runs"] = _rows(
        db, delete(SyntheticDatasetRun).where(SyntheticDatasetRun.dataset == DEMO)
    )
    db.flush()
    return removed


# ---- Insert ---------------------------------------------------------------------------------


def _local_noon(day: Any) -> datetime:
    return datetime.combine(day, time(6, 0), UTC)  # 12:00 Asia/Dhaka


def _insert(
    db: Session,
    settings: Settings,
    world: g.DemoWorld,
    institution_id: int,
    interactions: gi.InteractionSet | None = None,
) -> None:
    categories = {c.slug: c.id for c in db.execute(select(PlaceCategory)).scalars()}
    meals = {c.slug: c.id for c in db.execute(select(MealCategory)).scalars()}
    areas = {
        a.slug: a.id
        for a in db.execute(
            select(CampusArea).where(CampusArea.institution_id == institution_id)
        ).scalars()
    }
    units = {
        u.short_name: u.id
        for u in db.execute(
            select(AcademicUnit).where(
                AcademicUnit.institution_id == institution_id, AcademicUnit.is_synthetic.is_(False)
            )
        ).scalars()
    }
    halls = {
        h.name: h.id
        for h in db.execute(
            select(ResidentialHall).where(
                ResidentialHall.institution_id == institution_id,
                ResidentialHall.is_synthetic.is_(False),
            )
        ).scalars()
    }
    as_of = _local_noon(world.as_of)

    staff: dict[UserRole, User] = {}
    for email, role, name in DEMO_STAFF:
        user = User(
            email=email,
            password_hash=NO_LOGIN_HASH,
            role=role,
            institution_id=institution_id,
            is_synthetic=True,
            synthetic_dataset=DEMO,
            created_at=as_of - timedelta(days=400),
        )
        db.add(user)
        db.flush()
        db.add(StudentProfile(user_id=user.id, institution_id=institution_id, display_name=name))
        staff[role] = user
    collector, moderator = staff[UserRole.ADMIN], staff[UserRole.MODERATOR]

    place_ids: dict[str, uuid.UUID] = {}
    observed_places = {o.place_ref: o.observed_at for o in world.observations}
    for p in world.places:
        verified_at = observed_places.get(p.ref)
        place = FoodPlace(
            institution_id=institution_id,
            name=p.name,
            slug=unique_slug(db, slugify(p.name)),
            description=p.description,
            category_id=categories[p.category],
            campus_area_id=areas[p.area_slug],
            address_text=p.address,
            location=point(p.latitude, p.longitude),
            location_method=LocationMethod.SYNTHETIC,
            location_observed_at=as_of - timedelta(days=200),
            opening_hours_note=p.opening_hours,
            contact_phone=p.contact_phone,
            status=PlaceStatus(p.status),
            verification_status=RecordVerificationStatus.VERIFIED
            if verified_at
            else RecordVerificationStatus.UNVERIFIED,
            last_verified_at=verified_at,
            last_verified_by_id=collector.id if verified_at else None,
            data_source=DataSource.SYNTHETIC_SEED,
            source_note=f"Synthetic demo data, generator {world.version}, seed {world.seed}.",
            external_ref=p.ref,
            is_synthetic=True,
            synthetic_dataset=DEMO,
            published_at=as_of - timedelta(days=210),
            created_by_id=collector.id,
            created_at=as_of - timedelta(days=210),
        )
        db.add(place)
        db.flush()
        place_ids[p.ref] = place.id

    for item in world.menu_items:
        last = item.history[-1] if item.history else None
        menu_item = MenuItem(
            place_id=place_ids[item.place_ref],
            meal_category_id=meals.get(item.meal_category),
            name=item.name,
            current_price_bdt=item.current_price_bdt,
            price_verification_status=RecordVerificationStatus.VERIFIED
            if last and last.verified
            else RecordVerificationStatus.UNVERIFIED,
            price_last_verified_at=last.observed_at if last and last.verified else None,
            is_available=item.is_available,
            is_vegetarian=item.is_vegetarian,
            dietary_info_source=DataSource.SYNTHETIC_SEED
            if item.is_vegetarian is not None
            else None,
            external_ref=item.ref,
            data_source=DataSource.SYNTHETIC_SEED,
            is_synthetic=True,
        )
        db.add(menu_item)
        db.flush()
        nutrition = synthetic_nutrition(
            menu_item.id, menu_item.place_id, item.name, SyntheticDataset.DEMO
        )
        if nutrition is not None:
            db.add(nutrition)
        for price in item.history:
            db.add(
                MenuItemPriceHistory(
                    menu_item_id=menu_item.id,
                    price_bdt=price.price_bdt,
                    observed_at=price.observed_at,
                    recorded_at=price.observed_at,
                    data_source=DataSource.SYNTHETIC_SEED,
                    verification_status=RecordVerificationStatus.VERIFIED
                    if price.verified
                    else RecordVerificationStatus.UNVERIFIED,
                    verified_by_id=collector.id if price.verified else None,
                    note="Synthetic demo price observation.",
                )
            )

    for o in world.observations:
        db.add(
            FieldObservation(
                place_id=place_ids[o.place_ref],
                external_ref=o.ref,
                observed_at=o.observed_at,
                collector_code="DEMO",
                recorded_by_id=collector.id,
                hygiene_rating=o.hygiene_rating,
                environment_rating=o.environment_rating,
                handwashing_available=o.handwashing_available,
                drinking_water_visible=o.drinking_water_visible,
                seating_available=o.seating_available,
                shaded_or_indoor=o.shaded_or_indoor,
                notes="Synthetic demo observation (not a real visit).",
                data_source=DataSource.SYNTHETIC_SEED,
                is_synthetic=True,
            )
        )

    user_ids: dict[str, uuid.UUID] = {}
    for st in world.students:
        user = User(
            email=st.email,
            password_hash=NO_LOGIN_HASH,
            role=UserRole.STUDENT,
            institution_id=institution_id,
            email_verified_at=st.created_at,
            is_synthetic=True,
            synthetic_dataset=DEMO,
            created_at=st.created_at,
        )
        db.add(user)
        db.flush()
        user_ids[st.ref] = user.id
        db.add(
            StudentProfile(
                user_id=user.id,
                institution_id=institution_id,
                display_name=st.display_name,
                academic_unit_id=units[st.unit_short],
                residential_hall_id=halls.get(st.hall_name) if st.hall_name else None,
                residency=Residency(st.residency),
                admission_session=st.admission_session,
                du_verification_status=DuVerificationStatus.UNVERIFIED,
            )
        )
        w = st.weights
        db.add(
            UserPreferenceProfile(
                user_id=user.id,
                max_budget_bdt=st.budget_bdt,
                default_campus_area_id=areas[st.home_area_slug],
                max_walk_minutes=st.max_walk_minutes,
                vegetarian_only=st.vegetarian_only,
                weight_price=Decimal(str(w["price"])),
                weight_distance=Decimal(str(w["distance"])),
                weight_quality=Decimal(str(w["quality"])),
                weight_hygiene=Decimal(str(w["hygiene"])),
                weight_environment=Decimal(str(w["environment"])),
                weight_rating=Decimal(str(w["rating"])),
                uses_default_weights=False,
            )
        )
    simulated = {s.ref for s in world.students if s.simulated_verified}

    review_ids: dict[str, uuid.UUID] = {}
    for r in world.reviews:
        review = Review(
            place_id=place_ids[r.place_ref],
            author_id=user_ids[r.student_ref],
            rating_overall=r.rating_overall,
            rating_taste=r.rating_taste,
            rating_food_quality=r.rating_food_quality,
            rating_hygiene=r.rating_hygiene,
            rating_environment=r.rating_environment,
            rating_value=r.rating_value,
            comment=r.comment,
            visited_on=r.visited_on,
            status=ReviewStatus(r.status),
            author_du_status=DuVerificationStatus.UNVERIFIED,
            simulated_du_verified=r.student_ref in simulated,
            is_synthetic=True,
            synthetic_dataset=DEMO,
            created_at=r.created_at,
            updated_at=r.created_at,
        )
        db.add(review)
        db.flush()
        review_ids[r.ref] = review.id
        if r.status == "hidden":
            db.add(
                ModerationAction(
                    moderator_id=moderator.id,
                    action=ModerationActionType.HIDE_REVIEW,
                    target_type=ModerationTargetType.REVIEW,
                    review_id=review.id,
                    reason="Synthetic demo moderation: off-topic content.",
                    created_at=r.created_at + timedelta(days=3),
                )
            )

    for rp in world.reports:
        resolved = rp.status != "open"
        report = ReviewReport(
            review_id=review_ids[rp.review_ref],
            reporter_id=user_ids[rp.reporter_ref],
            reason=ReportReason(rp.reason),
            status=ReportStatus(rp.status),
            resolved_at=rp.created_at + timedelta(days=1) if resolved else None,
            resolved_by_id=moderator.id if resolved else None,
            created_at=rp.created_at,
        )
        db.add(report)
        db.flush()
        if rp.status == "dismissed":
            db.add(
                ModerationAction(
                    moderator_id=moderator.id,
                    action=ModerationActionType.DISMISS_REPORT,
                    target_type=ModerationTargetType.REVIEW,
                    review_id=report.review_id,
                    report_id=report.id,
                    reason="Synthetic demo moderation: opinion, not abuse.",
                    created_at=rp.created_at + timedelta(days=1),
                )
            )
    db.flush()
    for place_id in place_ids.values():
        recalculate_summary(db, place_id)
    if interactions is not None:
        _insert_interactions(db, world, interactions, place_ids, user_ids, areas, institution_id)


def _insert_interactions(
    db: Session,
    world: g.DemoWorld,
    inter: gi.InteractionSet,
    place_ids: dict[str, uuid.UUID],
    user_ids: dict[str, uuid.UUID],
    areas: dict[str, int],
    institution_id: int,
) -> None:
    """Simulated recommendation logs as demo rows (bulk inserts; provenance on every row)."""
    students = {s.ref: s for s in world.students}
    runs: list[dict[str, Any]] = []
    items: list[dict[str, Any]] = []
    events: list[dict[str, Any]] = []
    for session in inter.sessions:
        st = students[session.student_ref]
        ctx = session.context
        run_id = uuid.uuid4()
        runs.append(
            {
                "id": run_id,
                "user_id": user_ids[st.ref],
                "institution_id": institution_id,
                "mode": "best_overall",
                "origin_kind": "area",
                "algorithm_version": sc.ALGORITHM_VERSION,
                "budget_bdt": ctx.budget_bdt,
                "campus_area_id": areas.get(ctx.origin_slug),
                "weights": dict(st.weights),
                "filters": {
                    "flexibility_pct": sc.DEFAULT_FLEXIBILITY_PCT,
                    "max_walk_minutes": ctx.max_walk_minutes,
                    "strict_walk_limit": False,
                    "vegetarian_only": ctx.vegetarian_only,
                    "include_unknown_prices": False,
                    "logging_policy": inter.logging_policy,
                    "simulated": True,
                },
                "ranker": "weighted",
                "model_version": None,
                "is_synthetic": True,
                "synthetic_dataset": DEMO,
                "created_at": session.created_at,
            }
        )
        for imp in session.impressions:
            items.append(
                {
                    "run_id": run_id,
                    "rank": imp.position,
                    "place_id": place_ids[imp.place_ref],
                    "score": Decimal(str(round(imp.engine_score, 5))),
                    "components": {
                        "simulated": True,
                        "policy_source": imp.source,
                        "place_ref": imp.place_ref,
                    },
                }
            )
            for k, kind in enumerate(imp.events):
                events.append(
                    {
                        "user_id": user_ids[st.ref],
                        "run_id": run_id,
                        "place_id": place_ids[imp.place_ref],
                        "interaction": RecommendationInteractionType(kind),
                        "is_synthetic": True,
                        "synthetic_dataset": DEMO,
                        "created_at": session.created_at
                        + timedelta(minutes=imp.position, seconds=k),
                    }
                )
    if runs:
        db.execute(insert(RecommendationRun), runs)
        db.execute(insert(RecommendationRunItem), items)
    if events:
        db.execute(insert(RecommendationInteraction), events)
    if inter.favorites:
        db.execute(
            insert(UserFavorite),
            [
                {
                    "user_id": user_ids[f.student_ref],
                    "place_id": place_ids[f.place_ref],
                    "created_at": f.created_at,
                    "is_synthetic": True,
                    "synthetic_dataset": DEMO,
                }
                for f in inter.favorites
            ],
        )
    db.flush()


def _present_counts(db: Session) -> dict[str, int]:
    return {
        "places": int(
            db.execute(select(func.count()).where(FoodPlace.synthetic_dataset == DEMO)).scalar_one()
        ),
        "reviews": int(
            db.execute(select(func.count()).where(Review.synthetic_dataset == DEMO)).scalar_one()
        ),
        "students": int(
            db.execute(
                select(func.count()).where(
                    User.synthetic_dataset == DEMO, User.role == UserRole.STUDENT
                )
            ).scalar_one()
        ),
        "sessions": int(
            db.execute(
                select(func.count()).where(RecommendationRun.synthetic_dataset == DEMO)
            ).scalar_one()
        ),
        "impressions": int(
            db.execute(
                select(func.count())
                .select_from(RecommendationRunItem)
                .join(RecommendationRun, RecommendationRun.id == RecommendationRunItem.run_id)
                .where(RecommendationRun.synthetic_dataset == DEMO)
            ).scalar_one()
        ),
        "canteen_sales_records": int(
            db.execute(
                select(func.count()).where(CanteenSalesRecord.synthetic_dataset == DEMO)
            ).scalar_one()
        ),
    }


def seed_demo(
    db: Session, settings: Settings, *, seed: int = g.DEFAULT_SEED, force: bool = False
) -> SeedResult:
    """Generate and store the demo dataset (idempotent; one transaction). Commits."""
    _guard(settings)
    institution_id = active_institution_id(db, settings)
    reference = load_reference(db, institution_id)
    world = g.generate(reference, seed=seed)
    interactions = gi.generate_interactions(world, reference)
    demand = canteen_demo.generate(world, seed)
    digest = hashlib.sha256(
        f"{world.content_hash()}:{interactions.content_hash()}:{demand.content_hash()}".encode()
    ).hexdigest()
    counts = {**world.counts(), **interactions.counts(), **demand.counts()}
    counts["interactions"] = counts["impressions"]
    latest = db.execute(
        select(SyntheticDatasetRun)
        .where(SyntheticDatasetRun.dataset == DEMO)
        .order_by(SyntheticDatasetRun.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()
    present = _present_counts(db)
    expected = {k: counts[k] for k in present}
    if not force and latest is not None and latest.content_sha256 == digest and present == expected:
        return SeedResult("unchanged", counts, digest, {})
    try:
        removed = reset_demo(db, settings)
        _insert(db, settings, world, institution_id, interactions)
        canteen_demo.insert_world(db, demand, institution_id)
        db.add(
            SyntheticDatasetRun(
                dataset=DEMO,
                generator_version=world.version,
                seed=seed,
                parameters={
                    "as_of": world.as_of.isoformat(),
                    "targets": g.Targets().__dict__,
                    "stages": [*g.STAGES, "interactions", "canteen_demand"],
                    "interactions_version": interactions.version,
                    "logging_policy": interactions.logging_policy,
                    "world_sha256": world.content_hash(),
                    "interactions_sha256": interactions.content_hash(),
                    "canteen_demand_version": demand.version,
                    "canteen_demand_sha256": demand.content_hash(),
                },
                counts=counts,
                content_sha256=digest,
            )
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    return SeedResult("generated", counts, digest, removed)


def reset_and_commit(db: Session, settings: Settings) -> dict[str, int]:
    try:
        removed = reset_demo(db, settings)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return removed
