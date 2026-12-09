"""Survey pipeline tests. Fixture rows below are made up for testing (not survey responses)."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from mealmind_api.core.config import Settings
from mealmind_api.main import create_app
from mealmind_api.modules.survey import __main__ as cli
from mealmind_api.modules.survey import analysis as an
from mealmind_api.modules.survey import codebook as cb
from mealmind_api.modules.survey import summary as survey

BASE: dict[str, str] = {
    "timestamp": "2026/09/29 9:00:00 PM GMT+6",
    "name": "Test Person",
    "department": "Computer Science and Engineering (CSE)",
    "hall": "Shahidullah Hall",
    "living": "Non-resident – staying outside the university",
    "daytime_area": "Department / Institute area",
    "eat_where": "Hall canteen;TSC area",
    "goto_place": "Math Canteen",
    "nearest_places": "Tong, TSC",
    "visit_frequency": "Almost every day",
    "choice_reasons": "It is very close;Food is cheap",
    **dict.fromkeys(cb.RATING_ITEMS, "3"),
    "goto_distance": "2–5 minutes",
    "meal_spend": "৳50–80",
    **dict.fromkeys(cb.IMPORTANCE_ITEMS, "Very Important"),
    "tradeoff_near_vs_better": "Nearby + cheap + average quality",
    "travel_farther": "Yes, up to 5 extra minutes",
    "pay_more": "Up to ৳20 extra",
    "preferred_option": "Cheap + close + good food",
    "limited_budget_priority": "Good quality within my budget",
    "similar_price_tiebreak": "Distance",
    "would_use": "Definitely yes",
    "wants": "Cheapest food nearby;Healthy food",
    "styles": "“Best food near you”;“Best value for money”",
    "verified_reviews_useful": "4",
    "would_contribute": "Sometimes",
}


def write_export(path: Path, rows: list[dict[str, str]]) -> Path:
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, quoting=csv.QUOTE_ALL)
        w.writerow([prefix for _, prefix in cb.COLUMNS])
        for row in rows:
            w.writerow([row[code] for code in cb.COLUMN_CODES])
    return path


def rows(*overrides: dict[str, str]) -> list[dict[str, str]]:
    return [{**BASE, **o} for o in overrides]


def test_read_export_drops_names_orders_by_time_and_assigns_waves(tmp_path: Path) -> None:
    path = write_export(
        tmp_path / "x.csv",
        rows(
            {"timestamp": "2026/12/06 9:00:00 AM GMT+6", "name": "\tSecond Person"},
            {"timestamp": "2026/09/30 1:00:00 AM GMT+6", "name": "Test Person"},
            {"timestamp": "2026/09/29 9:00:00 PM GMT+6", "name": "test person "},
        ),
    )
    responses, quality = an.read_export(path)
    assert [r.respondent_id for r in responses] == ["R001", "R002", "R003"]
    assert [r.wave for r in responses] == ["wave1", "wave1", "wave2"]
    assert all("name" not in r.answers and "timestamp" not in r.answers for r in responses)
    assert quality["repeated_respondent_names"] == 1
    assert quality["cells_with_tab_or_padding"] == 2
    assert responses[0].multi["styles"] == ["Best food near you", "Best value for money"]


def test_header_and_option_validation(tmp_path: Path) -> None:
    path = tmp_path / "bad.csv"
    path.write_text('"Timestamp","Name"\n', encoding="utf-8")
    with pytest.raises(an.SurveyFormatError, match="columns"):
        an.read_export(path)
    bad = write_export(tmp_path / "bad2.csv", rows({"meal_spend": "Tk 1000"}))
    with pytest.raises(an.SurveyFormatError, match="meal_spend"):
        an.read_export(bad)
    late = write_export(tmp_path / "bad3.csv", rows({"timestamp": "2027/01/01 1:00:00 AM GMT+6"}))
    with pytest.raises(an.SurveyFormatError, match="outside"):
        an.read_export(late)


def _one(tmp_path: Path, **override: str) -> an.Response:
    responses, _ = an.read_export(write_export(tmp_path / "one.csv", rows(override)))
    return responses[0]


def test_factor_weights_shift_scale_and_average_quality(tmp_path: Path) -> None:
    r = _one(
        tmp_path,
        imp_price="Extremely Important",  # 4
        imp_distance="Not Important",  # 0
        imp_taste="Very Important",  # 3
        imp_food_quality="Slightly Important",  # 1 -> quality 2
        imp_hygiene="Moderately Important",  # 2
        imp_environment="Not Important",  # 0
        imp_reviews="Slightly Important",  # 1
    )
    w = an.factor_weights(r)
    assert w is not None
    assert w == pytest.approx(
        {"price": 4 / 9, "distance": 0, "quality": 2 / 9, "hygiene": 2 / 9,
         "environment": 0, "rating": 1 / 9}
    )  # fmt: skip
    none = _one(tmp_path, **dict.fromkeys(cb.IMPORTANCE_ITEMS, "Not Important"))
    assert an.factor_weights(none) is None


def test_budget_walk_and_flexibility(tmp_path: Path) -> None:
    r = _one(
        tmp_path,
        meal_spend="৳81–120",
        goto_distance="6–10 minutes",
        travel_farther="Distance does not matter much if the food is good",
        pay_more="More than ৳100 extra if the quality is significantly better",
    )
    assert an.budget_bdt(r) == 120
    assert an.comfortable_walk_min(r) == 25
    assert an.flexibility_pct(r) == 50  # capped
    cheap = _one(tmp_path, pay_more="No, I mainly prefer cheaper food", meal_spend="Below ৳50")
    assert an.flexibility_pct(cheap) == 0
    assert an.budget_bdt(cheap) == 50


def test_round_to_one_and_deterministic_bootstrap() -> None:
    w = an.round_to_one({"a": 1 / 3, "b": 1 / 3, "c": 1 / 3})
    assert sum(w.values()) == pytest.approx(1, abs=1e-12)
    values = [1.0, 2.0, 3.0, 4.0, 5.0]
    assert an.bootstrap_ci(values, salt="x") == an.bootstrap_ci(values, salt="x")
    lo, hi = an.bootstrap_ci(values, salt="x")
    assert 1 <= lo <= 3 <= hi <= 5


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Math canteen, pusti er chipa, Tong",
         {"Math canteen", "Pushti canteen / tong", "Tong stalls near CSE / Mokarram Bhaban"}),
        ("CSE er chipa", {"Tong stalls near CSE / Mokarram Bhaban"}),
        ("Curzon Hall Tong.Shahidullah hall Canteen,Fazlul Huq Muslim Hall Canteen",
         {"Curzon Hall canteen / tong", "Shahidullah Hall canteen",
          "Fazlul Huq Muslim Hall canteen"}),
        ("\tMadhur Canteen", {"Madhur Canteen"}),
        ("Match Canteen,TSC Cafeteria", {"Math canteen", "TSC cafeteria / TSC area"}),
        ("Hall Canteen", set()),
    ],
)  # fmt: skip
def test_place_matching(text: str, expected: set[str]) -> None:
    found, unmatched = cb.match_places(text)
    assert set(found) == expected
    assert not unmatched


def test_summary_groups_small_cells_and_has_no_personal_data(tmp_path: Path) -> None:
    path = write_export(
        tmp_path / "s.csv",
        rows(
            *[{"timestamp": f"2026/09/29 9:0{i}:00 PM GMT+6", "name": f"P{i}"} for i in range(4)],
            {"timestamp": "2026/12/06 9:00:00 AM GMT+6", "department": "Law", "name": "Q"},
        ),
    )
    responses, quality = an.read_export(path)
    summary = an.summarize(responses, quality, "0" * 64)
    deps = {d["value"]: d["count"] for d in summary["respondents"]["departments"]}
    # 4 CSE + 1 Law: both below k = 5, so they are only reported combined.
    assert deps == {"Other departments": 5}
    text = json.dumps(summary)
    assert "P1" not in text and "Test Person" not in text
    assert sum(summary["defaults"]["weights"].values()) == pytest.approx(1, abs=1e-9)
    assert summary["mode_preference"][0]["mode"] == "best_quality_within_budget"
    assert an.summarize(responses, quality, "0" * 64) == summary  # deterministic
    # Small-cell suppression: the single Law respondent's daytime area/visit answers etc. are
    # not distinguishable; places named by fewer than 3 respondents are left out.
    places = summary["field_survey_candidates"]["places"]
    assert all(p["respondents"] >= an.SUBGROUP_MIN for p in places)
    # Waves are described by size and dates only (no per-wave statistics).
    assert all(set(w) == {"n", "first_date", "last_date"} for w in summary["waves"].values())


def test_small_cells_are_combined_and_suppression_is_idempotent() -> None:
    items = [
        {"value": "a", "count": 10, "share": 0.5},
        {"value": "b", "count": 2, "share": 0.1},
        {"value": "c", "count": 1, "share": 0.05},
        {"value": "d", "count": 0, "share": 0.0},
    ]
    out = an.suppress_small_cells(items, 20)
    assert [i["value"] for i in out] == ["a", "d", an.OTHER_ANSWERS]
    assert out[-1] == {"value": an.OTHER_ANSWERS, "count": 3, "groups": 2, "share": 0.15}
    assert an.suppress_small_cells(out, 20) == out


def test_secondary_suppression_prevents_recovery_by_subtraction() -> None:
    # One small answer alone could be recovered as n minus the shown counts: the next
    # smallest answer is combined with it.
    items = [{"value": v, "count": c} for v, c in (("a", 30), ("b", 18), ("c", 2), ("d", 1))]
    out = an.suppress_small_cells(items[:3], 50)
    assert out == [
        {"value": "a", "count": 30},
        {"value": an.OTHER_ANSWERS, "count": 20, "groups": 2},
    ]
    # A combined row below k grows until it reaches k.
    out = an.suppress_small_cells(items, 51, k=5, label="Other")
    assert out[-1]["count"] >= 5 and out[-1]["groups"] >= 2
    assert all(i["count"] >= 5 for i in out[:-1])
    assert an.suppress_small_cells(out, 51, k=5) == out


def test_small_calibration_subgroups_use_the_overall_mix(tmp_path: Path) -> None:
    overrides = [
        {"timestamp": f"2026/09/29 9:0{i}:00 PM GMT+6", "name": f"P{i}"} for i in range(6)
    ] + [
        {
            "timestamp": "2026/09/29 9:30:00 PM GMT+6",
            "name": "Q",
            "limited_budget_priority": "Lowest possible price",
            "meal_spend": "৳121–180",
            "hall": "Not affiliated with a hall",
        }
    ]
    responses, _ = an.read_export(write_export(tmp_path / "s.csv", rows(*overrides)))
    cal = an.demo_calibration(responses)
    bands = cal["budget_bands_by_archetype"]
    # The single "Lowest possible price" respondent's spend band is not described on its own:
    # the archetype gets the overall mix (6 of 7 in Tk 50-80, 1 of 7 in Tk 121-180).
    shares = {b["band"]: b["share"] for b in bands["budget_first"]}
    assert shares == {"50_80": round(6 / 7, 4), "121_180": round(1 / 7, 4)}
    assert cal["residency_shares"]["non_resident"] == 0.0


def test_cli_build_writes_only_the_summary(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    raw = write_export(
        tmp_path / "raw.csv",
        rows(*[{"timestamp": f"2026/09/29 9:0{i}:00 PM GMT+6", "name": f"P{i}"} for i in range(4)]),
    )
    out = tmp_path / "summary.json"
    monkeypatch.setattr(cli, "SUMMARY_PATH", out)
    assert cli.main(["build", "--raw", str(raw)]) == 0
    assert sorted(p.name for p in tmp_path.iterdir()) == ["raw.csv", "summary.json"]
    text = out.read_text(encoding="utf-8")
    assert "P1" not in text and "Test Person" not in text and "9:01:00" not in text


# ---- The committed summary -------------------------------------------------------------------


def test_committed_summary_reproduces_the_report_pilot_figures() -> None:
    data = survey.load()
    assert data["n"] == 51
    assert {k: v["n"] for k, v in data["waves"].items()} == {"wave1": 22, "wave2": 29}
    pilot = data["report_pilot_check"]
    # Feasibility report (Survey-Validated Edition, 1 Oct 2026): 21 respondents, 18 CSE.
    assert (pilot["n"], pilot["cse"]) == (21, 18)
    assert pilot["spend_at_or_below_80_share"] == 0.905
    assert pilot["distance_importance_mean"] == 4.10
    assert pilot["hygiene_importance_mean"] == 4.00
    assert pilot["travel_farther_share"] == 0.762
    assert pilot["would_use_yes_share"] == 0.714


def test_committed_summary_has_no_small_cells() -> None:
    data = survey.load()
    assert data["summary_version"] == an.SUMMARY_VERSION
    for lists, k in ((an.IDENTIFYING_LISTS, an.SUBGROUP_MIN), (an.SUPPRESSED_LISTS, an.SMALL_CELL)):
        for section, key in lists:
            for item in data[section][key]:
                if "groups" in item:
                    assert item["count"] >= k and item["groups"] >= 2, (section, key, item)
                else:
                    assert not 0 < item["count"] < k, (section, key, item)
    for key in ("departments", "halls"):
        for item in data["respondents"][key]:
            assert item["count"] >= an.SUBGROUP_MIN
            assert item.get("groups", 2) >= 2
    assert all(m["count"] >= an.SMALL_CELL for m in data["mode_preference"])
    places = data["field_survey_candidates"]["places"]
    assert all(p["respondents"] >= an.SUBGROUP_MIN for p in places)
    for p in places:
        assert all(p[k] is None or p[k] >= an.SUBGROUP_MIN for k in ("as_go_to", "as_nearest"))
    # No per-wave statistics: wave 1 differs from the public pilot figures by one person.
    assert all(set(w) == {"n", "first_date", "last_date"} for w in data["waves"].values())
    shares = data["demo_calibration"]["residency_shares"].values()
    assert all(s == 0 or s * data["n"] >= an.SUBGROUP_MIN - 1e-6 for s in shares)
    assert an.apply_disclosure_control(data) == data


def test_public_summary_hides_admin_fields() -> None:
    public = survey.public()
    assert "field_survey_candidates" not in public
    assert "raw_sha256" not in public
    assert survey.load()["field_survey_candidates"]["places"]


def test_committed_summary_matches_raw_export_when_present() -> None:
    if not cli.DEFAULT_RAW.is_file():
        pytest.skip("raw survey export is git-ignored and not present")
    assert cli.main(["check"]) == 0


# ---- API (unit level, no database) -----------------------------------------------------------


def test_public_summary_endpoint(client: TestClient) -> None:
    res = client.get("/api/v1/survey/summary")
    assert res.status_code == 200
    body = res.json()
    assert body["n"] == 51
    assert "field_survey_candidates" not in body and "raw_sha256" not in body
    assert res.headers["cache-control"] == "public, max-age=3600"


def test_summary_is_404_for_other_institutions(settings: Settings) -> None:
    other = settings.model_copy(update={"institution_slug": "buet"})
    app = create_app(other)
    with TestClient(app, raise_server_exceptions=False) as c:
        res = c.get("/api/v1/survey/summary")
    assert res.status_code == 404
    assert res.json()["error"]["code"] == "not_found"


def test_field_survey_list_needs_admin(client: TestClient) -> None:
    assert client.get("/api/v1/admin/survey/field-survey-candidates").status_code == 401


def test_modes_follow_survey_priorities(client: TestClient) -> None:
    res = client.get("/api/v1/recommendation-modes")
    assert res.status_code == 200
    modes = res.json()
    assert modes[0]["key"] == "best_overall" and modes[0]["survey_share"] is None
    expected = [m["mode"] for m in survey.load()["mode_preference"]]
    assert [m["key"] for m in modes[1:]] == expected
    assert all(0 < m["survey_share"] < 1 for m in modes[1:])
