"""Synthetic offline evaluation: determinism, metric sanity and leave-one-out protocol."""

from __future__ import annotations

import pytest

from mealmind_api.modules.demo import generator as g
from mealmind_api.modules.recommendations import evaluation as ev

from .test_demo_generator import REFERENCE

SMALL = g.Targets(students=40, reviews=320, preference_profiles=40)


@pytest.fixture(scope="module")
def report() -> dict[str, object]:
    return ev.evaluate(g.generate(REFERENCE, targets=SMALL), REFERENCE)


def test_ndcg_basics() -> None:
    gains = {"a": 3.0, "b": 2.0, "c": 0.0}
    assert ev.ndcg(["a", "b", "c"], gains, 3) == pytest.approx(1)
    assert ev.ndcg(["c", "b", "a"], gains, 3) < 0.8
    assert ev.ndcg(["x"], {}, 3) == 0


def test_evaluation_is_deterministic(report: dict[str, object]) -> None:
    again = ev.evaluate(g.generate(REFERENCE, targets=SMALL), REFERENCE)
    assert again == report


def test_metrics_are_valid_and_engine_beats_random(report: dict[str, object]) -> None:
    metrics = report["metrics"]
    assert isinstance(metrics, dict) and set(metrics) == set(ev.METHODS)
    for cell in metrics.values():
        for value in cell.values():
            assert 0 <= value["mean"] <= 1
            assert value["ci95"][0] <= value["mean"] <= value["ci95"][1] + 1e-9
    assert metrics["weighted_cohort"]["ndcg@10"]["mean"] > metrics["random"]["ndcg@10"]["mean"]
    assert "NOT real" in str(report["dataset"])
    assert "SYNTHETIC" in ev.markdown(report)
