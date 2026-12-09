"""AI Food Assistant: rule parser and the optional Claude parser with its rule fallback."""

from __future__ import annotations

import pytest

from mealmind_api.modules.assistant import parser as p
from mealmind_api.modules.assistant.service import dish_terms, interpret

VOCAB = p.Vocabulary(
    areas=(
        p.AreaTerm("tsc", "TSC (Teacher-Student Centre)"),
        p.AreaTerm("nilkhet", "Nilkhet"),
        p.AreaTerm("hall-rokeya-hall", "Rokeya Hall"),
        p.AreaTerm("doel-chattar", "Doel Chattar"),
        p.AreaTerm("hall-shaheed-sergeant-zahurul-huq-hall", "Shaheed Sergeant Zahurul Huq Hall"),
        p.AreaTerm("hall-amar-ekushey-hall", "Amar Ekushey Hall"),
    ),
    departments=(
        p.DepartmentTerm(1, "CSE", "Computer Science and Engineering"),
        p.DepartmentTerm(2, "NE", "Nuclear Engineering"),
    ),
    dish_words=frozenset({"faluda", "khichuri", "egg", "hall", "lunch", "with", "tea"}),
)


def parse(text: str) -> p.ParsedQuery:
    return p.parse(text, VOCAB)


def test_the_four_feature_examples() -> None:
    a = parse("TSC er ashepashe ৮০ takar moddhe bhalo khabar dekhao")
    assert (a.area_slug, a.budget_bdt, a.dish, a.priority) == ("tsc", 80, None, None)

    b = parse("Ami CSE department-e achhi, ৫ minuter moddhe kothay khete pari?")
    assert (b.department_id, b.max_walk_minutes, b.budget_bdt) == (1, 5, None)

    c = parse("১০০ takar moddhe beshi protein kothay pabo?")
    assert (c.budget_bdt, c.health_tags) == (100, ("high_protein",))

    d = parse("Ajke khichuri kothay pawa jabe?")
    assert (d.dish, d.mentions_today, d.budget_bdt) == ("khichuri", True, None)


@pytest.mark.parametrize(
    ("text", "budget", "walk"),
    [
        ("৮০ টাকার মধ্যে", 80, None),
        ("Tk 120", 120, None),
        ("under 150 please", 150, None),
        ("budget 90", 90, None),
        ("৳70", 70, None),
        ("60 er moddhe", 60, None),
        ("pach minute", None, 5),
        ("দশ মিনিটের মধ্যে", None, 10),
        ("10 min, 80 tk", 80, 10),
        ("5 taka", None, None),  # outside Tk 10-5000: ignored with a note
        ("90 minutes", None, None),  # outside 1-60 min
        ("CSE 21 batch", None, None),  # a bare number is not a budget
    ],
)
def test_budget_and_walking_numbers(text: str, budget: int | None, walk: int | None) -> None:
    q = parse(text)
    assert (q.budget_bdt, q.max_walk_minutes) == (budget, walk)


def test_out_of_range_numbers_are_explained() -> None:
    assert parse("5 taka").notes == ["Ignored a budget of Tk 5 (allowed: Tk 10-5000)."]
    assert "walking limit" in parse("90 min").notes[0]


@pytest.mark.parametrize(
    ("text", "slug"),
    [
        ("টিএসসির কাছে", "tsc"),
        ("nilkhete", "nilkhet"),
        ("নীলক্ষেতে", "nilkhet"),
        ("Teacher-Student Centre", "tsc"),
        ("rokeya hall theke", "hall-rokeya-hall"),
        ("doel chottor", "doel-chattar"),
        ("Zahurul Haque Hall er kache", "hall-shaheed-sergeant-zahurul-huq-hall"),  # survey
        ("amar ekushay hall", "hall-amar-ekushey-hall"),  # spelling from the survey
        ("Ruqayyah Hall er pashe", "hall-rokeya-hall"),  # English name of Rokeya Hall
        ("dhanmondi", None),  # unknown places are never guessed
    ],
)
def test_areas_come_from_the_vocabulary(text: str, slug: str | None) -> None:
    assert parse(text).area_slug == slug


def test_departments_short_codes_and_my_department() -> None:
    assert parse("cse er pashe").department_id == 1
    assert parse("Computer Science and Engineering").department_id == 1
    assert parse("ne kothay").department_id is None  # 2-letter code needs "department"
    assert parse("NE department").department_id == 2
    mine = parse("amar department er kache")
    assert mine.my_department and mine.department_id is None


@pytest.mark.parametrize(
    ("text", "dish"),
    [
        ("খিচুড়ি", "khichuri"),
        ("khichudi khabo", "khichuri"),
        ("চা খাবো", "cha"),
        ("আমি চাই", None),  # চা is a whole word, not the start of চাই
        ("dim paratha", "egg"),
        ("faluda", "faluda"),  # a word from the database menu
        ("hall lunch", None),  # generic menu words are not dishes
        ("kacchi biryani", "kacchi"),  # the first dish mentioned
    ],
)
def test_dishes(text: str, dish: str | None) -> None:
    assert parse(text).dish == dish


def test_tags_vegetarian_and_priority() -> None:
    q = parse("sasta healthy niramish kichu, kom tel")
    assert q.health_tags == ("less_oily", "balanced")
    assert q.vegetarian is True and q.priority == "cheapest_acceptable"
    assert parse("sobcheye kache").priority == "closest_acceptable"
    assert parse("TSC er kache").priority is None  # "near X" names a start, not a mode
    assert parse("porishkar jayga").priority == "hygiene_focused"
    assert parse("bhalo khabar").is_empty


def test_chips_show_the_words_they_came_from_and_parsing_is_deterministic() -> None:
    text = "TSC er ashepashe ৮০ takar moddhe"
    q = parse(text)
    assert [(c.field, c.value, c.matched_text) for c in q.chips] == [
        ("budget_bdt", "Tk 80 or less", "80 takar"),
        ("area", "TSC (Teacher-Student Centre)", "tsc"),
    ]
    assert parse(text) == q


def test_dish_terms_are_latin_whole_words() -> None:
    assert dish_terms("cha") == ["cha", "chaa", "tea"]
    assert dish_terms("faluda") == ["faluda"]
    assert dish_terms("fried rice") == ["fried rice"]


# ---- No external AI service ----------------------------------------------------------------


def test_interpret_uses_only_the_local_rules() -> None:
    q, parser = interpret("TSC er kache sasta khichuri", VOCAB)
    assert parser.kind == "rules" and parser.model is None and parser.fallback_reason is None
    assert q == parse("TSC er kache sasta khichuri")


def test_no_external_llm_client_or_settings_remain() -> None:
    import importlib.util

    from mealmind_api.core.config import Settings

    assert importlib.util.find_spec("mealmind_api.modules.assistant.llm") is None
    fields = set(Settings.model_fields)
    assert not {f for f in fields if "anthropic" in f or "llm" in f}
