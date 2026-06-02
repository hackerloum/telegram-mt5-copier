"""
Scalping strategy — EMA crossover with trend filter + RSI guard.

Long  : fast EMA crosses ABOVE slow EMA, price above trend EMA, RSI < long_max
Short : fast EMA crosses BELOW slow EMA, price below trend EMA, RSI > short_min

SL/TP are sized from ATR so the strategy adapts to current volatility.
Only one signal is emitted per crossover (no re-entry on the same cross).
"""
from dataclasses import dataclass

import numpy as np

import indicators


@dataclass
class Signal:
    direction: str          # "BUY" or "SELL"
    sl_distance: float      # price distance for stop loss
    tp_distance: float      # price distance for take profit
    reason: str
    atr: float


class Strategy:
    def __init__(self, config):
        self.c = config
        self._last_cross: str | None = None  # "up" / "down" — dedupe per cross

    def evaluate(self, rates) -> Signal | None:
        """
        rates: numpy structured array from MT5 copy_rates (needs 'high','low','close').
        Evaluate on CLOSED candles (caller passes only closed bars).
        """
        close = rates["close"]
        high = rates["high"]
        low = rates["low"]

        need = max(self.c.ema_trend, self.c.ema_slow, self.c.rsi_period, self.c.atr_period) + 5
        if len(close) < need:
            return None

        ema_fast = indicators.ema(close, self.c.ema_fast)
        ema_slow = indicators.ema(close, self.c.ema_slow)
        ema_trend = indicators.ema(close, self.c.ema_trend)
        rsi_val = indicators.rsi(close, self.c.rsi_period)[-1]
        atr_val = indicators.atr(high, low, close, self.c.atr_period)
        if atr_val <= 0:
            return None

        price = float(close[-1])
        f_now, f_prev = ema_fast[-1], ema_fast[-2]
        s_now, s_prev = ema_slow[-1], ema_slow[-2]
        trend = ema_trend[-1]

        crossed_up = f_prev <= s_prev and f_now > s_now
        crossed_down = f_prev >= s_prev and f_now < s_now

        sl = atr_val * self.c.sl_atr_mult
        tp = atr_val * self.c.tp_atr_mult

        # LONG
        if crossed_up and self._last_cross != "up":
            self._last_cross = "up"
            if price > trend and rsi_val < self.c.rsi_long_max:
                return Signal("BUY", sl, tp,
                              f"EMA{self.c.ema_fast}>EMA{self.c.ema_slow} cross, price>trend, RSI {rsi_val:.0f}",
                              atr_val)
            return None  # cross happened but filters failed — still consume the cross

        # SHORT
        if crossed_down and self._last_cross != "down":
            self._last_cross = "down"
            if price < trend and rsi_val > self.c.rsi_short_min:
                return Signal("SELL", sl, tp,
                              f"EMA{self.c.ema_fast}<EMA{self.c.ema_slow} cross, price<trend, RSI {rsi_val:.0f}",
                              atr_val)
            return None

        return None
