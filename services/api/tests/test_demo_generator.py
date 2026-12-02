"""Synthetic demo generator: determinism, targets, constraints and built-in relationships."""

from __future__ import annotations

import statistics
from dataclasses import replace

import pytest

from mealmind_api.modules.demo import generator as g

HUBS = {
    "tsc": (23.731810, 90.396173),
    "nilkhet": (23.732936, 90.386085),
    "palashi": (23.727076, 90.389338),
    "shahbagh": (23.737336, 90.396172),
    "azimpur": (23.725295, 90.383464),
    "chankharpul": (23.723134, 90.399890),
    "bakshibazar": (23.721822, 90.394966),
    "katabon": (23.737647, 90.388938),
    "doel-chattar": (23.727976, 90.400304),
    "arts-faculty": (23.734232, 90.392792),
    "science-library": (23.728360, 90.399253),
    "charukola": (23.735720, 90.395253),
}
REFERENCE = g.Reference(
    areas=(
        *(g.RefArea(slug, slug.title(), "landmark", lat, lon) for slug, (lat, lon) in HUBS.items()),
        g.RefArea("hall-a", "Hall A", "residential_hall", 23.7290, 90.3907, "Hall A"),
        g.RefArea("hall-r", "Rokeya Hall", "residential_hall", 23.7325, 90.3949, "Rokeya Hall"),
    ),
    units=(g.RefUnit("CSE", "Computer Science and Engineering"), g.RefUnit("ECON", "Economics")),
    halls=(
        g.RefHall("Hall A", "HA", "hall-a", False),
        g.RefHall("Rokeya Hall", "RH", "hall-r", True),
    ),
)


@pytest.fixture(scope="module")
def world() -> g.DemoWorld:
    return g.generate(REFERENCE)


def test_targets_are_met_exactly(world: g.DemoWorld) -> None:
    counts = world.counts()
    assert counts["places"] == 80
    assert counts["menu_items"] == 600
    assert counts["students"] == counts["preference_profiles"] == 250
    assert counts["reviews"] == 2000
    assert counts["interactions"] == 0  # generated in the recommendation/ML phases
    assert len({p.category for p in world.places}) == 6
    assert len({p.area_slug for p in world.places}) == 12


def test_generation_is_deterministic_and_seed_sensitive(world: g.DemoWorld) -> None:
    again = g.generate(REFERENCE)
    assert again.content_hash() == world.content_hash()
    assert g.generate(REFERENCE, seed=7).content_hash() != world.content_hash()


def test_stages_use_independent_random_streams() -> None:
    a = g.stage_rng(1, "places").random()
    assert a == g.stage_rng(1, "places").random()
    assert a != g.stage_rng(1, "menus").random()


def test_records_respect_database_rules(world: g.DemoWorld) -> None:
    for p in world.places:
        assert 23.66 <= p.latitude <= 23.80 and 90.33 <= p.longitude <= 90.46
        assert not any(b in p.name.lower() for b in g.REAL_NAME_BLOCKLIST)
        assert "[DEV]" not in p.name
    assert len({p.name for p in world.places}) == len(world.places)
    for item in world.menu_items:
        if item.current_price_bdt is not None:
            assert 1 <= item.current_price_bdt <= 100_000
            assert item.history and item.history[-1].price_bdt == item.current_price_bdt
            times = [h.observed_at for h in item.history]
            assert times == sorted(times)
    keys = {(i.place_ref, i.name) for i in world.menu_items}
    assert len(keys) == len(world.menu_items)  # unique (place, name)
    for s in world.students:
        assert abs(sum(s.weights.values()) - 1) <= 0.005
        assert all(0 <= w <= 1 for w in s.weights.values())
        assert s.email.endswith("@demo.mealmind.test")
    pairs = {(r.student_ref, r.place_ref) for r in world.reviews}
    assert len(pairs) == len(world.reviews)  # one review per student per place
    for r in world.reviews:
        assert 1 <= r.rating_overall <= 5 and 1 <= r.rating_food_quality <= 5
        assert r.visited_on <= world.as_of
    for report in world.reports:
        review = next(r for r in world.reviews if r.ref == report.review_ref)
        assert report.reporter_ref != review.student_ref


def test_prices_are_student_friendly(world: g.DemoWorld) -> None:
    stats = g.summary_statistics(world)
    assert stats["price_bdt"]["share_at_or_below_80"] >= 0.7
    by_cat = stats["median_price_by_category"]
    assert by_cat["tong-shop"] < by_cat["canteen"] < by_cat["restaurant"]


def test_relationships_are_not_independent_noise(world: g.DemoWorld) -> None:
    places = {p.ref: p for p in world.places}
    published = [r for r in world.reviews if r.status == "published"]
    # Higher latent quality -> higher food-quality ratings.
    good = [r.rating_food_quality for r in published if places[r.place_ref].quality > 0.7]
    poor = [r.rating_food_quality for r in published if places[r.place_ref].quality < 0.45]
    assert statistics.mean(good) > statistics.mean(poor) + 0.8
    # Hygiene ratings follow latent hygiene; street food is rated less hygienic than cafés.
    hyg = {
        cat: [
            r.rating_hygiene
            for r in published
            if r.rating_hygiene is not None and places[r.place_ref].category == cat
        ]
        for cat in ("street-food", "cafe")
    }
    assert statistics.mean(hyg["cafe"]) > statistics.mean(hyg["street-food"])
    # Budget-first students mostly review cheaper places than quality seekers do.
    medians = g.place_median_price(world)
    students = {s.ref: s for s in world.students}

    def mean_price(archetype: str) -> float:
        return statistics.mean(
            medians.get(r.place_ref, 0)
            for r in world.reviews
            if students[r.student_ref].archetype == archetype
        )

    assert mean_price("budget_first") < mean_price("quality_seeker")


def test_reference_without_hubs_is_rejected() -> None:
    broken = replace(REFERENCE, areas=REFERENCE.areas[:3])
    with pytest.raises(ValueError, match="hubs"):
        g.generate(broken)
