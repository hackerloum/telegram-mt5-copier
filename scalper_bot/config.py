"""Configuration loader — reads from .env (BOM-safe)."""
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ENV_PATH = Path(__file__).resolve().parent / ".env"
load_dotenv(ENV_PATH, encoding="utf-8-sig")


def _str(key: str, default: str = "") -> str:
    return (os.getenv(key) or default).strip()


def _float(key: str, default: float) -> float:
    try:
        return float(os.getenv(key, default))
    except (TypeError, ValueError):
        return default


def _int(key: str, default: int) -> int:
    try:
        return int(float(os.getenv(key, default)))
    except (TypeError, ValueError):
        return default


def _bool(key: str, default: bool) -> bool:
    return str(os.getenv(key, default)).strip().lower() in {"1", "true", "yes", "on"}


@dataclass
class Config:
    mt5_path: str = _str("MT5_PATH")
    symbol: str = _str("SYMBOL", "XAUUSD")
    timeframe: str = _str("TIMEFRAME", "M1")

    demo_only: bool = _bool("DEMO_ONLY", True)
    kill_switch: bool = _bool("KILL_SWITCH", False)

    ema_fast: int = _int("EMA_FAST", 9)
    ema_slow: int = _int("EMA_SLOW", 21)
    ema_trend: int = _int("EMA_TREND", 50)
    rsi_period: int = _int("RSI_PERIOD", 14)
    rsi_long_max: float = _float("RSI_LONG_MAX", 70)
    rsi_short_min: float = _float("RSI_SHORT_MIN", 30)
    atr_period: int = _int("ATR_PERIOD", 14)

    lot: float = _float("LOT", 0.01)
    sl_atr_mult: float = _float("SL_ATR_MULT", 1.5)
    tp_atr_mult: float = _float("TP_ATR_MULT", 1.5)
    max_spread: float = _float("MAX_SPREAD", 0.50)
    max_open_trades: int = _int("MAX_OPEN_TRADES", 1)
    breakeven_atr: float = _float("BREAKEVEN_ATR", 0.0)

    daily_loss_limit: float = _float("DAILY_LOSS_LIMIT", 50.0)
    daily_profit_target: float = _float("DAILY_PROFIT_TARGET", 0.0)
    max_trades_per_day: int = _int("MAX_TRADES_PER_DAY", 30)

    session_enabled: bool = _bool("SESSION_ENABLED", False)
    session_start: str = _str("SESSION_START", "07:00")
    session_end: str = _str("SESSION_END", "20:00")

    poll_seconds: float = _float("POLL_SECONDS", 2)


config = Config()
