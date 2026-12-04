"""Learned ranking through the API against real PostgreSQL (Phase 7)."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from mealmind_api.core.config import Settings
from mealmind_api.db.enums import InstitutionVerificationPolicy, UserRole
from mealmind_api.modules.engagement.models import UserFavorite
from mealmind_api.modules.institutions.models import Institution
from mealmind_api.modules.recommendations import service as rec
from mealmind_api.modules.recommendations.ml import serving
from mealmind_api.modules.recommendations.ml.models import MLModelActivation
from mealmind_api.modules.recommendations.models import RecommendationRun
from mealmind_ml import registry

from ..ml_artifacts import temp_models_dir, write_artifact
from .conftest import Api, UserFactory
from .test_recommendations import add_reviews, make_place

pytestmark = pytest.mark.db
V1, V2 = "ranker-test-0001", "ranker-test-0002"


@pytest.fixture(scope="module")
def models() -> Iterator[tuple[str, Path]]:
    with temp_models_dir() as (rel, path):
        write_artifact(path, V1, seed=0)
        write_artifact(path, V2, seed=1)
        write_artifact(path, "ranker-nogate-0001", gate=False)
        yield rel, path


@pytest.fixture
def auth_settings(mail_dir: Path, models: tuple[str, Path]) -> Settings:  # overrides conftest
    return Settings(
        _env_file=None,
        environment="test",
        password_hash_profile="test_cheap",
        auth_secret_key="integration-test-secret-key-0123456789",
        dev_mail_outbox_dir=str(mail_dir),
        session_touch_interval_seconds=0,
        cors_origins=["http://127.0.0.1:3000"],
        ml_models_dir=models[0],
    )


@pytest.fixture(autouse=True)
def fresh_caches() -> Iterator[None]:
    rec.clear_cache()
    serving.clear_cache()
    yield
    rec.clear_cache()
    serving.clear_cache()


@pytest.fixture
def admin(new_api: Callable[[], Api], make_user: UserFactory) -> Api:
    client = new_api()
    client.login(make_user(UserRole.ADMIN).email)
    return client


@pytest.fixture
def places(admin: Api, db: Session, make_user: UserFactory) -> str:
    t = uuid.uuid4().hex[:6]
    for i, prices in enumerate(([30, 50], [40, 70], [20, 60, 90], [55], [35, 45])):
        p = make_place(admin, f"Place {i} {t}", prices, offset_m=80.0 + 120 * i)
        add_reviews(db, make_user, p["id"], [5 - (i % 3), 4, 4], hygiene=3 + (i % 2))
    return t


def recs(api: Api, **params: Any) -> dict[str, Any]:
    r = api.get("/recommendations", params={"near_area": "tsc", "limit": 20, **params})
    assert r.status_code == 200, r.text
    body: dict[str, Any] = r.json()
    return body


def activate(admin: Api, version: str | None, reason: str = "integration test") -> Any:
    return admin.post("/admin/ml/activation", json={"model_version": version, "reason": reason})


def test_without_activation_the_weighted_engine_serves(api: Api, places: str) -> None:
    info = api.get("/recommendations/model").json()
    assert info["available"] is False and info["fallback_reason"] == "no_active_model"
    body = recs(api)
    assert body["ranker"]["kind"] == "weighted"
    assert body["ranker"]["fallback_reason"] == "no_active_model"
    assert body["algorithm_version"] == "weighted-v1.0"
    assert all(i["ml"] is None for i in body["items"])


def test_activated_model_ranks_and_explains(admin: Api, api: Api, places: str) -> None:
    assert activate(admin, V1).status_code == 200
    body = recs(api)
    assert body["ranker"]["kind"] == "ml" and body["ranker"]["model_version"] == V1
    assert body["ranker"]["trained_on"] == "synthetic" and "SYNTHETIC" in body["ranker"]["notice"]
    assert body["ranker"]["personalization"] == "preferences"  # anonymous cold start
    assert body["algorithm_version"] == "learned-v1"
    scores = [i["ml"]["score"] for i in body["items"]]
    assert scores == sorted(scores, reverse=True)
    assert [i["rank"] for i in body["items"]] == list(range(1, len(scores) + 1))
    for item in body["items"]:
        ml = item["ml"]
        assert 0 <= ml["match"] <= 1 and ml["confidence_label"] in ("high", "medium", "low")
        assert ml["personalized"] is False and ml["summary"]
        for f in ml["factors"]:
            assert f["key"] in (
                "price", "distance", "quality", "hygiene", "environment", "reviews", "value",
                "category", "menu", "popularity", "place_history", "category_history", "behaviour",
            )  # fmt: skip
            assert f["detail"]
        # Phase 6 breakdown stays available and exact.
        assert sum(c["contribution"] for c in item["components"]) == pytest.approx(
            item["score"], abs=1e-3
        )
    weighted = recs(api, ranker="weighted")
    assert weighted["ranker"]["kind"] == "weighted"
    assert weighted["ranker"]["fallback_reason"] == "requested_weighted"
    rules = recs(api, mode="cheapest_acceptable", ranker="ml")
    assert rules["ranker"]["kind"] == "weighted"
    assert rules["ranker"]["fallback_reason"] == "mode_uses_rules"


def test_model_info_is_public_but_reveals_no_internals(
    admin: Api, api: Api, models: tuple[str, Path]
) -> None:
    activate(admin, V1)
    r = api.get("/recommendations/model")
    assert r.status_code == 200
    info = r.json()
    assert info["available"] is True and info["model_version"] == V1
    assert info["evaluation_kind"] == "synthetic" and info["feature_count"] == 60
    text = r.text
    manifest = registry.read_manifest(models[1], V1)
    assert manifest["artifact_sha256"] not in text
    assert "pytest-models" not in text and "joblib" not in text
    assert "reference" not in info and "serving" not in info


def test_admin_endpoints_require_admin_and_csrf(
    api: Api, new_api: Callable[[], Api], make_user: UserFactory
) -> None:
    assert api.get("/admin/ml/models").status_code == 401
    student = new_api()
    student.login(make_user().email)
    assert student.get("/admin/ml/models").status_code == 403
    assert activate(student, V1).status_code == 403
    moderator = new_api()
    moderator.login(make_user(UserRole.MODERATOR).email)
    assert moderator.get("/admin/ml/models").status_code == 403
    admin = new_api()
    admin.login(make_user(UserRole.ADMIN).email)
    no_csrf = admin.post(
        "/admin/ml/activation", csrf=False, json={"model_version": V1, "reason": "x y z"}
    )
    assert no_csrf.status_code == 403


def test_activation_validation_rollback_and_history(admin: Api, api: Api, db: Session) -> None:
    assert activate(admin, "ranker-unknown-01").status_code == 404
    gate = activate(admin, "ranker-nogate-0001")
    assert gate.status_code == 422 and gate.json()["error"]["code"] == "model_not_activatable"
    assert admin.post("/admin/ml/rollback", json={"reason": "nothing yet"}).status_code == 409
    assert activate(admin, V1).status_code == 200
    listing = activate(admin, V2).json()
    assert listing["active_version"] == V2
    assert {m["version"] for m in listing["models"]} >= {V1, V2}
    assert next(m for m in listing["models"] if m["version"] == V2)["active"] is True
    rolled = admin.post("/admin/ml/rollback", json={"reason": "V2 looked worse"}).json()
    assert rolled["active_version"] == V1
    assert rolled["activations"][0]["action"] == "rollback"
    off = activate(admin, None, "switch learned ranking off").json()
    assert off["active_version"] is None
    assert recs(api)["ranker"]["fallback_reason"] == "deactivated"
    actions = [a["action"] for a in off["activations"]]
    assert actions[:4] == ["deactivate", "rollback", "activate", "activate"]
    detail = admin.get(f"/admin/ml/models/{V1}").json()
    assert detail["summary"]["version"] == V1 and len(detail["features"]) == 60
    assert admin.get("/admin/ml/models/ranker-unknown-01").status_code == 404
    assert admin.get("/admin/ml/models/..%2Fetc").status_code in (404, 422)


def test_tampered_artifact_falls_back_safely(
    admin: Api, api: Api, places: str, models: tuple[str, Path]
) -> None:
    activate(admin, V2)
    assert recs(api)["ranker"]["kind"] == "ml"
    path = models[1] / V2 / registry.MODEL_FILE
    original = path.read_bytes()
    try:
        path.write_bytes(original + b"tampered")
        serving.clear_cache()
        body = recs(api)
        assert body["ranker"]["kind"] == "weighted"
        assert body["ranker"]["fallback_reason"] == "integrity_failed"
        assert body["items"]  # students still get recommendations
        listing = admin.get("/admin/ml/models").json()
        bad = next(m for m in listing["models"] if m["version"] == V2)
        assert bad["loadable"] is False and bad["load_error"] == "integrity_failed"
    finally:
        path.write_bytes(original)


def test_activation_is_institution_scoped(admin: Api, api: Api, db: Session) -> None:
    other = Institution(
        slug=f"inst{uuid.uuid4().hex[:6]}",
        name=f"Other University {uuid.uuid4().hex[:6]}",
        short_name=f"OU{uuid.uuid4().hex[:6]}",
        country_code="BD",
        timezone="Asia/Dhaka",
        is_active=False,
        verification_policy=InstitutionVerificationPolicy.ADMIN_DOCUMENT_REVIEW,
    )
    db.add(other)
    db.flush()
    manifest = registry.read_manifest(admin.settings.ml_models_path, V1)
    db.add(
        MLModelActivation(
            institution_id=other.id,
            model_version=V1,
            artifact_sha256=manifest["artifact_sha256"],
            action="activate",
            reason="other institution",
        )
    )
    db.commit()
    assert api.get("/recommendations/model").json()["fallback_reason"] == "no_active_model"
    listing = admin.get("/admin/ml/models").json()
    assert listing["active_version"] is None and listing["activations"] == []


def test_consented_history_personalises_and_is_stored(
    admin: Api, new_api: Callable[[], Api], make_user: UserFactory, db: Session, places: str
) -> None:
    activate(admin, V1)
    student = new_api()
    user = make_user()
    student.login(user.email)
    assert student.put("/me/recommendation-consent", json={"granted": True}).status_code == 200
    first = recs(student)
    assert first["ranker"]["kind"] == "ml" and first["run_id"]
    assert first["ranker"]["personalization"] == "preferences"
    run = db.get(RecommendationRun, uuid.UUID(first["run_id"]))
    assert run is not None and run.ranker == "ml" and run.model_version == V1
    assert run.algorithm_version == "learned-v1" and run.is_synthetic is False
    slug = first["items"][0]["place"]["slug"]
    for kind in ("click", "visit_intent", "save"):
        r = student.post(
            f"/recommendations/runs/{first['run_id']}/feedback",
            json={"place_slug": slug, "interaction": kind},
        )
        assert r.status_code == 201, r.text
    fav = db.execute(select(UserFavorite).where(UserFavorite.user_id == user.id)).scalars().all()
    assert len(fav) == 1 and fav[0].is_synthetic is False
    second = recs(student)
    assert second["ranker"]["personalization"] == "history"
    assert second["ranker"]["history_sessions"] >= 1
    assert all(i["ml"]["personalized"] for i in second["items"])
    # Revoking consent stops history being used (stored runs are not read).
    student.put("/me/recommendation-consent", json={"granted": False})
    assert recs(student)["ranker"]["personalization"] == "preferences"


def test_synthetic_model_never_serves_production_like_settings(
    admin: Api, api: Api, db: Session
) -> None:
    activate(admin, V1)
    settings = api.settings
    state = serving.resolve_model(db, settings, 1)
    assert state.model is not None
    prod_like: Any = type(
        "ProdLike",
        (),
        {
            "ml_ranking_enabled": True,
            "ml_models_path": settings.ml_models_path,
            "visible_synthetic_datasets": (),
        },
    )()
    assert serving.resolve_model(db, prod_like, 1).fallback_reason == "synthetic_model_not_allowed"
