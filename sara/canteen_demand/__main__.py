"""CLI: ``python -m canteen_demand {generate,train,predict}`` (run from ``sara/``)."""

from __future__ import annotations

import argparse
import json

from . import service


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="canteen_demand")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("generate", help="write the synthetic sales CSV to sara/data/")
    tr = sub.add_parser("train", help="evaluate on a chronological hold-out, refit and save")
    tr.add_argument("--test-days", type=int, default=120)
    pr = sub.add_parser("predict", help="forecast tomorrow per item")
    pr.add_argument("--canteen")
    pr.add_argument("--shortage-cost", type=float, default=1.5)
    pr.add_argument("--waste-cost", type=float, default=1.0)
    args = parser.parse_args(argv)

    if args.cmd == "generate":
        df = service.history()
        print(f"{len(df)} synthetic rows, {df['date'].min()} .. {df['date'].max()}")
    elif args.cmd == "train":
        model, path = service.train(args.test_days)
        print(f"saved {path}")
        print(json.dumps(model.metrics, indent=2))
        print("NOTE: synthetic data - metrics are pipeline checks, not real accuracy.")
    else:
        fc = service.tomorrow_forecast(args.canteen, args.shortage_cost, args.waste_cost)
        show = fc[
            [
                "canteen",
                "meal_time",
                "item",
                "intentions",
                "predicted",
                "q10",
                "q90",
                "recommended_prep",
            ]
        ].round(1)
        print(f"Forecast for {fc['date'].iloc[0]} (synthetic demonstration data)")
        print(show.to_string(index=False))
        print(
            f"TOTAL predicted {fc['predicted'].sum():.0f}, prepare {fc['recommended_prep'].sum()}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
