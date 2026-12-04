"""MealMind ML package (generic, domain-free learning-to-rank tooling).

* ``evaluation.metrics`` -- NDCG/Precision/Recall/MRR, ranking agreement, bootstrap CIs.
* ``training.rankers`` -- pointwise and pairwise rankers around scikit-learn estimators.
* ``training.splits`` -- deterministic user-grouped splits and leakage guards.
* ``features.contributions`` -- measured feature-group effects (occlusion, permutation).
* ``registry`` -- versioned artifacts with SHA-256 verification before loading.

Domain data (the synthetic world, interactions, recommendation features) lives in the API
package (``mealmind_api.modules.recommendations.ml``), which is the authoritative
recommendation implementation. Models trained on synthetic data are pipeline checks, not
validated real-world models (docs/ML_EVALUATION.md).
"""

__version__ = "0.2.0"
