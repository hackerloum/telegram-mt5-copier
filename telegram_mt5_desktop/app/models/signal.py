from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class Signal:
    raw_text: str
    direction: str
    symbol: str
    sl: float
    tp: float
    tp_levels: list[float] = field(default_factory=list)
    entry_low: Optional[float] = None
    entry_high: Optional[float] = None
    source_channel: Optional[str] = None
    telegram_message_id: Optional[int] = None
    received_at: datetime = field(default_factory=datetime.now)
    is_scalp: bool = False
    instant_scalp: bool = False

    def summary(self) -> str:
        entry = ""
        if self.entry_low is not None and self.entry_high is not None:
            entry = f" ENTRY {self.entry_low:g}-{self.entry_high:g}"
        scalp = " [scalp]" if self.is_scalp else ""
        if len(self.tp_levels) > 1:
            levels = ", ".join(f"{level:g}" for level in self.tp_levels)
            return f"{self.direction} {self.symbol}{entry} SL {self.sl:g} TP1 {self.tp:g} ALL_TP [{levels}]{scalp}"
        return f"{self.direction} {self.symbol}{entry} SL {self.sl:g} TP {self.tp:g}{scalp}"
