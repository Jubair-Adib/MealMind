"""Ranking metrics and resampling statistics (pure NumPy; deterministic given a seed).

Conventions
-----------
* ``ranked`` is a list of item keys in the order a method returns them (best first).
* ``gains`` maps item key -> graded relevance (0 = not relevant). Items missing from ``gains``
  have gain 0.
* ``relevant`` is the set of item keys counted as hits for Precision/Recall/MRR.
* NDCG uses the exponential gain ``2^g - 1`` and ``log2(rank + 1)`` discounts; the ideal DCG is
  computed from every gain in ``gains`` (not only the ranked items), so a method that omits a
  relevant item is penalised.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence

import numpy as np
from numpy.typing import NDArray


def _gain(g: float, kind: str) -> float:
    return 2.0**g - 1.0 if kind == "exp" else g


def dcg_at_k(
    ranked: Sequence[str], gains: Mapping[str, float], k: int, *, gain: str = "exp"
) -> float:
    return float(
        sum(_gain(gains.get(x, 0.0), gain) / math.log2(i + 2) for i, x in enumerate(ranked[:k]))
    )


def ndcg_at_k(
    ranked: Sequence[str], gains: Mapping[str, float], k: int, *, gain: str = "exp"
) -> float:
    """Normalised DCG@k in [0, 1]; 0 when no item has a positive gain.

    ``gain="exp"`` uses 2^g - 1 (graded labels); ``gain="linear"`` uses g (needed for
    inverse-propensity-weighted labels, which are not small integers).
    """
    ideal = sorted(gains.values(), reverse=True)[:k]
    idcg = sum(_gain(g, gain) / math.log2(i + 2) for i, g in enumerate(ideal))
    return dcg_at_k(ranked, gains, k, gain=gain) / idcg if idcg > 0 else 0.0


def precision_at_k(ranked: Sequence[str], relevant: set[str], k: int) -> float:
    if k <= 0:
        raise ValueError("k must be positive")
    return sum(1 for x in ranked[:k] if x in relevant) / k


def recall_at_k(ranked: Sequence[str], relevant: set[str], k: int) -> float:
    if not relevant:
        return 0.0
    return sum(1 for x in ranked[:k] if x in relevant) / len(relevant)


def reciprocal_rank(ranked: Sequence[str], relevant: set[str]) -> float:
    for i, x in enumerate(ranked, 1):
        if x in relevant:
            return 1.0 / i
    return 0.0


def kendall_tau(
    scores_a: Sequence[float] | NDArray[np.float64], scores_b: Sequence[float] | NDArray[np.float64]
) -> float:
    """Kendall's tau-b between two score vectors over the same items ("ranking agreement").

    1 = identical order, 0 = unrelated, -1 = reversed. Ties are handled (tau-b). Returns 0.0
    when either vector is constant.
    """
    a = np.asarray(scores_a, dtype=float)
    b = np.asarray(scores_b, dtype=float)
    if a.shape != b.shape:
        raise ValueError("score vectors must have the same length")
    n = a.size
    if n < 2:
        return 0.0
    i, j = np.triu_indices(n, k=1)
    da = np.sign(a[i] - a[j])
    db = np.sign(b[i] - b[j])
    concordant_minus_discordant = float(np.sum(da * db))
    ties_a = float(np.sum(da == 0))
    ties_b = float(np.sum(db == 0))
    pairs = float(i.size)
    denom = math.sqrt((pairs - ties_a) * (pairs - ties_b))
    return concordant_minus_discordant / denom if denom > 0 else 0.0


def bootstrap_ci(
    values: Sequence[float], *, seed: int, n_resamples: int = 1000, level: float = 0.95
) -> tuple[float, float]:
    """Percentile bootstrap confidence interval of the mean (resampling units = students)."""
    data = np.asarray(values, dtype=float)
    if data.size == 0:
        return (0.0, 0.0)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, data.size, size=(n_resamples, data.size))
    means = data[idx].mean(axis=1)
    alpha = (1 - level) / 2
    return float(np.quantile(means, alpha)), float(np.quantile(means, 1 - alpha))


def paired_bootstrap(
    a: Sequence[float],
    b: Sequence[float],
    *,
    seed: int,
    n_resamples: int = 1000,
    level: float = 0.95,
) -> dict[str, float]:
    """Mean difference a - b over paired units, its bootstrap CI and the share of resamples in
    which a does not beat b (a one-sided bootstrap p-value approximation)."""
    x = np.asarray(a, dtype=float)
    y = np.asarray(b, dtype=float)
    if x.shape != y.shape:
        raise ValueError("paired samples must have the same length")
    if x.size == 0:
        return {"mean_diff": 0.0, "ci_low": 0.0, "ci_high": 0.0, "p_not_better": 1.0}
    diff = x - y
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, diff.size, size=(n_resamples, diff.size))
    means = diff[idx].mean(axis=1)
    alpha = (1 - level) / 2
    return {
        "mean_diff": float(diff.mean()),
        "ci_low": float(np.quantile(means, alpha)),
        "ci_high": float(np.quantile(means, 1 - alpha)),
        "p_not_better": float(np.mean(means <= 0)),
    }


def summarize(values: Sequence[float], *, seed: int) -> dict[str, float | list[float] | int]:
    low, high = bootstrap_ci(values, seed=seed)
    data = np.asarray(values, dtype=float)
    return {
        "mean": round(float(data.mean()), 4) if data.size else 0.0,
        "ci95": [round(low, 4), round(high, 4)],
        "n": int(data.size),
    }
