"""High-impact economic events from the public weekly calendar feed."""
import json
import time
import urllib.request
from datetime import datetime

FEED_URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
_CACHE_TTL = 30 * 60
_cache: tuple[float, list] | None = None


def high_impact_events(currencies: set[str]) -> list[tuple[str, datetime]]:
    """Return (title, local naive time) for high-impact events in these currencies."""
    wanted = {code.upper() for code in currencies}
    if not wanted:
        return []
    events = []
    for item in _load_feed():
        if str(item.get("impact", "")).lower() != "high":
            continue
        country = str(item.get("country", "")).upper()
        if country not in wanted:
            continue
        when = _parse_local(item.get("date"))
        if when is None:
            continue
        title = str(item.get("title") or country)
        events.append((f"{country} {title}", when))
    return events


def currencies_for_symbol(symbol: str) -> set[str]:
    text = (symbol or "").upper()
    codes = ("USD", "EUR", "GBP", "JPY", "AUD", "NZD", "CAD", "CHF", "XAU", "XAG")
    found = {code for code in codes if code in text}
    if "XAU" in found or "GOLD" in text:
        found.add("USD")
    if not found:
        found.add("USD")
    return found


def _load_feed() -> list:
    global _cache
    now = time.monotonic()
    if _cache and (now - _cache[0]) < _CACHE_TTL:
        return _cache[1]
    try:
        with urllib.request.urlopen(FEED_URL, timeout=8) as response:
            payload = json.loads(response.read().decode("utf-8"))
        events = payload if isinstance(payload, list) else []
    except Exception:
        events = _cache[1] if _cache else []
    _cache = (now, events)
    return events


def _parse_local(value) -> datetime | None:
    if not value:
        return None
    text = str(value).strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed
    return parsed.astimezone().replace(tzinfo=None)


def _reset_cache_for_tests(events: list | None = None) -> None:
    global _cache
    if events is None:
        _cache = None
    else:
        _cache = (time.monotonic(), events)
