"""Learned-ranker command line (development/test databases; reads reference geography only).

    uv run python -m mealmind_api.modules.recommendations.ml.cli train [--activate] [--reuse]
    uv run python -m mealmind_api.modules.recommendations.ml.cli list
    uv run python -m mealmind_api.modules.recommendations.ml.cli activate <version> [--reason ..]
    uv run python -m mealmind_api.modules.recommendations.ml.cli deactivate [--reason ..]
    uv run python -m mealmind_api.modules.recommendations.ml.cli rollback [--reason ..]
    uv run python -m mealmind_api.modules.recommendations.ml.cli real-data-check

``train`` regenerates the deterministic SYNTHETIC world and interaction logs, trains and
compares all model families, writes a new version to artifacts/models/<version>/ and the latest
report to artifacts/reports/ml_evaluation_synthetic.{json,md}. ``--reuse`` skips training when a
version with the same configuration hash (seeds, data hashes, code and feature versions,
library version) already exists. ``--activate`` activates the version only if it passed its
promotion gate.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

import sklearn
from sqlalchemy import func, select

import mealmind_api.db.models  # noqa: F401  (register every ORM model)
from mealmind_api.core.config import REPO_ROOT, get_settings
from mealmind_api.core.errors import AppError
from mealmind_api.db.enums import ConsentType
from mealmind_api.db.session import get_sessionmaker
from mealmind_api.modules.demo.seeding import load_reference
from mealmind_api.modules.identity.models import User, UserConsent
from mealmind_api.modules.institutions.service import active_institution_id
from mealmind_api.modules.recommendations.ml import admin, training
from mealmind_api.modules.recommendations.ml import features as F
from mealmind_api.modules.recommendations.models import (
    RecommendationInteraction,
    RecommendationRun,
    RecommendationRunItem,
)
from mealmind_ml import registry

# Minimum REAL, consented data before a real-data model may even be trained (docs/ML_EVALUATION.md
# §7). These are engineering thresholds for a meaningful user-grouped split, not guarantees.
REAL_DATA_MINIMUMS = {"students": 150, "sessions": 1500, "impressions": 15000, "clicks": 1500}


def _reusable(models_dir: Any, config_sha: str | None) -> dict[str, Any] | None:
    for m in registry.list_manifests(models_dir):
        if (
            m.get("config_sha256") == config_sha
            and m.get("runtime", {}).get("scikit_learn") == sklearn.__version__
            and m.get("feature_version") == F.FEATURE_VERSION
            and admin._file_ok(get_settings(), m)[0]
        ):
            return m
    return None


def _expected_config_sha(reference: Any, config: training.TrainingConfig) -> str:
    import hashlib

    from mealmind_api.modules.demo import generator as g
    from mealmind_api.modules.demo import interactions as gi

    world = g.generate(reference, seed=config.world_seed)
    inter = gi.generate_interactions(world, reference, sessions=config.sessions)
    return hashlib.sha256(
        json.dumps(
            {
                "config": config.to_dict(),
                "code": training.TRAINING_CODE_VERSION,
                "features": F.FEATURE_VERSION,
                "world": world.content_hash(),
                "interactions": inter.content_hash(),
            },
            sort_keys=True,
        ).encode()
    ).hexdigest()


def cmd_train(args: argparse.Namespace) -> int:
    settings = get_settings()
    config = training.TrainingConfig()
    with get_sessionmaker()() as db:
        institution_id = active_institution_id(db, settings)
        reference = load_reference(db, institution_id)
        manifest: dict[str, Any] | None = None
        if args.reuse:
            manifest = _reusable(settings.ml_models_path, _expected_config_sha(reference, config))
            if manifest:
                print(f"Reusing {manifest['version']} (same configuration hash; not retrained).")
        if manifest is None:
            result = training.run_training(reference, config)
            manifest = registry.save_artifact(
                settings.ml_models_path,
                result.version,
                result.model,
                result.manifest,
                result.evaluation,
                result.report,
            )
            reports = REPO_ROOT / "artifacts" / "reports"
            reports.mkdir(parents=True, exist_ok=True)
            (reports / "ml_evaluation_synthetic.json").write_text(
                json.dumps(result.evaluation, indent=2, sort_keys=True) + "\n"
            )
            (reports / "ml_evaluation_synthetic.md").write_text(result.report)
            print(result.report)
            print(f"Saved artifacts/models/{result.version}/ in {result.timings['total']:.0f}s")
        if args.activate:
            if not manifest.get("promotion_gate", {}).get("passed"):
                print("Not activated: the promotion gate was not passed.", file=sys.stderr)
                return 3
            admin.activate(
                db,
                settings,
                institution_id=institution_id,
                version=manifest["version"],
                reason="Activated by the training command (promotion gate passed).",
                actor_id=None,
            )
            db.commit()
            print(f"Activated {manifest['version']} for institution {institution_id}.")
    return 0


def cmd_list(_args: argparse.Namespace) -> int:
    settings = get_settings()
    with get_sessionmaker()() as db:
        out = admin.list_models(db, settings, active_institution_id(db, settings))
    print(f"Active: {out.active_version or '(none: weighted engine)'}")
    for m in out.models:
        gate = "gate passed" if m.promotion_gate.get("passed") else "gate NOT passed"
        flag = " *active*" if m.active else ""
        print(f"  {m.version}  {m.model_label}  [{m.trained_on}; {gate}]{flag}")
    return 0


def cmd_activation(args: argparse.Namespace) -> int:
    settings = get_settings()
    with get_sessionmaker()() as db:
        institution_id = active_institution_id(db, settings)
        if args.command == "rollback":
            row = admin.rollback(
                db, settings, institution_id=institution_id, reason=args.reason, actor_id=None
            )
        else:
            row = admin.activate(
                db,
                settings,
                institution_id=institution_id,
                version=getattr(args, "version", None),
                reason=args.reason,
                actor_id=None,
            )
        db.commit()
        print(f"{row.action}: {row.model_version or 'weighted engine only'}")
    return 0


def cmd_real_check(_args: argparse.Namespace) -> int:
    """Count REAL (non-synthetic), consented recommendation data. Never trains."""
    with get_sessionmaker()() as db:
        consented = select(UserConsent.user_id).where(
            UserConsent.consent_type == ConsentType.INTERACTION_LOGGING,
            UserConsent.revoked_at.is_(None),
        )
        real_runs = select(RecommendationRun.id).where(
            RecommendationRun.is_synthetic.is_(False),
            RecommendationRun.user_id.in_(consented),
            RecommendationRun.user_id.in_(select(User.id).where(User.is_synthetic.is_(False))),
        )
        counts = {
            "students": db.execute(
                select(func.count(func.distinct(RecommendationRun.user_id))).where(
                    RecommendationRun.id.in_(real_runs)
                )
            ).scalar_one(),
            "sessions": db.execute(
                select(func.count()).where(RecommendationRun.id.in_(real_runs))
            ).scalar_one(),
            "impressions": db.execute(
                select(func.count())
                .select_from(RecommendationRunItem)
                .where(RecommendationRunItem.run_id.in_(real_runs))
            ).scalar_one(),
            "clicks": db.execute(
                select(func.count())
                .select_from(RecommendationInteraction)
                .where(
                    RecommendationInteraction.run_id.in_(real_runs),
                    RecommendationInteraction.interaction == "click",
                )
            ).scalar_one(),
        }
    ready = all(int(counts[k]) >= v for k, v in REAL_DATA_MINIMUMS.items())
    print(json.dumps({"real_consented": counts, "minimums": REAL_DATA_MINIMUMS}, indent=2))
    print(
        "Enough real data for a first experiment (follow docs/ML_EVALUATION.md §7)."
        if ready
        else "Not enough real consented data: keep serving the weighted engine / synthetic demo."
    )
    return 0 if ready else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="MealMind learned ranker")
    sub = parser.add_subparsers(dest="command", required=True)
    t = sub.add_parser("train", help="Train + evaluate on SYNTHETIC data and save a new version")
    t.add_argument("--activate", action="store_true")
    t.add_argument("--reuse", action="store_true")
    sub.add_parser("list")
    a = sub.add_parser("activate")
    a.add_argument("version")
    a.add_argument("--reason", default="Activated from the command line.")
    d = sub.add_parser("deactivate")
    d.add_argument("--reason", default="Learned ranking turned off from the command line.")
    r = sub.add_parser("rollback")
    r.add_argument("--reason", default="Rolled back from the command line.")
    sub.add_parser("real-data-check")
    args = parser.parse_args(argv)
    settings = get_settings()
    if args.command in ("train", "activate", "deactivate", "rollback") and not settings.is_dev_like:
        print(
            f"Refusing to train/activate synthetic models in '{settings.environment}'.",
            file=sys.stderr,
        )
        return 2
    try:
        if args.command == "train":
            return cmd_train(args)
        if args.command == "list":
            return cmd_list(args)
        if args.command == "real-data-check":
            return cmd_real_check(args)
        return cmd_activation(args)
    except (AppError, registry.ArtifactError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
