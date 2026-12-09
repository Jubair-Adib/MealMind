"""Codebook for the MealMind DU student food-preference survey (Google Forms export).

Maps the 41 export columns to short codes and every answer option to a stable value. The raw
column order is checked by header text, so a re-ordered export fails loudly instead of
silently mixing up questions. Documented in docs/SURVEY.md §3.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

SURVEY_ID = "du-food-survey-2026"
SURVEY_TITLE = "MealMind – University of Dhaka Student Food Preference Survey"

# Waves are defined by response date (Asia/Dhaka). The feasibility report's pilot analysis
# (21 respondents) used the first 21 responses of wave 1; one more wave-1 response arrived
# later on 1 October 2026.
WAVES: tuple[tuple[str, str, str], ...] = (
    ("wave1", "2026-09-29", "2026-10-01"),
    ("wave2", "2026-12-06", "2026-12-07"),
)
PILOT_REPORT_N = 21

# --- Columns ---------------------------------------------------------------------------------

# code -> header prefix (matched with str.startswith after whitespace normalisation).
COLUMNS: tuple[tuple[str, str], ...] = (
    ("timestamp", "Timestamp"),
    ("name", ""),  # unnamed column holding the respondent's name: dropped on read
    ("department", "2. Department / Institute"),
    ("hall", "3. Hall / Affiliated Hall"),
    ("living", "4. Current living status"),
    ("daytime_area", "5. During a normal university day"),
    ("eat_where", "6. Where do you usually eat"),
    ("goto_place", "7. What is your main"),
    ("nearest_places", "8. What are the nearest food places"),
    ("visit_frequency", "9. How often do you visit"),
    ("choice_reasons", "10. Why do you usually choose"),
    ("rate_taste", "11. How would you rate the taste"),
    ("rate_quality", "12. How would you rate the overall food quality"),
    ("rate_hygiene", "13. How would you rate the hygiene"),
    ("rate_environment", "14. How would you rate the environment"),
    ("rate_service", "15. How would you rate the service"),
    ("rate_value", "16. How would you rate the value for money"),
    ("rate_overall", "17. How satisfied are you overall"),
    ("goto_distance", "18. Approximately how far"),
    ("meal_spend", "19. What is your average cost"),
    ("imp_price", "20. What matters most when choosing a food place? [Price]"),
    ("imp_distance", "20. What matters most when choosing a food place? [Distance]"),
    ("imp_taste", "20. What matters most when choosing a food place? [Taste]"),
    ("imp_food_quality", "20. What matters most when choosing a food place? [Food quality]"),
    ("imp_hygiene", "20. What matters most when choosing a food place? [Hygiene]"),
    ("imp_environment", "20. What matters most when choosing a food place? [Environment]"),
    ("imp_portion", "20. What matters most when choosing a food place? [Portion size]"),
    ("imp_variety", "20. What matters most when choosing a food place? [Food variety]"),
    ("imp_service_speed", "20. What matters most when choosing a food place? [Service speed]"),
    ("imp_reviews", "20. What matters most when choosing a food place? [Reviews/reputation]"),
    ("tradeoff_near_vs_better", "21. If a nearby place is cheap"),
    ("travel_farther", "22. Would you travel farther"),
    ("pay_more", "23. Would you pay more"),
    ("preferred_option", "24. Which option would you personally prefer"),
    ("limited_budget_priority", "25. When your budget is limited"),
    ("similar_price_tiebreak", "26. If two restaurants have similar prices"),
    ("would_use", "27. Would you use an app/web platform"),
    ("wants", "28. What would you like MealMind to help you find"),
    ("styles", "29. Which recommendation style"),
    ("verified_reviews_useful", "30. How useful would verified reviews"),
    ("would_contribute", "31. Would you contribute ratings/reviews"),
)
COLUMN_CODES = tuple(code for code, _ in COLUMNS)
MULTI_SELECT = frozenset({"eat_where", "choice_reasons", "wants", "styles"})
FREE_TEXT = frozenset({"name", "goto_place", "nearest_places"})

# --- Scales ----------------------------------------------------------------------------------

IMPORTANCE_LEVELS: dict[str, int] = {  # Likert 1-5 as asked
    "Not Important": 1,
    "Slightly Important": 2,
    "Moderately Important": 3,
    "Very Important": 4,
    "Extremely Important": 5,
}
IMPORTANCE_ITEMS: dict[str, str] = {
    "imp_price": "Price",
    "imp_distance": "Distance",
    "imp_taste": "Taste",
    "imp_food_quality": "Food quality",
    "imp_hygiene": "Hygiene",
    "imp_environment": "Environment",
    "imp_portion": "Portion size",
    "imp_variety": "Food variety",
    "imp_service_speed": "Service speed",
    "imp_reviews": "Reviews/reputation",
}
# Survey importance items behind each recommendation factor (docs/SURVEY.md §5.1). Portion
# size, variety and service speed have no factor in the weighted engine and are reported only.
FACTOR_ITEMS: dict[str, tuple[str, ...]] = {
    "price": ("imp_price",),
    "distance": ("imp_distance",),
    "quality": ("imp_taste", "imp_food_quality"),
    "hygiene": ("imp_hygiene",),
    "environment": ("imp_environment",),
    "rating": ("imp_reviews",),
}
RATING_ITEMS: dict[str, str] = {
    "rate_taste": "Taste",
    "rate_quality": "Food quality",
    "rate_hygiene": "Hygiene",
    "rate_environment": "Environment & seating",
    "rate_service": "Service",
    "rate_value": "Value for money",
    "rate_overall": "Overall satisfaction",
}


@dataclass(frozen=True)
class Band:
    code: str
    label: str
    upper: int | None  # inclusive upper bound used for defaults; None = open-ended


SPEND_BANDS: dict[str, Band] = {
    "Below ৳50": Band("lt50", "Below Tk 50", 50),
    "৳50–80": Band("50_80", "Tk 50–80", 80),
    "৳81–120": Band("81_120", "Tk 81–120", 120),
    "৳121–180": Band("121_180", "Tk 121–180", 180),
    "৳181–250": Band("181_250", "Tk 181–250", 250),
    "More than ৳250": Band("gt250", "More than Tk 250", None),
}
DISTANCE_BANDS: dict[str, Band] = {
    "Less than 2 minutes walk": Band("lt2", "Under 2 min", 2),
    "2–5 minutes": Band("2_5", "2–5 min", 5),
    "6–10 minutes": Band("6_10", "6–10 min", 10),
    "11–15 minutes": Band("11_15", "11–15 min", 15),
    "16–20 minutes": Band("16_20", "16–20 min", 20),
    "More than 20 minutes": Band("gt20", "More than 20 min", None),
}
# Extra walking minutes a respondent accepts for better food (Q22).
TRAVEL_EXTRA_MIN: dict[str, int] = {
    "No, I normally choose the nearest place": 0,
    "Yes, up to 5 extra minutes": 5,
    "Yes, up to 10 extra minutes": 10,
    "Yes, up to 15 extra minutes": 15,
    "Distance does not matter much if the food is good": 15,  # capped: open-ended answer
}
# Extra taka a respondent would pay for better/more hygienic food (Q23).
PAY_MORE_BDT: dict[str, int] = {
    "No, I mainly prefer cheaper food": 0,
    "Up to ৳20 extra": 20,
    "Up to ৳50 extra": 50,
    "Up to ৳100 extra": 100,
    "More than ৳100 extra if the quality is significantly better": 100,  # capped
}
PAY_MORE_LABELS: dict[str, str] = {
    "No, I mainly prefer cheaper food": "No, prefers cheaper food",
    "Up to ৳20 extra": "Up to Tk 20 more",
    "Up to ৳50 extra": "Up to Tk 50 more",
    "Up to ৳100 extra": "Up to Tk 100 more",
    "More than ৳100 extra if the quality is significantly better": "More than Tk 100 more",
}
WOULD_USE_ORDER = ("Definitely yes", "Probably yes", "Maybe", "Probably not", "Definitely not")
CONTRIBUTE_ORDER = (
    "Yes, regularly",
    "Sometimes",
    "Only if rating takes less than 30 seconds",
    "Probably not",
)
# Q25 answers line up one-to-one with recommendation modes (docs/RECOMMENDATIONS.md §5).
LIMITED_BUDGET_TO_MODE: dict[str, str] = {
    "Good quality within my budget": "best_quality_within_budget",
    "Best amount of food for the price": "best_value",
    "Hygiene even if slightly more expensive": "hygiene_focused",
    "Shortest distance": "closest_acceptable",
    "Lowest possible price": "cheapest_acceptable",
}
# Q25 priority -> demo-generator archetype (modules/demo/generator.py). "Best amount of food
# for the price" weighs price and quality together, which is the generator's "balanced" type.
LIMITED_BUDGET_TO_ARCHETYPE: dict[str, str] = {
    "Good quality within my budget": "quality_seeker",
    "Best amount of food for the price": "balanced",
    "Hygiene even if slightly more expensive": "hygiene_conscious",
    "Shortest distance": "nearby_first",
    "Lowest possible price": "budget_first",
}
# Taka range drawn uniformly inside each spend band by the demo generator.
SPEND_BAND_RANGES: dict[str, tuple[int, int]] = {
    "lt50": (30, 50),
    "50_80": (50, 80),
    "81_120": (85, 120),
    "121_180": (125, 180),
    "181_250": (185, 250),
    "gt250": (255, 350),
}
LIVING_STATUS: dict[str, str] = {
    "Resident student – currently staying in a university hall": "resident",
    "Non-resident – staying outside the university": "non_resident",
    "Day scholar / commute from home": "day_scholar",
}
# Answer options whose wording changed between waves -> one canonical label.
OPTION_ALIASES: dict[str, str] = {
    "Department/Institute canteen": "Department/Institute canteen/tong",
    "Food Price": "Price",
    "“Best food near you”": "Best food near you",
}


def clean_text(value: str) -> str:
    """Trim tabs/whitespace (several exported cells start with a tab) and collapse spaces."""
    return re.sub(r"\s+", " ", value.replace("\t", " ")).strip()


def clean_option(value: str) -> str:
    v = clean_text(value).strip('“”"')
    return OPTION_ALIASES.get(v, v)


# --- Halls and departments --------------------------------------------------------------------

# Survey spelling -> reference name in migration 0009 (public record). Names not listed here
# are kept as reported and flagged for verification (docs/SURVEY.md §6), never invented.
HALL_ALIASES: dict[str, str] = {
    "Shahidullah Hall": "Dr. Muhammad Shahidullah Hall",
    "Sir A. F. Rahman Hall": "A. F. Rahman Hall",
    "Surja Sen Hall": "Masterda Surja Sen Hall",
    "Amar Ekushay Hall": "Amar Ekushey Hall",
    "Kabi Jasimuddin": "Kabi Jasimuddin Hall",
    "Zahurul Haque Hall": "Shaheed Sergeant Zahurul Huq Hall",
    # English name of রোকেয়া হল (OpenStreetMap way 686319396, name:en "Ruqayyah Hall").
    "Ruqayyah Hall": "Rokeya Hall",
}
HALL_NONE = frozenset({"Not affiliated with a hall", "Other"})
DEPARTMENT_ALIASES: dict[str, str] = {
    "Computer Science and Engineering (CSE)": "Computer Science and Engineering",
    "Electical and Electronic Engineering(EEE)": "Electrical and Electronic Engineering",
    "Applied Chemistry and Chemical Engineering(ACCE)": (
        "Applied Chemistry and Chemical Engineering"
    ),
    "Islamic History & Culture": "Islamic History and Culture",
    "Institute Of Education & Research": "Institute of Education and Research",
    "Accounting": "Accounting and Information Systems",
}

# --- Places mentioned (Q7, Q8) -----------------------------------------------------------------
# Free-text place names -> one canonical label. Used ONLY to build the team's field-survey
# priority list (admin). These are real establishments: survey answers are never turned into
# public ratings, reviews or hygiene values for them.


@dataclass(frozen=True)
class PlacePattern:
    label: str
    area_hint: str | None
    pattern: re.Pattern[str]


def _p(label: str, area: str | None, *regexes: str) -> PlacePattern:
    return PlacePattern(label, area, re.compile("|".join(regexes), re.IGNORECASE))


PLACE_PATTERNS: tuple[PlacePattern, ...] = (
    _p("Tong stalls near CSE / Mokarram Bhaban", "Curzon Hall area",
       r"\bcse\b(?! dept)", r"(?<!ti er )\bchipa\b", r"mok+a?r+a?m", r"beside cse",
       r"tong behind cse", r"(?:^|[,;])\s*\"?tong\"?\s*(?:[,;]|$)", r"\"tong\""),
    _p("Pushti canteen / tong", "Curzon Hall area", r"pu?sh?ti"),
    _p("Math canteen", "Curzon Hall area", r"ma(?:t|tc)h\b.{0,6}canteen", r"\bmath\b"),
    _p("Curzon Hall canteen / tong", "Curzon Hall area", r"curzon"),
    _p("Science complex tong", "Curzon Hall area", r"scien(?:ce|tific) (?:complex|tong)"),
    _p("Nutrition institute canteen", "Curzon Hall area", r"nutrition canteen"),
    _p("Shahidullah Hall canteen", "Curzon Hall area",
       r"shahidullah (?:hall )?(?:canteen|extension)",
       r"shahidullah hall(?! extension)\b(?!.*pukur)"),
    _p("Shahidullah Hall pond-side stalls", "Curzon Hall area", r"pukur"),
    _p("Fazlul Huq Muslim Hall canteen", "Curzon Hall area", r"fazlul huq", r"f\.?\s?h\.? hall"),
    _p("Amar Ekushey Hall canteen", "Curzon Hall area", r"amar ekushe?a?y"),
    _p("Hakim Chattar", "Curzon Hall area", r"hakim"),
    _p("Shaheed Minar area food stalls", "Curzon Hall area", r"shahid minar"),
    _p("Street food behind DMC", "Curzon Hall area", r"behind dmc"),
    _p("TSC cafeteria / TSC area", "TSC", r"\btsc\b"),
    _p("Madhur Canteen", "Arts Faculty area", r"madhu"),
    _p("Arts Faculty canteen", "Arts Faculty area", r"arts faculty"),
    _p("FBS canteen", "Business Faculty area", r"\bfbs\b"),
    _p("DU Central Cafeteria", "TSC", r"central cafeteria"),
    _p("Kabi Sufia Kamal Hall canteen", "Nilkhet", r"\bsk canteen"),
    _p("Zahir's canteen", None, r"zah?e?e?ir"),
    _p("Kasem's shop", None, r"kasem"),
    _p("Jagannath Hall canteen", "Palashi", r"jagannath"),
    _p("Bangladesh-Kuwait Maitree Hall canteen", "Nilkhet", r"kuwait"),
    _p("A. F. Rahman Hall canteen", "Nilkhet", r"a\.?\s?f\.? rahman"),
    _p("Nilkhet food shops", "Nilkhet", r"nilkhet"),
    _p("Restaurants in Shahbagh", "Shahbagh", r"shahbag"),
)  # fmt: skip
# Answers that name no specific place (generic or not a place) -> not counted.
PLACE_GENERIC = re.compile(
    r"^(?:hall canteen|my hall canteen|canteen|i skip meals.*|hall canteen ?, ?department/institute"
    r" canteen|other)$",
    re.IGNORECASE,
)


def match_places(text: str) -> tuple[list[str], bool]:
    """Canonical place labels mentioned in ``text`` and whether anything stayed unmatched."""
    t = clean_text(text)
    if not t or PLACE_GENERIC.match(t):
        return [], False
    found = [p.label for p in PLACE_PATTERNS if p.pattern.search(t)]
    return found, not found
