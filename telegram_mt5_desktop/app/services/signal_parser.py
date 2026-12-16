import re

from app.models.signal import Signal
from app.utils.symbol_normalizer import normalize_symbol


class SignalParser:
    DIRECTION_WORDS = r"BUY|SELL|LONG|SHORT"
    DIRECTION_MAP = {
        "BUY": "BUY",
        "LONG": "BUY",
        "SELL": "SELL",
        "SHORT": "SELL",
    }

    DIRECTION_FIRST_RE = re.compile(
        rf"\b({DIRECTION_WORDS})\b\s+([A-Z/]+)",
        re.IGNORECASE,
    )
    SYMBOL_FIRST_RE = re.compile(
        rf"\b([A-Z/]+)\b\s+({DIRECTION_WORDS})\b",
        re.IGNORECASE,
    )
    ENTRY_RANGE_RE = re.compile(
        r"\b(?:ENTRY|ZONE)\b\s*[:=@]?\s*(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)",
        re.IGNORECASE,
    )
    AT_RANGE_RE = re.compile(r"@\s*(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)")
    SL_RE = re.compile(
        r"\b(?:SL|S/?L|STOP(?:\s*LOSS)?)\b\s*[:=@-]?\s*(\d+(?:\.\d+)?)",
        re.IGNORECASE,
    )
    # Handles "TP1 4514", "TP1: 4514", "TP 4514", and the tricky "TP 1 : 4514"
    # (a detached index followed by a separator must NOT be read as the price).
    TP_RE = re.compile(
        r"\bTP\d*\b\s*(?:\d{1,2}\s*[:=@\-]\s*)?[:=@\-]?\s*(\d+(?:\.\d+)?)",
        re.IGNORECASE,
    )
    # "Target 1: 3677.5", "Targets: 3677.5", "Target:3672"
    TARGET_RE = re.compile(
        r"\bTARGETS?\s*\d*\b\s*[:=@\-]?\s*(\d+(?:\.\d+)?)",
        re.IGNORECASE,
    )

    def parse(
        self,
        raw_text: str,
        source_channel: str | None = None,
        telegram_message_id: int | None = None,
    ) -> Signal:
        text = " ".join(raw_text.strip().split())
        order_match = self._find_order(text)
        sl_match = self.SL_RE.search(text)
        tp_matches = self._find_tp_levels(text)

        if not order_match:
            raise ValueError("No BUY/SELL or LONG/SHORT signal found")
        if not sl_match:
            raise ValueError("Signal rejected: SL is required")
        if not tp_matches:
            raise ValueError("Signal rejected: TP is required")

        direction, symbol = order_match
        sl_value = float(sl_match.group(1))
        tp_levels = [float(value) for value in tp_matches]

        # Safety guard: drop implausible TP values that come from mis-parsed
        # labels (e.g. "TP 1 : 4456" yielding 1). A real TP sits within a wide
        # band around the stop loss; anything outside is almost certainly noise.
        low, high = sl_value * 0.5, sl_value * 2.0
        plausible = [tp for tp in tp_levels if low <= tp <= high]
        if not plausible:
            raise ValueError("Signal rejected: implausible TP levels")
        tp_levels = plausible

        entry_range = self._find_entry_range(text)

        return Signal(
            raw_text=raw_text,
            direction=direction,
            symbol=symbol,
            sl=float(sl_match.group(1)),
            tp=tp_levels[0],
            tp_levels=tp_levels,
            entry_low=entry_range[0] if entry_range else None,
            entry_high=entry_range[1] if entry_range else None,
            source_channel=source_channel,
            telegram_message_id=telegram_message_id,
        )

    # Filler words that appear right after BUY/SELL and get mistaken for the
    # symbol (e.g. "XAUUSD | BUY NOW" parsed as symbol NOW → "no tick for NOW").
    FILLER_WORDS = {
        "NOW", "TODAY", "HERE", "THIS", "IT", "ALL", "MORE", "THE", "AT",
        "LIMIT", "STOP", "ZONE", "SIGNAL", "ENTRY", "ASAP", "AGAIN",
        "TARGET", "TARGETS", "LOSS",
    }
    ANY_SYMBOL_RE = re.compile(r"\b([A-Z]{3,10}(?:/[A-Z]{3,6})?m?)\b")

    def _normalize_direction(self, raw: str) -> str:
        return self.DIRECTION_MAP[raw.strip().upper()]

    def _find_order(self, text: str) -> tuple[str, str] | None:
        symbol_first = self.SYMBOL_FIRST_RE.search(text)
        if symbol_first and symbol_first.group(1).upper() not in self.FILLER_WORDS:
            return (
                self._normalize_direction(symbol_first.group(2)),
                normalize_symbol(symbol_first.group(1)),
            )

        direction_first = self.DIRECTION_FIRST_RE.search(text)
        if direction_first:
            direction = self._normalize_direction(direction_first.group(1))
            symbol = direction_first.group(2).upper()
            if symbol in self.FILLER_WORDS:
                rescued = self._rescue_symbol(text)
                if rescued is None:
                    return None
                symbol = rescued
            return direction, normalize_symbol(symbol)

        return None

    def _rescue_symbol(self, text: str) -> str | None:
        """When the token after BUY/SELL is filler (NOW, TODAY…), find the real
        symbol elsewhere in the message (e.g. 'XAUUSD | BUY NOW')."""
        skip = self.FILLER_WORDS | {
            "BUY", "SELL", "LONG", "SHORT", "TP", "SL", "AND", "FOR", "WITH",
        }
        for match in self.ANY_SYMBOL_RE.finditer(text):
            candidate = match.group(1)
            if candidate.upper() not in skip:
                return candidate
        return None

    def _find_tp_levels(self, text: str) -> list[str]:
        # Prefer labeled Target lines when present; otherwise classic TP tokens.
        targets = self.TARGET_RE.findall(text)
        if targets:
            return list(targets)
        return list(self.TP_RE.findall(text))

    def _find_entry_range(self, text: str) -> tuple[float, float] | None:
        match = self.ENTRY_RANGE_RE.search(text) or self.AT_RANGE_RE.search(text)
        if not match:
            return None

        first = float(match.group(1))
        second = self._expand_range_value(match.group(1), match.group(2))
        return min(first, second), max(first, second)

    @staticmethod
    def _expand_range_value(first_text: str, second_text: str) -> float:
        if "." in second_text:
            return float(second_text)

        first_int = first_text.split(".", 1)[0]
        second_int = second_text
        if len(second_int) < len(first_int):
            prefix = first_int[: -len(second_int)]
            return float(prefix + second_int)

        return float(second_text)
