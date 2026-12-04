"""Phase 7: synthetic interactions, features, leakage controls, training, artifacts, serving.

No database is needed: the demo world and its interaction logs are generated in memory from the
same fixed reference geography as tests/test_demo_generator.py.
"""

from __future__ import annotations

import copy
import json
from dataclasses import replace
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

from mealmind_api.modules.demo import generator as g
from mealmind_api.modules.demo import interactions as gi
from mealmind_api.modules.recommendations import scoring as sc
from mealmind_api.modules.recommendations.ml import dataset as D
from mealmind_api.modules.recommendations.ml import features as F
from mealmind_api.modules.recommendations.ml import serving, training
from mealmind_ml import registry
from mealmind_ml.features.contributions import group_occlusion

from .ml_artifacts import temp_models_dir, write_artifact
from .test_demo_generator import REFERENCE


@pytest.fixture(scope="module")
def world() -> g.DemoWorld:
    return g.generate(REFERENCE)


@pytest.fixture(scope="module")
def inter(world: g.DemoWorld) -> gi.InteractionSet:
    return gi.generate_interactions(world, REFERENCE)


@pytest.fixture(scope="module")
def source(world: g.DemoWorld, inter: gi.InteractionSet) -> D.SyntheticSource:
    return D.SyntheticSource(world, REFERENCE, inter)


# ---- synthetic interactions ----------------------------------------------------------------------


def test_interaction_targets_and_determinism(world: g.DemoWorld, inter: gi.InteractionSet) -> None:
    counts = inter.counts()
    assert counts["sessions"] == 1000
    assert counts["impressions"] == 10_000
    assert len({s.student_ref for s in inter.sessions}) == 250  # every synthetic student
    assert all(len(s.impressions) == gi.SLATE_SIZE for s in inter.sessions)
    assert all(
        sum(i.source == "explore" for i in s.impressions) == gi.EXPLORATION_SLOTS
        for s in inter.sessions
    )
    world_hash = world.content_hash()
    again = gi.generate_interactions(world, REFERENCE)
    assert again.content_hash() == inter.content_hash()
    assert world.content_hash() == world_hash  # the base demo world is untouched
    assert gi.generate_interactions(world, REFERENCE, seed=7).content_hash() != inter.content_hash()


def test_interaction_labels_and_provenance_rules(inter: gi.InteractionSet) -> None:
    pairs = {(f.student_ref, f.place_ref) for f in inter.favorites}
    assert len(pairs) == len(inter.favorites)  # one favourite per student and place
    as_of = max(s.created_at for s in inter.sessions)
    for s in inter.sessions:
        assert (as_of - s.created_at).days <= gi.WINDOW_DAYS
        for imp in s.impressions:
            if set(imp.events) & set(gi.NEGATIVE_EVENTS):
                assert imp.label == 0
            if "save" in imp.events:
                assert imp.label == 3 and "click" in imp.events
            if imp.label > 0:
                assert "click" in imp.events
    summary = gi.summary(inter)
    assert 0.1 < summary["click_through_rate"] < 0.3
    assert summary["ctr_by_position"]["1"] > summary["ctr_by_position"]["5"]
    assert summary["ctr_by_position"]["5"] > summary["ctr_by_position"]["10"]


def test_interactions_follow_student_preferences(
    world: g.DemoWorld, inter: gi.InteractionSet
) -> None:
    places = {p.ref: p for p in world.places}
    prices = gi.place_prices(world)
    clicked_u: list[float] = []
    ignored_u: list[float] = []
    ratio: dict[str, list[float]] = {"budget_first": [], "quality_seeker": []}
    students = {s.ref: s for s in world.students}
    for s in inter.sessions:
        tr = inter.traits[s.student_ref]
        for imp in s.impressions:
            u = gi.expected_utility(
                tr, places[imp.place_ref], s.context, prices.get(imp.place_ref, ())
            )
            (clicked_u if "click" in imp.events else ignored_u).append(u)
            arch = students[s.student_ref].archetype
            if "click" in imp.events and arch in ratio:
                t = gi.typical_price(prices[imp.place_ref], s.context.budget_bdt) or 0
                ratio[arch].append(t)
    assert np.mean(clicked_u) > np.mean(ignored_u) + 0.05
    assert np.mean(ratio["budget_first"]) < np.mean(ratio["quality_seeker"])


def test_revealed_preferences_tilt_away_from_stated(
    inter: gi.InteractionSet, world: g.DemoWorld
) -> None:
    """The documented stated-vs-revealed assumption: price/distance up, hygiene down."""
    stated = {k: np.mean([s.weights[k] for s in world.students]) for k in g.WEIGHT_KEYS}
    true = {k: np.mean([t.true_weights[k] for t in inter.traits.values()]) for k in g.WEIGHT_KEYS}
    assert true["price"] > stated["price"]
    assert true["distance"] > stated["distance"]
    assert true["hygiene"] < stated["hygiene"]


# ---- features ----------------------------------------------------------------------------------


def test_feature_specification_is_complete() -> None:
    assert len(F.FEATURE_NAMES) == len(set(F.FEATURE_NAMES)) == 60
    grouped = {i for idx in F.GROUPS.values() for i in idx}
    prefs = {i for i, f in enumerate(F.FEATURES) if f.group == "preferences"}
    assert grouped | prefs == set(range(len(F.FEATURES)))
    assert not grouped & prefs
    for f in F.FEATURES:
        assert f.definition and f.normalization and f.missing
    assert set(F.GROUPS) == set(F.GROUP_LABELS)


def test_feature_values_are_finite_and_bounded(source: D.SyntheticSource) -> None:
    students = sorted(source.sessions_by_student)[:20]
    pop = D.popularity_from(source, students)
    sessions, _ = D.session_instances(source, students, pop, leave_one_out=True)
    X = np.vstack([s.X for s in sessions])
    assert np.isfinite(X).all()
    for name in F.FEATURE_NAMES:
        col = X[:, F.INDEX[name]]
        if name.startswith(("comp_", "conf_", "w_", "x_", "cat_", "pop_")) or name in (
            "has_origin",
            "share_within_budget",
            "veg_within_budget",
            "h_place_saved",
        ):
            assert col.min() >= 0 and col.max() <= 1, name
    weights = X[:, [F.INDEX[f"w_{k}"] for k in sc.FACTORS]].sum(axis=1)
    assert np.allclose(weights, 1.0, atol=0.01)


def test_cold_start_rows_have_no_history_signal(source: D.SyntheticSource) -> None:
    st = sorted(source.sessions_by_student)[0]
    inst = D.rank_instance(source, st, F.History(), F.Popularity(), "cold")
    assert inst is not None
    for name in F.FEATURE_NAMES:
        col = inst.X[:, F.INDEX[name]]
        if name.startswith(("h_place", "h_rev", "h_too", "h_sessions", "h_category_seen")):
            assert np.all(col == 0), name
        if name in ("h_price_gap", "h_walk_gap", "h_category_lift"):
            assert np.all(col == 0), name
    assert np.allclose(inst.X[:, F.INDEX["h_click_rate"]], 0.2)


# ---- leakage -----------------------------------------------------------------------------------


def test_history_uses_only_earlier_sessions(source: D.SyntheticSource) -> None:
    st = next(s for s, ss in sorted(source.sessions_by_student.items()) if len(ss) >= 3)
    pop = F.Popularity()
    before, _ = D.session_instances(source, [st], pop, leave_one_out=False)
    mutated = copy.deepcopy(source.interactions)
    last = [s for s in mutated.sessions if s.student_ref == st][-1]
    for imp in last.impressions:
        imp.events = ["click", "save"]  # the scored session's own outcomes change
    after_src = D.SyntheticSource(source.world, REFERENCE, mutated)
    after, _ = D.session_instances(after_src, [st], pop, leave_one_out=False)
    for a, b in zip(before, after, strict=True):
        assert np.array_equal(a.X, b.X)  # features never see the session's own labels
    assert not np.array_equal(before[-1].labels, after[-1].labels)


def test_features_never_read_hidden_simulator_attributes(source: D.SyntheticSource) -> None:
    hidden = copy.deepcopy(source.world)
    hidden.places = [
        replace(p, quality=1 - p.quality, hygiene=1 - p.hygiene, popularity=1 - p.popularity)
        for p in hidden.places
    ]  # reviews, menus and logs unchanged
    a_src = D.SyntheticSource(hidden, REFERENCE, source.interactions)
    students = sorted(source.sessions_by_student)[:5]
    pop = D.popularity_from(source, students)
    a, _ = D.session_instances(source, students, pop, leave_one_out=True)
    b, _ = D.session_instances(a_src, students, pop, leave_one_out=True)
    for x, y in zip(a, b, strict=True):
        assert np.array_equal(x.X, y.X)


def test_leave_one_out_popularity_and_reviews(source: D.SyntheticSource) -> None:
    students = sorted(source.sessions_by_student)
    st = students[0]
    pop = D.popularity_from(source, students)
    own_pop = D.popularity_from(source, [st])
    for key, (seen, clicks, positives) in own_pop.totals.items():
        assert pop.counts(key, st) == (
            pop.totals[key][0] - seen,
            pop.totals[key][1] - clicks,
            pop.totals[key][2] - positives,
        )
    reviewer = next(r.student_ref for r in source.world.reviews if r.status == "published")
    mine = {
        r.place_ref
        for r in source.world.reviews
        if r.student_ref == reviewer and r.status == "published"
    }
    full = {f.key: f.overall.count for f in source.place_features("nobody")}
    loso = {f.key: f.overall.count for f in source.place_features(reviewer)}
    for key in full:
        assert full[key] - loso[key] == (1 if key in mine else 0)


def test_warm_start_excludes_places_from_the_history_window(source: D.SyntheticSource) -> None:
    st = next(s for s, ss in sorted(source.sessions_by_student.items()) if len(ss) >= 3)
    _, hist = D.session_instances(source, [st], F.Popularity(), leave_one_out=False)
    warm = D.rank_instance(source, st, hist[st], F.Popularity(), "warm")
    assert warm is not None
    assert not set(warm.keys) & set(hist[st].places)


# ---- training, selection, artifacts ------------------------------------------------------------

SMALL = training.TrainingConfig(
    families=("pairwise_logistic", "hist_gradient_boosting", "gradient_boosting"),
    bootstrap_resamples=200,
    importance_repeats=1,
    cv_folds=2,
)


@pytest.fixture(scope="module")
def trained() -> training.TrainingResult:
    return training.run_training(REFERENCE, SMALL)


def test_training_report_is_complete_and_labelled_synthetic(
    trained: training.TrainingResult,
) -> None:
    m, ev = trained.manifest, trained.evaluation
    assert m["dataset"]["kind"] == "synthetic" and ev["evaluation_kind"] == "synthetic"
    assert "SYNTHETIC" in ev["notice"] and "SYNTHETIC" in trained.report
    assert m["seed"] == SMALL.seed and len(m["config_sha256"]) == 64
    assert [f["name"] for f in m["features"]] == list(F.FEATURE_NAMES)
    assert m["dataset"]["counts"]["impressions"] == 10_000
    students = m["splits"]["students"]
    assert students == {"train": 150, "validation": 50, "test": 50}
    for protocol in ("cold_start", "warm_start", "logged", "logged_hidden_utility"):
        table = ev["test"][protocol]["methods"]
        assert set(training.BASELINES) <= set(table)
        for cell in table["weighted_baseline"].values():
            assert cell["ci95"][0] <= cell["mean"] <= cell["ci95"][1]
    assert ev["cross_validation"]["students"] == 250
    assert set(ev["feature_importance"]["groups"]) == {"preferences", *F.GROUPS}
    assert isinstance(m["promotion_gate"]["passed"], bool)


def test_learned_ranker_beats_naive_baselines(trained: training.TrainingResult) -> None:
    for protocol in ("cold_start", "warm_start"):
        t = trained.evaluation["test"][protocol]["methods"]
        sel = trained.evaluation["selected_family"]
        assert t[sel]["ndcg@10"]["mean"] > t["random"]["ndcg@10"]["mean"] + 0.3
        assert t[sel]["ndcg@10"]["mean"] > t["popularity"]["ndcg@10"]["mean"]
        assert t[sel]["ndcg@10"]["mean"] > t["weighted_cohort"]["ndcg@10"]["mean"]


def test_selected_model_honours_domain_constraints(trained: training.TrainingResult) -> None:
    coef = getattr(trained.model, "coef", None)
    if coef is not None:  # linear: every constrained coefficient has the declared sign
        for sign, c, name in zip(F.MONOTONE, coef, F.FEATURE_NAMES, strict=True):
            assert sign * c >= -1e-9, name
    assert set(trained.manifest["monotone_constraints"]) == {
        f.name for f in F.FEATURES if f.monotone
    }
    assert "gradient_boosting" not in trained.evaluation["selection_eligible"]


def test_better_ratings_never_lower_the_score(trained: training.TrainingResult) -> None:
    X = np.random.default_rng(3).random((40, len(F.FEATURE_NAMES)))
    for name in ("comp_hygiene", "comp_quality", "comp_value", "x_hygiene"):
        up = X.copy()
        up[:, F.INDEX[name]] += 0.2
        assert np.all(trained.model.predict(up) >= trained.model.predict(X) - 1e-9), name
    cheaper = X.copy()
    cheaper[:, F.INDEX["price_ratio"]] -= 0.2
    assert np.all(trained.model.predict(cheaper) >= trained.model.predict(X) - 1e-9)


def test_selection_never_uses_test_students(trained: training.TrainingResult) -> None:
    trials = trained.evaluation["trials"]
    assert all("validation_ndcg@10" in t for t in trials)
    eligible = trained.evaluation["selection_eligible"]
    best = max(
        (t for t in trials if t["family"] in eligible), key=lambda t: t["validation_ndcg@10"]
    )
    assert best["family"] == trained.evaluation["selected_family"]


def test_artifact_round_trip_preserves_predictions(trained: training.TrainingResult) -> None:
    with temp_models_dir() as (_rel, path):
        manifest = registry.save_artifact(
            path,
            trained.version,
            trained.model,
            trained.manifest,
            trained.evaluation,
            trained.report,
        )
        loaded = registry.load_verified(path, trained.version, manifest["artifact_sha256"])
        X = np.random.default_rng(0).random((30, len(F.FEATURE_NAMES)))
        assert np.allclose(loaded.predict(X), trained.model.predict(X))
        assert json.loads((path / trained.version / registry.EVALUATION_FILE).read_text())["notice"]


def test_training_is_reproducible() -> None:
    cfg = replace(SMALL, families=("pairwise_logistic",), cv_folds=0)
    a = training.run_training(REFERENCE, cfg)
    b = training.run_training(REFERENCE, cfg)
    X = np.random.default_rng(1).random((50, len(F.FEATURE_NAMES)))
    assert np.array_equal(a.model.predict(X), b.model.predict(X))
    assert a.manifest["config_sha256"] == b.manifest["config_sha256"]
    assert a.evaluation["test"] == b.evaluation["test"]


# ---- serving -----------------------------------------------------------------------------------


def _stub_settings(rel: str, *, enabled: bool = True, datasets: tuple[str, ...] = ("demo",)) -> Any:
    from mealmind_api.core.config import Settings

    real = Settings(_env_file=None, environment="test", ml_models_dir=rel)
    return SimpleNamespace(
        ml_ranking_enabled=enabled,
        ml_models_path=real.ml_models_path,
        visible_synthetic_datasets=datasets,
    )


def _activation(version: str | None, sha: str | None) -> Any:
    return SimpleNamespace(model_version=version, artifact_sha256=sha)


def test_resolve_model_fallback_reasons(monkeypatch: pytest.MonkeyPatch) -> None:
    with temp_models_dir() as (rel, path):
        manifest = write_artifact(path)
        sha = manifest["artifact_sha256"]
        serving.clear_cache()

        def resolve(activation: Any, **kw: Any) -> str | None:
            monkeypatch.setattr(serving, "current_activation", lambda db, i: activation)
            return serving.resolve_model(None, _stub_settings(rel, **kw), 1).fallback_reason  # type: ignore[arg-type]

        assert resolve(_activation("ranker-test-0001", sha)) is None
        assert resolve(_activation("ranker-test-0001", sha), enabled=False) == (
            "disabled_by_configuration"
        )
        assert resolve(None) == "no_active_model"
        assert resolve(_activation(None, None)) == "deactivated"
        assert resolve(_activation("ranker-test-0001", "f" * 64)) == "integrity_failed"
        assert resolve(_activation("ranker-missing-01", sha)) == "artifact_missing"
        assert resolve(_activation("ranker-test-0001", sha), datasets=()) == (
            "synthetic_model_not_allowed"
        )
        for reason in ("no_active_model", "integrity_failed", "synthetic_model_not_allowed"):
            assert serving.FALLBACK_MESSAGES[reason]


def test_incompatible_feature_schema_is_refused() -> None:
    with temp_models_dir() as (rel, path):
        manifest = write_artifact(path)
        mpath = path / "ranker-test-0001" / registry.MANIFEST_FILE
        data = json.loads(mpath.read_text())
        data["features"] = data["features"][:-1]
        mpath.write_text(json.dumps(data))
        serving.clear_cache()
        with pytest.raises(registry.ArtifactError) as exc:
            serving.load_model(_stub_settings(rel), "ranker-test-0001", manifest["artifact_sha256"])
        assert exc.value.code == "incompatible_features"


def test_serving_rank_orders_and_explains_from_measured_effects(source: D.SyntheticSource) -> None:
    st = sorted(source.sessions_by_student)[3]
    student = source.students[st]
    ctx = source.home_context(student)
    req = source.request(student, ctx)
    cands = F.score_candidates(
        source.place_features(st), source.categories, req, source.priors, source.distances(ctx)
    )
    with temp_models_dir() as (rel, path):
        manifest = write_artifact(path)
        serving.clear_cache()
        model = serving.load_model(
            _stub_settings(rel), "ranker-test-0001", manifest["artifact_sha256"]
        )
        out = serving.rank(
            model, cands, F.user_context(req), F.History(), F.Popularity(), source.priors,
            user_key=None, limit=5,
        )  # fmt: skip
    assert len(out) == 5
    scores = [o.score for o in out]
    assert scores == sorted(scores, reverse=True)
    X = F.feature_matrix(
        cands, F.user_context(req), F.History(), F.Popularity(), priors=source.priors
    )
    all_scores = model.predict(X)
    assert out[0].score == pytest.approx(float(all_scores.max()))
    index = {c.place.key: i for i, c in enumerate(cands)}
    rows = np.asarray([index[o.candidate.place.key] for o in out])
    _, effects = group_occlusion(model.predict, X[rows], dict(F.GROUPS), model.reference)
    for row, item in enumerate(out):
        assert 0 <= item.match <= 1 and 0 <= item.confidence <= 1
        assert item.weighted_rank == index[item.candidate.place.key] + 1
        for factor in item.factors:
            assert factor["key"] in F.GROUP_LABELS
            assert factor["effect"] == pytest.approx(float(effects[factor["key"]][row]), abs=1e-4)
            assert factor["detail"]
            assert (factor["direction"] == "up") == (factor["effect"] > 0)
        assert "your preferences" in serving.summary_text(item, personalized=False)
