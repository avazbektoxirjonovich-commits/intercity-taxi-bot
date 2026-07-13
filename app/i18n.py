import html
import json
from pathlib import Path

_LOCALES_DIR = Path(__file__).parent / "locales"
_CACHE: dict[str, dict[str, str]] = {}


def _load(lang: str) -> dict[str, str]:
    if lang not in _CACHE:
        path = _LOCALES_DIR / f"{lang}.json"
        if not path.exists():
            path = _LOCALES_DIR / "uz.json"
        _CACHE[lang] = json.loads(path.read_text(encoding="utf-8"))
    return _CACHE[lang]


def t(lang: str, key: str, **kwargs) -> str:
    """All bots send with ParseMode.HTML by default (app/bot.py). Every interpolated
    value here may originate from free-text a passenger/driver typed (an address, a
    name, a car model) — if it contains `&`, `<`, or `>`, Telegram rejects the whole
    message as unparsable HTML and it silently never arrives. Escaping every value here,
    once, protects every call site instead of relying on each one to remember to do it.
    No locale string actually uses real HTML tags (verified), so this is always safe."""
    strings = _load(lang)
    text = strings.get(key) or _load("uz").get(key) or key
    if kwargs:
        safe_kwargs = {k: html.escape(v) if isinstance(v, str) else v for k, v in kwargs.items()}
        try:
            return text.format(**safe_kwargs)
        except (KeyError, IndexError):
            return text
    return text
