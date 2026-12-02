"""Canonical repository-local paths for data and artifacts.

Data separation:
- data/raw/        original collected data (private, gitignored, never committed)
- data/processed/  derived, sanitised data (gitignored by default)
- data/synthetic/  clearly labelled synthetic/demo data; never mixed with real data
- artifacts/       trained models and evaluation reports (large files gitignored)
"""

from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
DATA_DIR = REPO_ROOT / "data"
RAW_DATA_DIR = DATA_DIR / "raw"
PROCESSED_DATA_DIR = DATA_DIR / "processed"
SYNTHETIC_DATA_DIR = DATA_DIR / "synthetic"
ARTIFACTS_DIR = REPO_ROOT / "artifacts"
MODELS_DIR = ARTIFACTS_DIR / "models"
REPORTS_DIR = ARTIFACTS_DIR / "reports"
