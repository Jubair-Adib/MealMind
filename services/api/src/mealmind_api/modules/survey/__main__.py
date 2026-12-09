"""Survey CLI.

    python -m mealmind_api.modules.survey build   # raw export -> aggregate summary JSON
    python -m mealmind_api.modules.survey check   # committed summary == fresh build (if raw exists)

Run through ``make survey-build`` / ``make survey-check``. Never prints personal data and never
writes row-level responses anywhere: the summary (aggregates with small-cell suppression) is the
only output (docs/SURVEY.md).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from mealmind_api.modules.survey import analysis
from mealmind_api.modules.survey.summary import SUMMARY_PATH, render

REPO_ROOT = Path(__file__).resolve().parents[6]
DEFAULT_RAW = REPO_ROOT / "data" / "raw" / "survey" / "responses_2026-12-07.csv"


def _build(raw: Path) -> str:
    responses, quality = analysis.read_export(raw)
    return render(analysis.summarize(responses, quality, analysis.raw_sha256(raw)))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m mealmind_api.modules.survey")
    parser.add_argument("command", choices=("build", "check"))
    parser.add_argument("--raw", type=Path, default=DEFAULT_RAW)
    args = parser.parse_args(argv)
    if not args.raw.is_file():
        print(f"Raw survey export not found: {args.raw}", file=sys.stderr)
        return 2 if args.command == "build" else 0
    text = _build(args.raw)
    if args.command == "check":
        if SUMMARY_PATH.read_text(encoding="utf-8") != text:
            print("Committed survey summary is out of date: run `make survey-build`.")
            return 1
        print("Survey summary matches the raw export.")
        return 0
    SUMMARY_PATH.write_text(text, encoding="utf-8")
    data = json.loads(text)
    print(
        f"Survey summary written ({data['n']} responses, waves "
        f"{', '.join(f'{k}={v["n"]}' for k, v in data['waves'].items())})."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
