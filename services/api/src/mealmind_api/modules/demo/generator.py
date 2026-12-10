"""Deterministic synthetic demonstration dataset for MealMind (pure Python, no database).

Every number here is an ENGINEERING ASSUMPTION chosen to look plausible around the University
of Dhaka -- not survey results and not measurements. See docs/SYNTHETIC_DATA.md.

Design
------
* A seeded ``random.Random`` per stage (``seed`` + stage name), so changing one stage never
  shifts another stage's draws, and the same (seed, version, reference data) always gives the
  same world (verified by ``content_hash``).
* A latent "world model" links the observable data: each place has hidden quality, hygiene,
  environment, price level and popularity; each student has a budget, an archetype and
  preference weights. Which places a student reviews depends on distance from their hall,
  affordability and popularity; the ratings they give depend on the place's latent attributes,
  their own priorities and a personal harshness bias -- not independent uniform noise.
* Real geography (DU halls, departments, neighbourhood reference points) is an INPUT; every
  generated business, person, menu, price, rating and review is fictional.
* Recommendation interactions (~10,000) are deliberately NOT generated here: their labels
  depend on the recommendation phase's design. ``StageRegistry`` documents where that stage
  plugs in, and ``latent_utility`` exposes the ground truth it will use.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from mealmind_api.modules.survey import summary as survey_summary

GENERATOR_VERSION = "1.1.0"  # 1.1.0: student mix calibrated on the DU survey (51 respondents)
DEFAULT_SEED = 20261201
# Fixed reference date: timestamps are relative to it, never to "now" (reproducibility).
DEFAULT_AS_OF = date(2026, 11, 30)


@dataclass(frozen=True)
class Targets:
    places: int = 80
    menu_items: int = 600
    students: int = 250
    reviews: int = 2000
    preference_profiles: int = 250
    # Prepared for the recommendation/ML phases; generated there, not here.
    interactions: int = 10_000


# ---- Reference input (real, public geography loaded from the database) --------------------


@dataclass(frozen=True)
class RefArea:
    slug: str
    name: str
    kind: str
    latitude: float
    longitude: float
    hall_name: str | None = None


@dataclass(frozen=True)
class RefUnit:
    short_name: str
    name: str


@dataclass(frozen=True)
class RefHall:
    name: str
    short_name: str
    area_slug: str | None  # campus area with a reference point, if any
    women_only: bool


@dataclass(frozen=True)
class Reference:
    areas: tuple[RefArea, ...]
    units: tuple[RefUnit, ...]
    halls: tuple[RefHall, ...]


WOMEN_HALLS = {
    "Rokeya Hall",
    "Shamsun Nahar Hall",
    "Kabi Sufia Kamal Hall",
    "Bangladesh-Kuwait Maitree Hall",
}
# The 12 demo hubs where fictional places are placed (real neighbourhood reference points).
HUB_SLUGS = (
    "tsc",
    "nilkhet",
    "palashi",
    "shahbagh",
    "azimpur",
    "chankharpul",
    "bakshibazar",
    "katabon",
    "doel-chattar",
    "arts-faculty",
    "science-library",
    "charukola",
)

# ---- Generated records ------------------------------------------------------------------------


@dataclass
class GPlace:
    ref: str
    name: str
    category: str
    area_slug: str
    latitude: float
    longitude: float
    address: str
    contact_phone: str | None
    opening_hours: str
    description: str
    status: str
    # latent ground truth (0..1), kept for later phases; never shown as data
    quality: float
    hygiene: float
    environment: float
    price_level: float
    popularity: float


@dataclass
class GPrice:
    price_bdt: int
    observed_at: datetime
    verified: bool


@dataclass
class GMenuItem:
    ref: str
    place_ref: str
    name: str
    meal_category: str
    is_vegetarian: bool | None
    is_available: bool
    current_price_bdt: int | None
    history: list[GPrice]


@dataclass
class GObservation:
    ref: str
    place_ref: str
    observed_at: datetime
    hygiene_rating: int
    environment_rating: int
    handwashing_available: bool
    drinking_water_visible: bool
    seating_available: bool
    shaded_or_indoor: bool


@dataclass
class GStudent:
    ref: str
    email: str
    display_name: str
    unit_short: str
    hall_name: str | None
    residency: str
    admission_session: str
    home_area_slug: str
    archetype: str
    budget_bdt: int
    max_walk_minutes: int
    vegetarian_only: bool
    weights: dict[str, float]
    harshness: float
    simulated_verified: bool
    created_at: datetime


@dataclass
class GReview:
    ref: str
    student_ref: str
    place_ref: str
    rating_overall: int
    rating_taste: int | None
    rating_food_quality: int
    rating_hygiene: int | None
    rating_environment: int | None
    rating_value: int | None
    comment: str | None
    visited_on: date
    created_at: datetime
    status: str  # published | withdrawn | hidden


@dataclass
class GReport:
    ref: str
    review_ref: str
    reporter_ref: str
    reason: str
    status: str  # open | dismissed | actioned
    created_at: datetime


@dataclass
class DemoWorld:
    seed: int
    version: str
    as_of: date
    places: list[GPlace] = field(default_factory=list)
    menu_items: list[GMenuItem] = field(default_factory=list)
    observations: list[GObservation] = field(default_factory=list)
    students: list[GStudent] = field(default_factory=list)
    reviews: list[GReview] = field(default_factory=list)
    reports: list[GReport] = field(default_factory=list)

    def counts(self) -> dict[str, int]:
        return {
            "places": len(self.places),
            "menu_items": len(self.menu_items),
            "price_observations": sum(len(i.history) for i in self.menu_items),
            "field_observations": len(self.observations),
            "students": len(self.students),
            "preference_profiles": len(self.students),
            "reviews": len(self.reviews),
            "reports": len(self.reports),
            "interactions": 0,
        }

    def content_hash(self) -> str:
        payload = json.dumps(asdict(self), sort_keys=True, default=str).encode()
        return hashlib.sha256(payload).hexdigest()


# ---- Vocabulary (fictional names; checked against a blocklist of well-known real places) --------

CATEGORY_PLAN = {  # category -> number of places (sums to Targets.places)
    "canteen": 14,
    "hall-dining": 10,
    "restaurant": 14,
    "cafe": 12,
    "tong-shop": 14,
    "street-food": 16,
}
NAME_WORDS = (
    "Shapla", "Bokul", "Kadam", "Shimul", "Palash", "Hasnahena", "Kamini", "Shiuli", "Chaya",
    "Megh", "Nodi", "Padma", "Jamuna", "Meghna", "Surma", "Karnaphuli", "Dhaleshwari", "Ichamati",
    "Shonali", "Rupali", "Akash", "Jonaki", "Prova", "Sraboni", "Basonto", "Ashar", "Falgun",
    "Choitro", "Ekota", "Bondhu", "Adda", "Mitali", "Shotodol", "Kingshuk", "Dolonchapa",
    "Golpata", "Nilachol", "Sandhya", "Bhorer Alo", "Saanjh", "Notun", "Matir", "Shabuj",
    "Lal Golap", "Kolapata", "Taal Gach", "Kachari", "Ghashphul", "Doyel", "Moyna",
)  # fmt: skip
SUFFIX = {
    "canteen": ("Canteen", "Khabar Ghor", "Bhojon Bilash", "Student Canteen"),
    "hall-dining": ("Dining Room", "Mess", "Dining Hall"),
    "restaurant": ("Restaurant", "Kitchen", "Rannaghor", "Bistro"),
    "cafe": ("Café", "Coffee House", "Tea Room", "Café & Books"),
    "tong-shop": ("Tea Stall", "Cha Corner", "Tong", "Cha Ghor"),
    "street-food": ("Fuchka Corner", "Jhalmuri Cart", "Chotpoti Stall", "Snacks Corner"),
}
# Well-known real Dhaka food businesses: a generated name must not contain these.
REAL_NAME_BLOCKLIST = (
    "madhur", "star", "sultan", "haji", "nanna", "fakhruddin", "kacchi bhai", "chillox",
    "takeout", "kfc", "pizza hut", "dominos", "bfc", "helvetia", "nirob", "beauty lacchi",
    "mama", "hotel al razzak", "al razzak", "bismillah", "dhaba", "north end", "gloria jean",
)  # fmt: skip

# item name, meal category, base price (Tk), vegetarian (None = unknown)
ITEMS: dict[str, tuple[tuple[str, str, int, bool | None], ...]] = {
    "breakfast": (
        ("Paratha", "breakfast", 10, True), ("Ruti", "breakfast", 8, True),
        ("Dal", "breakfast", 15, True), ("Egg fry", "breakfast", 20, False),
        ("Aloo paratha & dal", "breakfast", 40, True),
        ("Khichuri with egg", "breakfast", 50, False),
        ("Halwa", "breakfast", 15, True), ("Dim-paratha", "breakfast", 30, False),
    ),
    "rice": (
        ("Bhuna khichuri", "rice-meals", 60, False), ("Chicken khichuri", "rice-meals", 80, False),
        ("Beef tehari", "rice-meals", 120, False), ("Mutton kacchi", "rice-meals", 220, False),
        ("Morog polao", "rice-meals", 150, False), ("Rice, dal & bhaji", "rice-meals", 45, True),
        ("Fish curry with rice", "rice-meals", 80, False),
        ("Chicken curry with rice", "rice-meals", 90, False),
        ("Beef curry with rice", "rice-meals", 140, False),
        ("Bhorta platter", "rice-meals", 50, True),
        ("Egg curry with rice", "rice-meals", 60, False),
        ("Vegetable khichuri", "rice-meals", 45, True),
    ),
    "snacks": (
        ("Singara", "snacks", 10, True), ("Samosa", "snacks", 15, True),
        ("Puri", "snacks", 10, True),
        ("Aloo chop", "snacks", 10, True), ("Beguni", "snacks", 10, True),
        ("Chicken roll", "snacks", 60, False), ("Vegetable roll", "snacks", 30, True),
        ("Piyaju", "snacks", 10, True), ("Egg chop", "snacks", 25, False),
    ),
    "street": (
        ("Fuchka", "snacks", 50, True), ("Chotpoti", "snacks", 45, True),
        ("Jhalmuri", "snacks", 30, True), ("Doi fuchka", "snacks", 60, True),
        ("Velpuri", "snacks", 30, True), ("Chicken chaap", "fast-food", 90, False),
        ("Shik kabab", "fast-food", 70, False), ("Corn cup", "snacks", 40, True),
    ),
    "fast": (
        ("Chicken burger", "fast-food", 130, False), ("Fried chicken", "fast-food", 150, False),
        ("Club sandwich", "fast-food", 120, False), ("Chicken shawarma", "fast-food", 120, False),
        ("French fries", "fast-food", 80, True), ("Chowmein", "fast-food", 110, False),
        ("Pasta", "fast-food", 160, False), ("Pizza slice", "fast-food", 150, False),
    ),
    "drinks": (
        ("Cha", "beverages", 10, True), ("Dud cha", "beverages", 15, True),
        ("Malai cha", "beverages", 30, True), ("Lebu cha", "beverages", 10, True),
        ("Coffee", "beverages", 40, True), ("Cold coffee", "beverages", 90, True),
        ("Lassi", "beverages", 50, True), ("Fresh lime soda", "beverages", 40, True),
        ("Mineral water", "beverages", 20, True), ("Borhani", "beverages", 40, True),
    ),
    "sweets": (
        ("Rosogolla", "sweets-desserts", 15, True), ("Mishti doi", "sweets-desserts", 40, True),
        ("Firni", "sweets-desserts", 40, True), ("Faluda", "sweets-desserts", 120, True),
        ("Pitha", "sweets-desserts", 20, True), ("Jilapi", "sweets-desserts", 10, True),
        ("Shemai", "sweets-desserts", 30, True),
    ),
}  # fmt: skip
MENU_PLAN = {  # category -> (pools, min items, max items)
    "canteen": (("breakfast", "rice", "snacks", "drinks"), 8, 10),
    "hall-dining": (("breakfast", "rice", "drinks"), 6, 8),
    "restaurant": (("rice", "fast", "drinks", "sweets"), 9, 12),
    "cafe": (("fast", "snacks", "drinks", "sweets"), 7, 9),
    "tong-shop": (("drinks", "snacks"), 4, 6),
    "street-food": (("street", "drinks"), 4, 6),
}
# Latent profile per category: (quality, hygiene, environment, price level) means.
CATEGORY_PROFILE = {
    "canteen": (0.55, 0.55, 0.50, 0.95),
    "hall-dining": (0.45, 0.50, 0.40, 0.75),
    "restaurant": (0.72, 0.70, 0.70, 1.35),
    "cafe": (0.65, 0.72, 0.80, 1.30),
    "tong-shop": (0.50, 0.40, 0.30, 0.85),
    "street-food": (0.62, 0.35, 0.25, 0.90),
}
HOURS = {
    "canteen": ("Sat-Thu 7:30-21:00", "Daily 7:00-22:00"),
    "hall-dining": ("Daily 7:00-10:00, 13:00-15:00, 20:00-22:00",),
    "restaurant": ("Daily 11:00-23:00", "Daily 12:00-23:30"),
    "cafe": ("Daily 9:00-22:00", "Sat-Thu 10:00-23:00"),
    "tong-shop": ("Daily 6:00-24:00", "Daily 6:30-23:00"),
    "street-food": ("Daily 15:00-22:00", "Daily 16:00-23:00"),
}
DESCRIPTIONS = {
    "canteen": "Busy student canteen with set meals and snacks.",
    "hall-dining": "Simple dining room serving fixed daily meals.",
    "restaurant": "Sit-down restaurant popular for biryani and curries.",
    "cafe": "Café with coffee, light meals and space to study.",
    "tong-shop": "Roadside tea stall with snacks.",
    "street-food": "Street-food stall, best in the evening.",
}
FEMALE_NAMES = (
    "Nusrat", "Farhana", "Tasnim", "Sadia", "Raisa", "Mehjabin", "Anika", "Lamia", "Sumaiya",
    "Tahmina", "Jannatul", "Nabila", "Rumana", "Afsana", "Ishrat", "Maliha", "Sharmin", "Tanzila",
    "Priyanka", "Ritu", "Shreya", "Moumita", "Tanjila", "Fariha", "Labiba", "Nazia", "Orpita",
)  # fmt: skip
MALE_NAMES = (
    "Tanvir", "Rafiul", "Sakib", "Mahmudul", "Arif", "Rakib", "Imran", "Fahim", "Shuvo", "Nayeem",
    "Rifat", "Sabbir", "Ashik", "Mehedi", "Tamim", "Shohag", "Anik", "Riyad", "Zahid", "Arnab",
    "Sourav", "Pritom", "Joy", "Rashed", "Faisal", "Nahid", "Sajid", "Ehsan", "Rony",
)  # fmt: skip
LAST_NAMES = (
    "Ahmed", "Jahan", "Hasan", "Afrin", "Islam", "Akter", "Rahman", "Hossain", "Karim",
    "Chowdhury", "Sultana", "Kabir", "Alam", "Sarker", "Talukder", "Uddin",
)  # fmt: skip
HUB_ADDRESSES: dict[str, tuple[str, ...]] = {
    "tsc": ("Hakim Chattar Side, TSC, Dhaka University", "TSC Corner Walkway, Dhaka University"),
    "nilkhet": ("Fuller Road & Nilkhet Crossing, Dhaka", "Nilkhet Book Market Lane, Dhaka"),
    "palashi": ("Palashi Mor, Near Zahurul Huq Hall, DU", "Palashi Bazar Road, Dhaka"),
    "shahbagh": ("Shahbagh Mor, Near Public Library, Dhaka", "Shahbagh Footover Side, Dhaka"),
    "azimpur": ("Azimpur Road, Near Home Economics, Dhaka", "Azimpur Bus Stand Side, Dhaka"),
    "chankharpul": (
        "Chankharpul Mor, Near Shahidullah Hall, Dhaka",
        "Chankharpul Bazar Road, Dhaka",
    ),
    "bakshibazar": ("Bakshibazar Mor, Dhaka 1211", "Bakshibazar Lane, Near DU South"),
    "katabon": ("Katabon Mosque Road, Near DU Campus", "Katabon Crossing, Dhaka 1000"),
    "doel-chattar": ("Curzon Hall & Doyel Chattar Crossing, DU", "Fazlul Huq Muslim Hall Road, DU"),
    "arts-faculty": ("Arts Building (Kala Bhaban) West Arcade, DU", "Aparajeyo Bangla Walkway, DU"),
    "science-library": (
        "Science Annex Road, Opposite Curzon Hall, DU",
        "Shahidullah Hall Gate Side, DU",
    ),
    "charukola": ("Charukola Gate Side, Shahbagh Road, DU", "Faculty of Fine Arts Walkway, DU"),
}
# archetype -> (share before survey calibration, weight centre, budget range Tk before
# calibration). Since 1.1.0 the shares, budgets, walking limits and residency are drawn from the
# survey summary's `demo_calibration` block (_survey_mix); the weight centres stay design values.
ARCHETYPES = {
    "budget_first": (0.34, {"price": 0.40, "distance": 0.20, "quality": 0.15, "hygiene": 0.10,
                            "environment": 0.05, "rating": 0.10}, (50, 80)),
    "nearby_first": (0.22, {"price": 0.20, "distance": 0.40, "quality": 0.15, "hygiene": 0.10,
                            "environment": 0.05, "rating": 0.10}, (60, 100)),
    "quality_seeker": (0.18, {"price": 0.10, "distance": 0.10, "quality": 0.40, "hygiene": 0.15,
                              "environment": 0.10, "rating": 0.15}, (100, 220)),
    "hygiene_conscious": (0.14, {"price": 0.15, "distance": 0.15, "quality": 0.15,
                                 "hygiene": 0.40, "environment": 0.05, "rating": 0.10},
                          (70, 150)),
    "balanced": (0.12, {"price": 0.20, "distance": 0.20, "quality": 0.20, "hygiene": 0.15,
                        "environment": 0.10, "rating": 0.15}, (70, 140)),
}  # fmt: skip
WEIGHT_KEYS = ("price", "distance", "quality", "hygiene", "environment", "rating")
POSITIVE = (
    "Best {item} right after morning classes on campus.",
    "Tasty {item} and quick service between lectures.",
    "My usual spot around DU for {item}, fair student pricing.",
    "Clean enough and the {item} is always served fresh.",
    "Worth the walk from the hall for their {item}.",
    "Friendly staff, {item} was piping hot.",
)  # fmt: skip
MIXED = (
    "Crowded during lunch hours, great {item} for the price.",
    "Decent {item}, though seating fills up fast at noon.",
    "Price went up a bit recently; {item} is still solid.",
    "Average {item}. Convenient if you are near the faculty.",
)  # fmt: skip
NEGATIVE = (
    "{item} was cold and overpriced.", "Not very clean, would not order {item} again.",
    "Long wait and the {item} was bland.", "Too expensive for what you get.",
)  # fmt: skip

# ---- Helpers -------------------------------------------------------------------------------------


def stage_rng(seed: int, stage: str) -> random.Random:
    digest = hashlib.sha256(f"{seed}:{stage}".encode()).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))  # noqa: S311 - not security


def clamp(value: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, value))


def offset_point(lat: float, lon: float, meters: float, bearing: float) -> tuple[float, float]:
    """Point ``meters`` away on ``bearing`` (radians); small-distance approximation."""
    dlat = meters * math.cos(bearing) / 111_320
    dlon = meters * math.sin(bearing) / (111_320 * math.cos(math.radians(lat)))
    return round(lat + dlat, 6), round(lon + dlon, 6)


def distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6_371_008.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (
        math.sin((p2 - p1) / 2) ** 2
        + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    )
    return 2 * r * math.asin(math.sqrt(a))


def round_price(value: float) -> int:
    if value < 20:
        return max(5, round(value))
    return max(5, int(round(value / 5) * 5))


def at(day: date, rng: random.Random, start_hour: int = 8, end_hour: int = 21) -> datetime:
    """A deterministic time on ``day`` (Asia/Dhaka local hours, stored as UTC: -6 h)."""
    hour = rng.randint(start_hour, end_hour)
    return datetime.combine(day, time(hour, rng.choice((0, 10, 20, 30, 40, 50))), UTC) - timedelta(
        hours=6
    )


def to_rating(score: float) -> int:
    return int(clamp(round(score), 1, 5))


# ---- Stages --------------------------------------------------------------------------------------


def _places(world: DemoWorld, ref: Reference, targets: Targets) -> None:
    rng = stage_rng(world.seed, "places")
    detail_rng = stage_rng(world.seed, "place_details")
    hubs = [a for a in ref.areas if a.slug in HUB_SLUGS]
    if len(hubs) < len(HUB_SLUGS):
        raise ValueError("Reference areas are missing demo hubs; run the 0009 migration.")
    hubs.sort(key=lambda a: HUB_SLUGS.index(a.slug))
    plan = dict(CATEGORY_PLAN)
    if sum(plan.values()) != targets.places:
        scale = targets.places / sum(plan.values())
        plan = {k: max(1, round(v * scale)) for k, v in plan.items()}
    used: set[str] = set()
    n = 0
    for category, count in plan.items():
        q0, h0, e0, p0 = CATEGORY_PROFILE[category]
        for _ in range(count):
            n += 1
            for _attempt in range(200):
                name = f"{rng.choice(NAME_WORDS)} {rng.choice(SUFFIX[category])}"
                lowered = name.lower()
                if name not in used and not any(b in lowered for b in REAL_NAME_BLOCKLIST):
                    break
            else:  # pragma: no cover - vocabulary is large enough
                name = f"{name} {n}"
            used.add(name)
            hub = hubs[(n * 7 + rng.randrange(len(hubs))) % len(hubs)]
            lat, lon = offset_point(
                hub.latitude, hub.longitude, rng.uniform(40, 380), rng.uniform(0, 2 * math.pi)
            )
            quality = clamp(rng.gauss(q0, 0.13), 0.05, 0.98)
            # Hygiene correlates with price level and quality (cleaner places cost more).
            price_level = clamp(rng.gauss(p0, 0.12), 0.6, 1.8)
            hygiene = clamp(rng.gauss(h0 + 0.25 * (price_level - 1) + 0.2 * (quality - 0.5), 0.12))
            environment = clamp(rng.gauss(e0 + 0.2 * (price_level - 1), 0.12))
            popularity = clamp(rng.betavariate(2, 3) + 0.25 * quality, 0.05, 1)
            status = "temporarily_closed" if rng.random() < 0.04 else "active"
            prefix = detail_rng.choice(("710", "810", "910", "610", "510"))
            phone = (
                f"+880 1{prefix}-{detail_rng.randint(100000, 999999)}"
                if category != "street-food" or detail_rng.random() < 0.35
                else None
            )
            world.places.append(
                GPlace(
                    ref=f"DEMO-P{n:03d}",
                    name=name,
                    category=category,
                    area_slug=hub.slug,
                    latitude=lat,
                    longitude=lon,
                    address=detail_rng.choice(HUB_ADDRESSES[hub.slug]),
                    contact_phone=phone,
                    opening_hours=rng.choice(HOURS[category]),
                    description=DESCRIPTIONS[category],
                    status=status,
                    quality=round(quality, 4),
                    hygiene=round(hygiene, 4),
                    environment=round(environment, 4),
                    price_level=round(price_level, 4),
                    popularity=round(popularity, 4),
                )
            )


def _menus(world: DemoWorld, targets: Targets) -> None:
    rng = stage_rng(world.seed, "menus")
    sizes = []
    for place in world.places:
        _pools, lo, hi = MENU_PLAN[place.category]
        sizes.append(rng.randint(lo, hi))
    # Nudge sizes so the total matches the target (deterministically).
    i = 0
    while sum(sizes) != targets.menu_items and i < 10_000:
        j = i % len(sizes)
        lo, hi = MENU_PLAN[world.places[j].category][1:]
        if sum(sizes) < targets.menu_items and sizes[j] < hi + 2:
            sizes[j] += 1
        elif sum(sizes) > targets.menu_items and sizes[j] > lo - 1:
            sizes[j] -= 1
        i += 1
    as_of = world.as_of
    for place, size in zip(world.places, sizes, strict=True):
        pools = MENU_PLAN[place.category][0]
        candidates = [item for pool in pools for item in ITEMS[pool]]
        chosen = rng.sample(candidates, min(size, len(candidates)))
        for k, (name, meal, base, veg) in enumerate(chosen, start=1):
            price = round_price(base * place.price_level * rng.uniform(0.9, 1.12))
            unknown = rng.random() < 0.05
            history: list[GPrice] = []
            observed = as_of - timedelta(days=rng.randint(3, 75))
            if not unknown:
                # Earlier, slightly lower observations (food inflation), oldest first.
                for back in range(rng.choice((0, 0, 1, 1, 2))):
                    old_day = observed - timedelta(days=60 * (back + 1) + rng.randint(0, 20))
                    old_price = round_price(price * (1 - 0.06 * (back + 1)))
                    history.insert(0, GPrice(old_price, at(old_day, rng), rng.random() < 0.6))
                history.append(GPrice(price, at(observed, rng), rng.random() < 0.7))
            world.menu_items.append(
                GMenuItem(
                    ref=f"{place.ref}-M{k:02d}",
                    place_ref=place.ref,
                    name=name,
                    meal_category=meal,
                    is_vegetarian=veg,
                    is_available=rng.random() > 0.05,
                    current_price_bdt=None if unknown else price,
                    history=history,
                )
            )


def _observations(world: DemoWorld) -> None:
    rng = stage_rng(world.seed, "observations")
    n = 0
    for place in world.places:
        if rng.random() > 0.45:
            continue
        for _ in range(rng.choice((1, 1, 2))):
            n += 1
            day = world.as_of - timedelta(days=rng.randint(5, 120))
            world.observations.append(
                GObservation(
                    ref=f"DEMO-OBS{n:03d}",
                    place_ref=place.ref,
                    observed_at=at(day, rng, 10, 18),
                    hygiene_rating=to_rating(1 + 4 * place.hygiene + rng.gauss(0, 0.45)),
                    environment_rating=to_rating(1 + 4 * place.environment + rng.gauss(0, 0.45)),
                    handwashing_available=rng.random() < 0.25 + 0.6 * place.hygiene,
                    drinking_water_visible=rng.random() < 0.3 + 0.6 * place.hygiene,
                    seating_available=place.category not in ("tong-shop", "street-food")
                    or rng.random() < 0.3,
                    shaded_or_indoor=place.category in ("canteen", "restaurant", "cafe")
                    or rng.random() < 0.4,
                )
            )


def _weights(rng: random.Random, centre: dict[str, float]) -> dict[str, float]:
    raw = {k: rng.gammavariate(max(0.05, centre[k] * 30), 1) for k in WEIGHT_KEYS}
    total = sum(raw.values())
    rounded = {k: round(v / total, 3) for k, v in raw.items()}
    # Make the 3-decimal weights sum to exactly 1 (adjust the largest).
    largest = max(rounded, key=lambda k: rounded[k])
    rounded[largest] = round(rounded[largest] + 1 - sum(rounded.values()), 3)
    return rounded


@dataclass(frozen=True)
class SurveyMix:
    archetypes: tuple[str, ...]
    archetype_shares: tuple[float, ...]
    budget_bands: dict[str, tuple[tuple[tuple[int, int], ...], tuple[float, ...]]]
    walk_minutes: tuple[int, ...]
    walk_shares: tuple[float, ...]
    residency: tuple[str, ...]
    residency_shares: tuple[float, ...]


def _survey_mix() -> SurveyMix:
    """Synthetic students follow the survey's distributions (docs/SYNTHETIC_DATA.md §survey).

    They remain fictional: only shares are used, never a respondent's row.
    """
    cal = survey_summary.load()["demo_calibration"]
    names = tuple(a for a in ARCHETYPES if a in cal["archetype_shares"])
    walks = sorted((int(k), v) for k, v in cal["comfortable_walk_minutes"].items())
    residency = ("resident", "attached", "non_resident")
    return SurveyMix(
        archetypes=names,
        archetype_shares=tuple(cal["archetype_shares"][a] for a in names),
        budget_bands={
            a: (
                tuple((b["low"], b["high"]) for b in bands),
                tuple(b["share"] for b in bands),
            )
            for a, bands in cal["budget_bands_by_archetype"].items()
        },
        walk_minutes=tuple(k for k, _ in walks),
        walk_shares=tuple(v for _, v in walks),
        residency=residency,
        residency_shares=tuple(cal["residency_shares"][r] for r in residency),
    )


def _students(world: DemoWorld, ref: Reference, targets: Targets) -> None:
    rng = stage_rng(world.seed, "students")
    hubs = [a.slug for a in ref.areas if a.slug in HUB_SLUGS]
    halls = list(ref.halls)
    women = [h for h in halls if h.women_only]
    men = [h for h in halls if not h.women_only]
    mix = _survey_mix()
    for n in range(1, targets.students + 1):
        female = rng.random() < 0.45
        first = rng.choice(FEMALE_NAMES if female else MALE_NAMES)
        display = f"{first} {rng.choice(LAST_NAMES)}"
        residency = rng.choices(mix.residency, mix.residency_shares)[0]
        hall = rng.choice(women if female else men) if (women and men) else None
        home = (
            hall.area_slug
            if hall is not None and hall.area_slug and residency == "resident"
            else rng.choice(hubs)
        )
        archetype = rng.choices(mix.archetypes, mix.archetype_shares)[0]
        _share, centre, _range = ARCHETYPES[archetype]
        ranges, band_shares = mix.budget_bands[archetype]
        lo, hi = rng.choices(ranges, band_shares)[0]
        year = rng.randint(2019, 2024)
        world.students.append(
            GStudent(
                ref=f"DEMO-S{n:03d}",
                email=f"student{n:03d}@demo.mealmind.test",
                display_name=display,
                unit_short=rng.choice(ref.units).short_name,
                hall_name=hall.name if hall and residency != "non_resident" else None,
                residency=residency,
                admission_session=f"{year}-{(year + 1) % 100:02d}",
                home_area_slug=home,
                archetype=archetype,
                budget_bdt=int(round(rng.uniform(lo, hi) / 5) * 5),
                max_walk_minutes=rng.choices(mix.walk_minutes, mix.walk_shares)[0],
                vegetarian_only=rng.random() < 0.05,
                weights=_weights(rng, centre),
                harshness=round(rng.gauss(0, 0.35), 4),
                simulated_verified=rng.random() < 0.35,
                created_at=at(world.as_of - timedelta(days=rng.randint(120, 400)), rng),
            )
        )


def place_median_price(world: DemoWorld) -> dict[str, float]:
    prices: dict[str, list[int]] = {}
    for item in world.menu_items:
        if item.current_price_bdt is not None:
            prices.setdefault(item.place_ref, []).append(item.current_price_bdt)
    return {k: sorted(v)[len(v) // 2] for k, v in prices.items()}


def latent_utility(student: GStudent, place: GPlace, distance: float, median_price: float) -> float:
    """Ground-truth appeal (0..1) of a place to a student -- used for review choice and ratings,
    and exposed for the recommendation/ML phases (never shown in the UI)."""
    w = student.weights
    affordability = clamp(1.2 - median_price / max(student.budget_bdt, 1) * 0.6)
    nearness = math.exp(-distance / 700)
    return (
        w["price"] * affordability
        + w["distance"] * nearness
        + w["quality"] * place.quality
        + w["hygiene"] * place.hygiene
        + w["environment"] * place.environment
        + w["rating"] * place.popularity
    )


def _reviews(world: DemoWorld, ref: Reference, targets: Targets) -> None:
    rng = stage_rng(world.seed, "reviews")
    area_xy = {a.slug: (a.latitude, a.longitude) for a in ref.areas}
    medians = place_median_price(world)
    items_by_place: dict[str, list[str]] = {}
    for item in world.menu_items:
        items_by_place.setdefault(item.place_ref, []).append(item.name.lower())
    open_places = [p for p in world.places if p.status == "active"]
    # Review counts per student: skewed (a few very active reviewers), scaled to the target.
    raw = [rng.paretovariate(1.6) for _ in world.students]
    scale = targets.reviews / sum(raw)
    counts = [max(1, min(len(open_places), round(r * scale))) for r in raw]
    k = 0
    while sum(counts) != targets.reviews and k < 100_000:
        j = k % len(counts)
        if sum(counts) > targets.reviews and counts[j] > 1:
            counts[j] -= 1
        elif sum(counts) < targets.reviews and counts[j] < len(open_places):
            counts[j] += 1
        k += 1
    n = 0
    for student, count in zip(world.students, counts, strict=True):
        home = area_xy[student.home_area_slug]
        weighted = []
        for place in open_places:
            d = distance_m(home[0], home[1], place.latitude, place.longitude)
            median = medians.get(place.ref, 60.0)
            appeal = latent_utility(student, place, d, median)
            weighted.append((place, d, median, (0.2 + place.popularity) * math.exp(3 * appeal)))
        chosen: list[tuple[GPlace, float, float]] = []
        pool = list(weighted)
        for _ in range(count):
            total = sum(w for *_r, w in pool)
            pick = rng.uniform(0, total)
            acc = 0.0
            for idx, (place, dist, median, weight) in enumerate(pool):
                acc += weight
                if acc >= pick:
                    chosen.append((place, dist, median))
                    pool.pop(idx)
                    break
        for place, _dist, median in chosen:
            n += 1

            def noise(sd: float = 0.55) -> float:
                return rng.gauss(0, sd)

            bias = student.harshness
            quality = 1 + 4 * place.quality + bias + noise()
            taste = quality + noise(0.4)
            hygiene = 1 + 4 * place.hygiene + bias + noise()
            environment = 1 + 4 * place.environment + bias + noise()
            affordable = 1.15 - median / student.budget_bdt * 0.55
            value = 1 + 4 * clamp(affordable + 0.3 * (place.quality - 0.5)) + noise()
            pw = student.weights
            overall = (
                pw["quality"] * quality + pw["hygiene"] * hygiene
                + pw["environment"] * environment + pw["price"] * value
                + (pw["distance"] + pw["rating"]) * (quality + value) / 2
                + noise(0.35)
            )  # fmt: skip
            # Students use the ends of the scale more than a weighted mean would.
            overall_r = to_rating(3 + 1.3 * (overall - 3))
            dish = rng.choice(items_by_place.get(place.ref, ["food"]))
            comment = None
            if rng.random() < 0.45:
                template = rng.choice(
                    POSITIVE if overall_r >= 4 else MIXED if overall_r == 3 else NEGATIVE
                )
                comment = template.format(item=dish)
            visited = world.as_of - timedelta(days=rng.randint(1, 180))
            roll = rng.random()
            status = "withdrawn" if roll < 0.02 else "hidden" if roll < 0.03 else "published"
            world.reviews.append(
                GReview(
                    ref=f"DEMO-R{n:04d}",
                    student_ref=student.ref,
                    place_ref=place.ref,
                    rating_overall=overall_r,
                    rating_taste=to_rating(taste) if rng.random() < 0.85 else None,
                    rating_food_quality=to_rating(quality),
                    rating_hygiene=to_rating(hygiene) if rng.random() < 0.7 else None,
                    rating_environment=to_rating(environment) if rng.random() < 0.7 else None,
                    rating_value=to_rating(value) if rng.random() < 0.8 else None,
                    comment=comment,
                    visited_on=visited,
                    created_at=at(visited + timedelta(days=rng.randint(0, 3)), rng, 9, 23),
                    status=status,
                )
            )


def _reports(world: DemoWorld) -> None:
    rng = stage_rng(world.seed, "reports")
    students = [s.ref for s in world.students]
    n = 0
    for review in world.reviews:
        harsh = review.rating_overall <= 2 and review.comment is not None
        if review.status == "hidden" or (harsh and rng.random() < 0.12):
            reporters = rng.sample([s for s in students if s != review.student_ref], 1)
            for reporter in reporters:
                n += 1
                status = (
                    "actioned"
                    if review.status == "hidden"
                    else rng.choice(("open", "open", "dismissed"))
                )
                world.reports.append(
                    GReport(
                        ref=f"DEMO-RP{n:03d}",
                        review_ref=review.ref,
                        reporter_ref=reporter,
                        reason=rng.choice(("spam", "offensive", "false_information", "other")),
                        status=status,
                        created_at=review.created_at + timedelta(hours=rng.randint(2, 72)),
                    )
                )


# Stage registry: later phases add e.g. ("interactions", generate_interactions) here.
STAGES = ("places", "menus", "observations", "students", "reviews", "reports")


def generate(
    reference: Reference,
    *,
    seed: int = DEFAULT_SEED,
    as_of: date = DEFAULT_AS_OF,
    targets: Targets | None = None,
) -> DemoWorld:
    targets = targets or Targets()
    world = DemoWorld(seed=seed, version=GENERATOR_VERSION, as_of=as_of)
    _places(world, reference, targets)
    _menus(world, targets)
    _observations(world)
    _students(world, reference, targets)
    _reviews(world, reference, targets)
    _reports(world)
    return world


def summary_statistics(world: DemoWorld) -> dict[str, Any]:
    """Distribution summary used in docs/SYNTHETIC_DATA.md and tests."""
    prices = [i.current_price_bdt for i in world.menu_items if i.current_price_bdt is not None]
    published = [r for r in world.reviews if r.status == "published"]
    dist = {str(k): sum(1 for r in published if r.rating_overall == k) for k in range(1, 6)}
    by_cat: dict[str, list[int]] = {}
    lookup = {p.ref: p.category for p in world.places}
    for item in world.menu_items:
        if item.current_price_bdt is not None:
            by_cat.setdefault(lookup[item.place_ref], []).append(item.current_price_bdt)
    budgets = sorted(s.budget_bdt for s in world.students)
    return {
        "counts": world.counts(),
        "price_bdt": {
            "min": min(prices),
            "median": sorted(prices)[len(prices) // 2],
            "max": max(prices),
            "share_at_or_below_80": round(sum(p <= 80 for p in prices) / len(prices), 3),
        },
        "median_price_by_category": {k: sorted(v)[len(v) // 2] for k, v in sorted(by_cat.items())},
        "overall_rating_distribution": dist,
        "mean_overall_rating": round(sum(r.rating_overall for r in published) / len(published), 2),
        "student_budget_bdt": {
            "median": budgets[len(budgets) // 2],
            "share_at_or_below_80": round(sum(b <= 80 for b in budgets) / len(budgets), 3),
        },
        "archetypes": {a: sum(1 for s in world.students if s.archetype == a) for a in ARCHETYPES},
    }
