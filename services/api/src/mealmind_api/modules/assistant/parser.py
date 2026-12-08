"""Deterministic query parser for the AI Food Assistant (Bangla, English and Banglish).

Pure and side-effect free: it turns a free-text question into search FILTERS only (budget,
walking limit, start area or department, dish, healthy-food tags, vegetarian, priority). It
never produces places, prices or ratings; those come from the database afterwards. Areas,
departments and dish words are matched against a vocabulary loaded from the database, so the
parser cannot point at a place or dish that does not exist. Rules: docs/adr/0021.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

BUDGET_RANGE = (10, 5000)  # same limits as GET /recommendations
WALK_RANGE = (1, 60)

# Bangla digits -> ASCII.
_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
_BN = "ঀ-৿"  # Bangla block (letters, vowel signs, nukta)

# Number words used with minutes ("pach minute", "পাঁচ মিনিট").
NUMBER_WORDS: dict[str, int] = {
    "ek": 1, "dui": 2, "tin": 3, "char": 4, "pach": 5, "panch": 5, "choy": 6, "chhoy": 6,
    "sat": 7, "at": 8, "noy": 9, "dosh": 10, "das": 10, "ponero": 15, "pochish": 25,
    "bish": 20, "tirish": 30, "এক": 1, "দুই": 2, "তিন": 3, "চার": 4, "পাঁচ": 5, "ছয়": 6,
    "সাত": 7, "আট": 8, "নয়": 9, "দশ": 10, "পনেরো": 15, "পনের": 15, "বিশ": 20, "ত্রিশ": 30,
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "ten": 10, "fifteen": 15,
    "twenty": 20, "thirty": 30,
}  # fmt: skip
NUMBER_WORDS = {unicodedata.normalize("NFC", k): v for k, v in NUMBER_WORDS.items()}

_CURRENCY = r"(?:tk\.?|taka\w*|টাকা[" + _BN + r"]*|bdt|৳|/-)"
_MINUTE = r"(?:min\w*|minit\w*|মিনিট[" + _BN + r"]*)"
_WITHIN = r"(?:moddh?e\w*|modhe|moddhey|মধ্যে|ভিতরে|niche|নিচে|or less|er kom)"
_LIMIT_WORD = r"(?:under|within|below|budget|বাজেট|max(?:imum)?|upto|up to)"

# Mode keys of the recommendation engine, chosen by priority words.
PRIORITY_WORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("closest_acceptable", ("nearest", "closest", "sobcheye kache", "shobcheye kache",
                            "sob theke kache", "সবচেয়ে কাছে")),
    ("cheapest_acceptable", ("cheapest", "cheap", "sasta", "shosta", "sosta", "সস্তা",
                             "kom dam", "kom dame", "কম দাম", "কম দামে", "low price")),
    ("hygiene_focused", ("hygiene", "hygienic", "clean", "porishkar", "poriskar",
                         "পরিষ্কার", "পরিচ্ছন্ন", "safe food")),
    ("best_quality_within_budget", ("best quality", "tasty", "moja", "mojar", "মজার",
                                    "মজা", "sera", "সেরা", "quality")),
    ("best_value", ("value", "worth", "best value", "dam onujayi", "দাম অনুযায়ী")),
)  # fmt: skip

HEALTH_WORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("high_protein", ("protein", "প্রোটিন", "high protein", "gym")),
    ("low_calorie", ("low calorie", "kom calorie", "কম ক্যালরি", "ক্যালরি কম", "diet",
                     "ডায়েট")),
    ("less_oily", ("less oily", "less oil", "kom tel", "tel kom", "কম তেল", "তেল কম")),
    ("balanced", ("healthy", "helthy", "স্বাস্থ্যকর", "shasthokor", "sasthokor",
                  "balanced", "পুষ্টিকর", "pushtikor")),
)  # fmt: skip

HEALTH_LABELS = {
    "high_protein": "High protein",
    "low_calorie": "Low calorie",
    "less_oily": "Less oily",
    "balanced": "Healthy (balanced)",
}

VEG_WORDS = ("vegetarian", "veg", "niramish", "niramis", "নিরামিষ", "no meat", "meatless")

DEPT_WORDS = ("department", "dept", "depertment", "bibhag", "bivag", "বিভাগ", "ডিপার্টমেন্ট")

TODAY_WORDS = ("ajke", "aaj", "today", "আজ", "আজকে", "ekhon", "এখন", "now")

# Common dish names: canonical Latin word -> spellings (Bangla script, Banglish, English).
DISH_SYNONYMS: dict[str, tuple[str, ...]] = {
    "khichuri": ("khichuri", "khichudi", "khichri", "khichdi", "খিচুড়ি", "খিচুরি"),
    "biryani": ("biryani", "biriyani", "birani", "বিরিয়ানি", "বিরানি"),
    "kacchi": ("kacchi", "kachchi", "kachhi", "কাচ্চি"),
    "tehari": ("tehari", "তেহারি"),
    "polao": ("polao", "pulao", "পোলাও"),
    "cha": ("cha", "chaa", "tea", "চা"),
    "coffee": ("coffee", "kofi", "কফি"),
    "fuchka": ("fuchka", "fuska", "phuchka", "ফুচকা"),
    "chotpoti": ("chotpoti", "chatpati", "চটপটি"),
    "paratha": ("paratha", "porota", "parota", "পরোটা"),
    "ruti": ("ruti", "roti", "রুটি"),
    "singara": ("singara", "shingara", "সিঙ্গারা", "সিঙাড়া"),
    "samosa": ("samosa", "somucha", "সমুচা"),
    "dal": ("dal", "daal", "ডাল"),
    "egg": ("egg", "dim", "ডিম"),
    "chicken": ("chicken", "murgi", "murgir", "মুরগি", "মুরগির"),
    "fish": ("fish", "mach", "maach", "মাছ"),
    "beef": ("beef", "goru", "gorur", "গরু", "গরুর"),
    "rice": ("rice", "bhat", "ভাত"),
    "burger": ("burger", "বার্গার"),
    "pizza": ("pizza", "পিজ্জা", "পিৎজা"),
    "sandwich": ("sandwich", "স্যান্ডউইচ"),
    "shawarma": ("shawarma", "shwarma", "শর্মা"),
    "chowmein": ("chowmein", "chow mein", "noodles", "নুডলস", "চাউমিন"),
    "fried rice": ("fried rice", "ফ্রাইড রাইস"),
    "kabab": ("kabab", "kebab", "কাবাব"),
    "jhalmuri": ("jhalmuri", "ঝালমুড়ি"),
    "puri": ("puri", "পুরি"),
    "lassi": ("lassi", "লাচ্ছি", "লাস্সি"),
    "juice": ("juice", "জুস"),
    "pitha": ("pitha", "পিঠা"),
    "bhorta": ("bhorta", "ভর্তা"),
    "doi fuchka": ("doi fuchka", "দই ফুচকা"),
}

# Words that appear in menu-item names but do not name a dish on their own.
GENERIC_MENU_WORDS = frozenset(
    {
        "with", "and", "meal", "set", "plate", "platter", "special", "hall", "item", "curry",
        "fry", "fried", "old", "draft", "cup", "soft", "drink", "fresh", "cold", "water",
        "mineral", "club", "lunch", "dinner", "menu", "bhaji",
    }
)  # fmt: skip

# Hand-written spellings for real reference areas (public names; coordinates come from the
# database, never from here).
AREA_ALIASES: dict[str, tuple[str, ...]] = {
    "tsc": ("tsc", "t.s.c", "t s c", "টিএসসি", "টি এস সি"),
    "nilkhet": ("nilkhet", "nilkhet", "নীলক্ষেত", "নিলক্ষেত"),
    "palashi": ("palashi", "polashi", "পলাশী", "পলাশি"),
    "shahbagh": ("shahbagh", "shahbag", "শাহবাগ"),
    "azimpur": ("azimpur", "আজিমপুর"),
    "katabon": ("katabon", "কাঁটাবন", "কাটাবন"),
    "bakshibazar": ("bakshibazar", "bokshibazar", "বকশীবাজার", "বকশিবাজার"),
    "chankharpul": ("chankharpul", "chankhar pul", "চানখারপুল"),
    "doel-chattar": ("doel chattar", "doel chottor", "দোয়েল চত্বর"),
    "charukola": ("charukola", "চারুকলা", "fine arts"),
    "arts-faculty": ("kola bhobon", "kala bhaban", "kola bhaban", "arts faculty", "কলা ভবন"),
    "science-library": ("science library", "সায়েন্স লাইব্রেরি"),
    "du-metro-station": ("metro station", "metro", "মেট্রো"),
    "hall-salimullah-muslim-hall": ("sm hall", "salimullah", "সলিমুল্লাহ"),
    "hall-fazlul-huq-muslim-hall": ("fh hall", "fazlul huq", "ফজলুল হক"),
    "hall-dr-muhammad-shahidullah-hall": ("shahidullah", "sh hall", "শহীদুল্লাহ"),
    "hall-jagannath-hall": ("jagannath", "jagonnath", "জগন্নাথ"),
    "hall-rokeya-hall": ("rokeya", "ruqayyah", "রোকেয়া"),  # "Ruqayyah Hall": its English name
    "hall-haji-muhammad-mohsin-hall": ("mohsin", "মুহসীন", "মহসিন"),
    "hall-masterda-surja-sen-hall": ("surja sen", "surjasen", "সূর্যসেন", "সূর্য সেন"),
    "hall-kabi-jasimuddin-hall": ("jasimuddin", "jashimuddin", "জসীমউদ্দীন"),
    # "zahurul haque" and "amar ekushay": spellings students used in the 2026 survey.
    "hall-shaheed-sergeant-zahurul-huq-hall": (
        "zahurul huq",
        "zahurul haque",
        "zh hall",
        "জহুরুল হক",
    ),
    "hall-shamsun-nahar-hall": ("shamsun nahar", "শামসুন নাহার"),
    "hall-a-f-rahman-hall": ("af rahman", "a f rahman", "এ এফ রহমান"),
    "hall-bijoy-ekattor-hall": ("bijoy ekattor", "bijoy 71", "বিজয় একাত্তর"),
    "hall-amar-ekushey-hall": ("amar ekushey", "amar ekushe", "amar ekushay", "অমর একুশে"),
    "hall-sir-p-j-hartog-international-hall": ("hartog", "হার্টগ"),
}

PRIORITY_LABELS = {
    "best_overall": "Best overall",
    "closest_acceptable": "Closest",
    "cheapest_acceptable": "Cheapest",
    "hygiene_focused": "Hygiene first",
    "best_quality_within_budget": "Best quality in budget",
    "best_value": "Best value",
}


@dataclass(frozen=True)
class AreaTerm:
    slug: str
    name: str


@dataclass(frozen=True)
class DepartmentTerm:
    id: int
    short_name: str | None
    name: str


@dataclass(frozen=True)
class Vocabulary:
    """What the database knows: visible areas, departments and words of menu-item names."""

    areas: tuple[AreaTerm, ...] = ()
    departments: tuple[DepartmentTerm, ...] = ()
    dish_words: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Chip:
    """One understood filter, shown back to the student ("what I understood")."""

    field: str
    value: str
    matched_text: str | None = None


@dataclass
class ParsedQuery:
    budget_bdt: int | None = None
    max_walk_minutes: int | None = None
    area_slug: str | None = None
    department_id: int | None = None
    my_department: bool = False  # "amar department" -> the student's profile department
    dish: str | None = None  # canonical dish word; searched in menu-item names
    health_tags: tuple[str, ...] = ()
    vegetarian: bool | None = None
    priority: str | None = None  # recommendation mode key
    mentions_today: bool = False
    chips: list[Chip] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def is_empty(self) -> bool:
        return not (
            self.budget_bdt
            or self.max_walk_minutes
            or self.area_slug
            or self.department_id
            or self.my_department
            or self.dish
            or self.health_tags
            or self.vegetarian
            or self.priority
        )


def normalize(text: str) -> str:
    """NFC, lower case, ASCII digits, punctuation and hyphens as spaces, single spaces."""
    text = unicodedata.normalize("NFC", text).translate(_DIGITS).lower()
    text = text.replace("৳", " ৳ ").replace("/-", " /- ")
    text = re.sub("[\u2018\u2019'\"\u201c\u201d,;:!?()\\[\\]{}|\u0964]", " ", text)
    text = re.sub(r"(?<=[a-z" + _BN + r"])-(?=[a-z" + _BN + r"])", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _phrase(alias: str) -> re.Pattern[str]:
    """Whole-phrase pattern; Latin words may carry a Banglish case ending (tsc er, nilkhete),
    Bangla words a case ending (টিএসসির, নীলক্ষেতে) but not other letters (চা ≠ চাই)."""
    a = normalize(alias)
    body = re.escape(a).replace(r"\ ", r"\s+")
    if re.search(r"[a-z0-9.]$", a):
        tail = r"(?:e|er|r|te|ey|y|o)?(?![a-z0-9])"
    else:
        tail = unicodedata.normalize("NFC", "(?:এর|য়ের|ের|র|তে|ে|য়|কে|টা|টি|গুলো)?")
        tail += r"(?![" + _BN + r"])"
    return re.compile(r"(?<![a-z0-9" + _BN + r"])" + body + tail)


def _first(text: str, aliases: tuple[str, ...]) -> tuple[int, str] | None:
    best: tuple[int, int, str] | None = None
    for alias in aliases:
        m = _phrase(alias).search(text)
        if m and (best is None or (m.start(), -len(m.group())) < (best[0], best[1])):
            best = (m.start(), -len(m.group()), m.group())
    return (best[0], best[2]) if best else None


def _blank(text: str, span: tuple[int, int]) -> str:
    return text[: span[0]] + " " * (span[1] - span[0]) + text[span[1] :]


def _clamp(value: int, bounds: tuple[int, int]) -> int | None:
    return value if bounds[0] <= value <= bounds[1] else None


def _numbers(text: str, q: ParsedQuery) -> str:
    """Budget and walking minutes. Returns the text with the matched spans blanked."""
    num = r"(\d{1,5})"
    word = "|".join(sorted((re.escape(w) for w in NUMBER_WORDS), key=len, reverse=True))
    walk = re.search(r"(?<![a-z0-9])(?:" + num + r"|(" + word + r"))\s*" + _MINUTE, text)
    if walk:
        value = int(walk.group(1)) if walk.group(1) else NUMBER_WORDS[walk.group(2)]
        minutes = _clamp(value, WALK_RANGE)
        if minutes is None:
            q.notes.append(f"Ignored a walking limit of {value} min (allowed: 1-60 min).")
        else:
            q.max_walk_minutes = minutes
            q.chips.append(Chip("max_walk_minutes", f"≤ {minutes} min walk", walk.group()))
        text = _blank(text, walk.span())

    patterns = (
        num + r"\s*" + _CURRENCY,
        r"(?:" + _CURRENCY + r"|" + _LIMIT_WORD + r")\s*(?:of\s*)?(?:tk\.?\s*)?" + num,
        num + r"\s*(?:er\s+|এর\s*)?" + _WITHIN,
    )
    for pattern in patterns:
        m = re.search(r"(?<![a-z0-9])" + pattern, text)
        if m:
            value = int(m.group(1))
            budget = _clamp(value, BUDGET_RANGE)
            if budget is None:
                q.notes.append(f"Ignored a budget of Tk {value} (allowed: Tk 10-5000).")
            else:
                q.budget_bdt = budget
                q.chips.append(Chip("budget_bdt", f"Tk {budget} or less", m.group().strip()))
            return _blank(text, m.span())
    return text


def _area(text: str, vocab: Vocabulary, q: ParsedQuery) -> None:
    best: tuple[int, int, AreaTerm, str] | None = None
    for area in vocab.areas:
        aliases = {area.name, re.sub(r"\s*\(.*?\)", "", area.name)}
        aliases.update(re.findall(r"\((.*?)\)", area.name))
        aliases.update(AREA_ALIASES.get(area.slug, ()))
        hit = _first(text, tuple(a for a in aliases if len(normalize(a)) >= 3))
        if hit and (best is None or (hit[0], -len(hit[1])) < (best[0], best[1])):
            best = (hit[0], -len(hit[1]), area, hit[1])
    if best:
        q.area_slug = best[2].slug
        q.chips.append(Chip("area", best[2].name, best[3].strip()))


def _department(text: str, vocab: Vocabulary, q: ParsedQuery) -> None:
    dept_word = _first(text, DEPT_WORDS)
    for unit in vocab.departments:
        aliases = [unit.name]
        if unit.short_name:
            short = unit.short_name.lower()
            # Short codes of 2 letters ("ne") are ordinary words; require "department" after.
            if len(short) >= 3:
                aliases.append(short)
            aliases.extend(f"{short} {w}" for w in DEPT_WORDS)
        hit = _first(text, tuple(aliases))
        if hit:
            q.department_id = unit.id
            q.chips.append(Chip("department", unit.short_name or unit.name, hit[1].strip()))
            return
    if dept_word and _first(text, ("amar", "my", "আমার", "nijer", "own")):
        q.my_department = True
        q.chips.append(Chip("department", "Your department", dept_word[1].strip()))


def _dish(text: str, vocab: Vocabulary, q: ParsedQuery) -> None:
    best: tuple[int, str, str] | None = None
    for canonical, spellings in DISH_SYNONYMS.items():
        hit = _first(text, spellings)
        if hit and (best is None or hit[0] < best[0]):
            best = (hit[0], canonical, hit[1])
    # Any other word that names a dish on a visible menu (faluda, borhani, shemai ...).
    for m in re.finditer(r"[a-z]{4,}", text):
        word = m.group()
        if word in vocab.dish_words and word not in GENERIC_MENU_WORDS:
            if best is None or m.start() < best[0]:
                best = (m.start(), word, word)
            break
    if best:
        q.dish = best[1]
        q.chips.append(Chip("dish", best[1].title(), best[2].strip()))


def _tags(text: str, q: ParsedQuery) -> None:
    tags = []
    for tag, words in HEALTH_WORDS:
        hit = _first(text, words)
        if hit:
            tags.append(tag)
            q.chips.append(Chip("health", HEALTH_LABELS[tag], hit[1].strip()))
    q.health_tags = tuple(tags)
    veg = _first(text, VEG_WORDS)
    if veg:
        q.vegetarian = True
        q.chips.append(Chip("vegetarian", "Vegetarian only", veg[1].strip()))


def _priority(text: str, q: ParsedQuery) -> None:
    best: tuple[int, str, str] | None = None
    for mode, words in PRIORITY_WORDS:
        hit = _first(text, words)
        if hit and (best is None or hit[0] < best[0]):
            best = (hit[0], mode, hit[1])
    if best:
        q.priority = best[1]
        q.chips.append(Chip("priority", PRIORITY_LABELS[best[1]], best[2].strip()))


def parse(query: str, vocab: Vocabulary) -> ParsedQuery:
    """Extract search filters from a question. Deterministic: same input, same output."""
    q = ParsedQuery()
    text = normalize(query)
    text = _numbers(text, q)
    _area(text, vocab, q)
    _department(text, vocab, q)
    _dish(text, vocab, q)
    _tags(text, q)
    _priority(text, q)
    q.mentions_today = _first(text, TODAY_WORDS) is not None
    return q
