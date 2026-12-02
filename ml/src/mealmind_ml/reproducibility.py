"""Helpers for deterministic experiments."""

from __future__ import annotations

import random

import numpy as np

DEFAULT_SEED = 404


def make_rng(seed: int = DEFAULT_SEED) -> np.random.Generator:
    """Return a seeded NumPy generator and seed Python's `random` module."""
    random.seed(seed)
    return np.random.default_rng(seed)
