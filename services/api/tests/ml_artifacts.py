"""Test helper: write a small, VALID learned-ranker artifact into a repo-local temp directory."""

from __future__ import annotations

import shutil
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Any

import numpy as np

from mealmind_api.core.config import REPO_ROOT
from mealmind_api.modules.recommendations.ml import features as F
from mealmind_ml import registry
from mealmind_ml.training.rankers import PairwiseLinearRanker


@contextmanager
def temp_models_dir() -> Iterator[tuple[str, Path]]:
    """(ML_MODELS_DIR setting value, absolute path) under .tmp/, removed afterwards."""
    rel = f".tmp/pytest-models/{uuid.uuid4().hex}"
    path = REPO_ROOT / rel
    path.mkdir(parents=True)
    try:
        yield rel, path
    finally:
        shutil.rmtree(path, ignore_errors=True)


def write_artifact(
    models_dir: Path,
    version: str = "ranker-test-0001",
    *,
    kind: str = "synthetic",
    gate: bool = True,
    seed: int = 0,
) -> dict[str, Any]:
    """Fit a pairwise ranker on a toy problem whose preference follows the weighted-score terms,
    and save it with a complete manifest."""
    rng = np.random.default_rng(seed)
    d = len(F.FEATURE_NAMES)
    X = rng.random((400, d))
    signal = X[:, [F.INDEX[f"x_{k}"] for k in ("price", "quality", "hygiene")]].sum(axis=1)
    groups = np.repeat(np.arange(40), 10)
    y = np.zeros(400)
    for g in range(40):
        idx = np.flatnonzero(groups == g)
        y[idx[np.argsort(-signal[idx])[:3]]] = [3, 2, 1]
    model = PairwiseLinearRanker("pairwise_logistic", seed=seed).fit(X, y, groups)
    quantiles = np.quantile(model.predict(X), np.linspace(0, 1, 101)).tolist()
    manifest = {
        "kind": "mealmind-ranker",
        "trained_at": "2026-12-03T00:00:00+00:00",
        "model_family": "pairwise_logistic",
        "model_label": "Pairwise logistic ranker (test)",
        "objective": "pairwise_logistic",
        "params": model.params(),
        "selected_params": {"C": 1.0},
        "feature_version": F.FEATURE_VERSION,
        "features": [asdict(f) for f in F.FEATURES],
        "groups": {k: list(v) for k, v in F.GROUPS.items()},
        "group_labels": F.GROUP_LABELS,
        "dataset": {
            "kind": kind,
            "description": "test fixture",
            "counts": {"students": 10, "places": 8, "sessions": 40, "impressions": 400},
        },
        "training_config": {"seed": seed},
        "config_sha256": "0" * 64,
        "splits": {"students": {"train": 6, "validation": 2, "test": 2}},
        "metrics_summary": {"test": {}},
        "promotion_gate": {"passed": gate, "rule": "test"},
        "serving": {
            "reference": X.mean(axis=0).tolist(),
            "feature_p01": np.zeros(d).tolist(),
            "feature_p99": np.full(d, 5.0).tolist(),
            "score_quantiles": quantiles,
            "modes": ["best_overall"],
        },
        "runtime": {"scikit_learn": "test"},
        "evaluation_kind": kind,
        "notice": "Test artifact.",
    }
    return registry.save_artifact(models_dir, version, model, manifest, {"notice": "test"}, "# t\n")
