"""Position-bias (examination propensity) estimation from randomized exploration slots.

Logged clicks are biased toward whatever the logging policy displayed first. When some slots
show uniformly random places at random positions (exploration), those items' relevance does
not depend on position, so their click rate by position estimates how likely each position is
to be examined. We fit the standard power-law examination model

    P(click | random item at position k) = c * k^(-eta)

by maximum likelihood over a grid of ``eta`` (``c`` has a closed form per ``eta``), and use
``propensity(k) = k^(-eta)`` (position 1 = 1) for inverse-propensity weighting (IPS) in
training and in logged-session evaluation (Joachims, Swaminathan & Schnabel, 2017).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray


@dataclass(frozen=True)
class PowerPropensity:
    eta: float
    c: float
    n_impressions: int
    n_clicks: int
    floor: float = 0.05

    def __call__(self, positions: NDArray[np.int64]) -> NDArray[np.float64]:
        p = np.asarray(positions, dtype=float) ** (-self.eta)
        return np.maximum(p, self.floor)

    def to_dict(self) -> dict[str, float | int]:
        return {
            "eta": round(self.eta, 4),
            "c": round(self.c, 5),
            "n_impressions": self.n_impressions,
            "n_clicks": self.n_clicks,
            "floor": self.floor,
        }


def fit_power_propensity(
    positions: NDArray[np.int64], clicks: NDArray[np.int64], *, grid_step: float = 0.01
) -> PowerPropensity:
    """MLE of (c, eta) from randomized impressions (positions >= 1, clicks 0/1)."""
    k = np.asarray(positions, dtype=float)
    y = np.asarray(clicks, dtype=float)
    if k.size == 0 or y.sum() == 0:
        return PowerPropensity(0.0, float(y.mean()) if y.size else 0.0, int(k.size), int(y.sum()))
    # Sufficient statistics: impressions and clicks per distinct position.
    pos, inverse = np.unique(k, return_inverse=True)
    n_k = np.bincount(inverse).astype(float)
    c_k = np.bincount(inverse, weights=y)
    best: tuple[float, float, float] | None = None
    for eta in np.arange(0.0, 2.0 + 1e-9, grid_step):
        base = pos ** (-eta)
        # Profile likelihood in c: maximise numerically on a fine grid of feasible c.
        c_max = 1.0 / base.max()
        cs = np.linspace(1e-4, min(c_max, 1.0) - 1e-6, 400)
        p = np.clip(np.outer(cs, base), 1e-9, 1 - 1e-9)
        ll = (c_k * np.log(p) + (n_k - c_k) * np.log(1 - p)).sum(axis=1)
        i = int(np.argmax(ll))
        if best is None or ll[i] > best[0]:
            best = (float(ll[i]), float(eta), float(cs[i]))
    if best is None:  # pragma: no cover - the grid is never empty
        raise RuntimeError("empty propensity grid")
    return PowerPropensity(best[1], best[2], int(k.size), int(y.sum()))
