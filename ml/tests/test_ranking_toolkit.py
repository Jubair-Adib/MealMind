"""Metrics, propensity estimation, preference pairs, splits and verified artifacts."""

from __future__ import annotations

import json
import math
import shutil
import uuid
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pytest
from scipy.stats import kendalltau

from mealmind_ml import paths, registry
from mealmind_ml.evaluation import metrics as M
from mealmind_ml.evaluation.propensity import fit_power_propensity
from mealmind_ml.features.contributions import group_occlusion, group_permutation_importance
from mealmind_ml.training.rankers import (
    CANDIDATES,
    PairwiseLinearRanker,
    PointwiseRanker,
    preference_pairs,
)
from mealmind_ml.training.splits import assert_disjoint, assign_user_splits

# ---- metrics ---------------------------------------------------------------------------------


def test_ndcg_matches_hand_computation() -> None:
    gains = {"a": 3.0, "b": 2.0, "c": 0.0, "d": 1.0}
    ranked = ["c", "a", "d", "b"]
    dcg = 0 / math.log2(2) + 7 / math.log2(3) + 1 / math.log2(4) + 3 / math.log2(5)
    idcg = 7 / math.log2(2) + 3 / math.log2(3) + 1 / math.log2(4)
    assert M.ndcg_at_k(ranked, gains, 4) == pytest.approx(dcg / idcg)
    assert M.ndcg_at_k(["a", "b", "d", "c"], gains, 4) == pytest.approx(1.0)
    assert M.ndcg_at_k(["x"], {"x": 0.0}, 5) == 0.0  # nothing relevant


def test_ndcg_penalises_missing_relevant_items() -> None:
    gains = {"a": 3.0, "b": 3.0}
    assert M.ndcg_at_k(["a"], gains, 2) < 1.0


def test_linear_gain_variant() -> None:
    gains = {"a": 10.0, "b": 1.0}
    assert M.ndcg_at_k(["b", "a"], gains, 2, gain="linear") == pytest.approx(
        (1 + 10 / math.log2(3)) / (10 + 1 / math.log2(3))
    )


def test_precision_recall_mrr() -> None:
    ranked = ["x", "a", "y", "b", "z"]
    relevant = {"a", "b", "c"}
    assert M.precision_at_k(ranked, relevant, 5) == pytest.approx(2 / 5)
    assert M.recall_at_k(ranked, relevant, 5) == pytest.approx(2 / 3)
    assert M.reciprocal_rank(ranked, relevant) == pytest.approx(1 / 2)
    assert M.reciprocal_rank(["x"], relevant) == 0.0
    assert M.recall_at_k(ranked, set(), 5) == 0.0


def test_kendall_tau_agrees_with_scipy_including_ties() -> None:
    rng = np.random.default_rng(1)
    a = rng.integers(0, 5, 40).astype(float)
    b = a + rng.normal(0, 1.5, 40)
    assert M.kendall_tau(a, b) == pytest.approx(kendalltau(a, b).statistic, abs=1e-9)
    assert M.kendall_tau([1, 2, 3], [3, 2, 1]) == pytest.approx(-1.0)
    assert M.kendall_tau([1, 1, 1], [1, 2, 3]) == 0.0


def test_bootstrap_is_deterministic_and_covers_the_mean() -> None:
    values = list(np.random.default_rng(2).normal(0.5, 0.1, 200))
    low, high = M.bootstrap_ci(values, seed=3)
    assert (low, high) == M.bootstrap_ci(values, seed=3)
    assert low < float(np.mean(values)) < high
    paired = M.paired_bootstrap([v + 0.05 for v in values], values, seed=3)
    assert paired["mean_diff"] == pytest.approx(0.05)
    assert paired["ci_low"] > 0
    assert paired["p_not_better"] == 0.0


# ---- propensity --------------------------------------------------------------------------------


def test_power_propensity_recovers_simulated_position_bias() -> None:
    rng = np.random.default_rng(4)
    positions = rng.integers(1, 11, 60_000)
    clicks = (rng.random(positions.size) < 0.3 * positions ** (-0.6)).astype(np.int64)
    fit = fit_power_propensity(positions, clicks)
    assert fit.eta == pytest.approx(0.6, abs=0.05)
    assert fit.c == pytest.approx(0.3, abs=0.03)
    p = fit(np.array([1, 4, 10]))
    assert p[0] == pytest.approx(1.0)
    assert p[0] > p[1] > p[2] >= fit.floor


# ---- rankers -----------------------------------------------------------------------------------


def test_preference_pairs_never_cross_sessions_and_are_balanced() -> None:
    X = np.arange(12, dtype=float).reshape(6, 2)
    y = np.array([1.0, 0.0, 0.0, 2.0, 2.0, 2.0])  # second session has identical labels
    groups = np.array([0, 0, 0, 1, 1, 1])
    pairs, labels, weights = preference_pairs(X, y, groups, max_pairs_per_group=10, seed=0)
    assert len(pairs) == 4  # session 0: (0>1), (0>2), both orientations; session 1: none
    assert labels.sum() == 2
    assert np.allclose(weights, 1.0)
    for row in pairs:  # every difference is between rows 0..2 (same session)
        assert abs(row[0]) in (2.0, 4.0)
    with pytest.raises(ValueError, match="No preference pairs"):
        preference_pairs(X[3:], y[3:], groups[3:], max_pairs_per_group=10, seed=0)


def _toy_problem(seed: int = 0) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    X = rng.random((600, 4))
    utility = 2 * X[:, 0] - X[:, 1]
    groups = np.repeat(np.arange(60), 10)
    y = np.zeros(600)
    for g in range(60):
        idx = np.flatnonzero(groups == g)
        y[idx[np.argsort(-utility[idx])[:3]]] = [3, 2, 1]
    return X, y, groups


def test_pairwise_ranker_learns_the_preference_direction() -> None:
    X, y, groups = _toy_problem()
    model = PairwiseLinearRanker("pairwise_logistic", seed=0).fit(X, y, groups)
    assert model.coef[0] > 0 > model.coef[1]
    assert abs(model.coef[2]) < model.coef[0] / 3
    again = PairwiseLinearRanker("pairwise_logistic", seed=0).fit(X, y, groups)
    assert np.allclose(model.predict(X), again.predict(X))  # deterministic


@pytest.mark.parametrize("spec", CANDIDATES, ids=lambda s: s.key)
def test_every_candidate_family_fits_and_beats_random(spec: object) -> None:
    from mealmind_ml.training.rankers import CandidateSpec

    assert isinstance(spec, CandidateSpec)
    X, y, groups = _toy_problem(1)
    model = spec.build(spec.grid[0], seed=0).fit(X, y, groups)
    Xt, yt, gt = _toy_problem(2)
    scores = model.predict(Xt)
    ndcgs = []
    for g in range(60):
        idx = np.flatnonzero(gt == g)
        keys = [str(i) for i in idx]
        ranked = [keys[i] for i in np.argsort(-scores[idx])]
        ndcgs.append(M.ndcg_at_k(ranked, dict(zip(keys, yt[idx], strict=True)), 10))
    assert float(np.mean(ndcgs)) > 0.8
    assert isinstance(model, PointwiseRanker | PairwiseLinearRanker)


def test_occlusion_equals_exact_contribution_for_linear_models() -> None:
    X, y, groups = _toy_problem()
    model = PairwiseLinearRanker("pairwise_logistic", seed=0).fit(X, y, groups)
    reference = X.mean(axis=0)
    base, effects = group_occlusion(model.predict, X[:5], {"a": [0], "b": [1, 2]}, reference)
    scaled = (X[:5] - reference) / model.scaler.scale_
    assert np.allclose(effects["a"], model.coef[0] * scaled[:, 0])
    assert np.allclose(effects["b"], scaled[:, 1:3] @ model.coef[1:3])
    assert np.allclose(base, model.predict(X[:5]))


def test_permutation_importance_finds_the_informative_feature() -> None:
    X, y, groups = _toy_problem()
    model = PairwiseLinearRanker("pairwise_logistic", seed=0).fit(X, y, groups)

    def score(Xp: np.ndarray) -> float:
        return float(np.corrcoef(model.predict(Xp), 2 * X[:, 0] - X[:, 1])[0, 1])

    imp = group_permutation_importance(score, X, {"x0": [0], "x3": [3]}, seed=0, repeats=2)
    assert imp["x0"]["mean"] > 0.3 > abs(imp["x3"]["mean"])


# ---- splits ------------------------------------------------------------------------------------


def test_user_splits_are_deterministic_disjoint_and_sized() -> None:
    users = [f"S{i:03d}" for i in range(250)]
    splits = assign_user_splits(users, seed=7)
    assert splits == assign_user_splits(reversed(users), seed=7)
    counts = {k: sum(v == k for v in splits.values()) for k in ("train", "validation", "test")}
    assert counts == {"train": 150, "validation": 50, "test": 50}
    assert splits != assign_user_splits(users, seed=8)
    assert_disjoint(a=["x", "y"], b=["z"])
    with pytest.raises(AssertionError):
        assert_disjoint(a=["x"], b=["x"])


# ---- registry ----------------------------------------------------------------------------------


@pytest.fixture
def models_dir() -> Iterator[Path]:
    path = paths.REPO_ROOT / ".tmp" / "pytest-ml" / uuid.uuid4().hex
    path.mkdir(parents=True)
    yield path
    shutil.rmtree(path, ignore_errors=True)


def _save(models_dir: Path, version: str = "ranker-test-0001") -> dict[str, object]:
    X, y, groups = _toy_problem()
    model = PairwiseLinearRanker("pairwise_logistic", seed=0).fit(X, y, groups)
    return registry.save_artifact(
        models_dir, version, model, {"trained_at": "2026-12-03T00:00:00+00:00"}, {"ok": 1}, "# r\n"
    )


def test_registry_round_trip_and_pinned_hash(models_dir: Path) -> None:
    manifest = _save(models_dir)
    sha = str(manifest["artifact_sha256"])
    model = registry.load_verified(models_dir, "ranker-test-0001", sha)
    X, _, _ = _toy_problem()
    assert isinstance(model, PairwiseLinearRanker)
    assert np.isfinite(model.predict(X)).all()
    assert registry.list_versions(models_dir) == ["ranker-test-0001"]
    assert registry.read_evaluation(models_dir, "ranker-test-0001") == {"ok": 1}
    with pytest.raises(registry.ArtifactError) as exc:
        registry.load_verified(models_dir, "ranker-test-0001", "0" * 64)
    assert exc.value.code == "integrity_failed"
    with pytest.raises(registry.ArtifactError) as exc:
        _save(models_dir)
    assert exc.value.code == "version_exists"


def test_registry_refuses_tampered_artifacts(models_dir: Path) -> None:
    manifest = _save(models_dir)
    path = models_dir / "ranker-test-0001" / registry.MODEL_FILE
    path.write_bytes(path.read_bytes() + b"tamper")
    with pytest.raises(registry.ArtifactError) as exc:
        registry.load_verified(models_dir, "ranker-test-0001", str(manifest["artifact_sha256"]))
    assert exc.value.code == "integrity_failed"


def test_registry_rejects_unsafe_versions_and_symlinks(models_dir: Path, tmp_path: Path) -> None:
    for bad in ("../escape", "UPPER", "a", "x/y", ""):
        with pytest.raises(registry.ArtifactError) as exc:
            registry.read_manifest(models_dir, bad)
        assert exc.value.code == "invalid_version"
    manifest = _save(models_dir)
    (models_dir / "ranker-link-0001").symlink_to(models_dir / "ranker-test-0001")
    with pytest.raises(registry.ArtifactError) as exc:
        registry.load_verified(models_dir, "ranker-link-0001", str(manifest["artifact_sha256"]))
    assert exc.value.code == "unsafe_path"
    assert "ranker-link-0001" not in registry.list_versions(models_dir)


def test_registry_rejects_manifest_without_hash(models_dir: Path) -> None:
    _save(models_dir)
    mpath = models_dir / "ranker-test-0001" / registry.MANIFEST_FILE
    data = json.loads(mpath.read_text())
    data.pop("artifact_sha256")
    mpath.write_text(json.dumps(data))
    with pytest.raises(registry.ArtifactError) as exc:
        registry.read_manifest(models_dir, "ranker-test-0001")
    assert exc.value.code == "manifest_invalid"
    assert registry.list_manifests(models_dir) == []


# ---- monotonic constraints ---------------------------------------------------------------------


def test_monotone_pairwise_ranker_respects_sign_bounds() -> None:
    X, y, groups = _toy_problem()  # utility = 2*x0 - x1
    free = PairwiseLinearRanker("pairwise_logistic", seed=0).fit(X, y, groups)
    assert free.coef[1] < 0
    bounded = PairwiseLinearRanker("pairwise_logistic", seed=0, monotone=(1, 1, 0, 0)).fit(
        X, y, groups
    )
    assert bounded.coef[0] > 0
    assert bounded.coef[1] == pytest.approx(0.0, abs=1e-9)  # the bound is active
    assert bounded.params()["monotone_constraints"] == 2
    with pytest.raises(ValueError, match="one constraint per feature"):
        PairwiseLinearRanker("p", monotone=(1, 0)).fit(X, y, groups)


def test_unconstrained_bounds_match_scikit_learn_objective() -> None:
    from mealmind_ml.training.rankers import _bounded_logistic

    X, y, groups = _toy_problem()
    model = PairwiseLinearRanker("pairwise_logistic", seed=0, C=0.5).fit(X, y, groups)
    pairs, labels, weights = preference_pairs(
        model.scaler.transform(X), y, groups, max_pairs_per_group=60, seed=0
    )
    coef = _bounded_logistic(pairs, labels, weights, 0.5, (0, 0, 0, 0))
    assert np.allclose(coef, model.coef, rtol=0.01, atol=0.01)  # same objective, other solver


def test_tree_families_receive_monotonic_constraints() -> None:
    cst = (1, -1, 0, 0)
    by_key = {c.key: c for c in CANDIDATES}
    rf = by_key["random_forest"].build(by_key["random_forest"].grid[0], 0, cst)
    hgb = by_key["hist_gradient_boosting"].build(by_key["hist_gradient_boosting"].grid[0], 0, cst)
    gbr = by_key["gradient_boosting"].build(by_key["gradient_boosting"].grid[0], 0, cst)
    assert isinstance(rf, PointwiseRanker) and rf.estimator.monotonic_cst == list(cst)
    assert isinstance(hgb, PointwiseRanker) and hgb.estimator.monotonic_cst == list(cst)
    assert not by_key["gradient_boosting"].supports_monotone
    assert isinstance(gbr, PointwiseRanker) and "monotonic_cst" not in gbr.estimator.get_params()
