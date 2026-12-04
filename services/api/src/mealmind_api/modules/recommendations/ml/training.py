"""Train, compare, select and document learned rankers (SYNTHETIC data; deterministic).

Pipeline (docs/ML_EVALUATION.md):

1. Generate the demo world and its logged interactions from fixed seeds.
2. Split STUDENTS 60/20/20 into train / validation / test (seeded hash; no student in two
   splits). Popularity features come from training students only.
3. Fit every candidate model family over a small grid on training students' logged sessions.
4. Select by validation logged-session NDCG@10 -- an observable criterion that would also work
   with real data. The promotion gate requires the selected model to beat the Phase 6
   weighted baseline on that same validation metric.
5. Report once on the test students: logged-session re-ranking AND full-candidate ranking
   against the simulator's hidden utility (cold start and warm start), bootstrap 95 % CIs,
   paired differences vs. the baseline, per-student and per-category analyses, feature-group
   permutation importance.

Nothing here is evidence of real-world accuracy: the ground truth comes from the same
generator family as the training data (docs/ML_EVALUATION.md §6).
"""

from __future__ import annotations

import hashlib
import json
import platform
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any

import joblib
import numpy as np
import sklearn
from numpy.typing import NDArray

from mealmind_api.modules.demo import generator as g
from mealmind_api.modules.demo import interactions as gi
from mealmind_api.modules.recommendations.ml import dataset as D
from mealmind_api.modules.recommendations.ml import features as F
from mealmind_ml.evaluation import metrics as M
from mealmind_ml.evaluation.propensity import PowerPropensity, fit_power_propensity
from mealmind_ml.features.contributions import group_permutation_importance
from mealmind_ml.training.rankers import CANDIDATES, CandidateSpec, Ranker
from mealmind_ml.training.splits import assert_disjoint, assign_user_splits

TRAINING_CODE_VERSION = "ml-training-1.0.0"
BASELINES = ("weighted_baseline", "weighted_cohort", "popularity", "random")
BASELINE_LABELS = {
    "weighted_baseline": "Phase 6 weighted engine (student's own weights)",
    "weighted_cohort": "Phase 6 weighted engine (cohort default weights)",
    "popularity": "Most clicked by other students",
    "random": "Random order",
}
A_METRICS = ("ndcg@5", "ndcg@10", "precision@5", "recall@10", "mrr", "ranking_agreement")
B_METRICS = ("ndcg@5", "ndcg@10", "precision@5", "mrr", "ips_ndcg@5", "ips_ndcg@10")
GUARDRAIL_METRIC = "ips_ndcg@10"
PROTOCOLS = (
    "logged",
    "logged_first_session",
    "logged_with_history",
    "logged_hidden_utility",
    "cold_start",
    "warm_start",
)
U_METRICS = ("ndcg@5", "ndcg@10", "ranking_agreement")
CV_PROTOCOLS = ("cold_start", "warm_start", "logged", "logged_hidden_utility")
SYNTHETIC_NOTICE = (
    "SYNTHETIC-DATA EXPERIMENT. Students, places, interactions and the ground truth are "
    "generated; these numbers check that the pipeline learns structure the simulator contains. "
    "They are not evidence of real-world recommendation accuracy."
)


@dataclass(frozen=True)
class TrainingConfig:
    seed: int = 404
    split_seed: int = 20261203
    world_seed: int = g.DEFAULT_SEED
    sessions: int = gi.SESSIONS
    fractions: tuple[float, float, float] = (0.6, 0.2, 0.2)
    families: tuple[str, ...] = tuple(c.key for c in CANDIDATES)
    bootstrap_resamples: int = 1000
    importance_repeats: int = 3
    cv_folds: int = 5  # user-grouped cross-validation of the selected model (0 = skip)
    monotone: bool = True  # domain monotonic constraints (docs/ML_ARCHITECTURE.md §4)
    ips_training: bool = False  # ablation: IPS-weighted training (rejected, ML_EVALUATION §5)
    ips_clip: float = 10.0

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), "fractions": list(self.fractions), "families": list(self.families)}


@dataclass
class TrainingResult:
    version: str
    model: Ranker
    manifest: dict[str, Any]
    evaluation: dict[str, Any]
    report: str
    promoted: bool
    timings: dict[str, float] = field(default_factory=dict)


# ---- Ordering and per-instance metrics -----------------------------------------------------------


def order(
    keys: Sequence[str], scores: NDArray[np.float64], tiebreak: NDArray[np.float64]
) -> list[str]:
    """Descending score; ties by the weighted baseline score, then the original order."""
    idx = np.lexsort((np.arange(len(keys)), -np.round(tiebreak, 9), -np.round(scores, 9)))
    return [keys[i] for i in idx]


def metrics_a(inst: D.RankInstance, scores: NDArray[np.float64]) -> dict[str, float]:
    ranked = order(inst.keys, scores, inst.baseline)
    return {
        "ndcg@5": M.ndcg_at_k(ranked, inst.gains, 5),
        "ndcg@10": M.ndcg_at_k(ranked, inst.gains, 10),
        "precision@5": M.precision_at_k(ranked, inst.relevant, 5),
        "recall@10": M.recall_at_k(ranked, inst.relevant, 10),
        "mrr": M.reciprocal_rank(ranked, inst.relevant),
        "ranking_agreement": M.kendall_tau(scores, inst.utility),
    }


_PROPENSITY: list[PowerPropensity] = []  # set per training run (training students only)


def metrics_b(inst: D.SessionInstance, scores: NDArray[np.float64]) -> dict[str, float] | None:
    """Logged-session metrics. ``ips_*`` divide each label by the examination propensity of the
    position it was SHOWN at (estimated from exploration slots), which removes the advantage a
    method gets from agreeing with the logging policy's order."""
    if not np.any(inst.labels > 0):
        return None  # no observed preference in this session: nothing to rank
    ranked = order(inst.keys, scores, inst.baseline)
    gains = dict(zip(inst.keys, inst.labels.tolist(), strict=True))
    relevant = {k for k, lab in gains.items() if lab >= 1}
    prop = _PROPENSITY[-1](inst.positions) if _PROPENSITY else np.ones(len(inst.keys))
    ips = dict(zip(inst.keys, (inst.labels / prop).tolist(), strict=True))
    return {
        "ndcg@5": M.ndcg_at_k(ranked, gains, 5),
        "ndcg@10": M.ndcg_at_k(ranked, gains, 10),
        "precision@5": M.precision_at_k(ranked, relevant, 5),
        "mrr": M.reciprocal_rank(ranked, relevant),
        "ips_ndcg@5": M.ndcg_at_k(ranked, ips, 5, gain="linear"),
        "ips_ndcg@10": M.ndcg_at_k(ranked, ips, 10, gain="linear"),
    }


def metrics_u(inst: D.SessionInstance, scores: NDArray[np.float64]) -> dict[str, float] | None:
    """Diagnostic: the same logged slate, judged by hidden utility instead of clicks."""
    if inst.utility is None:
        return None
    ranks = np.argsort(np.argsort(-inst.utility, kind="stable"), kind="stable")
    n = len(inst.keys)
    gains = {k: float(3 - min(3, 4 * int(r) // n)) for k, r in zip(inst.keys, ranks, strict=True)}
    ranked = order(inst.keys, scores, inst.baseline)
    return {
        "ndcg@5": M.ndcg_at_k(ranked, gains, 5),
        "ndcg@10": M.ndcg_at_k(ranked, gains, 10),
        "ranking_agreement": M.kendall_tau(scores, inst.utility),
    }


Scorer = Callable[[Any], NDArray[np.float64]]


def _monotone(config: TrainingConfig) -> tuple[int, ...] | None:
    return F.MONOTONE if config.monotone else None


def _baseline_method(name: str, seed: int) -> Callable[[Sequence[Any]], list[NDArray[np.float64]]]:
    def run(instances: Sequence[Any]) -> list[NDArray[np.float64]]:
        return baseline_scores(name, instances, seed)

    return run


def _model_method(model: Ranker) -> Callable[[Sequence[Any]], list[NDArray[np.float64]]]:
    def run(instances: Sequence[Any]) -> list[NDArray[np.float64]]:
        return _batch_predict(model, instances)

    return run


def _batch_predict(model: Ranker, instances: Sequence[Any]) -> list[NDArray[np.float64]]:
    if not instances:
        return []
    X = np.vstack([i.X for i in instances])
    pred = model.predict(X)
    out, start = [], 0
    for inst in instances:
        out.append(pred[start : start + len(inst.keys)])
        start += len(inst.keys)
    return out


def baseline_scores(name: str, instances: Sequence[Any], seed: int) -> list[NDArray[np.float64]]:
    rng = np.random.default_rng(seed)
    out = []
    for inst in instances:
        if name == "weighted_baseline":
            out.append(inst.baseline)
        elif name == "weighted_cohort":
            out.append(inst.cohort)
        elif name == "popularity":
            out.append(
                inst.popularity
                if hasattr(inst, "popularity")
                else inst.X[:, F.INDEX["pop_click_rate"]]
            )
        elif name == "random":
            out.append(rng.random(len(inst.keys)))
        else:
            raise ValueError(name)
    return out


def per_instance(
    instances: Sequence[Any], scores: Sequence[NDArray[np.float64]], kind: str
) -> list[dict[str, float] | None]:
    fn: Callable[[Any, NDArray[np.float64]], dict[str, float] | None] = (
        metrics_a if kind == "A" else metrics_u if kind == "U" else metrics_b
    )
    return [fn(i, s) for i, s in zip(instances, scores, strict=True)]


def mean_metric(rows: Sequence[dict[str, float] | None], metric: str) -> float:
    vals = [r[metric] for r in rows if r is not None]
    return float(np.mean(vals)) if vals else 0.0


# ---- Main pipeline ------------------------------------------------------------------------------


def dataset_provenance(world: g.DemoWorld, inter: gi.InteractionSet) -> dict[str, Any]:
    return {
        "kind": "synthetic",
        "synthetic_dataset": "demo",
        "description": "Deterministic MealMind demo world + simulated recommendation logs "
        "(fictional students and places; NOT real interactions).",
        "world_generator_version": world.version,
        "world_seed": world.seed,
        "world_sha256": world.content_hash(),
        "interactions_version": inter.version,
        "interactions_seed": inter.seed,
        "interactions_sha256": inter.content_hash(),
        "logging_policy": inter.logging_policy,
        "counts": {
            **world.counts(),
            **inter.counts(),
            "interactions": inter.counts()["impressions"],
        },
    }


def run_training(
    reference: g.Reference,
    config: TrainingConfig | None = None,
    *,
    now: datetime | None = None,
) -> TrainingResult:
    import time

    config = config or TrainingConfig()
    t0 = time.perf_counter()
    timings: dict[str, float] = {}
    world = g.generate(reference, seed=config.world_seed)
    inter = gi.generate_interactions(world, reference, sessions=config.sessions)
    source = D.SyntheticSource(world, reference, inter)
    timings["generate"] = time.perf_counter() - t0

    students = sorted(source.sessions_by_student)
    splits = assign_user_splits(students, seed=config.split_seed, fractions=config.fractions)
    train = [s for s in students if splits[s] == "train"]
    val = [s for s in students if splits[s] == "validation"]
    test = [s for s in students if splits[s] == "test"]
    assert_disjoint(train=train, validation=val, test=test)

    # Stage 1 data: fit on train students; select on validation students.
    pop_train = D.popularity_from(source, train)
    train_sessions, _ = D.session_instances(source, train, pop_train, leave_one_out=True)
    val_sessions, _ = D.session_instances(source, val, pop_train, leave_one_out=False)
    val_rank = D.rank_instances(source, val, pop_train)
    X, y, groups, positions = D.stack(train_sessions)
    explore = np.concatenate([s.explore for s in train_sessions])
    propensity = fit_power_propensity(positions[explore], (y[explore] > 0).astype(np.int64))
    _PROPENSITY.clear()
    _PROPENSITY.append(propensity)

    def ips_weights(
        labels: NDArray[np.float64], pos: NDArray[np.int64]
    ) -> NDArray[np.float64] | None:
        if not config.ips_training:
            return None
        return np.where(labels > 0, np.minimum(1 / propensity(pos), config.ips_clip), 1.0)

    timings["features"] = time.perf_counter() - t0 - timings["generate"]

    # ---- fit every family x grid on train; score on validation --------------------------------
    t1 = time.perf_counter()
    val_rank_all = val_rank["cold"] + val_rank["warm"]
    base_val_rank = per_instance(
        val_rank_all, baseline_scores("weighted_baseline", val_rank_all, 0), "A"
    )
    base_val_logged = per_instance(
        val_sessions, baseline_scores("weighted_baseline", val_sessions, 0), "B"
    )
    base_val = mean_metric(base_val_rank, "ndcg@10")
    trials: list[dict[str, Any]] = []
    best_by_family: dict[str, tuple[float, CandidateSpec, dict[str, Any], dict[str, Any]]] = {}
    for spec in CANDIDATES:
        if spec.key not in config.families:
            continue
        for params in spec.grid:
            model = spec.build(params, config.seed, _monotone(config))
            model.fit(X, y, groups, ips_weights(y, positions))
            rank_rows = per_instance(val_rank_all, _batch_predict(model, val_rank_all), "A")
            logged_rows = per_instance(val_sessions, _batch_predict(model, val_sessions), "B")
            score = mean_metric(rank_rows, "ndcg@10")
            pairs = [
                (a, b)
                for a, b in zip(logged_rows, base_val_logged, strict=True)
                if a is not None and b is not None
            ]
            guard = M.paired_bootstrap(
                [a[GUARDRAIL_METRIC] for a, _ in pairs],
                [b[GUARDRAIL_METRIC] for _, b in pairs],
                seed=config.seed,
                n_resamples=config.bootstrap_resamples,
            )
            trial = {
                "family": spec.key,
                "params": params,
                "validation_ndcg@10": round(score, 4),
                f"validation_{GUARDRAIL_METRIC}_diff": round(guard["mean_diff"], 4),
                f"validation_{GUARDRAIL_METRIC}_diff_ci95": [
                    round(guard["ci_low"], 4),
                    round(guard["ci_high"], 4),
                ],
            }
            trials.append(trial)
            if spec.key not in best_by_family or score > best_by_family[spec.key][0] + 1e-12:
                best_by_family[spec.key] = (score, spec, params, trial)
    timings["fit"] = time.perf_counter() - t1
    # Pre-declared rule: only families that honour the domain constraints may be selected and
    # served (explanations must never say a better rating lowered a place's score). Families
    # without constraint support are reported for comparison only.
    eligible = [
        k
        for k, (_s, spec, _p, _t) in best_by_family.items()
        if spec.supports_monotone or not config.monotone
    ]
    selected_key = max(eligible, key=lambda k: (best_by_family[k][0], k))
    sel_score, sel_spec, sel_params, sel_trial = best_by_family[selected_key]
    beats_baseline = sel_score > base_val
    non_inferior = sel_trial[f"validation_{GUARDRAIL_METRIC}_diff_ci95"][1] >= 0
    # Pre-declared gate: held-out full-candidate NDCG@10. Logged-click metrics are reported but do
    # not gate, because they are biased toward the incumbent logging policy (see the
    # logged_hidden_utility diagnostic and docs/ML_EVALUATION.md §5).
    promoted = beats_baseline

    # Stage 2: refit each family's chosen parameters on train + validation students; evaluate
    # once on the test students (never used for fitting, selection or popularity).
    t1b = time.perf_counter()
    fit_students = train + val
    pop_final = D.popularity_from(source, fit_students)
    fit_sessions, _ = D.session_instances(source, fit_students, pop_final, leave_one_out=True)
    test_sessions, _ = D.session_instances(source, test, pop_final, leave_one_out=False)
    test_rank = D.rank_instances(source, test, pop_final)
    Xf, yf, gf, pf = D.stack(fit_sessions)
    final_models: dict[str, Ranker] = {}
    for key, (_s, spec, params, _t) in best_by_family.items():
        final_models[key] = spec.build(params, config.seed, _monotone(config)).fit(
            Xf, yf, gf, ips_weights(yf, pf)
        )
    selected = final_models[selected_key]
    timings["refit"] = time.perf_counter() - t1b

    # ---- evaluate all methods on test --------------------------------------------------------
    methods: dict[str, Callable[[Sequence[Any]], list[NDArray[np.float64]]]] = {}
    for b in BASELINES:
        methods[b] = _baseline_method(b, config.seed)
    for key, model in final_models.items():
        methods[key] = _model_method(model)

    def evaluate_split(
        sessions: list[D.SessionInstance], rank: dict[str, list[D.RankInstance]], seed: int
    ) -> dict[str, Any]:
        out: dict[str, Any] = {}
        per: dict[str, dict[str, list[dict[str, float] | None]]] = {}
        first = [s for s in sessions if not s.has_history]
        later = [s for s in sessions if s.has_history]
        for name, fn in methods.items():
            per[name] = {
                "logged": per_instance(sessions, fn(sessions), "B"),
                "logged_first_session": per_instance(first, fn(first), "B"),
                "logged_with_history": per_instance(later, fn(later), "B"),
                "logged_hidden_utility": per_instance(sessions, fn(sessions), "U"),
                "cold_start": per_instance(rank["cold"], fn(rank["cold"]), "A"),
                "warm_start": per_instance(rank["warm"], fn(rank["warm"]), "A"),
            }
        for protocol in PROTOCOLS:
            metric_names = (
                U_METRICS
                if protocol == "logged_hidden_utility"
                else B_METRICS
                if protocol.startswith("logged")
                else A_METRICS
            )
            table: dict[str, Any] = {}
            for name in methods:
                rows = [r for r in per[name][protocol] if r is not None]
                table[name] = {
                    m: M.summarize([r[m] for r in rows], seed=seed) for m in metric_names
                }
            base_rows = per["weighted_baseline"][protocol]
            diffs: dict[str, Any] = {}
            for name in final_models:
                pairs = [
                    (a, b)
                    for a, b in zip(per[name][protocol], base_rows, strict=True)
                    if a is not None and b is not None
                ]
                diffs[name] = {
                    m: {
                        k: round(v, 4)
                        for k, v in M.paired_bootstrap(
                            [a[m] for a, _ in pairs],
                            [b[m] for _, b in pairs],
                            seed=seed,
                            n_resamples=config.bootstrap_resamples,
                        ).items()
                    }
                    for m in metric_names
                }
            out[protocol] = {"methods": table, "paired_vs_weighted_baseline": diffs}
        return out

    t2 = time.perf_counter()
    test_eval = evaluate_split(test_sessions, test_rank, config.seed + 2)
    timings["evaluate"] = time.perf_counter() - t2

    # ---- user-grouped K-fold cross-validation of the selected configuration -------------------
    t_cv = time.perf_counter()
    cross_validation = (
        _cross_validate(source, students, sel_spec, sel_params, config)
        if config.cv_folds >= 2
        else {}
    )
    timings["cross_validation"] = time.perf_counter() - t_cv

    # ---- per-student and per-category analysis (test, selected model) ------------------------
    analysis = {
        "cold_start": _per_user_category(test_rank["cold"], methods, selected_key, config.seed),
        "warm_start": _per_user_category(test_rank["warm"], methods, selected_key, config.seed),
    }

    # ---- feature-group permutation importance (test full-candidate instances) ----------------
    t3 = time.perf_counter()
    imp_inst = test_rank["cold"] + test_rank["warm"]
    Xi = np.vstack([i.X for i in imp_inst])
    sizes = [len(i.keys) for i in imp_inst]

    def score_fn(Xp: NDArray[np.float64]) -> float:
        pred = selected.predict(Xp)
        rows, start = [], 0
        for inst, n in zip(imp_inst, sizes, strict=True):
            rows.append(metrics_a(inst, pred[start : start + n]))
            start += n
        return mean_metric(rows, "ndcg@10")

    groups_all = {
        "preferences": tuple(i for i, f in enumerate(F.FEATURES) if f.group == "preferences"),
        **F.GROUPS,
    }
    importance = group_permutation_importance(
        score_fn, Xi, groups_all, seed=config.seed, repeats=config.importance_repeats
    )
    timings["importance"] = time.perf_counter() - t3

    # ---- serving metadata ------------------------------------------------------------------------
    cal_pred = (
        np.concatenate(_batch_predict(selected, val_rank_all)) if val_rank_all else np.zeros(1)
    )
    quantiles = np.quantile(cal_pred, np.linspace(0, 1, 101)).round(6).tolist()
    reference_vec = Xf.mean(axis=0).round(6).tolist()
    p01 = np.quantile(Xf, 0.01, axis=0).round(6).tolist()
    p99 = np.quantile(Xf, 0.99, axis=0).round(6).tolist()
    linear = None
    if hasattr(selected, "coef"):
        coef = selected.coef
        linear = {n: round(float(c), 5) for n, c in zip(F.FEATURE_NAMES, coef, strict=True)}

    now = now or datetime.now(UTC)
    short = {
        "random_forest": "rf",
        "gradient_boosting": "gbr",
        "hist_gradient_boosting": "hgb",
        "pairwise_logistic": "pairlr",
    }.get(selected_key, "m")
    version = f"ranker-{now:%Y%m%d-%H%M%S}-{short}"
    provenance = dataset_provenance(world, inter)
    config_dict = config.to_dict()
    config_hash = hashlib.sha256(
        json.dumps(
            {
                "config": config_dict,
                "code": TRAINING_CODE_VERSION,
                "features": F.FEATURE_VERSION,
                "world": provenance["world_sha256"],
                "interactions": provenance["interactions_sha256"],
            },
            sort_keys=True,
        ).encode()
    ).hexdigest()

    def headline(protocol: str, metric: str) -> dict[str, Any]:
        t = test_eval[protocol]["methods"]
        return {
            "ml": t[selected_key][metric],
            "weighted_baseline": t["weighted_baseline"][metric],
            "difference": test_eval[protocol]["paired_vs_weighted_baseline"][selected_key][metric],
        }

    summary = {
        "selection_metric": "validation full-candidate NDCG@10 (cold + warm start, hidden-utility "
        "relevance; synthetic only)",
        "logged_check": f"validation logged-session {GUARDRAIL_METRIC} (reported, not gating)",
        "validation": {
            "ml_ndcg@10": round(sel_score, 4),
            "weighted_baseline_ndcg@10": round(base_val, 4),
            f"{GUARDRAIL_METRIC}_diff": sel_trial[f"validation_{GUARDRAIL_METRIC}_diff"],
            f"{GUARDRAIL_METRIC}_diff_ci95": sel_trial[f"validation_{GUARDRAIL_METRIC}_diff_ci95"],
        },
        "position_propensity": propensity.to_dict(),
        "test": {
            p: {
                m: headline(p, m)
                for m in (("ips_ndcg@10", "ndcg@10") if p == "logged" else ("ndcg@10", "ndcg@5"))
            }
            for p in ("logged", "cold_start", "warm_start")
        },
        "promoted": promoted,
        "cross_validation": {
            p: {
                m: cross_validation["protocols"][p]["headline"][m]
                for m in cross_validation["protocols"][p]["headline"]
            }
            for p in cross_validation.get("protocols", {})
        },
    }
    split_info = {
        "method": "students hashed with split_seed; every interaction of a student in one split",
        "students": {"train": len(train), "validation": len(val), "test": len(test)},
        "selection_stage_training_rows": len(y),
        "final_training_rows": len(yf),
        "final_training_students": len(fit_students),
        "training_sessions": len(train_sessions),
        "validation_sessions": len(val_sessions),
        "test_sessions": len(test_sessions),
        "cold_start_instances": {
            "validation": len(val_rank["cold"]),
            "test": len(test_rank["cold"]),
        },
        "warm_start_instances": {
            "validation": len(val_rank["warm"]),
            "test": len(test_rank["warm"]),
        },
        "label_distribution_final_training": {str(k): int(np.sum(yf == k)) for k in range(4)},
        "refit": "selected parameters refitted on train + validation students before testing",
    }
    evaluation = {
        "notice": SYNTHETIC_NOTICE,
        "evaluation_kind": "synthetic",
        "version": version,
        "selected_family": selected_key,
        "baselines": BASELINE_LABELS,
        "families": {c.key: c.label for c in CANDIDATES if c.key in config.families},
        "selection_eligible": eligible,
        "trials": trials,
        "summary": summary,
        "splits": split_info,
        "test": test_eval,
        "analysis_test": analysis,
        "cross_validation": cross_validation,
        "feature_importance": {
            "method": "Drop in test full-candidate NDCG@10 (cold + warm start) when a feature "
            f"group is permuted across rows ({config.importance_repeats} seeded repeats).",
            "groups": {
                k: {kk: round(vv, 5) for kk, vv in v.items()} for k, v in importance.items()
            },
            "group_labels": {"preferences": "Your stated preferences", **F.GROUP_LABELS},
            "linear_coefficients": linear,
        },
        "protocols": {
            "logged": "Re-rank each held-out logged session (10 shown places) by the method; "
            "graded observed labels. Plain NDCG is biased toward the logging policy (the "
            "weighted engine); ips_ndcg divides labels by the estimated examination propensity "
            "of the position they were shown at.",
            "logged_first_session": "Logged sessions with no earlier history (cold start).",
            "logged_with_history": "Logged sessions after at least one earlier session.",
            "logged_hidden_utility": "Diagnostic: the same held-out logged slates judged by the "
            "hidden utility instead of clicks (synthetic only). Shows how much of the click-"
            "based gap is logging-policy bias rather than worse ranking.",
            "cold_start": "Unseen students with no history; all eligible places for their home "
            "area and budget; relevance = top 10% of hidden utility (synthetic only).",
            "warm_start": "Unseen students; history = their own logged sessions (never trained "
            "on); every place shown to them before is excluded; hidden-utility relevance.",
        },
    }
    manifest = {
        "kind": "mealmind-ranker",
        "trained_at": now.isoformat(),
        "model_family": selected_key,
        "model_label": sel_spec.label,
        "objective": sel_spec.objective,
        "params": selected.params(),
        "selected_params": sel_params,
        "feature_version": F.FEATURE_VERSION,
        "features": [asdict(f) for f in F.FEATURES],
        "monotone_constraints": {
            f.name: f.monotone for f in F.FEATURES if config.monotone and f.monotone
        },
        "groups": {k: list(v) for k, v in F.GROUPS.items()},
        "group_labels": F.GROUP_LABELS,
        "dataset": provenance,
        "training_config": config_dict,
        "config_sha256": config_hash,
        "training_code_version": TRAINING_CODE_VERSION,
        "seed": config.seed,
        "splits": split_info,
        "metrics_summary": summary,
        "promotion_gate": {
            "rule": "validation full-candidate NDCG@10 (held-out students) of the selected model > "
            "weighted baseline. Logged-click non-inferiority is reported, not gating.",
            "beats_baseline": beats_baseline,
            "non_inferior_on_logged": non_inferior,
            "passed": promoted,
        },
        "serving": {
            "reference": reference_vec,
            "feature_p01": p01,
            "feature_p99": p99,
            "score_quantiles": quantiles,
            "modes": ["best_overall"],
        },
        "runtime": {
            "python": platform.python_version(),
            "scikit_learn": sklearn.__version__,
            "numpy": np.__version__,
            "joblib": joblib.__version__,
        },
        "evaluation_kind": "synthetic",
        "notice": SYNTHETIC_NOTICE,
    }
    timings["total"] = time.perf_counter() - t0
    return TrainingResult(
        version,
        selected,
        manifest,
        evaluation,
        report_markdown(manifest, evaluation),
        promoted,
        timings,
    )


def _cross_validate(
    source: D.SyntheticSource,
    students: list[str],
    spec: CandidateSpec,
    params: dict[str, Any],
    config: TrainingConfig,
) -> dict[str, Any]:
    """Every student is evaluated exactly once as an unseen student: folds are disjoint
    student groups; for each fold the selected configuration is refitted on the other folds
    (popularity from those folds only) and compared with the baselines on the held-out fold."""
    order_keys = sorted(
        students, key=lambda k: hashlib.sha256(f"cv:{config.split_seed}:{k}".encode()).hexdigest()
    )
    folds = [order_keys[i :: config.cv_folds] for i in range(config.cv_folds)]
    names = ("weighted_baseline", "weighted_cohort", "popularity", "random", "ml")
    rows: dict[str, dict[str, list[dict[str, float] | None]]] = {
        n: {p: [] for p in CV_PROTOCOLS} for n in names
    }
    for k, held_out in enumerate(folds):
        fit_students = [st for i, f in enumerate(folds) if i != k for st in f]
        assert_disjoint(fit=fit_students, held_out=held_out)
        pop = D.popularity_from(source, fit_students)
        fit_sessions, _ = D.session_instances(source, fit_students, pop, leave_one_out=True)
        X, y, groups, _pos = D.stack(fit_sessions)
        model = spec.build(params, config.seed, _monotone(config)).fit(X, y, groups)
        test_sessions, _ = D.session_instances(source, held_out, pop, leave_one_out=False)
        rank = D.rank_instances(source, held_out, pop)
        methods = {b: _baseline_method(b, config.seed + k) for b in names if b != "ml"}
        methods["ml"] = _model_method(model)
        for n, fn in methods.items():
            rows[n]["cold_start"] += per_instance(rank["cold"], fn(rank["cold"]), "A")
            rows[n]["warm_start"] += per_instance(rank["warm"], fn(rank["warm"]), "A")
            rows[n]["logged"] += per_instance(test_sessions, fn(test_sessions), "B")
            rows[n]["logged_hidden_utility"] += per_instance(test_sessions, fn(test_sessions), "U")
    out: dict[str, Any] = {
        "folds": config.cv_folds,
        "students": len(students),
        "method": "user-grouped K-fold: disjoint student folds; selected configuration refitted "
        "per fold on the other folds; every student evaluated once as unseen",
        "protocols": {},
    }
    seed = config.seed + 3
    for protocol in CV_PROTOCOLS:
        metric_names = (
            U_METRICS
            if protocol == "logged_hidden_utility"
            else B_METRICS
            if protocol == "logged"
            else A_METRICS
        )
        table = {
            n: {
                m: M.summarize([r[m] for r in rows[n][protocol] if r is not None], seed=seed)
                for m in metric_names
            }
            for n in names
        }
        pairs = [
            (a, b)
            for a, b in zip(rows["ml"][protocol], rows["weighted_baseline"][protocol], strict=True)
            if a is not None and b is not None
        ]
        diffs = {
            m: {
                kk: round(v, 4)
                for kk, v in M.paired_bootstrap(
                    [a[m] for a, _ in pairs],
                    [b[m] for _, b in pairs],
                    seed=seed,
                    n_resamples=config.bootstrap_resamples,
                ).items()
            }
            for m in metric_names
        }
        head_metrics = ("ips_ndcg@10", "ndcg@10") if protocol == "logged" else ("ndcg@10",)
        out["protocols"][protocol] = {
            "methods": table,
            "paired_ml_vs_weighted_baseline": diffs,
            "headline": {
                m: {
                    "ml": table["ml"][m],
                    "weighted_baseline": table["weighted_baseline"][m],
                    "difference": diffs[m],
                }
                for m in head_metrics
            },
        }
    return out


def _per_user_category(
    instances: list[D.RankInstance],
    methods: dict[str, Callable[[Sequence[Any]], list[NDArray[np.float64]]]],
    selected: str,
    seed: int,
) -> dict[str, Any]:
    if not instances:
        return {}
    ml = methods[selected](instances)
    base = methods["weighted_baseline"](instances)
    rows: list[tuple[D.RankInstance, float, float, NDArray[np.float64], NDArray[np.float64]]] = []
    for inst, s_ml, s_base in zip(instances, ml, base, strict=True):
        rows.append(
            (
                inst,
                metrics_a(inst, s_ml)["ndcg@10"],
                metrics_a(inst, s_base)["ndcg@10"],
                s_ml,
                s_base,
            )
        )
    diffs = [m - b for _, m, b, _, _ in rows]
    by_arch: dict[str, list[float]] = {}
    for inst, m, b, _, _ in rows:
        by_arch.setdefault(inst.archetype, []).append(m - b)
    categories: dict[str, dict[str, float]] = {}
    for cat in F.CATEGORY_SLUGS:
        hits_ml = hits_base = rel = 0
        slots_ml = slots_base = slots_true = 0
        for inst, _m, _b, s_ml, s_base in rows:
            top_ml = set(order(inst.keys, s_ml, inst.baseline)[:10])
            top_b = set(order(inst.keys, s_base, inst.baseline)[:10])
            true_top = set(order(inst.keys, inst.utility, inst.baseline)[:10])
            cat_keys = {k for k, c in zip(inst.keys, inst.categories, strict=True) if c == cat}
            rel_cat = inst.relevant & cat_keys
            rel += len(rel_cat)
            hits_ml += len(rel_cat & top_ml)
            hits_base += len(rel_cat & top_b)
            slots_ml += len(top_ml & cat_keys)
            slots_base += len(top_b & cat_keys)
            slots_true += len(true_top & cat_keys)
        n_slots = 10 * len(rows)
        categories[cat] = {
            "relevant_items": rel,
            "recall@10_ml": round(hits_ml / rel, 4) if rel else 0.0,
            "recall@10_weighted_baseline": round(hits_base / rel, 4) if rel else 0.0,
            "top10_share_ml": round(slots_ml / n_slots, 4),
            "top10_share_weighted_baseline": round(slots_base / n_slots, 4),
            "top10_share_ideal": round(slots_true / n_slots, 4),
        }
    return {
        "students": len(rows),
        "ndcg@10_difference_per_student": {
            "mean": round(float(np.mean(diffs)), 4),
            "median": round(float(np.median(diffs)), 4),
            "wins": int(sum(d > 0.005 for d in diffs)),
            "ties": int(sum(abs(d) <= 0.005 for d in diffs)),
            "losses": int(sum(d < -0.005 for d in diffs)),
            "ci95": [round(v, 4) for v in M.bootstrap_ci(diffs, seed=seed)],
        },
        "by_archetype": {
            k: {"students": len(v), "mean_ndcg@10_difference": round(float(np.mean(v)), 4)}
            for k, v in sorted(by_arch.items())
        },
        "by_category": categories,
    }


# ---- Report --------------------------------------------------------------------------------------


def _fmt(cell: dict[str, Any]) -> str:
    return f"{cell['mean']:.3f} [{cell['ci95'][0]:.3f}, {cell['ci95'][1]:.3f}]"


def report_markdown(manifest: dict[str, Any], evaluation: dict[str, Any]) -> str:
    sel = evaluation["selected_family"]
    lines = [
        f"# Learned ranker {manifest.get('version', evaluation['version'])}"
        " — SYNTHETIC-data evaluation",
        "",
        f"> {SYNTHETIC_NOTICE}",
        "",
        f"* Selected: **{manifest['model_label']}** (`{sel}`), "
        f"params `{json.dumps(manifest['selected_params'])}`",
        f"* Trained {manifest['trained_at']} · features `{manifest['feature_version']}` "
        f"({len(manifest['features'])}) · seed {manifest['seed']}",
        f"* Data: world {manifest['dataset']['world_generator_version']} (seed "
        f"{manifest['dataset']['world_seed']}), interactions "
        f"{manifest['dataset']['interactions_version']} · "
        f"{manifest['dataset']['counts']['impressions']} impressions in "
        f"{manifest['dataset']['counts']['sessions']} sessions",
        f"* Students train/validation/test: {manifest['splits']['students']}",
        f"* Promotion gate ({manifest['promotion_gate']['rule']}): "
        f"**{'passed' if manifest['promotion_gate']['passed'] else 'NOT passed'}**",
        "",
        "## Model selection (validation students; fitted on training students)",
        "",
        f"| Family | Params | Full-candidate NDCG@10 | Logged {GUARDRAIL_METRIC} vs baseline |",
        "| --- | --- | --- | --- |",
    ]
    for t in evaluation["trials"]:
        ci = t[f"validation_{GUARDRAIL_METRIC}_diff_ci95"]
        lines.append(
            f"| {t['family']} | `{json.dumps(t['params'])}` | {t['validation_ndcg@10']:.4f} | "
            f"{t[f'validation_{GUARDRAIL_METRIC}_diff']:+.4f} [{ci[0]:+.4f}, {ci[1]:+.4f}] |"
        )
    v = evaluation["summary"]["validation"]
    lines += [
        "",
        f"Weighted baseline validation NDCG@10: {v['weighted_baseline_ndcg@10']:.4f}.",
    ]
    names = list(evaluation["baselines"]) + list(evaluation["families"])
    for protocol in (
        "cold_start",
        "warm_start",
        "logged",
        "logged_hidden_utility",
        "logged_first_session",
        "logged_with_history",
    ):
        block = evaluation["test"][protocol]
        metrics = list(next(iter(block["methods"].values())).keys())
        lines += [
            "",
            f"## Test — {protocol.replace('_', ' ')}",
            "",
            evaluation["protocols"][protocol],
            "",
            "| Method | " + " | ".join(metrics) + " |",
            "| --- | " + " | ".join("---" for _ in metrics) + " |",
        ]
        for name in names:
            if name in block["methods"]:
                mark = " (selected)" if name == sel else ""
                lines.append(
                    f"| {name}{mark} | "
                    + " | ".join(_fmt(block["methods"][name][m]) for m in metrics)
                    + " |"
                )
        head = (
            "ips_ndcg@10"
            if protocol.startswith("logged") and protocol != "logged_hidden_utility"
            else "ndcg@10"
        )
        d = block["paired_vs_weighted_baseline"][sel][head]
        lines.append("")
        lines.append(
            f"Selected - weighted baseline, {head}: {d['mean_diff']:+.4f} "
            f"(95% CI {d['ci_low']:+.4f} to {d['ci_high']:+.4f})."
        )
    cv = evaluation.get("cross_validation") or {}
    if cv:
        lines += [
            "",
            f"## User-grouped {cv['folds']}-fold cross-validation ({cv['students']} students, "
            "each evaluated once as unseen)",
            "",
            "| Protocol | Metric | ML | Weighted baseline | Difference [95% CI] |",
            "| --- | --- | --- | --- | --- |",
        ]
        for protocol, block in cv["protocols"].items():
            for metric, h in block["headline"].items():
                d = h["difference"]
                lines.append(
                    f"| {protocol.replace('_', ' ')} | {metric} | {_fmt(h['ml'])} | "
                    f"{_fmt(h['weighted_baseline'])} | {d['mean_diff']:+.4f} "
                    f"[{d['ci_low']:+.4f}, {d['ci_high']:+.4f}] |"
                )
    lines += [
        "",
        "## Feature-group importance (test, permutation)",
        "",
        "| Group | NDCG@10 drop |",
        "| --- | --- |",
    ]
    imp = evaluation["feature_importance"]
    for k, v in sorted(imp["groups"].items(), key=lambda kv: -kv[1]["mean"]):
        lines.append(f"| {imp['group_labels'].get(k, k)} | {v['mean']:+.4f} ± {v['std']:.4f} |")
    for kind, an in evaluation["analysis_test"].items():
        if not an:
            continue
        d = an["ndcg@10_difference_per_student"]
        lines += [
            "",
            f"## Per-student analysis — {kind.replace('_', ' ')} (test)",
            "",
            f"{an['students']} students; NDCG@10 difference (selected - baseline) mean "
            f"{d['mean']:+.4f}, median {d['median']:+.4f}; wins/ties/losses "
            f"{d['wins']}/{d['ties']}/{d['losses']}.",
            "",
            "| Archetype | Students | Mean NDCG@10 difference |",
            "| --- | --- | --- |",
        ]
        for a, v in an["by_archetype"].items():
            lines.append(f"| {a} | {v['students']} | {v['mean_ndcg@10_difference']:+.4f} |")
        lines += [
            "",
            "| Category | Relevant | Recall@10 ML | Recall@10 baseline "
            "| Top-10 share ML / baseline / ideal |",
            "| --- | --- | --- | --- | --- |",
        ]
        for c, v in an["by_category"].items():
            lines.append(
                f"| {c} | {v['relevant_items']} | {v['recall@10_ml']:.3f} | "
                f"{v['recall@10_weighted_baseline']:.3f} | {v['top10_share_ml']:.3f} / "
                f"{v['top10_share_weighted_baseline']:.3f} / {v['top10_share_ideal']:.3f} |"
            )
    return "\n".join(lines) + "\n"
