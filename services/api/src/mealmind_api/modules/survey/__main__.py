"""Survey CLI.

    python -m mealmind_api.modules.survey build   # raw export -> summary JSON + anonymised CSV
    python -m mealmind_api.modules.survey check   # committed summary == fresh build (if raw exists)

Run through ``make survey-build`` / ``make survey-check``. Never prints personal data.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

from mealmind_api.modules.survey import analysis
from mealmind_api.modules.survey.summary import SUMMARY_PATH, render

REPO_ROOT = Path(__file__).resolve().parents[6]
DEFAULT_RAW = REPO_ROOT / "data" / "raw" / "survey" / "responses_2026-12-07.csv"
DEFAULT_ANON = REPO_ROOT / "data" / "processed" / "survey" / "du_food_survey_2026_anonymised.csv"


def _build(raw: Path) -> tuple[str, list[dict[str, str]]]:
    responses, quality = analysis.read_export(raw)
    summary = analysis.summarize(responses, quality, analysis.raw_sha256(raw))
    return render(summary), analysis.anonymised_rows(responses)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m mealmind_api.modules.survey")
    parser.add_argument("command", choices=("build", "check"))
    parser.add_argument("--raw", type=Path, default=DEFAULT_RAW)
    parser.add_argument("--anon-out", type=Path, default=DEFAULT_ANON)
    args = parser.parse_args(argv)
    if not args.raw.is_file():
        print(f"Raw survey export not found: {args.raw}", file=sys.stderr)
        return 2 if args.command == "build" else 0
    text, rows = _build(args.raw)
    if args.command == "check":
        if SUMMARY_PATH.read_text(encoding="utf-8") != text:
            print("Committed survey summary is out of date: run `make survey-build`.")
            return 1
        print("Survey summary matches the raw export.")
        return 0
    SUMMARY_PATH.write_text(text, encoding="utf-8")
    args.anon_out.parent.mkdir(parents=True, exist_ok=True)
    with args.anon_out.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    data = json.loads(text)
    print(
        f"Survey summary written ({data['n']} responses, waves "
        f"{', '.join(f'{k}={v["n"]}' for k, v in data['waves'].items())}); anonymised rows in "
        f"{args.anon_out.relative_to(REPO_ROOT)} (git-ignored)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
