"""Deterministic analysis of the survey export -> aggregate summary (no row-level output).

Pure functions (no database). ``python -m mealmind_api.modules.survey build`` runs them on the
git-ignored raw export and writes the committed summary JSON. Every number MealMind shows or
uses from the survey comes from :func:`summarize`. Method: docs/SURVEY.md §4–5.
"""

from __future__ import annotations

import csv
import hashlib
import random
import statistics
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from mealmind_api.modules.survey import codebook as cb

SUMMARY_VERSION = 3  # 3: k = 5 for identifying data and subgroups, secondary suppression
DHAKA = timezone(timedelta(hours=6), "Asia/Dhaka")
BOOTSTRAP_SEED = 20261208
BOOTSTRAP_RESAMPLES = 2000
# Disclosure control (docs/SURVEY.md §2). Two thresholds:
# - SUBGROUP_MIN (k = 5): identifying characteristics (department, hall, living status,
#   residency, daytime area, where students eat, places named) and every statistic computed
#   over a subgroup of respondents;
# - SMALL_CELL (k = 3): opinion answers counted over all respondents (no subgroup).
# Combined rows must hold at least k respondents and at least two answers (secondary
# suppression), so a hidden count cannot be recovered by subtracting the shown ones from n.
SUBGROUP_MIN = 5
SMALL_CELL = 3
OTHER_ANSWERS = "Other answers (combined)"
OTHER_GROUPS = "Other (combined)"
# Lists of identifying characteristics: k = SUBGROUP_MIN.
IDENTIFYING_LISTS = (
    ("respondents", "living_status"),
    ("respondents", "daytime_area"),
    ("current_habits", "eat_where"),
)
# Opinion lists over all respondents: k = SMALL_CELL. Ordinal 1-5 distributions, means with
# bootstrap intervals, the derived defaults and the mode preference (needed to order the
# modes; every count >= SMALL_CELL, checked by tests) stay exact: they are whole-sample
# single-question marginals, and no answer is cross-tabulated with an identifying list.
SUPPRESSED_LISTS = (
    ("spend", "bands"),
    ("spend", "pay_more"),
    ("walking", "goto_distance"),
    ("walking", "travel_farther"),
    ("tradeoffs", "near_vs_better"),
    ("tradeoffs", "preferred_option"),
    ("tradeoffs", "limited_budget_priority"),
    ("tradeoffs", "similar_price_tiebreak"),
    ("current_habits", "visit_frequency"),
    ("current_habits", "choice_reasons"),
    ("product", "would_use"),
    ("product", "wants"),
    ("product", "styles"),
    ("product", "would_contribute"),
)
FACTORS = tuple(cb.FACTOR_ITEMS)
TEAM_CONFIRMATION = (
    "On 2026-12-08 the MealMind team confirmed that all 51 responses were submitted by real "
    "University of Dhaka students themselves and may be used in the project."
)


class SurveyFormatError(ValueError):
    """The export does not match the codebook (missing/re-ordered columns, unknown options)."""


@dataclass
class Response:
    respondent_id: str
    wave: str
    responded_on: date
    answers: dict[str, str]
    multi: dict[str, list[str]] = field(default_factory=dict)


# ---- Reading -------------------------------------------------------------------------------


def _check_header(header: Sequence[str]) -> None:
    if len(header) != len(cb.COLUMNS):
        raise SurveyFormatError(f"Expected {len(cb.COLUMNS)} columns, got {len(header)}.")
    for (code, prefix), actual in zip(cb.COLUMNS, header, strict=True):
        if not cb.clean_text(actual).startswith(cb.clean_text(prefix)):
            raise SurveyFormatError(f"Column '{code}' should start with '{prefix}'.")


def _parse_timestamp(value: str) -> datetime:
    # Google Forms export, local time with the zone as text, e.g. "2026/01/01 9:00:00 PM GMT+6".
    local = datetime.strptime(value.replace(" GMT+6", ""), "%Y/%m/%d %I:%M:%S %p")  # noqa: DTZ007
    return local.replace(tzinfo=DHAKA)


def _wave(day: date) -> str:
    for name, start, end in cb.WAVES:
        if date.fromisoformat(start) <= day <= date.fromisoformat(end):
            return name
    raise SurveyFormatError(f"Response date {day} is outside the known survey waves.")


def read_export(path: Path) -> tuple[list[Response], dict[str, int]]:
    """Read the export, drop the name column and return responses in submission order.

    Also returns data-quality counters (no personal data) for docs/SURVEY.md §6.
    """
    with path.open(encoding="utf-8", newline="") as fh:
        rows = list(csv.reader(fh))
    if not rows:
        raise SurveyFormatError("The export is empty.")
    _check_header(rows[0])
    body = [r for r in rows[1:] if any(c.strip() for c in r)]
    quality: Counter[str] = Counter()
    names: Counter[str] = Counter()
    parsed: list[tuple[datetime, dict[str, str]]] = []
    for r in body:
        if len(r) != len(cb.COLUMNS):
            raise SurveyFormatError("A response row has the wrong number of columns.")
        quality["cells_with_tab_or_padding"] += sum(1 for c in r if c != c.strip() or "\t" in c)
        raw = dict(zip(cb.COLUMN_CODES, r, strict=True))
        names[cb.clean_text(raw.pop("name")).casefold()] += 1
        parsed.append((_parse_timestamp(cb.clean_text(raw.pop("timestamp"))), raw))
    parsed.sort(key=lambda p: p[0])
    quality["repeated_respondent_names"] = sum(c - 1 for c in names.values() if c > 1)
    out: list[Response] = []
    for i, (ts, raw) in enumerate(parsed, start=1):
        answers: dict[str, str] = {}
        multi: dict[str, list[str]] = {}
        for code, value in raw.items():
            if code in cb.MULTI_SELECT:
                multi[code] = sorted(
                    {cb.clean_option(v) for v in value.split(";") if cb.clean_text(v)}
                )
            elif code in cb.FREE_TEXT:
                answers[code] = cb.clean_text(value)
            else:
                answers[code] = cb.clean_option(value)
        out.append(Response(f"R{i:03d}", _wave(ts.date()), ts.date(), answers, multi))
    _validate(out)
    return out, dict(sorted(quality.items()))


def _validate(responses: Iterable[Response]) -> None:
    known: dict[str, Iterable[str]] = {
        "meal_spend": cb.SPEND_BANDS,
        "goto_distance": cb.DISTANCE_BANDS,
        "travel_farther": cb.TRAVEL_EXTRA_MIN,
        "pay_more": cb.PAY_MORE_BDT,
        "limited_budget_priority": cb.LIMITED_BUDGET_TO_MODE,
        "living": cb.LIVING_STATUS,
        "would_use": cb.WOULD_USE_ORDER,
        "would_contribute": cb.CONTRIBUTE_ORDER,
    }
    for code in cb.IMPORTANCE_ITEMS:
        known[code] = cb.IMPORTANCE_LEVELS
    for resp in responses:
        for code, options in known.items():
            if resp.answers[code] not in options:
                raise SurveyFormatError(f"{resp.respondent_id}: unknown answer for '{code}'.")
        for code in (*cb.RATING_ITEMS, "verified_reviews_useful"):
            if resp.answers[code] not in {"1", "2", "3", "4", "5"}:
                raise SurveyFormatError(f"{resp.respondent_id}: '{code}' is not a 1-5 rating.")


def raw_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ---- Per-respondent derived values ---------------------------------------------------------


def importance(resp: Response, code: str) -> int:
    return cb.IMPORTANCE_LEVELS[resp.answers[code]]


def factor_weights(resp: Response) -> dict[str, float] | None:
    """The six engine weights this respondent's Q20 answers imply.

    Importance 1-5 is shifted to 0-4 so "Not important" contributes nothing (same meaning as a
    0 on the preference sliders); quality averages taste and food quality; weights are the
    shares of the total. ``None`` if every factor is "Not important".
    """
    raw = {
        f: statistics.fmean(importance(resp, c) - 1 for c in items)
        for f, items in cb.FACTOR_ITEMS.items()
    }
    total = sum(raw.values())
    if total <= 0:
        return None
    return {f: v / total for f, v in raw.items()}


def budget_bdt(resp: Response) -> int:
    upper = cb.SPEND_BANDS[resp.answers["meal_spend"]].upper
    return upper if upper is not None else 300


def comfortable_walk_min(resp: Response) -> int:
    """Walk to today's go-to place (band upper bound) + extra minutes accepted for better food."""
    upper = cb.DISTANCE_BANDS[resp.answers["goto_distance"]].upper or 25
    return upper + cb.TRAVEL_EXTRA_MIN[resp.answers["travel_farther"]]


def flexibility_pct(resp: Response) -> int:
    """Extra taka accepted for better food as a share of the usual spend, capped at 50 %."""
    extra = cb.PAY_MORE_BDT[resp.answers["pay_more"]]
    return min(50, round(extra * 100 / budget_bdt(resp)))


# ---- Statistics helpers ---------------------------------------------------------------------


def round_to_one(weights: dict[str, float]) -> dict[str, float]:
    """3-decimal weights that sum to exactly 1 (the largest absorbs rounding)."""
    rounded = {k: round(v, 3) for k, v in weights.items()}
    largest = max(rounded, key=lambda k: (rounded[k], k))
    rounded[largest] = round(rounded[largest] + 1 - sum(rounded.values()), 3)
    return rounded


def bootstrap_ci(values: Sequence[float], *, salt: str) -> tuple[float, float]:
    """Deterministic percentile 95 % CI of the mean."""
    rng = random.Random(f"{BOOTSTRAP_SEED}:{salt}")  # noqa: S311 -- statistics, not security
    n = len(values)
    means = sorted(statistics.fmean(rng.choices(values, k=n)) for _ in range(BOOTSTRAP_RESAMPLES))
    lo = means[int(0.025 * BOOTSTRAP_RESAMPLES)]
    hi = means[int(0.975 * BOOTSTRAP_RESAMPLES) - 1]
    return round(lo, 3), round(hi, 3)


def _median_low(values: Sequence[int]) -> int:
    return int(statistics.median_low(values))


def _share(count: int, n: int) -> float:
    return round(count / n, 3) if n else 0.0


def _counts(values: Iterable[str], order: Sequence[str] | None = None) -> list[dict[str, Any]]:
    c = Counter(values)
    keys = list(order) if order else sorted(c, key=lambda k: (-c[k], k))
    keys += [k for k in sorted(c, key=lambda k: (-c[k], k)) if k not in keys]
    return [{"value": k, "count": c[k]} for k in keys if order is None or c[k] or k in order]


def _with_shares(items: list[dict[str, Any]], n: int) -> list[dict[str, Any]]:
    return [{**i, "share": _share(i["count"], n)} for i in items]


def _grouped(values: Iterable[str], other_label: str) -> list[dict[str, Any]]:
    c = Counter(values)
    items = [{"value": k, "count": c[k]} for k in sorted(c, key=lambda k: (-c[k], k))]
    return suppress_small_cells(items, sum(c.values()), k=SUBGROUP_MIN, label=other_label)


def suppress_small_cells(
    items: list[dict[str, Any]], n: int, *, k: int = SMALL_CELL, label: str = OTHER_ANSWERS
) -> list[dict[str, Any]]:
    """Combine answers chosen by fewer than ``k`` respondents into one row.

    Secondary suppression: while the combined row holds fewer than ``k`` respondents or a single
    answer (whose count could be recovered from ``n`` or from the known answer options), the
    smallest remaining answer is added to it. Zero counts stay (they disclose nothing). An
    existing combined row (``groups``) is folded in, so the function is idempotent. Shares are
    recomputed from the combined count.
    """
    prior = [i for i in items if "groups" in i]
    plain = [i for i in items if "groups" not in i]
    small = [i for i in plain if 0 < i["count"] < k]
    keep = [i for i in plain if not 0 < i["count"] < k]
    if not small and not prior:
        return items
    count = sum(i["count"] for i in small) + sum(i["count"] for i in prior)
    groups = len(small) + sum(i["groups"] for i in prior)
    while (count < k or groups < 2) and any(i["count"] > 0 for i in keep):
        nxt = min((i for i in keep if i["count"] > 0), key=lambda i: (i["count"], i["value"]))
        keep.remove(nxt)
        count += nxt["count"]
        groups += 1
    combined: dict[str, Any] = {"value": prior[0]["value"] if prior else label}
    combined |= {"count": count, "groups": groups}
    if any("share" in i for i in items):
        combined["share"] = _share(count, n)
    return [*keep, combined]


def apply_disclosure_control(summary: dict[str, Any]) -> dict[str, Any]:
    """Small-cell suppression for everything committed to the (public) repository.

    - identifying lists (:data:`IDENTIFYING_LISTS`): k = ``SUBGROUP_MIN``; opinion lists
      (:data:`SUPPRESSED_LISTS`): k = ``SMALL_CELL``; both with secondary suppression;
    - the admin field-survey list keeps only places named by at least ``SUBGROUP_MIN``
      respondents (the rest are one total), and hides go-to/nearest splits below it.
    Department/hall groups, wave blocks and the demo calibration are controlled where they are
    computed. Idempotent: applying it to an already controlled summary changes nothing.
    """
    n = int(summary["n"])
    out = {**summary}
    for lists, k, label in (
        (IDENTIFYING_LISTS, SUBGROUP_MIN, OTHER_GROUPS),
        (SUPPRESSED_LISTS, SMALL_CELL, OTHER_ANSWERS),
    ):
        for section, key in lists:
            block = {**out[section]}
            block[key] = suppress_small_cells(block[key], n, k=k, label=label)
            out[section] = block
    fsc = {**out["field_survey_candidates"]}
    places = fsc["places"]
    dropped = [p for p in places if p["respondents"] < SUBGROUP_MIN]
    fsc["places"] = [
        {
            **p,
            **{
                key: p[key] if p[key] is None or p[key] >= SUBGROUP_MIN else None
                for key in ("as_go_to", "as_nearest")
            },
        }
        for p in places
        if p["respondents"] >= SUBGROUP_MIN
    ]
    fsc["suppressed_places"] = fsc.get("suppressed_places", 0) + len(dropped)
    out["field_survey_candidates"] = fsc
    return out


# ---- Summary --------------------------------------------------------------------------------


def _importance_block(responses: Sequence[Response]) -> list[dict[str, Any]]:
    out = []
    for code, label in cb.IMPORTANCE_ITEMS.items():
        vals = [importance(r, code) for r in responses]
        dist = Counter(vals)
        out.append(
            {
                "item": code.removeprefix("imp_"),
                "label": label,
                "n": len(vals),
                "mean": round(statistics.fmean(vals), 2),
                "sd": round(statistics.stdev(vals), 2),
                "ci95": bootstrap_ci(vals, salt=code),
                "top2_share": _share(dist[4] + dist[5], len(vals)),
                "distribution": [dist[k] for k in range(1, 6)],
            }
        )
    return sorted(out, key=lambda i: (-i["mean"], i["item"]))


def derived_defaults(responses: Sequence[Response]) -> dict[str, Any]:
    vectors = [w for r in responses if (w := factor_weights(r)) is not None]
    mean_w = {f: statistics.fmean(v[f] for v in vectors) for f in FACTORS}
    budgets = [budget_bdt(r) for r in responses]
    walks = [comfortable_walk_min(r) for r in responses]
    flex = [flexibility_pct(r) for r in responses]
    return {
        "weights": round_to_one(mean_w),
        "weights_ci95": {f: bootstrap_ci([v[f] for v in vectors], salt=f"w:{f}") for f in FACTORS},
        "weights_n": len(vectors),
        "budget_bdt": _median_low(budgets),
        "max_walk_minutes": _median_low(walks),
        "flexibility_pct": _median_low(flex),
        "method": (
            "weights = mean over respondents of their Q20 importance (1-5 shifted to 0-4; "
            "quality = mean of taste and food quality) divided by their total; budget = median "
            "upper bound of the usual meal-spend band; comfortable walk = median of (walk to "
            "today's go-to place + extra minutes accepted for better food); budget flexibility "
            "= median of extra taka accepted / usual spend, capped at 50 %."
        ),
    }


CALIBRATION_SMOOTHING = 5.0  # pseudo-respondents pulling small groups toward the overall mix


def demo_calibration(responses: Sequence[Response]) -> dict[str, Any]:
    """Distributions the synthetic demo generator samples from (docs/SYNTHETIC_DATA.md).

    Archetype shares follow Q25; each archetype's spend bands are its respondents' Q19 answers
    smoothed toward the overall mix, but only for archetypes with at least ``SUBGROUP_MIN``
    respondents (smaller ones use the overall mix, so no small subgroup is described);
    comfortable walk follows Q18+Q22; residency follows Q3/Q4 with categories below
    ``SUBGROUP_MIN`` folded into the largest one. Shares only -- no row-level data.
    """
    n = len(responses)
    band_code = {k: b.code for k, b in cb.SPEND_BANDS.items()}
    overall = Counter(band_code[r.answers["meal_spend"]] for r in responses)
    groups: dict[str, list[Response]] = {}
    for r in responses:
        arch = cb.LIMITED_BUDGET_TO_ARCHETYPE[r.answers["limited_budget_priority"]]
        groups.setdefault(arch, []).append(r)
    bands: dict[str, list[dict[str, Any]]] = {}
    for arch, members in sorted(groups.items()):
        if len(members) < SUBGROUP_MIN:
            members = list(responses)  # small subgroup: overall mix only
        c = Counter(band_code[r.answers["meal_spend"]] for r in members)
        denom = len(members) + CALIBRATION_SMOOTHING
        bands[arch] = [
            {
                "band": code,
                "low": lo,
                "high": hi,
                "share": round((c[code] + CALIBRATION_SMOOTHING * overall[code] / n) / denom, 4),
            }
            for code, (lo, hi) in cb.SPEND_BAND_RANGES.items()
            if overall[code]
        ]
    walks = Counter(comfortable_walk_min(r) for r in responses)
    living = Counter(cb.LIVING_STATUS[r.answers["living"]] for r in responses)
    unaffiliated = sum(r.answers["hall"] == "Not affiliated with a hall" for r in responses)
    residency = {
        "resident": living["resident"],
        "attached": n - living["resident"] - unaffiliated,
        "non_resident": unaffiliated,
    }
    largest = max(residency, key=lambda key: residency[key])
    for key, count in list(residency.items()):
        if key != largest and 0 < count < SUBGROUP_MIN:
            residency[largest] += count
            residency[key] = 0
    return {
        "archetype_shares": {a: round(len(m) / n, 4) for a, m in sorted(groups.items())},
        "budget_bands_by_archetype": bands,
        "comfortable_walk_minutes": {str(k): round(walks[k] / n, 4) for k in sorted(walks)},
        # generator residency: resident (lives in hall) / attached (hall, lives elsewhere) /
        # non_resident (no hall)
        "residency_shares": {key: round(count / n, 4) for key, count in residency.items()},
    }


def _ratings_block(responses: Sequence[Response]) -> list[dict[str, Any]]:
    out = []
    for code, label in cb.RATING_ITEMS.items():
        vals = [int(r.answers[code]) for r in responses]
        dist = Counter(vals)
        out.append(
            {
                "item": code.removeprefix("rate_"),
                "label": label,
                "n": len(vals),
                "mean": round(statistics.fmean(vals), 2),
                "ci95": bootstrap_ci(vals, salt=code),
                "distribution": [dist[k] for k in range(1, 6)],
            }
        )
    return out


def _wave_block(responses: Sequence[Response]) -> dict[str, Any]:
    """Size and dates only. Per-wave statistics are not published: wave 1 (22) differs from the
    report's pilot (the first 21, whose figures are public) by one respondent, so any wave-1
    figure next to the pilot figure would reveal that person's answer."""
    return {
        "n": len(responses),
        "first_date": min(r.responded_on for r in responses).isoformat(),
        "last_date": max(r.responded_on for r in responses).isoformat(),
    }


def _pilot_check(responses: Sequence[Response]) -> dict[str, Any]:
    """Recompute the report's pilot figures from the first 21 responses (reconciliation)."""
    pilot = list(responses[: cb.PILOT_REPORT_N])
    n = len(pilot)
    return {
        "n": n,
        "cse": sum(r.answers["department"].startswith("Computer Science") for r in pilot),
        "spend_at_or_below_80_share": _share(sum(budget_bdt(r) <= 80 for r in pilot), n),
        "distance_importance_mean": round(
            statistics.fmean(importance(r, "imp_distance") for r in pilot), 2
        ),
        "hygiene_importance_mean": round(
            statistics.fmean(importance(r, "imp_hygiene") for r in pilot), 2
        ),
        "travel_farther_share": _share(
            sum(cb.TRAVEL_EXTRA_MIN[r.answers["travel_farther"]] > 0 for r in pilot), n
        ),
        "would_use_yes_share": _share(
            sum(r.answers["would_use"] in ("Definitely yes", "Probably yes") for r in pilot), n
        ),
    }


def place_mentions(responses: Sequence[Response]) -> dict[str, Any]:
    """Admin-only field-survey priority list built from Q7/Q8 (no ratings attached)."""
    goto: Counter[str] = Counter()
    near: Counter[str] = Counter()
    anyone: Counter[str] = Counter()
    unmatched = 0
    areas = {p.label: p.area_hint for p in cb.PLACE_PATTERNS}
    for r in responses:
        g, g_miss = cb.match_places(r.answers["goto_place"])
        m, m_miss = cb.match_places(r.answers["nearest_places"])
        unmatched += int(g_miss) + int(m_miss)
        goto.update(set(g))
        near.update(set(m))
        anyone.update(set(g) | set(m))
    labels = sorted(anyone, key=lambda lb: (-anyone[lb], -goto[lb], lb))
    items = [
        {
            "label": label,
            "area_hint": areas[label],
            "respondents": anyone[label],
            "as_go_to": goto[label],
            "as_nearest": near[label],
        }
        for label in labels
    ]
    return {"places": items, "unmatched_answers": unmatched}


def summarize(
    responses: Sequence[Response], quality: dict[str, int], sha256: str
) -> dict[str, Any]:
    n = len(responses)
    if n < 2:
        raise SurveyFormatError("Need at least two responses.")
    waves = {
        name: _wave_block([r for r in responses if r.wave == name])
        for name, *_ in cb.WAVES
        if any(r.wave == name for r in responses)
    }
    departments = [cb.DEPARTMENT_ALIASES.get(d, d) for d in (r.answers["department"]
                                                             for r in responses)]  # fmt: skip
    halls = [cb.HALL_ALIASES.get(h, h) for h in (r.answers["hall"] for r in responses)]
    unknown_halls = sorted(
        {h for h in halls if h not in cb.HALL_ALIASES.values() and h not in cb.HALL_NONE}
        - KNOWN_HALLS
    )
    unknown_departments = sorted(set(departments) - KNOWN_DEPARTMENTS)
    modes = Counter(cb.LIMITED_BUDGET_TO_MODE[r.answers["limited_budget_priority"]]
                    for r in responses)  # fmt: skip
    useful = [int(r.answers["verified_reviews_useful"]) for r in responses]
    walks = [comfortable_walk_min(r) for r in responses]
    summary: dict[str, Any] = {
        "survey_id": cb.SURVEY_ID,
        "title": cb.SURVEY_TITLE,
        "summary_version": SUMMARY_VERSION,
        "raw_sha256": sha256,
        "n": n,
        "waves": waves,
        "provenance": {
            "collection": "Google Forms, self-reported by University of Dhaka students.",
            "team_confirmation": TEAM_CONFIRMATION,
            "consent_text_in_repository": False,
            "anonymisation": (
                "Aggregates only: no row-level responses are published. Names, timestamps "
                "and free text are dropped; free-text place answers are reduced to canonical "
                "place labels. Identifying characteristics (department, hall, living status, "
                "residency, daytime area, where students eat, places named) are shown only for "
                f"groups of at least {SUBGROUP_MIN} respondents; opinion answers chosen by "
                f"fewer than {SMALL_CELL} are combined; combined rows always hold several "
                "answers so hidden counts cannot be recovered by subtraction. No answer is "
                "cross-tabulated with an identifying characteristic, and survey waves are "
                "described by size and dates only."
            ),
            "representativeness": (
                "Convenience sample. Not representative of all University of Dhaka students; "
                "wave 1 is mostly CSE. Use as cohort-level evidence only."
            ),
        },
        "report_pilot_check": _pilot_check(responses),
        "respondents": {
            "living_status": _with_shares(
                _counts(cb.LIVING_STATUS[r.answers["living"]] for r in responses), n
            ),
            "departments": _grouped(departments, "Other departments"),
            "department_count": len(set(departments)),
            "halls": _grouped(halls, "Other halls / none"),
            "daytime_area": _with_shares(_counts(r.answers["daytime_area"] for r in responses), n),
        },
        "importance": _importance_block(responses),
        "defaults": derived_defaults(responses),
        "spend": {
            "bands": _with_shares(
                [
                    {"value": b.label, "code": b.code, "count": c}
                    for key, b in cb.SPEND_BANDS.items()
                    for c in [sum(r.answers["meal_spend"] == key for r in responses)]
                ],
                n,
            ),
            "at_or_below_80_share": _share(sum(budget_bdt(r) <= 80 for r in responses), n),
            "at_or_below_120_share": _share(sum(budget_bdt(r) <= 120 for r in responses), n),
            "pay_more": _with_shares(
                [
                    {"value": cb.PAY_MORE_LABELS[k], "count": c}
                    for k in cb.PAY_MORE_BDT
                    if (c := sum(r.answers["pay_more"] == k for r in responses))
                ],
                n,
            ),
        },
        "walking": {
            "goto_distance": _with_shares(
                [
                    {"value": b.label, "code": b.code, "count": c}
                    for key, b in cb.DISTANCE_BANDS.items()
                    if (c := sum(r.answers["goto_distance"] == key for r in responses))
                ],
                n,
            ),
            "travel_farther": _with_shares(
                _counts(r.answers["travel_farther"] for r in responses), n
            ),
            "would_walk_extra_share": _share(
                sum(cb.TRAVEL_EXTRA_MIN[r.answers["travel_farther"]] > 0 for r in responses), n
            ),
            "comfortable_walk_minutes": {
                "distribution": {str(k): v for k, v in sorted(Counter(walks).items())},
                "median": _median_low(walks),
                "p75": sorted(walks)[int(0.75 * (len(walks) - 1))],
            },
        },
        "tradeoffs": {
            "near_vs_better": _with_shares(
                _counts(r.answers["tradeoff_near_vs_better"] for r in responses), n
            ),
            "preferred_option": _with_shares(
                _counts(r.answers["preferred_option"] for r in responses), n
            ),
            "limited_budget_priority": _with_shares(
                _counts(r.answers["limited_budget_priority"] for r in responses), n
            ),
            "similar_price_tiebreak": _with_shares(
                _counts(r.answers["similar_price_tiebreak"] for r in responses), n
            ),
        },
        "mode_preference": [
            {"mode": m, "count": c, "share": _share(c, n)}
            for m, c in sorted(modes.items(), key=lambda kv: (-kv[1], kv[0]))
        ],
        "current_habits": {
            "visit_frequency": _with_shares(
                _counts(r.answers["visit_frequency"] for r in responses), n
            ),
            "eat_where": _with_shares(
                _counts(v for r in responses for v in r.multi["eat_where"]), n
            ),
            "choice_reasons": _with_shares(
                _counts(v for r in responses for v in r.multi["choice_reasons"]), n
            ),
            "goto_place_ratings": _ratings_block(responses),
        },
        "product": {
            "would_use": _with_shares(
                _counts((r.answers["would_use"] for r in responses), cb.WOULD_USE_ORDER[:4]), n
            ),
            "wants": _with_shares(_counts(v for r in responses for v in r.multi["wants"]), n),
            "styles": _with_shares(_counts(v for r in responses for v in r.multi["styles"]), n),
            "verified_reviews_useful": {
                "n": n,
                "mean": round(statistics.fmean(useful), 2),
                "ci95": bootstrap_ci(useful, salt="verified_reviews_useful"),
                "distribution": [useful.count(k) for k in range(1, 6)],
            },
            "would_contribute": _with_shares(
                _counts((r.answers["would_contribute"] for r in responses), cb.CONTRIBUTE_ORDER),
                n,
            ),
        },
        "field_survey_candidates": place_mentions(responses),
        "demo_calibration": demo_calibration(responses),
        "data_quality": {
            **quality,
            "unmatched_hall_names": unknown_halls,
            "unmatched_department_names": unknown_departments,
        },
    }
    return apply_disclosure_control(summary)


# Reference names from migrations 0009 and 0019 (public record) used to flag unmatched survey names.
KNOWN_HALLS = frozenset(
    {
        "Salimullah Muslim Hall", "Jagannath Hall", "Fazlul Huq Muslim Hall",
        "Dr. Muhammad Shahidullah Hall", "Shaheed Sergeant Zahurul Huq Hall",
        "Haji Muhammad Mohsin Hall", "Kabi Jasimuddin Hall", "Sir P. J. Hartog International Hall",
        "Masterda Surja Sen Hall", "A. F. Rahman Hall", "Bijoy Ekattor Hall", "Amar Ekushey Hall",
        "Rokeya Hall", "Shamsun Nahar Hall", "Kabi Sufia Kamal Hall",
        "Bangladesh-Kuwait Maitree Hall", "Muktijoddha Ziaur Rahman Hall",
    }
)  # fmt: skip
KNOWN_DEPARTMENTS = frozenset(
    {
        "Computer Science and Engineering", "Electrical and Electronic Engineering",
        "Applied Chemistry and Chemical Engineering", "Nuclear Engineering",
        "Robotics and Mechatronics Engineering", "Physics", "Chemistry", "Mathematics",
        "Statistics", "Applied Mathematics", "Theoretical Physics", "Botany", "Zoology",
        "Biochemistry and Molecular Biology", "Microbiology", "Psychology",
        "Genetic Engineering and Biotechnology", "Soil, Water and Environment",
        "Geography and Environment", "Geology", "Bangla", "English", "Philosophy", "History",
        "Islamic History and Culture", "Linguistics",
        "Information Science and Library Management", "Economics", "Political Science",
        "International Relations", "Sociology", "Mass Communication and Journalism",
        "Anthropology", "Public Administration", "Development Studies",
        "Accounting and Information Systems", "Management", "Marketing", "Finance",
        "Banking and Insurance", "Management Information Systems", "Law",
        "Institute of Business Administration", "Institute of Information Technology",
        "Institute of Statistical Research and Training", "Institute of Education and Research",
        # Added by migration 0019.
        "Pharmacy", "Disaster Science and Climate Resilience",
    }
)  # fmt: skip
