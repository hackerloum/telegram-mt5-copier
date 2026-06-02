"""
Parameter optimizer — sweeps timeframe / SL-TP / EMA combos over MT5 history,
runs the real backtest engine for each, and ranks them.

Usage:
    python optimizer.py [days]      # default 21

Honest note: the "best" here is in-sample. Always re-check the winner on a
DIFFERENT period (out-of-sample) before trusting it. A config that only works
on one slice of history is curve-fitting, not an edge.
"""
import itertools
import sys
from datetime import datetime, timedelta
from types import SimpleNamespace

import MetaTrader5 as mt5

from config import config
import backtest

# ---- Parameter grid (kept moderate so it finishes in a couple minutes) ----
TIMEFRAMES = ["M5", "M15"]                 # M1 is mostly noise; skip by default
SL_TP = [(1.0, 2.0), (1.0, 3.0), (1.5, 2.25), (1.5, 3.0)]   # favour TP > SL
EMA_SETS = [(9, 21, 50), (12, 26, 50), (21, 50, 200)]
RSI_LONG_MAX = 70
RSI_SHORT_MIN = 30

_TF = {"M1": mt5.TIMEFRAME_M1, "M5": mt5.TIMEFRAME_M5,
       "M15": mt5.TIMEFRAME_M15, "M30": mt5.TIMEFRAME_M30, "H1": mt5.TIMEFRAME_H1}


def _load(tf_name: str, days: int):
    end = datetime.now()
    start = end - timedelta(days=days)
    return mt5.copy_rates_range(config.symbol, _TF[tf_name], start, end)


def _cfg(ema, sl_mult, tp_mult) -> SimpleNamespace:
    return SimpleNamespace(
        ema_fast=ema[0], ema_slow=ema[1], ema_trend=ema[2],
        rsi_period=config.rsi_period, rsi_long_max=RSI_LONG_MAX, rsi_short_min=RSI_SHORT_MIN,
        atr_period=config.atr_period, sl_atr_mult=sl_mult, tp_atr_mult=tp_mult,
        lot=config.lot,
    )


def main(days: int):
    ok = mt5.initialize(path=config.mt5_path) if config.mt5_path else mt5.initialize()
    if not ok:
        print("MT5 initialize failed:", mt5.last_error())
        return
    mt5.symbol_select(config.symbol, True)

    results = []
    combos = list(itertools.product(TIMEFRAMES, SL_TP, EMA_SETS))
    print(f"Optimizing {config.symbol} over {days} days — {len(combos)} combinations...\n")

    rates_cache = {}
    for tf, (sl_mult, tp_mult), ema in combos:
        if tf not in rates_cache:
            rates_cache[tf] = _load(tf, days)
        rates = rates_cache[tf]
        if rates is None or len(rates) < backtest.WINDOW + 10:
            continue
        cfg = _cfg(ema, sl_mult, tp_mult)
        trades = backtest.simulate(rates, cfg)
        s = backtest.stats_from_trades(trades)
        s.update({"tf": tf, "sl": sl_mult, "tp": tp_mult, "ema": ema})
        results.append(s)
        print(f"  {tf:>3}  EMA{ema[0]}/{ema[1]}/{ema[2]:<3}  SL{sl_mult}/TP{tp_mult}  "
              f"-> {s['trades']:>4} trades  {s['win_rate']:>5.1f}% WR  PF {s['pf']:.2f}  net ${s['net']:,.2f}")

    mt5.shutdown()

    # Rank by net P/L, require a minimum trade count to be meaningful
    valid = [r for r in results if r["trades"] >= 15]
    valid.sort(key=lambda r: r["net"], reverse=True)

    print("\n" + "=" * 70)
    print(f"  TOP 5 CONFIGS — {config.symbol}, {days} days")
    print("=" * 70)
    if not valid:
        print("  No configuration produced enough trades to judge. Try more days.")
        return
    for r in valid[:5]:
        print(f"  {r['tf']:>3}  EMA {r['ema'][0]}/{r['ema'][1]}/{r['ema'][2]}  "
              f"SL {r['sl']}xATR  TP {r['tp']}xATR")
        print(f"       {r['trades']} trades | {r['win_rate']:.1f}% win | "
              f"PF {r['pf']:.2f} | net ${r['net']:,.2f} | maxDD ${r['max_dd']:,.2f}")

    best = valid[0]
    print("=" * 70)
    if best["net"] > 0 and best["pf"] > 1.2:
        print("  Best config is profitable IN-SAMPLE. Next: validate out-of-sample,")
        print("  set these values in .env, then demo-test before going live.")
        print(f"\n  Suggested .env:")
        print(f"    TIMEFRAME={best['tf']}")
        print(f"    EMA_FAST={best['ema'][0]}")
        print(f"    EMA_SLOW={best['ema'][1]}")
        print(f"    EMA_TREND={best['ema'][2]}")
        print(f"    SL_ATR_MULT={best['sl']}")
        print(f"    TP_ATR_MULT={best['tp']}")
    else:
        print("  HONEST RESULT: no tested config is convincingly profitable on this")
        print("  data. This EMA-crossover approach may not have an edge on this symbol.")
        print("  Don't run it live. Consider a different strategy or symbol.")
    print("=" * 70)


if __name__ == "__main__":
    days = int(sys.argv[1]) if len(sys.argv) > 1 else 21
    main(days)
