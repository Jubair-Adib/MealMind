"""Model-agnostic, measurable feature-group effects.

* ``group_occlusion``: for each feature group, how much the model's score for a row changes
  when that group's features are replaced by a reference value (the training mean). This is a
  measured counterfactual, not a narrative: "price raised this place's score by 0.21" means
  the model's output really drops by 0.21 if this place had typical price features. For a
  linear model it equals the exact additive contribution.
* ``group_permutation_importance``: global importance -- the drop in a ranking metric when a
  group's columns are shuffled across rows (seeded, averaged over repeats).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence

import numpy as np
from numpy.typing import NDArray

FloatArray = NDArray[np.float64]


def group_occlusion(
    predict: Callable[[FloatArray], FloatArray],
    X: FloatArray,
    groups: Mapping[str, Sequence[int]],
    reference: FloatArray,
) -> tuple[FloatArray, dict[str, FloatArray]]:
    """Return (scores, {group: score - score_with_group_at_reference}) for every row."""
    base = predict(X)
    names = list(groups)
    if not names:
        return base, {}
    # One batched prediction for all groups.
    stacked = np.repeat(X[np.newaxis, :, :], len(names), axis=0)
    for g, name in enumerate(names):
        idx = list(groups[name])
        stacked[g][:, idx] = reference[idx]
    occluded = predict(stacked.reshape(-1, X.shape[1])).reshape(len(names), X.shape[0])
    return base, {name: base - occluded[g] for g, name in enumerate(names)}


def group_permutation_importance(
    score: Callable[[FloatArray], float],
    X: FloatArray,
    groups: Mapping[str, Sequence[int]],
    *,
    seed: int,
    repeats: int = 3,
) -> dict[str, dict[str, float]]:
    """Metric drop when each group's columns are permuted jointly across rows."""
    rng = np.random.default_rng(seed)
    baseline = score(X)
    out: dict[str, dict[str, float]] = {}
    for name, idx in groups.items():
        drops = []
        for _ in range(repeats):
            Xp = X.copy()
            perm = rng.permutation(X.shape[0])
            cols = list(idx)
            Xp[:, cols] = X[perm][:, cols]
            drops.append(baseline - score(Xp))
        out[name] = {"mean": float(np.mean(drops)), "std": float(np.std(drops))}
    return out
