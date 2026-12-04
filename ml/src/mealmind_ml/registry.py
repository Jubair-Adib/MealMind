"""Versioned model artifacts with integrity verification.

Layout (one directory per version, inside the repository's ``artifacts/models/``)::

    artifacts/models/<version>/model.joblib      fitted ranker (joblib pickle)
    artifacts/models/<version>/manifest.json     version, features, data provenance, config,
                                                 seed, metrics, timestamp, artifact SHA-256
    artifacts/models/<version>/evaluation.json   full evaluation report
    artifacts/models/<version>/evaluation.md     human-readable report

Trust rules (joblib/pickle executes code on load, so only trusted, locally produced files may
ever be loaded):

* the version string is validated, and paths must resolve inside the models directory with no
  symbolic links;
* the SHA-256 of ``model.joblib`` must equal BOTH the manifest's ``artifact_sha256`` and the
  hash the caller pinned when the model was activated (stored in the database);
* only then is ``joblib.load`` called, and the loaded object must be a known ranker type.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
from pathlib import Path
from typing import Any

import joblib

from mealmind_ml.training.rankers import PairwiseLinearRanker, PointwiseRanker

MODEL_FILE = "model.joblib"
MANIFEST_FILE = "manifest.json"
EVALUATION_FILE = "evaluation.json"
REPORT_FILE = "evaluation.md"
VERSION_RE = re.compile(r"^[a-z0-9][a-z0-9-]{2,63}$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
KNOWN_TYPES = (PointwiseRanker, PairwiseLinearRanker)


class ArtifactError(Exception):
    """A model artifact is missing, malformed or fails verification."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _version_dir(models_dir: Path, version: str) -> Path:
    if not VERSION_RE.fullmatch(version):
        raise ArtifactError("invalid_version", "Model version names use a-z, 0-9 and '-'.")
    root = models_dir.resolve()
    target = root / version
    if target.is_symlink():
        raise ArtifactError("unsafe_path", "Model directories may not be symbolic links.")
    if target.resolve().parent != root:
        raise ArtifactError("unsafe_path", "Model directory escapes the models directory.")
    return target


def _file(models_dir: Path, version: str, name: str) -> Path:
    path = _version_dir(models_dir, version) / name
    if path.is_symlink():
        raise ArtifactError("unsafe_path", "Model files may not be symbolic links.")
    if not path.is_file():
        raise ArtifactError("artifact_missing", f"{name} not found for model {version}.")
    return path


def save_artifact(
    models_dir: Path,
    version: str,
    model: Any,
    manifest: dict[str, Any],
    evaluation: dict[str, Any],
    report_markdown: str,
) -> dict[str, Any]:
    """Write a new version atomically (temp dir + rename). Never overwrites a version."""
    target = _version_dir(models_dir, version)
    if target.exists():
        raise ArtifactError("version_exists", f"Model version {version} already exists.")
    models_dir.mkdir(parents=True, exist_ok=True)
    tmp = models_dir.resolve() / f".{version}.tmp"
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir()
    try:
        joblib.dump(model, tmp / MODEL_FILE, compress=3)
        out = {**manifest, "version": version, "artifact_sha256": sha256_file(tmp / MODEL_FILE)}
        (tmp / MANIFEST_FILE).write_text(json.dumps(out, indent=2, sort_keys=True) + "\n")
        (tmp / EVALUATION_FILE).write_text(json.dumps(evaluation, indent=2, sort_keys=True) + "\n")
        (tmp / REPORT_FILE).write_text(report_markdown)
        os.replace(tmp, target)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return out


def read_manifest(models_dir: Path, version: str) -> dict[str, Any]:
    path = _file(models_dir, version, MANIFEST_FILE)
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError) as exc:
        raise ArtifactError("manifest_invalid", f"Manifest of {version} is unreadable.") from exc
    if not isinstance(data, dict) or data.get("version") != version:
        raise ArtifactError("manifest_invalid", f"Manifest of {version} does not match.")
    if not SHA256_RE.fullmatch(str(data.get("artifact_sha256", ""))):
        raise ArtifactError("manifest_invalid", f"Manifest of {version} has no artifact hash.")
    return data


def read_evaluation(models_dir: Path, version: str) -> dict[str, Any]:
    path = _file(models_dir, version, EVALUATION_FILE)
    data = json.loads(path.read_text())
    if not isinstance(data, dict):
        raise ArtifactError("evaluation_invalid", f"Evaluation of {version} is malformed.")
    return data


def load_verified(models_dir: Path, version: str, expected_sha256: str) -> Any:
    """Load a ranker only after its SHA-256 matches the manifest AND the pinned hash."""
    if not SHA256_RE.fullmatch(expected_sha256):
        raise ArtifactError("integrity_failed", "No valid pinned artifact hash.")
    manifest = read_manifest(models_dir, version)
    path = _file(models_dir, version, MODEL_FILE)
    actual = sha256_file(path)
    if actual != manifest["artifact_sha256"] or actual != expected_sha256:
        raise ArtifactError("integrity_failed", f"Artifact hash mismatch for {version}.")
    model = joblib.load(path)
    if not isinstance(model, KNOWN_TYPES):
        raise ArtifactError("unknown_model_type", f"{version} is not a known ranker type.")
    return model


def list_versions(models_dir: Path) -> list[str]:
    if not models_dir.is_dir():
        return []
    return sorted(
        p.name
        for p in models_dir.iterdir()
        if p.is_dir() and not p.is_symlink() and VERSION_RE.fullmatch(p.name)
    )


def list_manifests(models_dir: Path) -> list[dict[str, Any]]:
    """Valid manifests, newest first (unreadable versions are skipped)."""
    out = []
    for version in list_versions(models_dir):
        try:
            out.append(read_manifest(models_dir, version))
        except ArtifactError:
            continue
    out.sort(key=lambda m: str(m.get("trained_at", "")), reverse=True)
    return out
