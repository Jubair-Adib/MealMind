"""Deterministic user-grouped data splits.

Students -- not rows -- are assigned to train / validation / test, so every interaction of one
student lands in exactly one split and evaluation measures generalisation to unseen students.
The assignment depends only on (seed, student key): adding rows never moves a student.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable
from typing import Literal

Split = Literal["train", "validation", "test"]


def assign_user_splits(
    user_keys: Iterable[str],
    *,
    seed: int,
    fractions: tuple[float, float, float] = (0.6, 0.2, 0.2),
) -> dict[str, Split]:
    if abs(sum(fractions) - 1) > 1e-9 or min(fractions) <= 0:
        raise ValueError("fractions must be positive and sum to 1")
    keys = sorted(set(user_keys), key=lambda k: hashlib.sha256(f"{seed}:{k}".encode()).hexdigest())
    n = len(keys)
    n_train = round(n * fractions[0])
    n_val = round(n * fractions[1])
    out: dict[str, Split] = {}
    for i, key in enumerate(keys):
        out[key] = "train" if i < n_train else "validation" if i < n_train + n_val else "test"
    return out


def assert_disjoint(**groups: Iterable[str]) -> None:
    """Raise if any key appears in more than one named group (leakage guard)."""
    seen: dict[str, str] = {}
    for name, keys in groups.items():
        for key in keys:
            if key in seen and seen[key] != name:
                raise AssertionError(f"{key!r} appears in both {seen[key]!r} and {name!r}")
            seen[key] = name
