"""AI Food Assistant: rule parser and the optional Claude parser with its rule fallback."""

from __future__ import annotations

import importlib.util
import json
from types import SimpleNamespace
from typing import Any

import pytest

from mealmind_api.core.config import Settings
from mealmind_api.modules.assistant import llm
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


# ---- Optional Claude parser --------------------------------------------------------------------


def settings(**extra: Any) -> Settings:
    return Settings(
        _env_file=None,
        environment="test",
        assistant_llm_provider="anthropic",
        anthropic_api_key="test-key",
        **extra,
    )


class FakeMessages:
    def __init__(self, result: Any) -> None:
        self.result = result
        self.calls: list[dict[str, Any]] = []

    def create(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


class FakeClient:
    def __init__(self, result: Any) -> None:
        self.messages = FakeMessages(result)
        self.beta = SimpleNamespace(messages=self.messages)


def reply(data: Any, stop: str = "end_turn") -> SimpleNamespace:
    text = data if isinstance(data, str) else json.dumps(data)
    blocks = [
        SimpleNamespace(type="thinking", thinking=""),
        SimpleNamespace(type="text", text=text),
    ]
    return SimpleNamespace(stop_reason=stop, content=blocks)


FILTERS = {
    "budget_bdt": 80,
    "max_walk_minutes": None,
    "area_slug": "tsc",
    "department": None,
    "my_department": False,
    "dish": "khichuri",
    "health_tags": ["high_protein"],
    "vegetarian_only": False,
    "priority": "cheapest_acceptable",
    "mentions_today": True,
}


def test_llm_filters_are_used_and_validated_against_the_vocabulary() -> None:
    client = FakeClient(reply(FILTERS))
    q, parser = interpret("TSC er kache sasta khichuri", VOCAB, settings(), client)
    assert parser.kind == "llm" and parser.model == "claude-opus-5-5"
    assert (q.budget_bdt, q.area_slug, q.dish, q.priority) == (
        80,
        "tsc",
        "khichuri",
        "cheapest_acceptable",
    )
    assert all(c.matched_text is None for c in q.chips)
    call = client.messages.calls[0]
    assert call["model"] == "claude-opus-5-5" and call["fallbacks"] == "default"
    assert call["messages"] == [{"role": "user", "content": "TSC er kache sasta khichuri"}]
    schema = call["output_config"]["format"]["schema"]
    assert schema["properties"]["area_slug"]["anyOf"][0]["enum"] == [a.slug for a in VOCAB.areas]
    assert "khichuri" in schema["properties"]["dish"]["anyOf"][0]["enum"]
    assert call["output_config"]["effort"] == "low"

    invented = {**FILTERS, "area_slug": "gulshan", "dish": "lobster", "budget_bdt": 1}
    q2 = llm.to_parsed(invented, VOCAB)
    assert (q2.area_slug, q2.dish, q2.budget_bdt) == (None, None, None)


@pytest.mark.parametrize(
    ("result", "reason"),
    [
        (reply(FILTERS, stop="refusal"), "refusal"),
        (reply(FILTERS, stop="max_tokens"), "invalid_output"),
        (reply("not json"), "invalid_output"),
        (reply([1, 2]), "invalid_output"),
        (type("APITimeoutError", (Exception,), {})(), "timeout"),
        (type("RateLimitError", (Exception,), {})(), "rate_limited"),
        (RuntimeError("boom"), "api_error"),
    ],
)
def test_llm_failures_fall_back_to_the_rules(result: Any, reason: str) -> None:
    q, parser = interpret("TSC er kache 80 takar moddhe", VOCAB, settings(), FakeClient(result))
    assert parser.kind == "rules" and parser.fallback_reason == reason
    assert (q.area_slug, q.budget_bdt) == ("tsc", 80)


def test_missing_package_and_disabled_provider() -> None:
    if importlib.util.find_spec("anthropic") is None:
        _q, parser = interpret("cha", VOCAB, settings())
        assert parser.fallback_reason == "package_missing"
    off = Settings(_env_file=None, environment="test")
    _q, parser = interpret("cha", VOCAB, off, FakeClient(RuntimeError("unused")))
    assert parser.kind == "rules" and parser.fallback_reason is None


def test_anthropic_provider_needs_a_key() -> None:
    with pytest.raises(ValueError, match="ANTHROPIC_API_KEY"):
        Settings(_env_file=None, environment="test", assistant_llm_provider="anthropic")


def test_other_models_skip_the_fallback_beta() -> None:
    client = FakeClient(reply(FILTERS))
    interpret("cha", VOCAB, settings(assistant_llm_model="claude-haiku-5-5"), client)
    assert "fallbacks" not in client.messages.calls[0]
