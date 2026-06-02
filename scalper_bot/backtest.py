"""
Backtest the scalping strategy over MT5 historical data.

Replays closed candles through the SAME Strategy + config the live bot uses,
simulating one-position-at-a-time with ATR-based SL/TP, and reports the stats
that matter: win rate, profit factor, net P/L, and max drawdown.

Usage:
    python backtest.py [days]          # default 14 days
    python backtest.py 30

Notes / assumptions (tune at the top of the file):
  - CONTRACT_SIZE = 100  (XAUUSD: 1.00 lot = 100 oz, so a $1 move = $100/lot)
  - SPREAD        = entry cost applied against you, in price
  - If a candle could hit BOTH the SL and TP, we assume the SL filled first
    (conservative — real fills are unknowable from OHLC alone).
"""
import sys
from datetime import datetime, timedelta

import MetaTrader5 as mt5

from config import config
from strategy import Strategy

CONTRACT_SIZE = 100.0   # XAUUSD contract size (oz per 1.0 lot)
SPREAD = 0.30           # assumed round-trip-ish entry cost in price units
WINDOW = 250            # bars passed to the strategy each step (matches live)

_TF = {
    "M1": mt5.TIMEFRAME_M1, "M5": mt5.TIMEFRAME_M5,
    "M15": mt5.TIMEFRAME_M15, "M30": mt5.TIMEFRAME_M30, "H1": mt5.TIMEFRAME_H1,
}


def load_rates(days: int):
    ok = mt5.initialize(path=config.mt5_path) if config.mt5_path else mt5.initialize()
    if not ok:
        print("MT5 initialize failed:", mt5.last_error())
        return None
    mt5.symbol_select(config.symbol, True)
    tf = _TF.get(config.timeframe.upper(), mt5.TIMEFRAME_M1)
    end = datetime.now()
    start = end - timedelta(days=days)
    rates = mt5.copy_rates_range(config.symbol, tf, start, end)
    mt5.shutdown()
    return rates


def run(days: int):
    rates = load_rates(days)
    if rates is None or len(rates) < WINDOW + 10:
        print("Not enough history returned. Try fewer days or check the symbol.")
        return

    strat = Strategy(config)
    position = None
    trades = []

    for i in range(WINDOW, len(rates)):
        bar = rates[i]
        high, low, close = float(bar["high"]), float(bar["low"]), float(bar["close"])

        # ---- manage an open position: did this candle hit SL or TP? ----
        if position:
            d = position
            exit_price = None
            outcome = None
            if d["dir"] == "BUY":
                if low <= d["sl"]:
                    exit_price, outcome = d["sl"], "loss"
                elif high >= d["tp"]:
                    exit_price, outcome = d["tp"], "win"
            else:  # SELL
                if high >= d["sl"]:
                    exit_price, outcome = d["sl"], "loss"
                elif low <= d["tp"]:
                    exit_price, outcome = d["tp"], "win"

            if exit_price is not None:
                pnl_price = (exit_price - d["entry"]) if d["dir"] == "BUY" else (d["entry"] - exit_price)
                pnl_money = pnl_price * CONTRACT_SIZE * config.lot
                trades.append({"dir": d["dir"], "pnl_price": pnl_price,
                               "pnl_money": pnl_money, "outcome": outcome})
                position = None

        # ---- look for a new entry only when flat (matches live) ----
        if position is None:
            sig = strat.evaluate(rates[i - WINDOW: i + 1])
            if sig:
                if sig.direction == "BUY":
                    entry = close + SPREAD / 2
                    sl = entry - sig.sl_distance
                    tp = entry + sig.tp_distance
                else:
                    entry = close - SPREAD / 2
                    sl = entry + sig.sl_distance
                    tp = entry - sig.tp_distance
                position = {"dir": sig.direction, "entry": entry, "sl": sl, "tp": tp}

    _report(days, rates, trades)


def _report(days, rates, trades):
    if not trades:
        print(f"\nNo trades generated over {days} days. "
              f"Try a longer period or looser parameters.")
        return

    wins = [t for t in trades if t["outcome"] == "win"]
    losses = [t for t in trades if t["outcome"] == "loss"]
    gross_profit = sum(t["pnl_money"] for t in wins)
    gross_loss = -sum(t["pnl_money"] for t in losses)
    net = sum(t["pnl_money"] for t in trades)
    win_rate = 100 * len(wins) / len(trades)
    pf = (gross_profit / gross_loss) if gross_loss > 0 else float("inf")
    avg_win = (gross_profit / len(wins)) if wins else 0
    avg_loss = (gross_loss / len(losses)) if losses else 0
    expectancy = net / len(trades)

    # equity curve + max drawdown
    equity = 0.0
    peak = 0.0
    max_dd = 0.0
    for t in trades:
        equity += t["pnl_money"]
        peak = max(peak, equity)
        max_dd = max(max_dd, peak - equity)

    first = datetime.fromtimestamp(int(rates[WINDOW]["time"]))
    last = datetime.fromtimestamp(int(rates[-1]["time"]))

    print("\n" + "=" * 52)
    print(f"  BACKTEST — {config.symbol} {config.timeframe}")
    print(f"  {first:%Y-%m-%d %H:%M}  to  {last:%Y-%m-%d %H:%M}")
    print(f"  EMA {config.ema_fast}/{config.ema_slow}/{config.ema_trend}  "
          f"RSI {config.rsi_period}  SL {config.sl_atr_mult}xATR  TP {config.tp_atr_mult}xATR  lot {config.lot}")
    print("=" * 52)
    print(f"  Trades            {len(trades)}")
    print(f"  Wins / Losses     {len(wins)} / {len(losses)}")
    print(f"  Win rate          {win_rate:.1f}%")
    print(f"  Profit factor     {pf:.2f}")
    print(f"  Net P/L           ${net:,.2f}")
    print(f"  Gross profit      ${gross_profit:,.2f}")
    print(f"  Gross loss        -${gross_loss:,.2f}")
    print(f"  Avg win / loss    ${avg_win:,.2f} / -${avg_loss:,.2f}")
    print(f"  Expectancy/trade  ${expectancy:,.2f}")
    print(f"  Max drawdown      ${max_dd:,.2f}")
    print("=" * 52)
    verdict = "PROFITABLE" if net > 0 and pf > 1.2 else ("MARGINAL" if net > 0 else "LOSING")
    print(f"  Verdict: {verdict}  (assumes ${SPREAD} spread, {CONTRACT_SIZE:.0f} oz/lot)")
    print("=" * 52)
    print("  Reminder: past performance != future results. Tune & re-test.")


if __name__ == "__main__":
    days = int(sys.argv[1]) if len(sys.argv) > 1 else 14
    run(days)
