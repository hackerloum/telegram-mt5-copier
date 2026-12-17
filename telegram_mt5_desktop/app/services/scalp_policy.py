"""Smart scalp configuration and deterministic decisions shared by replay and MT5."""
import math
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Policy(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    enabled: bool = False
    lot_per_position: float = Field(0.01, gt=0, le=100)
    initial: int = Field(2, ge=1, le=10)
    maximum: int = Field(4, ge=1, le=10)
    risk_pct: float = Field(1, gt=0, le=5)
    atr_multiple: float = Field(1.5, ge=0.5, le=5)
    wait_minutes: int = Field(5, ge=1, le=30)
    max_losses: int = Field(3, ge=1, le=20)
    spread_pct: float = Field(10, gt=0, le=30)
    split: list[int] = Field(default_factory=lambda: [1, 2, 1], min_length=1, max_length=10)
    additions: bool = True
    momentum: bool = True
    trailing: bool = True
    reports: bool = True
    close_instruction: Literal["protect", "freeze"] = "protect"

    @model_validator(mode="after")
    def validate_plan(self):
        if self.initial > self.maximum:
            raise ValueError("Initial positions cannot exceed maximum positions")
        if not all(1 <= n <= 10 for n in self.split):
            raise ValueError("Each split count must be between 1 and 10")
        return self


def policy(db):
    return Policy.model_validate_json(db.get_setting("smart_scalping") or "{}")


def momentum_ok(closes, sign):
    """EMA(5) versus EMA(13), last candle and 14-bar RSI on closed bars."""
    if len(closes) < 15 or not all(math.isfinite(c) and c > 0 for c in closes):
        return False

    def ema(period):
        value = closes[0]
        for close in closes[1:]:
            value += (close - value) * 2 / (period + 1)
        return value

    moves = [sign * (b - a) for a, b in zip(closes[-15:-1], closes[-14:])]
    total = sum(abs(delta) for delta in moves)
    rsi = 100 * sum(max(delta, 0) for delta in moves) / total if total else 50
    return sign * (ema(5) - ema(13)) > 0 and moves[-1] > 0 and 50 < rsi < 85


def exits(levels, sign, split, count):
    """Sort targets by distance, keeping the first published TP exclusively for BE."""
    if not levels:
        return [0.0] * count
    later = sorted({t for t in levels if sign * (t - levels[0]) > 0}, reverse=sign < 0)
    if not later:
        return [0.0] * count
    slots = [t for t, n in zip(later, split) for _ in range(n)]
    return (slots + [later[-1]] * count)[:count]


class Plan(BaseModel):
    channel: str
    symbol: str
    direction: Literal["BUY", "SELL"]
    account: str
    signal_id: int
    message_id: int
    started: float
    config: Policy
    budget: float
    sl: float
    distance: float
    # Existing positions retain the sizing rules in effect at entry.
    adaptive_minimum: bool = False
    tickets: list[int] = Field(default_factory=list)
    levels: list[float] = Field(default_factory=list)
    low: float | None = None
    high: float | None = None
    frozen: bool = False
    be: bool = False
    pending_send: bool = False
    last_add: float = 0
    last_reason: str = ""
    last_levels_id: int | None = None
    finished: bool = False

    @property
    def sign(self):
        return 1 if self.direction == "BUY" else -1

    def target(self, index):
        return exits(self.levels, self.sign, self.config.split, self.config.maximum)[index]

    def add_block(self, live, price, positions, frames):
        if self.low is None or self.high is None or not self.low <= price <= self.high:
            return "Outside entry zone"
        if any(self.sign * (live - p["price_open"]) <= 0 for p in positions):
            return "Waiting for all legs to be profitable"
        if self.sign * (live - self.sl) < self.distance * 0.5:
            return "Too close to stop"
        if self.sign * (self.levels[0] - price) <= self.distance * 0.1:
            return "Too close to TP1"
        if self.config.momentum and not all(momentum_ok(frames.get(tf, []), self.sign)
                                            for tf in ("M1", "M5")):
            return "M1/M5 momentum unconfirmed or overextended"
        return ""
