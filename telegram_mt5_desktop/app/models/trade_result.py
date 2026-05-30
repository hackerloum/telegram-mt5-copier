from dataclasses import dataclass
from typing import Optional


@dataclass
class TradeResult:
    success: bool
    message: str
    retcode: Optional[int] = None
    ticket: Optional[int] = None
    price: Optional[float] = None
    raw_result: Optional[str] = None

