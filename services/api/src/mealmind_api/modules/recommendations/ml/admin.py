"""Model management: public model information, registry listing, activation and rollback.

Activation rules (also enforced for the training CLI):

* the version must exist in the models directory, its file hash must equal the manifest's,
  its feature schema must match this server and it must load as a known ranker type;
* it must have passed its promotion gate (beat the weighted baseline on held-out students);
* a synthetic-trained model can never be activated in staging/production;
* every decision is an append-only ``ml_model_activations`` row plus an audit-log event.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from mealmind_api.core.config import Settings
from mealmind_api.core.errors import AppError, ConflictError, NotFoundError
from mealmind_api.modules.audit.service import record_audit
from mealmind_api.modules.organization.models import StudentProfile
from mealmind_api.modules.recommendations import schemas as s
from mealmind_api.modules.recommendations.ml import features as F
from mealmind_api.modules.recommendations.ml import serving
from mealmind_api.modules.recommendations.ml.models import MLModelActivation
from mealmind_ml import registry


class ModelActivationError(AppError):
    status_code = 422
    code = "model_not_activatable"


HEADLINES = (("cold_start", "ndcg@10"), ("warm_start", "ndcg@10"), ("logged", "ips_ndcg@10"))


def _headline(summary: dict[str, Any]) -> dict[str, dict[str, s.HeadlineMetric]]:
    out: dict[str, dict[str, s.HeadlineMetric]] = {}
    test = summary.get("test", {})
    for protocol, metric in HEADLINES:
        cell = test.get(protocol, {}).get(metric)
        if cell:
            out.setdefault(protocol, {})[metric] = s.HeadlineMetric(
                ml=s.MetricCell(**cell["ml"]),
                weighted_baseline=s.MetricCell(**cell["weighted_baseline"]),
                difference={k: float(v) for k, v in cell["difference"].items()},
            )
    return out


def _training_data(manifest: dict[str, Any]) -> dict[str, Any]:
    ds = manifest.get("dataset", {})
    counts = ds.get("counts", {})
    return {
        "kind": ds.get("kind"),
        "description": ds.get("description"),
        "students": counts.get("students"),
        "places": counts.get("places"),
        "sessions": counts.get("sessions"),
        "impressions": counts.get("impressions"),
        "logging_policy": ds.get("logging_policy"),
    }


def model_info(db: Session, settings: Settings, institution_id: int) -> s.ModelInfoOut:
    state = serving.resolve_model(db, settings, institution_id)
    if state.model is None:
        return s.ModelInfoOut(
            available=False,
            ranker="weighted",
            fallback_reason=state.fallback_reason,
            fallback_message=serving.FALLBACK_MESSAGES.get(state.fallback_reason or ""),
        )
    m = state.model.manifest
    kind = m.get("evaluation_kind", "synthetic")
    return s.ModelInfoOut(
        available=True,
        ranker="ml",
        fallback_reason=None,
        fallback_message=None,
        model_version=state.model.version,
        model_label=m.get("model_label"),
        objective=m.get("objective"),
        trained_at=datetime.fromisoformat(m["trained_at"]),
        feature_version=m.get("feature_version"),
        feature_count=len(m.get("features", [])),
        training_data=_training_data(m),
        evaluation_kind=kind if kind in ("synthetic", "real") else "synthetic",
        headline=_headline(m.get("metrics_summary", {})),
        notice=m.get("notice"),
    )


def _file_ok(settings: Settings, manifest: dict[str, Any]) -> tuple[bool, str | None]:
    """Hash check without unpickling (listing must never execute model code)."""
    try:
        path = settings.ml_models_path / manifest["version"] / registry.MODEL_FILE
        if path.is_symlink() or not path.is_file():
            return False, "artifact_missing"
        if registry.sha256_file(path) != manifest["artifact_sha256"]:
            return False, "integrity_failed"
        names = [f.get("name") for f in manifest.get("features", [])]
        if manifest.get("feature_version") != F.FEATURE_VERSION or names != list(F.FEATURE_NAMES):
            return False, "incompatible_features"
    except (OSError, KeyError) as exc:
        return False, type(exc).__name__
    return True, None


def summary_out(settings: Settings, m: dict[str, Any], active: str | None) -> s.ModelSummaryOut:
    ok, err = _file_ok(settings, m)
    return s.ModelSummaryOut(
        version=m["version"],
        trained_at=datetime.fromisoformat(m["trained_at"]),
        model_family=m.get("model_family", ""),
        model_label=m.get("model_label", ""),
        objective=m.get("objective", ""),
        feature_version=m.get("feature_version", ""),
        feature_count=len(m.get("features", [])),
        trained_on=str(m.get("dataset", {}).get("kind", "unknown")),
        dataset=_training_data(m)
        | {
            k: m.get("dataset", {}).get(k)
            for k in (
                "world_generator_version",
                "world_seed",
                "interactions_version",
                "interactions_seed",
                "world_sha256",
                "interactions_sha256",
                "counts",
            )
        },
        splits=m.get("splits", {}),
        promotion_gate=m.get("promotion_gate", {}),
        metrics_summary=m.get("metrics_summary", {}),
        config_sha256=m.get("config_sha256", ""),
        active=m["version"] == active,
        loadable=ok,
        load_error=err,
    )


def _actor_names(db: Session, ids: set[uuid.UUID]) -> dict[uuid.UUID, str]:
    if not ids:
        return {}
    return dict(
        db.execute(
            select(StudentProfile.user_id, StudentProfile.display_name).where(
                StudentProfile.user_id.in_(ids)
            )
        ).all()
    )


def activations(db: Session, institution_id: int, limit: int = 50) -> list[s.ActivationOut]:
    rows = (
        db.execute(
            select(MLModelActivation)
            .where(MLModelActivation.institution_id == institution_id)
            .order_by(MLModelActivation.created_at.desc(), MLModelActivation.id.desc())
            .limit(limit)
        )
        .scalars()
        .all()
    )
    names = _actor_names(db, {r.actor_id for r in rows if r.actor_id})
    return [
        s.ActivationOut(
            id=r.id,
            model_version=r.model_version,
            action=r.action,
            reason=r.reason,
            actor_display=names.get(r.actor_id, "Administrator")
            if r.actor_id
            else "Training command line",
            created_at=r.created_at,
        )
        for r in rows
    ]


def list_models(db: Session, settings: Settings, institution_id: int) -> s.ModelListOut:
    current = serving.current_activation(db, institution_id)
    active = current.model_version if current else None
    return s.ModelListOut(
        institution_id=institution_id,
        active_version=active,
        serving=model_info(db, settings, institution_id),
        models=[
            summary_out(settings, m, active)
            for m in registry.list_manifests(settings.ml_models_path)
        ],
        activations=activations(db, institution_id),
    )


def model_detail(
    settings: Settings, db: Session, institution_id: int, version: str
) -> s.ModelDetailOut:
    try:
        manifest = registry.read_manifest(settings.ml_models_path, version)
        evaluation = registry.read_evaluation(settings.ml_models_path, version)
        report = (settings.ml_models_path / version / registry.REPORT_FILE).read_text(
            encoding="utf-8"
        )
    except (registry.ArtifactError, OSError) as exc:
        raise NotFoundError("Model version not found.") from exc
    current = serving.current_activation(db, institution_id)
    return s.ModelDetailOut(
        summary=summary_out(settings, manifest, current.model_version if current else None),
        features=[{k: str(v) for k, v in f.items()} for f in manifest.get("features", [])],
        training_config=manifest.get("training_config", {}),
        runtime={k: str(v) for k, v in manifest.get("runtime", {}).items()},
        evaluation=evaluation,
        report_markdown=report,
    )


def activate(
    db: Session,
    settings: Settings,
    *,
    institution_id: int,
    version: str | None,
    reason: str,
    actor_id: uuid.UUID | None,
    action: str | None = None,
) -> MLModelActivation:
    """Append an activation (or deactivation) after verifying the artifact. Does not commit."""
    sha: str | None = None
    if version is not None:
        try:
            manifest = registry.read_manifest(settings.ml_models_path, version)
        except registry.ArtifactError as exc:
            raise NotFoundError("Model version not found.") from exc
        ok, err = _file_ok(settings, manifest)
        if not ok:
            raise ModelActivationError(f"Model {version} cannot be activated ({err}).")
        if not manifest.get("promotion_gate", {}).get("passed"):
            raise ModelActivationError(
                f"Model {version} did not beat the weighted baseline on held-out students."
            )
        if manifest.get("dataset", {}).get("kind") != "real" and not settings.is_dev_like:
            raise ModelActivationError(
                "Models trained on synthetic data are never activated outside development/test."
            )
        sha = str(manifest["artifact_sha256"])
        try:
            serving.load_model(settings, version, sha)
        except registry.ArtifactError as exc:
            raise ModelActivationError(
                f"Model {version} failed verification ({exc.code})."
            ) from exc
    row = MLModelActivation(
        institution_id=institution_id,
        model_version=version,
        artifact_sha256=sha,
        action=action or ("activate" if version else "deactivate"),
        reason=reason.strip(),
        actor_id=actor_id,
    )
    db.add(row)
    db.flush()
    record_audit(
        db,
        f"ml_model.{row.action}",
        actor_id=actor_id,
        target_type="ml_model",
        target_id=version or "none",
        details={"institution_id": institution_id},
    )
    return row


def rollback(
    db: Session,
    settings: Settings,
    *,
    institution_id: int,
    reason: str,
    actor_id: uuid.UUID | None,
) -> MLModelActivation:
    rows = (
        db.execute(
            select(MLModelActivation)
            .where(MLModelActivation.institution_id == institution_id)
            .order_by(MLModelActivation.created_at.desc(), MLModelActivation.id.desc())
        )
        .scalars()
        .all()
    )
    current = rows[0].model_version if rows else None
    previous = next(
        (r.model_version for r in rows[1:] if r.model_version and r.model_version != current), None
    )
    if previous is None:
        raise ConflictError("There is no earlier model version to roll back to.")
    return activate(
        db,
        settings,
        institution_id=institution_id,
        version=previous,
        reason=reason,
        actor_id=actor_id,
        action="rollback",
    )
