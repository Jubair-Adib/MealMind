"""Learning-to-rank wrappers around scikit-learn estimators.

Every ranker exposes the same small interface, so the serving layer never depends on a
concrete model type:

* ``fit(X, y, groups, sample_weight)`` -- ``y`` are graded relevance labels (0-3) of logged
  impressions, ``groups`` the query (recommendation session) each row belongs to and
  ``sample_weight`` optional inverse-propensity weights that correct position bias.
* ``predict(X)`` -- a real-valued score per row; only the ORDER within one request matters.

Two training objectives are provided:

* **Pointwise** (``PointwiseRanker``): a regressor fitted to graded relevance. Used with
  RandomForest, GradientBoosting and HistGradientBoosting.
* **Pairwise** (``PairwiseLinearRanker``): RankNet/RankSVM-style preference learning. For
  every pair of impressions in the same session with different labels, a logistic regression
  learns ``P(i preferred over j) = sigmoid(w · (x_i - x_j))``. The score of an item is
  ``w · x`` (standardised), so the ranking is consistent and the model is linear -- each
  feature's contribution is exactly ``w_k · x_k``. With IPS weights, each pair is weighted by
  the inverse examination propensity of its preferred (clicked) item.

Monotonic constraints: ``monotone[k]`` = +1 / -1 / 0 says that a higher value of feature k may
only raise / only lower / freely change the score (e.g. a better hygiene rating must never make
a place rank lower). The pairwise model enforces it with sign-bounded coefficients (L-BFGS-B);
RandomForest and HistGradientBoosting via scikit-learn's ``monotonic_cst``. Gradient Boosting
(``GradientBoostingRegressor``) has no such option, so it is fitted unconstrained and only
reported for comparison.

Position as a model input was tried and rejected: display position is almost collinear with the
logging policy's own score, so the model "explained away" real quality signals (ML_EVALUATION.md
§5).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from itertools import pairwise
from typing import Any, Protocol

import numpy as np
from numpy.typing import NDArray
from scipy.optimize import minimize
from sklearn.ensemble import (
    GradientBoostingRegressor,
    HistGradientBoostingRegressor,
    RandomForestRegressor,
)
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

FloatArray = NDArray[np.float64]


class Ranker(Protocol):
    name: str
    objective: str

    def fit(
        self,
        X: FloatArray,
        y: FloatArray,
        groups: NDArray[Any],
        sample_weight: FloatArray | None = None,
    ) -> Ranker: ...

    def predict(self, X: FloatArray) -> FloatArray: ...

    def params(self) -> dict[str, Any]: ...


@dataclass
class PointwiseRanker:
    """Regress graded relevance; rank by the predicted value."""

    name: str
    estimator: Any
    objective: str = "pointwise_regression"

    def fit(
        self,
        X: FloatArray,
        y: FloatArray,
        groups: NDArray[Any],
        sample_weight: FloatArray | None = None,
    ) -> PointwiseRanker:
        del groups  # pointwise: sessions only matter for evaluation
        self.estimator.fit(X, y, sample_weight=sample_weight)
        return self

    def predict(self, X: FloatArray) -> FloatArray:
        return np.asarray(self.estimator.predict(X), dtype=float)

    def params(self) -> dict[str, Any]:
        return _plain(self.estimator.get_params())


def preference_pairs(
    X: FloatArray,
    y: FloatArray,
    groups: NDArray[Any],
    *,
    max_pairs_per_group: int,
    seed: int,
    sample_weight: FloatArray | None = None,
) -> tuple[FloatArray, NDArray[np.int64], FloatArray]:
    """Difference vectors for every within-group pair with different labels.

    Each pair is added in both orientations (label 1 for ``x_i - x_j`` when ``y_i > y_j`` and
    label 0 for the reverse), which balances the classes and keeps the model antisymmetric.
    Pairs never cross groups, so no comparison mixes two different sessions or students.
    """
    rng = np.random.default_rng(seed)
    diffs: list[FloatArray] = []
    weights: list[FloatArray] = []
    order = np.argsort(groups, kind="stable")
    sorted_groups = groups[order]
    boundaries = np.flatnonzero(np.r_[True, sorted_groups[1:] != sorted_groups[:-1], True])
    for start, end in pairwise(boundaries):
        idx = order[start:end]
        labels = y[idx]
        i, j = np.triu_indices(idx.size, k=1)
        keep = labels[i] != labels[j]
        i, j = i[keep], j[keep]
        if i.size == 0:
            continue
        if i.size > max_pairs_per_group:
            pick = rng.choice(i.size, size=max_pairs_per_group, replace=False)
            i, j = i[pick], j[pick]
        hi = np.where(labels[i] > labels[j], idx[i], idx[j])
        lo = np.where(labels[i] > labels[j], idx[j], idx[i])
        diffs.append(X[hi] - X[lo])
        weights.append(sample_weight[hi] if sample_weight is not None else np.ones(len(hi)))
    if not diffs:
        raise ValueError("No preference pairs: every session has identical labels.")
    pos = np.vstack(diffs)
    w = np.concatenate(weights)
    pairs = np.vstack([pos, -pos])
    labels_out = np.r_[np.ones(len(pos), dtype=np.int64), np.zeros(len(pos), dtype=np.int64)]
    return pairs, labels_out, np.r_[w, w]


@dataclass
class PairwiseLinearRanker:
    """Pairwise logistic preference model on standardised features."""

    name: str
    C: float = 1.0
    max_pairs_per_group: int = 60
    seed: int = 0
    monotone: tuple[int, ...] | None = None
    objective: str = "pairwise_logistic"
    scaler: StandardScaler = field(default_factory=StandardScaler)
    model: LogisticRegression | None = None
    coef_: FloatArray | None = None

    def fit(
        self,
        X: FloatArray,
        y: FloatArray,
        groups: NDArray[Any],
        sample_weight: FloatArray | None = None,
    ) -> PairwiseLinearRanker:
        Xs = self.scaler.fit_transform(X)
        pairs, labels, weights = preference_pairs(
            Xs,
            y,
            groups,
            max_pairs_per_group=self.max_pairs_per_group,
            seed=self.seed,
            sample_weight=sample_weight,
        )
        if self.monotone is not None and any(self.monotone):
            self.coef_ = _bounded_logistic(pairs, labels, weights, self.C, self.monotone)
            self.model = None
            return self
        self.model = LogisticRegression(
            C=self.C, fit_intercept=False, max_iter=2000, random_state=self.seed
        )
        self.model.fit(pairs, labels, sample_weight=weights)
        self.coef_ = None
        return self

    @property
    def coef(self) -> FloatArray:
        if self.coef_ is not None:
            return self.coef_
        if self.model is None:
            raise RuntimeError("Ranker is not fitted.")
        return np.asarray(self.model.coef_[0], dtype=float)

    def predict(self, X: FloatArray) -> FloatArray:
        return np.asarray(self.scaler.transform(X) @ self.coef, dtype=float)

    def params(self) -> dict[str, Any]:
        return {
            "C": self.C,
            "max_pairs_per_group": self.max_pairs_per_group,
            "seed": self.seed,
            "monotone_constraints": sum(1 for m in self.monotone or () if m),
        }


def _bounded_logistic(
    pairs: FloatArray,
    labels: NDArray[np.int64],
    weights: FloatArray,
    C: float,
    monotone: tuple[int, ...],
) -> FloatArray:
    """argmin_b  C * sum_i w_i log(1 + exp(-s_i x_i.b)) + 0.5 |b|^2  subject to sign bounds.

    Same objective as scikit-learn's L2 logistic regression without intercept; ``s_i`` = +1/-1
    from the 1/0 labels.
    """
    if len(monotone) != pairs.shape[1]:
        raise ValueError("monotone must give one constraint per feature")
    signed = pairs * np.where(labels == 1, 1.0, -1.0)[:, None]

    def objective(b: FloatArray) -> tuple[float, FloatArray]:
        z = signed @ b
        loss = C * float(np.sum(weights * np.logaddexp(0.0, -z))) + 0.5 * float(b @ b)
        sig = 0.5 * (1.0 - np.tanh(0.5 * z))  # = sigmoid(-z), numerically stable
        grad = -C * (signed.T @ (weights * sig)) + b
        return loss, grad

    bounds = [(0.0, None) if m > 0 else (None, 0.0) if m < 0 else (None, None) for m in monotone]
    result = minimize(
        objective,
        np.zeros(pairs.shape[1]),
        jac=True,
        method="L-BFGS-B",
        bounds=bounds,
        options={"maxiter": 5000},
    )
    return np.asarray(result.x, dtype=float)


@dataclass(frozen=True)
class CandidateSpec:
    """One model family and the small hyper-parameter grid tried on the validation users."""

    key: str
    label: str
    objective: str
    grid: tuple[dict[str, Any], ...]
    supports_monotone: bool = True

    def build(
        self, params: dict[str, Any], seed: int, monotone: tuple[int, ...] | None = None
    ) -> Ranker:
        cst = list(monotone) if monotone is not None and any(monotone) else None
        if self.key == "random_forest":
            return PointwiseRanker(
                self.key,
                RandomForestRegressor(
                    n_estimators=300, random_state=seed, n_jobs=1, monotonic_cst=cst, **params
                ),
            )
        if self.key == "gradient_boosting":  # no monotonic_cst in scikit-learn
            return PointwiseRanker(
                self.key,
                GradientBoostingRegressor(random_state=seed, subsample=0.8, **params),
            )
        if self.key == "hist_gradient_boosting":
            return PointwiseRanker(
                self.key,
                HistGradientBoostingRegressor(
                    random_state=seed,
                    early_stopping=False,
                    l2_regularization=1.0,
                    monotonic_cst=cst,
                    **params,
                ),
            )
        if self.key == "pairwise_logistic":
            return PairwiseLinearRanker(self.key, seed=seed, monotone=monotone, **params)
        raise ValueError(f"Unknown model family {self.key!r}")


CANDIDATES: tuple[CandidateSpec, ...] = (
    CandidateSpec(
        "random_forest",
        "Random Forest (pointwise)",
        "pointwise_regression",
        (
            {"min_samples_leaf": 10, "max_features": 0.4},
            {"min_samples_leaf": 25, "max_features": 0.6},
        ),
    ),
    CandidateSpec(
        "gradient_boosting",
        "Gradient Boosting (pointwise, unconstrained)",
        "pointwise_regression",
        (
            {"n_estimators": 250, "learning_rate": 0.05, "max_depth": 2},
            {"n_estimators": 250, "learning_rate": 0.05, "max_depth": 3},
        ),
        supports_monotone=False,
    ),
    CandidateSpec(
        "hist_gradient_boosting",
        "HistGradientBoosting (pointwise)",
        "pointwise_regression",
        (
            {"max_iter": 250, "learning_rate": 0.05, "max_leaf_nodes": 15},
            {"max_iter": 250, "learning_rate": 0.05, "max_leaf_nodes": 31},
        ),
    ),
    CandidateSpec(
        "pairwise_logistic",
        "Monotone pairwise logistic ranker (RankNet-style, linear)",
        "pairwise_logistic",
        ({"C": 0.1}, {"C": 1.0}),
    ),
)


def _plain(params: dict[str, Any]) -> dict[str, Any]:
    """JSON-friendly estimator parameters (drop nested estimators/objects)."""
    out: dict[str, Any] = {}
    for k, v in params.items():
        if v is None or isinstance(v, bool | int | float | str):
            out[k] = v
    return out
