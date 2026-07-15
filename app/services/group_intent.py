import json
import logging
import re

from anthropic import AsyncAnthropic

from app.config import settings
from app.database.models import City

logger = logging.getLogger(__name__)

_client: AsyncAnthropic | None = None

_TRAVEL_INTENT_SCHEMA = {
    "type": "object",
    "properties": {
        "is_travel_request": {
            "type": "boolean",
            "description": "True only if the sender is announcing that THEY personally want/need to travel to one of the listed cities.",
        },
        "to_city_id": {
            "type": ["integer", "null"],
            "description": "id of the destination city from the list, or null if none matched or is_travel_request is false.",
        },
    },
    "required": ["is_travel_request", "to_city_id"],
    "additionalProperties": False,
}

# Free fallback used whenever ANTHROPIC_API_KEY is unset — plain keyword matching,
# no network call. Deliberately over-inclusive on the verb/phrase list and
# conservative on ambiguous city matches (see keyword_destination_city).
_TRAVEL_VERBS = (
    # uz: declaring your own travel
    "ketaman", "ketyapman", "ketyapti", "ketvotman", "ketmoqchiman", "ketsam", "ketuvchi",
    "ketaylik", "boraman", "bormoqchiman", "boryapman", "borsam", "boruvchi", "boraylik",
    "jo'nayman", "jo'namoqchiman", "yo'lga chiqaman", "yo'l olaman",
    # uz: asking whether a ride exists / looking for one — just as strong a lead
    "bormi", "bor ekan", "yo'qmi", "ketadigan", "boradigan", "jo'naydigan",
    "yo'lovchi", "yolovchi", "hamroh kerak", "sherik kerak", "yo'ldosh kerak",
    "haydovchi kerak", "mashina kerak", "taksi kerak", "kerak",
    "izlayapman", "qidiryapman", "qidirayapman",
    # ru
    "еду", "поеду", "едем", "уезжаю", "нужна машина", "нужен водитель",
    "ищу машину", "нужно уехать", "попутчик", "есть машина", "кто едет", "кто-нибудь едет",
)
_DATIVE_SUFFIXES = ("ga", "ka", "qa", "kka", "gga", "dagi", "га", "ка", "қа", "гга", "даги")
_APOSTROPHES = "'ʻ‘’`"

# Best-effort Latin Uzbek -> Cyrillic Uzbek transliteration — just accurate enough
# for place names, so someone writing in Cyrillic ("Тошкентга кетаман") still
# matches. Order matters: multi-char sequences must run before the single-char map.
_UZ_CYRILLIC_MULTI = (
    ("o'", "ў"), ("oʻ", "ў"), ("o‘", "ў"), ("o’", "ў"), ("o`", "ў"),
    ("g'", "ғ"), ("gʻ", "ғ"), ("g‘", "ғ"), ("g’", "ғ"), ("g`", "ғ"),
    ("sh", "ш"), ("ch", "ч"), ("yo", "ё"), ("yu", "ю"), ("ya", "я"),
)
_UZ_CYRILLIC_SINGLE = {
    "a": "а", "b": "б", "d": "д", "e": "е", "f": "ф", "g": "г", "h": "ҳ",
    "i": "и", "j": "ж", "k": "к", "l": "л", "m": "м", "n": "н", "o": "о",
    "p": "п", "q": "қ", "r": "р", "s": "с", "t": "т", "u": "у", "v": "в",
    "x": "х", "y": "й", "z": "з",
}


def _to_cyrillic(latin: str) -> str:
    s = latin
    for src, dst in _UZ_CYRILLIC_MULTI:
        s = s.replace(src, dst)
    return "".join(_UZ_CYRILLIC_SINGLE.get(ch, ch) for ch in s)


# Cyrillic Uzbek verb forms ("ketaman" -> "кетаман") generated once from the Latin
# list above — running already-Cyrillic Russian verbs through _to_cyrillic is a
# harmless no-op, so this set safely covers all three scripts in one pass.
_TRAVEL_VERBS_ALL = tuple(set(_TRAVEL_VERBS) | {_to_cyrillic(v) for v in _TRAVEL_VERBS})


def _normalize(s: str) -> str:
    """Casual texting frequently drops the apostrophe in names like "Qo'qon"
    ("Qoqon", "Qo`qon", ...) — stripping it from both the city name and the message
    before matching means every spelling variant lines up."""
    return "".join(ch for ch in s if ch not in _APOSTROPHES)


def _match_roots(name: str) -> list[str]:
    """Casual Uzbek texting commonly drops the city name's last consonant before a
    dative suffix ("Toshkentga" -> "Toshkenga") — matching on that shortened root too
    (in addition to the full name) means the typo-free and dropped-letter spellings
    both hit the same city. Also generates a Cyrillic transliteration (apostrophes
    matter for that, so it runs before `_normalize` strips them)."""
    variants = {_normalize(name), _normalize(_to_cyrillic(name))}
    roots: list[str] = []
    for variant in variants:
        roots.append(variant)
        if len(variant) > 5 and variant[-1].isalpha():
            roots.append(variant[:-1])
    return roots


def mentions_known_city(text: str, cities: list[City]) -> bool:
    """Cheap gate used before the (potentially paid, always at-least-CPU) full
    detection pass — skips messages that don't even mention a known city, using the
    same typo-tolerant roots as `keyword_destination_city` so a dropped-letter
    spelling isn't filtered out before it gets a chance to match."""
    lowered = _normalize(text.lower())
    for city in cities:
        for name in _match_roots(city.name_uz.lower()) + _match_roots(city.name_ru.lower()):
            if name and name in lowered:
                return True
    return False


def keyword_destination_city(text: str, cities: list[City]) -> int | None:
    """No-AI fallback: flags a message as travel intent if it contains both a known
    city name and one of `_TRAVEL_VERBS`, then picks the destination city — preferring
    one written with a dative suffix ("Toshkent-ga") or a Russian "в <city>" — over a
    plain mention. Ambiguous multi-city matches with no directional marker are
    skipped rather than guessed, since a wrong ping wastes a driver's attention."""
    lowered = _normalize(text.lower())
    if not any(v in lowered for v in _TRAVEL_VERBS_ALL):
        return None

    matches: list[tuple[int, bool]] = []
    for city in cities:
        names = _match_roots(city.name_uz.lower()) + _match_roots(city.name_ru.lower())
        for name in names:
            if not name:
                continue
            for m in re.finditer(re.escape(name), lowered):
                tail = lowered[m.end() : m.end() + 4]
                preceding = lowered[max(0, m.start() - 2) : m.start()].strip()
                is_destination = tail.startswith(_DATIVE_SUFFIXES) or preceding == "в"
                matches.append((city.id, is_destination))

    if not matches:
        return None
    destination_ids = {cid for cid, is_dest in matches if is_dest}
    if len(destination_ids) == 1:
        return next(iter(destination_ids))
    all_ids = {cid for cid, _ in matches}
    if len(all_ids) == 1:
        return next(iter(all_ids))
    return None


def _get_client() -> AsyncAnthropic | None:
    global _client
    if not settings.ANTHROPIC_API_KEY:
        return None
    if _client is None:
        _client = AsyncAnthropic(api_key=settings.ANTHROPIC_API_KEY)
    return _client


async def detect_destination_city(text: str, cities: list[City]) -> int | None:
    """Reads one Telegram group message and returns the id of the city the sender
    says THEY want to travel to (e.g. "Toshkentga ketaman"), or None if the message
    isn't a personal travel announcement (a driver's offer, small talk, spam, etc).
    Uses Claude when ANTHROPIC_API_KEY is set (more accurate on unusual phrasing);
    otherwise falls back to free keyword matching — no code change needed to switch,
    just add the key later."""
    client = _get_client()
    if not client:
        return keyword_destination_city(text, cities)
    if not cities:
        return None

    city_list = "\n".join(f"{c.id}: {c.name_uz} / {c.name_ru}" for c in cities)
    try:
        response = await client.messages.create(
            model="claude-opus-4-8",
            max_tokens=256,
            system=(
                "You read a single message from a Telegram taxi/carpool group chat in "
                "Uzbekistan (Uzbek and/or Russian). Decide whether the sender is personally "
                "announcing that they want or need to travel to one of the cities listed below "
                "right now (e.g. \"Toshkentga ketaman\", \"Qo'qonga boraman\") — not a driver "
                "advertising a ride, not a question, not small talk or spam. Known cities "
                f"(id: uz name / ru name):\n{city_list}"
            ),
            output_config={"format": {"type": "json_schema", "schema": _TRAVEL_INTENT_SCHEMA}},
            messages=[{"role": "user", "content": text}],
        )
    except Exception:
        logger.exception("Failed to classify group message for travel intent")
        return None

    if response.stop_reason == "refusal":
        return None
    text_block = next((b.text for b in response.content if b.type == "text"), None)
    if not text_block:
        return None
    try:
        data = json.loads(text_block)
    except (json.JSONDecodeError, TypeError):
        logger.warning("Non-JSON response from travel-intent classification: %r", text_block)
        return None
    if not data.get("is_travel_request"):
        return None
    city_id = data.get("to_city_id")
    return city_id if isinstance(city_id, int) else None
