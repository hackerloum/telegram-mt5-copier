"""Telegram channel/group scalping: heads-up memory, short waits, BE on TP1.

Keeps the same MT5 magic as normal copier trades so existing filters still
apply. Scalp orders use a distinct comment for logs and recovery.
"""
from __future__ import annotations

import re
import threading
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from app.utils.symbol_normalizer import normalize_symbol

# How long a heads-up arms the next levels message as a scalp.
SETUP_TTL = timedelta(minutes=15)
# Scalps go stale fast — do not sit on a pending zone for hours.
PENDING_TTL = timedelta(minutes=3)

SCALP_ORDER_COMMENT = "TG Copier scalp"

_DIRECTION_WORDS = r"BUY|SELL|LONG|SHORT"
_DIRECTION_MAP = {
    "BUY": "BUY",
    "LONG": "BUY",
    "SELL": "SELL",
    "SHORT": "SELL",
}

_SETUP_MARKERS = (
    "scalping setup",
    "scalp setup",
    "lets scalping",
    "let's scalping",
    "lets scalp",
    "let's scalp",
    "scalping",
    "scalp now",
)

_DIRECTION_RE = re.compile(rf"\b({_DIRECTION_WORDS})\b", re.IGNORECASE)
_SYMBOL_NEAR_DIR_RE = re.compile(
    rf"\b({_DIRECTION_WORDS})\b\s+([A-Za-z]{{3,10}})",
    re.IGNORECASE,
)
_SYMBOL_BEFORE_DIR_RE = re.compile(
    rf"\b([A-Za-z]{{3,10}})\b\s+({_DIRECTION_WORDS})\b",
    re.IGNORECASE,
)
_SL_RE = re.compile(
    r"\b(?:SL|S/?L|STOP(?:\s*LOSS)?)\b\s*[:=@-]?\s*\d",
    re.IGNORECASE,
)
_TP_RE = re.compile(r"\b(?:TP\d*|TARGETS?)\b\s*[:=@-]?\s*\d", re.IGNORECASE)

_FILLER = {
    "NOW", "TODAY", "HERE", "THIS", "IT", "ALL", "MORE", "THE", "AT",
    "LIMIT", "STOP", "ZONE", "SIGNAL", "ENTRY", "ASAP", "AGAIN",
    "TARGET", "TARGETS", "LOSS", "SLOWLY", "HIGH", "RISK", "LOW",
    "SETUP", "OUR", "TRADE", "LETS", "LET", "SCALPING", "SCALP",
}


@dataclass
class ScalpSetup:
    channel: str
    direction: str | None = None
    symbol: str | None = None
    created_at: datetime = field(default_factory=datetime.now)
    expires_at: datetime = field(default_factory=lambda: datetime.now() + SETUP_TTL)
    raw_text: str = ""

    def alive(self, now: datetime | None = None) -> bool:
        return (now or datetime.now()) < self.expires_at


@dataclass
class ScalpOpenTrade:
    signal_id: int
    channel: str | None
    symbol: str
    direction: str
    tp1: float
    tickets: set[int] = field(default_factory=set)
    be_done: bool = False


class ScalpMemory:
    """Per-channel heads-up + open scalp trade tracking (thread-safe)."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._setups: dict[str, ScalpSetup] = {}
        self._open: dict[int, ScalpOpenTrade] = {}

    @staticmethod
    def _key(channel: str | None) -> str:
        return (channel or "").strip() or "__unknown__"

    def remember_setup(
        self,
        channel: str | None,
        *,
        direction: str | None,
        symbol: str | None,
        raw_text: str,
        ttl: timedelta = SETUP_TTL,
    ) -> ScalpSetup:
        now = datetime.now()
        setup = ScalpSetup(
            channel=self._key(channel),
            direction=direction,
            symbol=symbol,
            created_at=now,
            expires_at=now + ttl,
            raw_text=raw_text,
        )
        with self._lock:
            self._setups[setup.channel] = setup
        return setup

    def consume_setup(self, channel: str | None) -> ScalpSetup | None:
        key = self._key(channel)
        with self._lock:
            setup = self._setups.get(key)
            if setup is None:
                return None
            if not setup.alive():
                self._setups.pop(key, None)
                return None
            self._setups.pop(key, None)
            return setup

    def peek_setup(self, channel: str | None) -> ScalpSetup | None:
        key = self._key(channel)
        with self._lock:
            setup = self._setups.get(key)
            if setup is None:
                return None
            if not setup.alive():
                self._setups.pop(key, None)
                return None
            return setup

    def track_open(
        self,
        signal_id: int,
        *,
        channel: str | None,
        symbol: str,
        direction: str,
        tp1: float,
        tickets: list[int],
    ) -> None:
        with self._lock:
            self._open[int(signal_id)] = ScalpOpenTrade(
                signal_id=int(signal_id),
                channel=channel,
                symbol=symbol,
                direction=direction,
                tp1=float(tp1),
                tickets={int(t) for t in tickets if t},
            )

    def open_trades(self) -> list[ScalpOpenTrade]:
        with self._lock:
            return [ScalpOpenTrade(
                signal_id=item.signal_id,
                channel=item.channel,
                symbol=item.symbol,
                direction=item.direction,
                tp1=item.tp1,
                tickets=set(item.tickets),
                be_done=item.be_done,
            ) for item in self._open.values()]

    def open_for_channel(self, channel: str | None) -> list[ScalpOpenTrade]:
        key = self._key(channel)
        with self._lock:
            return [
                item for item in self._open.values()
                if self._key(item.channel) == key and not item.be_done
            ]

    def mark_be_done(self, signal_id: int) -> None:
        with self._lock:
            item = self._open.get(int(signal_id))
            if item is not None:
                item.be_done = True

    def drop_signal(self, signal_id: int) -> None:
        with self._lock:
            self._open.pop(int(signal_id), None)

    def drop_ticket(self, ticket: int) -> None:
        with self._lock:
            gone: list[int] = []
            for signal_id, item in self._open.items():
                item.tickets.discard(int(ticket))
                if not item.tickets:
                    gone.append(signal_id)
            for signal_id in gone:
                self._open.pop(signal_id, None)


def _normalize_direction(raw: str) -> str:
    return _DIRECTION_MAP[raw.strip().upper()]


def parse_heads_up(raw_text: str) -> tuple[str | None, str | None] | None:
    """Return (direction, symbol) for a scalp heads-up, or None if not one.

    A heads-up names direction (and usually the symbol) but has no SL/TP levels.
    """
    text = " ".join((raw_text or "").strip().split())
    if not text:
        return None
    lower = text.lower()
    if not any(marker in lower for marker in _SETUP_MARKERS):
        return None
    # Partial levels, conflicting directions and management chatter must
    # never become market orders.
    if (_SL_RE.search(text) or _TP_RE.search(text)
            or len({_normalize_direction(d) for d in _DIRECTION_RE.findall(text)}) != 1
            or re.search(r"\b(?:cancel|closed?|avoid|skip|not|no|don['’]t|wait|hit|profit|limit|stop|entry|running|void)\b", lower)):
        return None
    if re.search(r"\d", text):
        return None

    direction: str | None = None
    symbol: str | None = None

    # Prefer "SELL gold" / "gold SELL" over "scalping SELL".
    near = _SYMBOL_NEAR_DIR_RE.search(text)
    if near:
        direction = _normalize_direction(near.group(1))
        token = near.group(2).upper()
        if token not in _FILLER:
            symbol = normalize_symbol(token)
    if symbol is None:
        before = _SYMBOL_BEFORE_DIR_RE.search(text)
        if before and before.group(1).upper() not in _FILLER:
            direction = _normalize_direction(before.group(2))
            symbol = normalize_symbol(before.group(1))
    if direction is None:
        match = _DIRECTION_RE.search(text)
        if match:
            direction = _normalize_direction(match.group(1))

    if direction is None:
        return None
    if symbol is None and re.search(r"\bgold\b", lower):
        symbol = "XAUUSD"
    return direction, symbol


def is_scalp_levels_hint(raw_text: str) -> bool:
    """True when the levels message itself marks a scalp (no prior heads-up needed)."""
    lower = " ".join((raw_text or "").lower().split())
    return any(marker in lower for marker in _SETUP_MARKERS)


def is_management_message(raw_text: str) -> bool:
    """Channel follow-up: TP1 touched / close & set breakeven (do not close for us)."""
    lower = " ".join((raw_text or "").lower().split())
    if not lower:
        return False
    has_tp1 = (
        "touch tp1" in lower
        or "touched tp1" in lower
        or "touch tp 1" in lower
        or "tp1" in lower
        or "tp 1" in lower
    )
    has_touch = "touch" in lower
    has_be = (
        "breakeven" in lower
        or "break even" in lower
        or "break-even" in lower
        or "be if you" in lower
    )
    has_close = (
        "close our trade" in lower
        or "close the trade" in lower
        or "lets close" in lower
        or "let's close" in lower
        or "let’s close" in lower
    )
    has_round = "round 1" in lower and (has_tp1 or has_touch)
    if has_round:
        return True
    if has_tp1 and (has_touch or has_be or has_close):
        return True
    if has_close and has_be:
        return True
    return False


def entry_decision(
    direction: str,
    live_price: float,
    entry_low: float,
    entry_high: float,
    tp1: float,
) -> str:
    """Return enter | wait | skip for a scalp with an entry zone."""
    low = float(entry_low)
    high = float(entry_high)
    live = float(live_price)
    target = float(tp1)
    if low > high:
        low, high = high, low

    if low <= live <= high:
        return "enter"

    direction = direction.upper()
    if direction == "SELL":
        # Still above the zone — wait for price to come into it.
        if live > high:
            return "wait"
        # Already through the zone toward TP1, or TP1 itself is touched.
        if live < low or live <= target:
            return "skip"
        return "skip"

    if direction == "BUY":
        if live < low:
            return "wait"
        if live > high or live >= target:
            return "skip"
        return "skip"

    return "skip"


def skip_reason(
    direction: str,
    live_price: float,
    entry_low: float,
    entry_high: float,
    tp1: float,
) -> str:
    live = float(live_price)
    if direction.upper() == "SELL":
        if live <= float(tp1):
            return (
                f"Scalp skipped: live {live:g} already at/through TP1 {float(tp1):g}"
            )
        return (
            f"Scalp skipped: live {live:g} already past entry zone "
            f"{float(entry_low):g}-{float(entry_high):g} toward TP1"
        )
    if live >= float(tp1):
        return f"Scalp skipped: live {live:g} already at/through TP1 {float(tp1):g}"
    return (
        f"Scalp skipped: live {live:g} already past entry zone "
        f"{float(entry_low):g}-{float(entry_high):g} toward TP1"
    )


def tp1_touched(direction: str, live_price: float, tp1: float) -> bool:
    if direction.upper() == "BUY":
        return float(live_price) >= float(tp1)
    return float(live_price) <= float(tp1)
