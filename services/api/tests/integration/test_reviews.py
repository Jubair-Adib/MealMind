"""Student reviews, rating aggregates, reporting and moderation against real PostgreSQL."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from mealmind_api.db.enums import (
    DuVerificationStatus,
    SyntheticDataset,
    UserRole,
    VerificationEvidenceType,
    VerificationRequestStatus,
)
from mealmind_api.modules.audit.models import AuditLog
from mealmind_api.modules.catalog.models import PlaceRatingSummary
from mealmind_api.modules.engagement.models import ModerationAction, Review
from mealmind_api.modules.identity.models import User
from mealmind_api.modules.organization.models import StudentProfile
from mealmind_api.modules.verification.models import StudentVerificationRequest

from .conftest import Api, UserFactory

pytestmark = pytest.mark.db

TODAY = datetime.now(ZoneInfo("Asia/Dhaka")).date()


@pytest.fixture
def admin(new_api: Callable[[], Api], make_user: UserFactory) -> Api:
    client = new_api()
    client.login(make_user(UserRole.ADMIN).email)
    return client


@pytest.fixture
def place(admin: Api) -> dict[str, Any]:
    token = uuid.uuid4().hex[:8]
    created = admin.post(
        "/admin/places",
        json={
            "name": f"Review Canteen {token}",
            "category_slug": "canteen",
            "data_source": "field_survey",
        },
    )
    assert created.status_code == 201, created.text
    body: dict[str, Any] = created.json()
    assert admin.post(f"/admin/places/{body['id']}/publish").status_code == 200
    return body


StudentFactory = Callable[..., tuple[Api, User]]


@pytest.fixture
def student(new_api: Callable[[], Api], make_user: UserFactory, db: Session) -> StudentFactory:
    def factory(
        *,
        email_verified: bool = True,
        du_verified: bool = False,
        synthetic: bool = False,
        role: UserRole = UserRole.STUDENT,
    ) -> tuple[Api, User]:
        user = make_user(role, synthetic=synthetic, complete_profile=True)
        if email_verified:
            user.email_verified_at = datetime.now(UTC)
        if du_verified:
            reviewer = make_user(UserRole.ADMIN)
            request = StudentVerificationRequest(
                user_id=user.id,
                institution_id=user.institution_id,
                evidence_type=VerificationEvidenceType.IN_PERSON,
                evidence_description="Student card shown in person.",
                status=VerificationRequestStatus.APPROVED,
                reviewed_by_id=reviewer.id,
                reviewed_at=datetime.now(UTC),
                decision_note="Checked.",
            )
            db.add(request)
            db.flush()
            profile = db.get(StudentProfile, user.id)
            assert profile is not None
            profile.du_verification_status = DuVerificationStatus.VERIFIED
            profile.du_verified_at = datetime.now(UTC)
            profile.du_verification_request_id = request.id
        db.commit()
        client = new_api()
        client.login(user.email)
        return client, user

    return factory


def insert(db: Session, row: object) -> None:
    db.add(row)
    db.flush()


def review_body(**overrides: Any) -> dict[str, Any]:
    body = {
        "rating_overall": 4,
        "rating_food_quality": 4,
        "rating_taste": 5,
        "rating_hygiene": 3,
        "comment": "Good khichuri, a bit crowded at lunch.",
        "visited_on": TODAY.isoformat(),
    }
    body.update(overrides)
    return body


def put(client: Api, slug: str, **overrides: Any) -> Any:
    return client.put(f"/places/{slug}/reviews/me", json=review_body(**overrides))


# ---- CRUD and validation -----------------------------------------------------------------------


def test_create_edit_withdraw_and_republish(place: dict[str, Any], student: StudentFactory) -> None:
    client, _ = student()
    slug = place["slug"]
    created = put(client, slug)
    assert created.status_code == 201, created.text
    review = created.json()
    assert review["is_own"] and review["status"] == "published"
    assert review["author"]["is_verified_du_student"] is False

    edited = put(client, slug, rating_overall=2, comment="Changed my mind.")
    assert edited.status_code == 200 and edited.json()["rating_overall"] == 2
    assert edited.json()["id"] == review["id"]  # one review per user per place

    listing = client.get(f"/places/{slug}/reviews").json()
    assert listing["total"] == 1 and listing["summary"]["overall"] == {"mean": 2.0, "count": 1}

    withdrawn = client.delete(f"/places/{slug}/reviews/me")
    assert withdrawn.status_code == 200 and withdrawn.json()["status"] == "withdrawn"
    assert client.get(f"/places/{slug}/reviews").json()["total"] == 0
    assert client.delete(f"/places/{slug}/reviews/me").status_code == 404

    again = put(client, slug, rating_overall=5)
    assert again.status_code == 200 and again.json()["status"] == "published"
    history = client.get("/me/reviews").json()
    assert history["total"] == 1 and history["items"][0]["place"]["slug"] == slug


@pytest.mark.parametrize(
    ("overrides", "field"),
    [
        ({"rating_overall": 0}, "rating_overall"),
        ({"rating_overall": 6}, "rating_overall"),
        ({"rating_taste": 7}, "rating_taste"),
        ({"rating_food_quality": None}, "rating_food_quality"),
        ({"visited_on": (TODAY + timedelta(days=2)).isoformat()}, "visited_on"),
        ({"visited_on": (TODAY - timedelta(days=400)).isoformat()}, "visited_on"),
        ({"comment": "x" * 1001}, "comment"),
        ({"comment": "Great deals at www.example.com"}, "comment"),
        ({"comment": "Nooooooooooooooo way"}, "comment"),
        ({"comment": "bad\x07char"}, "comment"),
        ({"unexpected": 1}, "unexpected"),
    ],
)
def test_rating_and_content_validation(
    place: dict[str, Any], student: StudentFactory, overrides: dict[str, Any], field: str
) -> None:
    client, _ = student()
    response = put(client, place["slug"], **overrides)
    assert response.status_code == 422, response.text
    assert field in str(response.json()["error"]), response.text


def test_database_enforces_rating_ranges(
    db: Session, place: dict[str, Any], make_user: UserFactory
) -> None:
    user = make_user()
    with pytest.raises(IntegrityError), db.begin_nested():
        insert(
            db,
            Review(
                place_id=uuid.UUID(place["id"]),
                author_id=user.id,
                rating_overall=4,
                rating_food_quality=4,
                rating_taste=9,
                author_du_status=DuVerificationStatus.UNVERIFIED,
            ),
        )


# ---- Eligibility and authorization ------------------------------------------------------------


def test_eligibility_rules(
    place: dict[str, Any], student: StudentFactory, api: Api, admin: Api
) -> None:
    slug = place["slug"]
    assert api.put(f"/places/{slug}/reviews/me", json=review_body()).status_code == 401
    unconfirmed, _ = student(email_verified=False)
    response = put(unconfirmed, slug)
    assert response.status_code == 403 and response.json()["error"]["code"] == "email_not_verified"
    # Synthetic accounts never review real places.
    synthetic, _ = student(synthetic=True)
    response = put(synthetic, slug)
    assert response.status_code == 403 and response.json()["error"]["code"] == "synthetic_account"
    # Unpublished places cannot be reviewed.
    assert admin.post(f"/admin/places/{place['id']}/unpublish").status_code == 200
    ok, _ = student()
    assert put(ok, slug).status_code == 404


def test_csrf_is_required(place: dict[str, Any], student: StudentFactory) -> None:
    client, _ = student()
    response = client.client.put(f"/api/v1/places/{place['slug']}/reviews/me", json=review_body())
    assert response.status_code == 403


def test_verified_badge_only_for_real_verified_students(
    place: dict[str, Any], student: StudentFactory
) -> None:
    client, _ = student(du_verified=True)
    review = put(client, place["slug"]).json()
    assert review["author"]["is_verified_du_student"] is True
    assert review["author"]["du_status"] == "verified"
    summary = client.get(f"/places/{place['slug']}/reviews").json()["summary"]
    assert summary["verified_review_count"] == 1


def test_synthetic_reviewers_can_never_be_verified_in_the_database(
    db: Session, place: dict[str, Any], make_user: UserFactory
) -> None:
    user = make_user(synthetic=True)
    for fields in (
        {
            "author_du_status": DuVerificationStatus.VERIFIED,
            "is_synthetic": True,
            "synthetic_dataset": SyntheticDataset.DEMO,
        },
        {"author_du_status": DuVerificationStatus.UNVERIFIED, "simulated_du_verified": True},
        {"author_du_status": DuVerificationStatus.UNVERIFIED, "is_synthetic": True},  # no dataset
    ):
        with pytest.raises(IntegrityError), db.begin_nested():
            insert(
                db,
                Review(
                    place_id=uuid.UUID(place["id"]),
                    author_id=user.id,
                    rating_overall=4,
                    rating_food_quality=4,
                    **fields,
                ),
            )


# ---- Aggregates ---------------------------------------------------------------------------------


def test_aggregates_distribution_and_sorting(
    place: dict[str, Any], student: StudentFactory, db: Session
) -> None:
    slug = place["slug"]
    ratings = [5, 4, 4, 2]
    for i, rating in enumerate(ratings):
        client, _ = student()
        hygiene = None if i == 0 else 3  # one reviewer skips hygiene
        assert (
            put(
                client, slug, rating_overall=rating, rating_hygiene=hygiene, comment=f"Visit {i}"
            ).status_code
            == 201
        )
    body = client.get(f"/places/{slug}/reviews", params={"sort": "highest"}).json()
    summary = body["summary"]
    assert summary["review_count"] == 4
    assert summary["overall"] == {"mean": 3.75, "count": 4}
    assert summary["hygiene"] == {"mean": 3.0, "count": 3}  # missing hygiene is not counted
    assert summary["distribution"] == {"1": 0, "2": 1, "3": 0, "4": 2, "5": 1}
    assert [r["rating_overall"] for r in body["items"]] == [5, 4, 4, 2]
    lowest = client.get(f"/places/{slug}/reviews", params={"sort": "lowest", "limit": 1}).json()
    assert lowest["items"][0]["rating_overall"] == 2 and lowest["total"] == 4
    stored = db.get(PlaceRatingSummary, uuid.UUID(place["id"]))
    db.refresh(stored)
    assert stored is not None and stored.review_count == 4 and stored.overall_sum == 15
    listed = client.get("/places", params={"q": place["name"]}).json()["items"][0]
    assert listed["rating"] == {"overall_mean": 3.75, "review_count": 4}


# ---- Spam and duplicates -----------------------------------------------------------------------


def test_duplicate_comment_and_rate_limit(
    admin: Api, place: dict[str, Any], student: StudentFactory, auth_settings: Any
) -> None:
    client, _ = student()
    comment = "Same text pasted everywhere for points."
    assert put(client, place["slug"], comment=comment).status_code == 201
    other = admin.post(
        "/admin/places",
        json={
            "name": f"Second {uuid.uuid4().hex[:6]}",
            "category_slug": "cafe",
            "data_source": "field_survey",
        },
    ).json()
    admin.post(f"/admin/places/{other['id']}/publish")
    duplicate = put(client, other["slug"], comment=comment)
    assert duplicate.status_code == 409 and duplicate.json()["error"]["code"] == "duplicate_review"

    settings = auth_settings
    settings.reviews_per_hour = 2
    try:
        put(client, other["slug"], comment="Different words this time.")
        limited = put(client, other["slug"], comment="And again different.")
        assert limited.status_code == 429 and "Retry-After" in limited.headers
    finally:
        settings.reviews_per_hour = 6


# ---- Reporting and moderation ------------------------------------------------------------------


def test_report_hide_restore_with_audit_trail(
    place: dict[str, Any],
    student: StudentFactory,
    new_api: Callable[[], Api],
    make_user: UserFactory,
    db: Session,
) -> None:
    slug = place["slug"]
    author, _ = student()
    review = put(author, slug, rating_overall=1).json()
    reporter, _ = student()
    report = reporter.post(
        f"/reviews/{review['id']}/reports", json={"reason": "offensive", "details": "Rude."}
    )
    assert report.status_code == 201, report.text
    again = reporter.post(f"/reviews/{review['id']}/reports", json={"reason": "spam"})
    assert again.status_code == 409
    own = author.post(f"/reviews/{review['id']}/reports", json={"reason": "spam"})
    assert own.status_code == 403

    # Students cannot moderate.
    assert reporter.get("/moderation/reviews").status_code == 403
    moderator = new_api()
    moderator.login(make_user(UserRole.MODERATOR).email)
    queue = moderator.get("/moderation/reviews").json()
    item = next(i for i in queue["items"] if i["review"]["id"] == review["id"])
    assert item["open_reports"][0]["reason"] == "offensive"

    assert (
        moderator.post(f"/moderation/reviews/{review['id']}/hide", json={"reason": "x"}).status_code
        == 422
    )
    hidden = moderator.post(
        f"/moderation/reviews/{review['id']}/hide", json={"reason": "Personal insult."}
    )
    assert hidden.status_code == 200 and hidden.json()["review"]["status"] == "hidden"
    public = author.get(f"/places/{slug}/reviews").json()
    assert public["total"] == 0 and public["summary"]["review_count"] == 0
    mine = author.get("/me/reviews").json()["items"][0]
    assert mine["status"] == "hidden" and mine["moderation_note"] == "Personal insult."
    # Authors cannot edit or withdraw a hidden review.
    assert put(author, slug).status_code == 409
    assert author.delete(f"/places/{slug}/reviews/me").status_code == 409

    hidden_queue = moderator.get("/moderation/reviews", params={"state": "hidden"}).json()
    assert any(i["review"]["id"] == review["id"] for i in hidden_queue["items"])
    restored = moderator.post(
        f"/moderation/reviews/{review['id']}/restore", json={"reason": "Context checked; fair."}
    )
    assert restored.status_code == 200
    assert author.get(f"/places/{slug}/reviews").json()["summary"]["review_count"] == 1

    history = moderator.get(f"/moderation/reviews/{review['id']}/history").json()
    assert [h["action"] for h in history] == ["restore_review", "hide_review"]
    actions = (
        db.execute(
            select(ModerationAction).where(ModerationAction.review_id == uuid.UUID(review["id"]))
        )
        .scalars()
        .all()
    )
    assert len(actions) == 2
    audit = (
        db.execute(select(AuditLog.action).where(AuditLog.target_id == review["id"]))
        .scalars()
        .all()
    )
    assert {"moderation.hide_review", "moderation.restore_review", "review.reported"} <= set(audit)


def test_reports_auto_hold_and_dismissal(
    place: dict[str, Any],
    student: StudentFactory,
    new_api: Callable[[], Api],
    make_user: UserFactory,
) -> None:
    author, _ = student()
    review = put(author, place["slug"]).json()
    report_ids = []
    for reason in ("spam", "false_information", "other"):
        reporter, _ = student()
        report_ids.append(
            reporter.post(f"/reviews/{review['id']}/reports", json={"reason": reason}).json()["id"]
        )
    assert author.get(f"/places/{place['slug']}/reviews").json()["total"] == 0  # on hold
    assert author.get(f"/places/{place['slug']}/reviews/me").json()["status"] == "pending"

    moderator = new_api()
    moderator.login(make_user(UserRole.MODERATOR).email)
    dismissed = moderator.post(
        f"/moderation/reports/{report_ids[0]}/dismiss", json={"reason": "Not spam."}
    )
    assert dismissed.status_code == 200 and dismissed.json()["status"] == "dismissed"
    # Below the threshold again: back in public view and in the aggregate.
    assert author.get(f"/places/{place['slug']}/reviews").json()["summary"]["review_count"] == 1
    assert (
        moderator.post(
            f"/moderation/reports/{report_ids[0]}/dismiss", json={"reason": "Twice."}
        ).status_code
        == 409
    )


def test_moderators_cannot_act_on_their_own_reviews(
    place: dict[str, Any], student: StudentFactory
) -> None:
    moderator, _ = student(role=UserRole.MODERATOR)
    review = put(moderator, place["slug"]).json()
    response = moderator.post(
        f"/moderation/reviews/{review['id']}/hide", json={"reason": "Self moderation."}
    )
    assert response.status_code == 403


def test_other_institutions_are_invisible_to_moderators(
    db: Session,
    place: dict[str, Any],
    student: StudentFactory,
    new_api: Callable[[], Api],
    make_user: UserFactory,
) -> None:
    author, _ = student()
    review = put(author, place["slug"]).json()
    db.execute(
        text(
            "INSERT INTO institutions (slug, name, short_name, country_code, timezone, "
            "verification_policy) VALUES ('other-u', 'Other University', 'OU', 'BD', "
            "'Asia/Dhaka', 'admin_document_review')"
        )
    )
    other_id = db.execute(text("SELECT id FROM institutions WHERE slug = 'other-u'")).scalar_one()
    outsider = make_user(UserRole.MODERATOR)
    db.execute(
        text("UPDATE users SET institution_id = :i WHERE id = :u"),
        {"i": other_id, "u": outsider.id},
    )
    db.commit()
    client = new_api()
    client.login(outsider.email)
    assert all(
        i["review"]["id"] != review["id"] for i in client.get("/moderation/reviews").json()["items"]
    )
    response = client.post(f"/moderation/reviews/{review['id']}/hide", json={"reason": "Outside."})
    assert response.status_code == 404
    # The outsider's admin views also exclude DU places.
    db.execute(text("UPDATE users SET role = 'admin' WHERE id = :u"), {"u": outsider.id})
    db.commit()
    assert client.get(f"/admin/places/{place['id']}").status_code == 404
