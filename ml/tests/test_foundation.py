from __future__ import annotations

import numpy as np
import pandas as pd
import sklearn

from mealmind_ml import paths
from mealmind_ml.reproducibility import make_rng


def test_scientific_stack_imports() -> None:
    assert int(np.__version__.split(".")[0]) >= 2
    assert int(pd.__version__.split(".")[0]) >= 2
    assert int(sklearn.__version__.split(".")[0]) >= 1


def test_paths_stay_inside_repository() -> None:
    for path in (
        paths.RAW_DATA_DIR,
        paths.PROCESSED_DATA_DIR,
        paths.SYNTHETIC_DATA_DIR,
        paths.MODELS_DIR,
        paths.REPORTS_DIR,
    ):
        assert path.is_relative_to(paths.REPO_ROOT)
    assert (paths.REPO_ROOT / "CLAUDE.md").exists()


def test_data_separation_directories_exist() -> None:
    assert paths.RAW_DATA_DIR.is_dir()
    assert paths.PROCESSED_DATA_DIR.is_dir()
    assert paths.SYNTHETIC_DATA_DIR.is_dir()
    assert paths.RAW_DATA_DIR != paths.SYNTHETIC_DATA_DIR


def test_rng_is_deterministic() -> None:
    assert np.array_equal(make_rng(7).random(5), make_rng(7).random(5))
