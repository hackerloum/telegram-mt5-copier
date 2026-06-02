"""
XAUUSD Scalping Bot — standalone.

Technical EMA-crossover scalper with trend + RSI filters and ATR-based SL/TP.
Demo-first: refuses to trade a live account unless DEMO_ONLY=false in .env.

Run:  python bot.py
Stop: Ctrl+C
"""
import logging
import signal
import sys
import time
from datetime import datetime, time as dtime
from logging.handlers import RotatingFileHandler
from pathlib import Path

from config import config
from mt5_client import MT5Client, SUCCESS
from strategy import Strategy

# ---------------- logging ----------------
LOG_DIR = Path(__file__).resolve().parent / "logs"
LOG_DIR.mkdir(exist_ok=True)
logger = logging.getLogger("scalper")
logger.setLevel(logging.INFO)
_fmt = logging.Formatter("%(asctime)s  %(levelname)-7s  %(message)s", "%Y-%m-%d %H:%M:%S")
_fh = RotatingFileHandler(LOG_DIR / "scalper.log", maxBytes=2_000_000, backupCount=5, encoding="utf-8")
_fh.setFormatter(_fmt)
_ch = logging.StreamHandler(sys.stdout)
_ch.setFormatter(_fmt)
logger.addHandler(_fh)
logger.addHandler(_ch)

_running = True


def _stop(*_):
    global _running
    _running = False
    logger.info("Shutdown requested…")


signal.signal(signal.SIGINT, _stop)
signal.signal(signal.SIGTERM, _stop)


def _in_session() -> bool:
    if not config.session_enabled:
        return True
    now = datetime.now().time()
    try:
        sh, sm = map(int, config.session_start.split(":"))
        eh, em = map(int, config.session_end.split(":"))
    except ValueError:
        return True
    start, end = dtime(sh, sm), dtime(eh, em)
    return start <= now <= end if start <= end else (now >= start or now <= end)


def _manage_breakeven(mt5c: MT5Client, last_atr: float):
    """Move SL to entry once price is BREAKEVEN_ATR x ATR in profit."""
    if config.breakeven_atr <= 0 or last_atr <= 0:
        return
    buffer_dist = config.breakeven_atr * last_atr
    for p in mt5c.my_positions():
        ticket = int(p["ticket"])
        entry = float(p["price_open"])
        cur = float(p["price_current"])
        sl = float(p["sl"])
        tp = float(p["tp"])
        is_buy = int(p["type"]) == 0
        profit = (cur - entry) if is_buy else (entry - cur)
        if profit >= buffer_dist:
            if (is_buy and sl < entry) or ((not is_buy) and (sl == 0 or sl > entry)):
                r = mt5c.modify_sl(ticket, entry, tp)
                if r.get("retcode") == SUCCESS:
                    logger.info(f"Moved #{ticket} to break-even @ {entry:.3f}")


def main():
    logger.info("=" * 60)
    logger.info(f"XAUUSD Scalper starting — symbol={config.symbol} tf={config.timeframe}")
    mt5c = MT5Client(config)

    if not mt5c.connect():
        logger.error(f"Could not connect to MetaTrader 5: {mt5c.last_error}")
        logger.error("Make sure the MT5 terminal is OPEN and logged into your broker, then retry.")
        return

    acct = mt5c.account()
    if not acct:
        logger.error("No account info. Is MT5 logged into a broker?")
        return

    demo = mt5c.is_demo()
    logger.info(f"Account {acct.get('login')} | {'DEMO' if demo else 'LIVE'} | "
                f"balance {acct.get('balance')} {acct.get('currency')}")

    if config.demo_only and not demo:
        logger.error("DEMO_ONLY is true but this is a LIVE account. Refusing to trade. "
                     "Set DEMO_ONLY=false in .env to allow live trading (at your own risk).")
        return

    strat = Strategy(config)
    last_candle_time = 0
    last_atr = 0.0
    halted_reason = ""

    logger.info("Running. Press Ctrl+C to stop.")
    while _running:
        try:
            # ----- daily guards -----
            pl = mt5c.closed_profit_today()
            if config.daily_loss_limit > 0 and pl <= -abs(config.daily_loss_limit):
                if halted_reason != "loss":
                    logger.warning(f"Daily loss limit hit ({pl:.2f}). No new trades today.")
                    halted_reason = "loss"
            elif config.daily_profit_target > 0 and pl >= config.daily_profit_target:
                if halted_reason != "profit":
                    logger.info(f"Daily profit target hit ({pl:.2f}). No new trades today.")
                    halted_reason = "profit"
            elif mt5c.trades_today() >= config.max_trades_per_day:
                if halted_reason != "count":
                    logger.info("Max trades for today reached. No new trades.")
                    halted_reason = "count"
            else:
                halted_reason = ""

            # ----- manage open trades every loop -----
            _manage_breakeven(mt5c, last_atr)

            # ----- only evaluate on a NEW closed candle -----
            rates = mt5c.rates(250)
            if rates is None or len(rates) < 2:
                time.sleep(config.poll_seconds)
                continue

            candle_time = int(rates[-1]["time"])
            if candle_time == last_candle_time:
                time.sleep(config.poll_seconds)
                continue
            last_candle_time = candle_time

            # ----- entry gate checks -----
            if config.kill_switch:
                time.sleep(config.poll_seconds)
                continue
            if halted_reason:
                time.sleep(config.poll_seconds)
                continue
            if not _in_session():
                time.sleep(config.poll_seconds)
                continue
            if len(mt5c.my_positions()) >= config.max_open_trades:
                time.sleep(config.poll_seconds)
                continue
            spread = mt5c.spread()
            if spread > config.max_spread:
                logger.info(f"Spread {spread:.2f} > max {config.max_spread} — skipping")
                time.sleep(config.poll_seconds)
                continue

            # ----- strategy -----
            sig = strat.evaluate(rates)
            if sig:
                last_atr = sig.atr
                logger.info(f"SIGNAL {sig.direction} | {sig.reason} | ATR={sig.atr:.3f} "
                            f"SL={sig.sl_distance:.3f} TP={sig.tp_distance:.3f}")
                result = mt5c.open_market(sig.direction, config.lot, sig.sl_distance, sig.tp_distance)
                if result.get("retcode") == SUCCESS:
                    logger.info(f"  -> OPENED {sig.direction} {config.lot} lots, ticket {result.get('order')}")
                else:
                    logger.error(f"  -> ORDER FAILED retcode={result.get('retcode')} {result.get('comment')}")

            time.sleep(config.poll_seconds)

        except Exception as exc:  # never let the loop die
            logger.exception(f"Loop error: {exc}")
            time.sleep(config.poll_seconds)

    mt5c.shutdown()
    logger.info("Stopped cleanly.")


if __name__ == "__main__":
    main()
