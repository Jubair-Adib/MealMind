"""Pure recommendation scoring: normalization, missing data, eligibility, modes, explanations."""

from __future__ import annotations

import pytest

from mealmind_api.modules.recommendations import scoring as sc
from mealmind_api.modules.survey import summary as survey

PRIORS = sc.Priors(overall=3.6, food_quality=3.6, hygiene=3.4, environment=3.5, value=3.7)


def place(
    key: str = "p",
    prices: tuple[int, ...] = (40, 60, 90),
    *,
    veg: bool | None = None,
    overall: tuple[float, int] = (0, 0),
    quality: tuple[float, int] = (0, 0),
    hygiene: tuple[float, int] = (0, 0),
    obs_hygiene: tuple[float, int] = (0, 0),
    coords: tuple[float, float] | None = (23.73, 90.395),
    closed: bool = False,
) -> sc.PlaceFeatures:
    return sc.PlaceFeatures(
        key=key,
        name=key.title(),
        prices=tuple(sc.MenuPrice(p, veg) for p in prices),
        unknown_price_items=0,
        latitude=coords[0] if coords else None,
        longitude=coords[1] if coords else None,
        overall=sc.RatingStat(*overall),
        food_quality=sc.RatingStat(*quality),
        hygiene=sc.RatingStat(*hygiene),
        obs_hygiene=sc.RatingStat(*obs_hygiene),
        temporarily_closed=closed,
    )


def req(**kw: object) -> sc.Request:
    return sc.Request(weights=dict(sc.COHORT_DEFAULT_WEIGHTS), **kw)  # type: ignore[arg-type]


BEST = sc.MODES["best_overall"]


# ---- weights -------------------------------------------------------------------------------------


def test_weights_normalize_to_exactly_one() -> None:
    w = sc.weights_from_importance(
        {"price": 5, "distance": 3, "quality": 3, "hygiene": 1, "environment": 1, "rating": 1}
    )
    assert sum(w.values()) == pytest.approx(1, abs=1e-9)
    assert w["price"] > w["distance"] > w["hygiene"]
    assert sum(sc.COHORT_DEFAULT_WEIGHTS.values()) == pytest.approx(1)
    with pytest.raises(ValueError, match="positive"):
        sc.normalize_weights(dict.fromkeys(sc.FACTORS, 0.0))
    assert sc.importance_from_weights(w)["price"] == 5


def test_cohort_defaults_come_from_the_survey_summary() -> None:
    data = survey.load()["defaults"]
    assert {f: data["weights"][f] for f in sc.FACTORS} == sc.COHORT_DEFAULT_WEIGHTS
    assert list(sc.COHORT_DEFAULT_WEIGHTS) == list(sc.FACTORS)
    assert sum(sc.COHORT_DEFAULT_WEIGHTS.values()) == pytest.approx(1, abs=1e-9)
    assert all(w > 0 for w in sc.COHORT_DEFAULT_WEIGHTS.values())
    assert sc.DEFAULT_BUDGET_BDT == data["budget_bdt"] == 80
    assert data["flexibility_pct"] == sc.DEFAULT_FLEXIBILITY_PCT
    assert data["max_walk_minutes"] == sc.DEFAULT_MAX_WALK_MINUTES
    # Each default weight lies inside its bootstrap 95 % interval.
    for f, (lo, hi) in data["weights_ci95"].items():
        assert lo <= sc.COHORT_DEFAULT_WEIGHTS[f] <= hi


@pytest.mark.parametrize("mode", list(sc.MODES.values()), ids=lambda m: m.key)
def test_every_mode_has_weights_summing_to_one(mode: sc.Mode) -> None:
    weights = sc.mode_weights(mode, dict(sc.COHORT_DEFAULT_WEIGHTS))
    if not mode.uses_value_component:
        assert weights["value"] == 0
    assert sum(weights.values()) == pytest.approx(1)
    s = sc.score_place(place(), req(has_origin=True), mode, PRIORS, 300.0)
    assert sum(c.contribution for c in s.components.values()) == pytest.approx(s.score)
    assert 0 <= s.score <= 1


# ---- components ----------------------------------------------------------------------------------


def test_missing_ratings_use_the_typical_place_not_zero() -> None:
    s = sc.score_place(place(), req(), BEST, PRIORS, None)
    q = s.components["quality"]
    assert q.status == "estimated" and q.confidence == 0
    assert q.value == pytest.approx((3.6 - 1) / 4)
    assert s.components["hygiene"].value == pytest.approx((3.4 - 1) / 4)


def test_shrinkage_prevents_review_count_bias() -> None:
    one_perfect = sc.rating_component("rating", sc.RatingStat(5, 1), 3.6, sc.SHRINKAGE_K)
    many_good = sc.rating_component("rating", sc.RatingStat(4.6 * 50, 50), 3.6, sc.SHRINKAGE_K)
    one_terrible = sc.rating_component("rating", sc.RatingStat(1, 1), 3.6, sc.SHRINKAGE_K)
    assert many_good.value > one_perfect.value  # one 5-star review is not "established"
    assert one_terrible.value > (2 - 1) / 4  # one 1-star review does not sink a new place
    assert one_perfect.confidence < 0.2 < many_good.confidence


def test_team_observations_count_inside_hygiene_and_are_reported_separately() -> None:
    with_obs = sc.rating_component(
        "hygiene", sc.RatingStat(0, 0), 3.4, 5, sc.RatingStat(9, 2)
    )  # two checklist visits averaging 4.5
    assert with_obs.status == "observed"
    assert with_obs.details["team_visits"] == 2 and with_obs.details["student_count"] == 0
    assert with_obs.value > (3.4 - 1) / 4


def test_distance_component_and_redistribution() -> None:
    r = req(has_origin=True, max_walk_minutes=15)
    near = sc.distance_component(0.0, r)
    at_limit = sc.distance_component(15 * 60 * r.walking_speed_mps / r.detour_factor, r)
    assert near.value == 1 and at_limit.value == pytest.approx(0.5)
    assert sc.distance_component(None, r).status == "estimated"
    s = sc.score_place(place(), req(), BEST, PRIORS, None)
    assert s.components["distance"].status == "not_used"
    assert s.weights["distance"] == 0 and sum(s.weights.values()) == pytest.approx(1)


def test_price_component_rewards_affordability_within_budget() -> None:
    cheap = sc.score_place(place("a", (20, 30, 40)), req(), BEST, PRIORS, None)
    dear = sc.score_place(place("b", (70, 95, 140)), req(), BEST, PRIORS, None)
    assert cheap.components["price"].value > dear.components["price"].value
    assert cheap.components["price"].details["items_within_budget"] == 3


# ---- eligibility ---------------------------------------------------------------------------------


def test_budget_boundaries_and_unknown_prices() -> None:
    r = req(budget_bdt=80)
    assert sc.eligibility(place(prices=(80, 120)), r, BEST, None, PRIORS) is None
    assert sc.eligibility(place(prices=(81, 120)), r, BEST, None, PRIORS) == "over_budget"
    assert sc.eligibility(place(prices=()), r, BEST, None, PRIORS) == "no_known_price"
    included = req(budget_bdt=80, include_unknown_prices=True)
    assert sc.eligibility(place(prices=()), included, BEST, None, PRIORS) is None
    s = sc.score_place(place(prices=()), included, BEST, PRIORS, None)
    assert s.components["price"].status == "estimated" and s.components["price"].value == 0.5


def test_hard_filters() -> None:
    assert sc.eligibility(place(closed=True), req(), BEST, None, PRIORS) == "temporarily_closed"
    veg = req(vegetarian_only=True)
    assert sc.eligibility(place(veg=False), veg, BEST, None, PRIORS) == "no_vegetarian_option"
    assert sc.eligibility(place(veg=True), veg, BEST, None, PRIORS) is None
    walk = req(has_origin=True, strict_walk_limit=True, max_walk_minutes=10)
    assert sc.eligibility(place(), walk, BEST, 2000.0, PRIORS) == "too_far"
    assert sc.eligibility(place(), walk, BEST, None, PRIORS) == "no_location"
    assert sc.eligibility(place(), req(has_origin=True), BEST, 2000.0, PRIORS) is None


def test_mode_rules() -> None:
    cheap = sc.MODES["cheapest_acceptable"]
    bad = place("bad", overall=(1.5 * 20, 20))
    assert sc.eligibility(bad, req(), cheap, None, PRIORS) == "not_acceptable"
    assert sc.eligibility(place("new"), req(), cheap, None, PRIORS) is None  # no reviews: kept
    low_prior = sc.Priors(overall=2.5)
    assert sc.eligibility(place("new"), req(), cheap, None, low_prior) is None  # evidence rule
    assert sc.eligibility(place("two", overall=(2, 2)), req(), cheap, None, PRIORS) is None
    hyg = sc.MODES["hygiene_focused"]
    dirty = place("dirty", hygiene=(2 * 10, 10))
    unproven = place("unproven", hygiene=(1, 1))  # one bad rating is not enough evidence
    assert sc.eligibility(dirty, req(), hyg, None, PRIORS) == "poor_hygiene"
    assert sc.eligibility(unproven, req(), hyg, None, PRIORS) is None
    quality = sc.MODES["best_quality_within_budget"]
    assert sc.budget_cap(req(budget_bdt=80), quality) == 80
    assert sc.budget_cap(req(budget_bdt=80, flexibility_pct=20), BEST) == 96


def test_modes_change_the_order_not_just_the_title() -> None:
    near_dear = place("near", (75, 140), quality=(3 * 10, 10), coords=(23.7301, 90.395))
    far_cheap = place("far", (15, 20), quality=(3 * 10, 10), coords=(23.738, 90.395))
    places = [near_dear, far_cheap]
    distances = {"near": 20.0, "far": 900.0}
    r = req(has_origin=True)
    closest = sc.rank(places, r, sc.MODES["closest_acceptable"], PRIORS, distances)
    cheapest = sc.rank(places, r, sc.MODES["cheapest_acceptable"], PRIORS, distances)
    assert [s.place.key for s in closest.items] == ["near", "far"]
    assert [s.place.key for s in cheapest.items] == ["far", "near"]


def test_ranking_is_deterministic_with_ties() -> None:
    places = [place("charlie"), place("alpha"), place("bravo")]
    first = sc.rank(places, req(), BEST, PRIORS, {})
    again = sc.rank(list(reversed(places)), req(), BEST, PRIORS, {})
    assert [s.place.key for s in first.items] == ["alpha", "bravo", "charlie"]
    assert [s.place.key for s in again.items] == ["alpha", "bravo", "charlie"]


def test_preference_changes_reorder_results() -> None:
    cheap_poor = place("cheap", (15, 20), quality=(2.5 * 20, 20))
    dear_great = place("great", (70, 80), quality=(4.8 * 20, 20))
    price_lover = sc.Request(
        weights=sc.weights_from_importance(
            {**dict.fromkeys(sc.FACTORS, 0), "price": 5, "quality": 1}
        )
    )
    foodie = sc.Request(
        weights=sc.weights_from_importance(
            {**dict.fromkeys(sc.FACTORS, 0), "quality": 5, "price": 1}
        )
    )
    assert (
        sc.rank([cheap_poor, dear_great], price_lover, BEST, PRIORS, {}).items[0].place.key
        == "cheap"
    )
    assert sc.rank([cheap_poor, dear_great], foodie, BEST, PRIORS, {}).items[0].place.key == "great"


# ---- explanations --------------------------------------------------------------------------------


def test_explanations_only_state_stored_facts() -> None:
    p = place(quality=(4.2 * 12, 12), hygiene=(3.0 * 4, 4), obs_hygiene=(4, 1))
    ranking = sc.rank([p], req(has_origin=True), BEST, PRIORS, {"p": 450.0})
    e = ranking.items[0].explanation
    assert "estimate, not a walking route" in str(e["distance"])
    assert e["distance_basis"] == "straight_line_estimate"
    assert "not an official inspection" in str(e["hygiene"])
    assert "from 12 food-quality/taste ratings" in str(e["quality"])
    assert "team checklist 4.0/5 from 1 visit" in str(e["hygiene"])
    assert "environment" in str(e["missing"])  # nobody rated it
    assert "2 of 3 priced items cost Tk 80 or less" in str(e["price"])
    no_origin = sc.rank([p], req(), BEST, PRIORS, {}).items[0].explanation
    assert no_origin["distance_basis"] == "none" and "not used" in str(no_origin["distance"])


def test_new_places_are_neither_boosted_nor_buried() -> None:
    established = [place(f"p{i}", overall=(3.6 * 30, 30), quality=(3.6 * 30, 30)) for i in range(3)]
    new = place("zz-new")
    ranking = sc.rank([*established, new], req(), BEST, PRIORS, {})
    scores = {s.place.key: s.score for s in ranking.items}
    assert scores["zz-new"] == pytest.approx(scores["p0"], abs=0.01)
    assert sc.confidence_label(ranking.items[-1].confidence) in ("low", "medium")


def test_typical_place_prior_resists_a_handful_of_ratings() -> None:
    assert sc.prior_mean(0, 0) == sc.FALLBACK_PRIOR
    few_angry = sc.prior_mean(1 * 3, 3)  # three 1-star ratings in the whole institution
    assert few_angry > 2.5  # the "acceptable" bar is not unreachable for everyone
    many = sc.prior_mean(4.2 * 2000, 2000)
    assert many == pytest.approx(4.19, abs=0.02)  # with plenty of data it is the real mean


def test_database_server_defaults_match_the_cohort_defaults() -> None:
    from mealmind_api.modules.engagement.models import UserPreferenceProfile

    cols = UserPreferenceProfile.__table__.c
    for f, w in sc.COHORT_DEFAULT_WEIGHTS.items():
        default = cols[f"weight_{f}"].server_default
        assert default is not None
        assert float(str(default.arg)) == w
    flex = cols["budget_flexibility_pct"].server_default
    assert flex is not None and int(str(flex.arg)) == sc.DEFAULT_FLEXIBILITY_PCT
