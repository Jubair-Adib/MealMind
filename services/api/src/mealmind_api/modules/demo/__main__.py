"""Demo dataset CLI (development/test databases only).

uv run python -m mealmind_api.modules.demo seed [--seed N] [--force]
uv run python -m mealmind_api.modules.demo reset
uv run python -m mealmind_api.modules.demo stats [--seed N]
"""

from __future__ import annotations

import argparse
import json
import sys

import mealmind_api.db.models  # noqa: F401  (register every ORM model)
from mealmind_api.core.config import get_settings
from mealmind_api.db.session import get_sessionmaker
from mealmind_api.modules.demo import generator as g
from mealmind_api.modules.demo import interactions as gi
from mealmind_api.modules.demo import seeding
from mealmind_api.modules.institutions.service import active_institution_id


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="MealMind synthetic demonstration dataset")
    sub = parser.add_subparsers(dest="command", required=True)
    seed_cmd = sub.add_parser("seed", help="Generate and store the demo dataset (idempotent)")
    seed_cmd.add_argument("--seed", type=int, default=g.DEFAULT_SEED)
    seed_cmd.add_argument("--force", action="store_true", help="Regenerate even if unchanged")
    sub.add_parser("reset", help="Remove every demo row (never real or dev-fixture rows)")
    stats_cmd = sub.add_parser("stats", help="Print distribution statistics (no writes)")
    stats_cmd.add_argument("--seed", type=int, default=g.DEFAULT_SEED)
    args = parser.parse_args(argv)

    settings = get_settings()
    if not settings.is_dev_like:
        print(f"Refusing to touch demo data in '{settings.environment}'.", file=sys.stderr)
        return 2
    with get_sessionmaker()() as db:
        try:
            if args.command == "seed":
                result = seeding.seed_demo(db, settings, seed=args.seed, force=args.force)
                print(f"Demo dataset {result.action} (sha256 {result.content_sha256[:12]}…)")
                print(json.dumps(result.counts, indent=2))
                if result.removed:
                    print("Removed previous demo rows:", json.dumps(result.removed))
                if not settings.demo_mode:
                    print("Note: set DEMO_MODE=true to show it in the app.")
            elif args.command == "reset":
                print("Removed:", json.dumps(seeding.reset_and_commit(db, settings)))
            else:
                reference = seeding.load_reference(db, active_institution_id(db, settings))
                world = g.generate(reference, seed=args.seed)
                stats = g.summary_statistics(world)
                stats["interactions"] = gi.summary(gi.generate_interactions(world, reference))
                print(json.dumps(stats, indent=2))
        except seeding.DemoSeedError as exc:
            print(str(exc), file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
