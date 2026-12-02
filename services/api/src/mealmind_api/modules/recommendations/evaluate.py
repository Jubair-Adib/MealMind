"""CLI: evaluate the weighted engine on the synthetic demo world (reads reference data only).

    uv run python -m mealmind_api.modules.recommendations.evaluate [--seed N]

Writes artifacts/reports/recommendation_eval_synthetic.{json,md}.
"""

from __future__ import annotations

import argparse
import json

import mealmind_api.db.models  # noqa: F401  (register every ORM model)
from mealmind_api.core.config import REPO_ROOT, get_settings
from mealmind_api.db.session import get_sessionmaker
from mealmind_api.modules.demo import generator as g
from mealmind_api.modules.demo.seeding import load_reference
from mealmind_api.modules.institutions.service import active_institution_id
from mealmind_api.modules.recommendations.evaluation import evaluate, markdown


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--seed", type=int, default=g.DEFAULT_SEED)
    args = parser.parse_args(argv)
    settings = get_settings()
    with get_sessionmaker()() as db:
        reference = load_reference(db, active_institution_id(db, settings))
    world = g.generate(reference, seed=args.seed)
    report = evaluate(world, reference)
    out = REPO_ROOT / "artifacts" / "reports"
    out.mkdir(parents=True, exist_ok=True)
    (out / "recommendation_eval_synthetic.json").write_text(json.dumps(report, indent=2) + "\n")
    (out / "recommendation_eval_synthetic.md").write_text(markdown(report))
    print(markdown(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
