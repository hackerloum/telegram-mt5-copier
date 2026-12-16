from datetime import datetime, timedelta
import logging
import math
import queue
import threading
from typing import Any, Callable

from app.services.scalp import SCALP_ORDER_COMMENT
from app.services.order_safety import (
    APP_MAGIC,
    RETRY_RETCODES,
    adjust_sltp,
    describe_retcode,
    freeze_distance,
    is_app_magic,
    min_stop_distance,
    normalize_volume,
    position_stops_frozen,
)

try:
    import MetaTrader5 as mt5
except ImportError:  # pragma: no cover - depends on local Windows install
    mt5 = None


logger = logging.getLogger("telegram_mt5_copier.mt5")


def choose_order_filling(filling_mode: int) -> int:
    """Pick an MT5 order filling type from a symbol's filling_mode bitmask.

    Symbol bits: FOK=1, IOC=2. Order constants: FOK=0, IOC=1, RETURN=2.
    IOC is preferred. RETURN is the fallback brokers accept when neither bit is set.
    """
    if filling_mode & 2:
        return 1
    if filling_mode & 1:
        return 0
    return 2


def _on_mt5_thread(method: Callable) -> Callable:
    """Run a method on the single MetaTrader5 worker thread.

    The terminal IPC is not safe to call from arbitrary threads, and it is
    tied to the thread that initialized it. Nested calls from that worker
    run inline so close/modify helpers can call each other.
    """

    def wrapper(self, *args, **kwargs):
        worker = getattr(self, "_worker", None)
        if worker is not None and threading.current_thread() is worker:
            return method(self, *args, **kwargs)
        return self._submit(lambda: method(self, *args, **kwargs))

    return wrapper


class MT5Service:
    SUCCESS_RETCODE = 10009

    def __init__(self, terminal_path: str | None = None):
        self.terminal_path = terminal_path
        self.connected = False
        self.last_error = ""
        self._queue: queue.Queue = queue.Queue()
        self._busy = False
        self._busy_lock = threading.Lock()
        self._worker = threading.Thread(
            target=self._worker_loop,
            name="mt5-ipc",
            daemon=True,
        )
        self._worker.start()

    def _worker_loop(self) -> None:
        while True:
            item = self._queue.get()
            if item is None:
                return
            fn, box, event = item
            with self._busy_lock:
                self._busy = True
            try:
                box["result"] = fn()
            except Exception as exc:  # noqa: BLE001 - hand the error back to the caller
                box["error"] = exc
            finally:
                with self._busy_lock:
                    self._busy = False
                event.set()

    def _submit(self, fn: Callable) -> Any:
        box: dict[str, Any] = {}
        event = threading.Event()
        self._queue.put((fn, box, event))
        if not event.wait(60):
            raise TimeoutError("MetaTrader5 call timed out after 60s")
        if "error" in box:
            raise box["error"]
        return box.get("result")

    def worker_queue_idle(self) -> bool:
        """True when no MetaTrader IPC calls are waiting or running."""
        with self._busy_lock:
            busy = self._busy
        return (not busy) and self._queue.empty()

    @_on_mt5_thread
    def initialize(self) -> bool:
        if mt5 is None:
            self.last_error = "MetaTrader5 package is not installed"
            self.connected = False
            return False

        if self.terminal_path:
            ok = mt5.initialize(path=self.terminal_path)
        else:
            ok = mt5.initialize()

        self.connected = bool(ok)
        if not ok:
            self.last_error = str(mt5.last_error())
        else:
            self.last_error = ""
        return self.connected

    @_on_mt5_thread
    def shutdown(self) -> None:
        if mt5 is not None:
            mt5.shutdown()
        self.connected = False

    @_on_mt5_thread
    def account_info(self) -> dict[str, Any] | None:
        if mt5 is None:
            return None
        info = mt5.account_info()
        return info._asdict() if info else None

    @_on_mt5_thread
    def is_demo_account(self) -> bool:
        info = self.account_info()
        if not info:
            return False
        haystack = " ".join(
            str(info.get(key, "")) for key in ("server", "company", "name")
        ).lower()
        return "demo" in haystack

    @_on_mt5_thread
    def symbol_tick(self, symbol: str) -> dict[str, Any] | None:
        if mt5 is None:
            return None
        mt5.symbol_select(symbol, True)
        tick = mt5.symbol_info_tick(symbol)
        return tick._asdict() if tick else None

    @_on_mt5_thread
    def symbol_info(self, symbol: str) -> dict[str, Any] | None:
        if mt5 is None:
            return None
        info = mt5.symbol_info(symbol)
        return info._asdict() if info else None

    @_on_mt5_thread
    def open_positions(self) -> list[dict[str, Any]]:
        if mt5 is None:
            return []
        positions = mt5.positions_get()
        if positions is None:
            return []
        return [position._asdict() for position in positions]

    @_on_mt5_thread
    def app_positions(self) -> list[dict[str, Any]]:
        """Open positions this copier is allowed to manage."""
        return [row for row in self.open_positions() if is_app_magic(row.get("magic"))]

    @_on_mt5_thread
    def open_positions_count(self) -> int:
        return len(self.open_positions())

    @_on_mt5_thread
    def close_position(self, ticket: int) -> dict[str, Any]:
        positions = mt5.positions_get(ticket=ticket) if mt5 is not None else None
        if not positions:
            return {"retcode": None, "comment": f"Position {ticket} not found"}
        return self.close_position_volume(ticket, float(positions[0].volume))

    @_on_mt5_thread
    def close_position_volume(self, ticket: int, volume: float) -> dict[str, Any]:
        if mt5 is None:
            return {"retcode": None, "comment": "MetaTrader5 package is not installed"}

        positions = mt5.positions_get(ticket=ticket)
        if not positions:
            return {"retcode": None, "comment": f"Position {ticket} not found"}

        position = positions[0]
        if not is_app_magic(getattr(position, "magic", 0)):
            return {
                "retcode": None,
                "comment": (
                    f"Refusing to close position {ticket}: magic "
                    f"{getattr(position, 'magic', 0)} is not this copier ({APP_MAGIC})"
                ),
            }
        symbol = position.symbol
        tick = mt5.symbol_info_tick(symbol)
        if not tick:
            return {"retcode": None, "comment": f"No live tick found for {symbol}"}

        is_buy = position.type == mt5.POSITION_TYPE_BUY
        close_type = mt5.ORDER_TYPE_SELL if is_buy else mt5.ORDER_TYPE_BUY
        price = tick.bid if is_buy else tick.ask
        close_volume = min(float(volume), float(position.volume))
        info = self.symbol_info(symbol)
        snapped = close_volume
        if info:
            normalized, reason = normalize_volume(
                close_volume,
                float(info.get("volume_min") or 0),
                float(info.get("volume_max") or 0),
                float(info.get("volume_step") or 0),
                allow_raise_to_min=False,
            )
            if normalized is None:
                # A remainder smaller than the minimum has to close in full.
                normalized, reason = normalize_volume(
                    float(position.volume),
                    float(info.get("volume_min") or 0),
                    float(info.get("volume_max") or 0),
                    float(info.get("volume_step") or 0),
                    allow_raise_to_min=True,
                )
            if normalized is None:
                logger.info("Close skipped ticket=%s: %s", ticket, reason)
                return {"retcode": None, "comment": reason}
            snapped = normalized
            if abs(snapped - close_volume) > 1e-9:
                logger.info(
                    "Close volume for %s ticket %s snapped from %s to %s",
                    symbol,
                    ticket,
                    close_volume,
                    snapped,
                )
        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "position": ticket,
            "symbol": symbol,
            "volume": min(snapped, float(position.volume)),
            "type": close_type,
            "price": price,
            "deviation": 20,
            "magic": APP_MAGIC,
            "comment": "Telegram MT5 Copier close",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": self._filling_from_info(info),
        }
        return self._send_deal(request, symbol, "close", with_stops=False)

    @_on_mt5_thread
    def close_all_positions(self) -> list[dict[str, Any]]:
        # Only this copier's magic. Manual trades and other EAs stay open.
        return [
            self.close_position(int(position["ticket"]))
            for position in self.app_positions()
        ]

    @_on_mt5_thread
    def move_sl_to_breakeven(self, ticket: int) -> dict[str, Any]:
        if mt5 is None:
            return {"retcode": None, "comment": "MetaTrader5 package is not installed"}

        positions = mt5.positions_get(ticket=ticket)
        if not positions:
            return {"retcode": None, "comment": f"Position {ticket} not found"}
        position = positions[0]
        return self.modify_position_sltp(ticket, float(position.price_open), float(position.tp))

    @_on_mt5_thread
    def modify_position_sltp(self, ticket: int, sl: float, tp: float, *, tighten_only: bool = False) -> dict[str, Any]:
        if mt5 is None:
            return {"retcode": None, "comment": "MetaTrader5 package is not installed"}
        positions = mt5.positions_get(ticket=ticket)
        if not positions:
            return {"retcode": None, "comment": f"Position {ticket} not found"}
        position = positions[0]
        if not is_app_magic(getattr(position, "magic", 0)):
            return {
                "retcode": None,
                "comment": (
                    f"Refusing to modify position {ticket}: magic "
                    f"{getattr(position, 'magic', 0)} is not this copier ({APP_MAGIC})"
                ),
            }
        symbol = position.symbol
        tick = mt5.symbol_info_tick(symbol)
        if not tick:
            return {"retcode": None, "comment": f"No live tick found for {symbol}"}
        is_buy = position.type == mt5.POSITION_TYPE_BUY
        price = tick.bid if is_buy else tick.ask
        info = self.symbol_info(symbol) or {}
        frozen = position_stops_frozen(
            price,
            float(getattr(position, "sl", 0) or 0),
            float(getattr(position, "tp", 0) or 0),
            freeze_distance(float(info.get("point") or 0), info.get("trade_freeze_level")),
        )
        if frozen:
            message = (
                f"Position {ticket} is inside the broker freeze level; SL/TP not modified"
            )
            logger.info(message)
            return {"retcode": 10029, "comment": message, "applied_sl": sl, "applied_tp": tp}

        sl, tp, notes = self._adjust_stops(info, is_buy, price, sl, tp)
        if tighten_only:
            current_sl = float(position.sl or 0)
            if sl <= 0 or (current_sl and (sl < current_sl if is_buy else sl > current_sl)):
                return {"retcode": None, "comment": "Refusing to loosen scalp protection"}
        for note in notes:
            logger.info("Modify %s ticket %s: %s", symbol, ticket, note)
        request = {
            "action": mt5.TRADE_ACTION_SLTP,
            "position": ticket,
            "symbol": symbol,
            "sl": sl,
            "tp": tp,
            "magic": APP_MAGIC,
            "comment": "Modify SL/TP",
        }
        result = self._send_and_log(request, symbol, "modify")
        result["applied_sl"] = sl
        result["applied_tp"] = tp
        if notes:
            result["stops_note"] = "; ".join(notes)
        return result

    @_on_mt5_thread
    def smart_deals(self):
        rows = self._deals_today()
        return None if rows is None else [d._asdict() for d in rows]

    @_on_mt5_thread
    def smart_frames(self, symbol):
        frames = {}
        for key, tf in (("M1", mt5.TIMEFRAME_M1), ("M5", mt5.TIMEFRAME_M5)):
            bars = mt5.copy_rates_from_pos(symbol, tf, 1, 40)
            frames[key] = [] if bars is None else [float(b["close"]) for b in bars]
        return frames

    @_on_mt5_thread
    def smart_positions(self):
        # Distinguish an IPC failure from a flat account.
        rows = mt5.positions_get()
        return None if rows is None else [p._asdict() for p in rows]

    @_on_mt5_thread
    def atr(self, symbol: str, period: int = 14, timeframe: Any = None) -> float | None:
        """
        Average True Range in price units — a measure of current market
        volatility. Used for adaptive break-even / trailing.
        """
        if mt5 is None:
            return None
        tf = timeframe if timeframe is not None else mt5.TIMEFRAME_M15
        mt5.symbol_select(symbol, True)
        rates = mt5.copy_rates_from_pos(symbol, tf, 0, period + 1)
        if rates is None or len(rates) < period + 1:
            return None

        true_ranges: list[float] = []
        prev_close = float(rates[0]["close"])
        for bar in rates[1:]:
            high = float(bar["high"])
            low = float(bar["low"])
            tr = max(high - low, abs(high - prev_close), abs(low - prev_close))
            true_ranges.append(tr)
            prev_close = float(bar["close"])

        if not true_ranges:
            return None
        return sum(true_ranges) / len(true_ranges)

    @_on_mt5_thread
    def history_deals(self, days: int = 35) -> list[dict[str, Any]]:
        if mt5 is None:
            return []
        end = datetime.now()
        start = end - timedelta(days=days)
        deals = mt5.history_deals_get(start, end)
        if deals is None:
            return []
        return [deal._asdict() for deal in deals]

    @_on_mt5_thread
    def order_send_market(
        self,
        symbol: str,
        direction: str,
        lot: float,
        sl: float,
        tp: float,
        price: float,
        comment: str | None = None,
        *, strict_price: bool = False,
    ) -> dict[str, Any]:
        if mt5 is None:
            return {
                "retcode": None,
                "order": None,
                "deal": None,
                "comment": "MetaTrader5 package is not installed",
            }

        info = self.symbol_info(symbol)
        snapped = float(lot)
        if info:
            normalized, reason = normalize_volume(
                lot,
                float(info.get("volume_min") or 0),
                float(info.get("volume_max") or 0),
                float(info.get("volume_step") or 0),
                allow_raise_to_min=True,
            )
            if normalized is None:
                logger.info("Order skipped %s: %s", symbol, reason)
                return {
                    "retcode": None,
                    "order": None,
                    "deal": None,
                    "comment": reason,
                }
            snapped = normalized
            if abs(snapped - float(lot)) > 1e-9:
                logger.info("Order volume for %s snapped from %s to %s", symbol, lot, snapped)

        is_buy = direction == "BUY"
        quoted = price
        planned_sl, planned_tp = sl, tp
        live = self.symbol_tick(symbol)
        if live:
            price = float(live["ask"] if is_buy else live["bid"])
        sl, tp, notes = self._adjust_stops(info, is_buy, price, sl, tp)
        for note in notes:
            logger.info("Order %s %s: %s", direction, symbol, note)

        # MT5 comments are short; keep magic as the real ownership filter.
        order_comment = (comment or "Telegram MT5 Copier").strip()[:31] or "Telegram MT5 Copier"
        order_type = mt5.ORDER_TYPE_BUY if is_buy else mt5.ORDER_TYPE_SELL
        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": symbol,
            "volume": snapped,
            "type": order_type,
            "price": price,
            "sl": sl,
            "tp": tp,
            "deviation": 20,
            "magic": APP_MAGIC,
            "comment": order_comment,
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": self._filling_from_info(info),
        }
        if strict_price:
            # An uncertain fill must never trigger a second automatic deal.
            if (not live or price != quoted or sl != planned_sl or tp != planned_tp
                    or snapped != lot):
                return {"retcode": 10004, "comment": "Requote or changed risk parameters"}
            request["deviation"] = 0
            result = self._send_and_log(request, symbol, "smart scalp")
        else:
            result = self._send_deal(request, symbol, "market", with_stops=True)
        result.setdefault("applied_sl", request["sl"])
        result.setdefault("applied_tp", request["tp"])
        result["applied_volume"] = request["volume"]
        if notes:
            extra = "; ".join(notes)
            result["stops_note"] = extra
            comment = result.get("comment") or ""
            result["comment"] = f"{comment} | {extra}".strip(" |")
        return result

    def _adjust_stops(
        self,
        info: dict[str, Any],
        is_buy: bool,
        price: float,
        sl: float,
        tp: float,
    ) -> tuple[float, float, list[str]]:
        if not info or price <= 0:
            return sl, tp, []
        distance = min_stop_distance(
            float(info.get("point") or 0),
            info.get("trade_stops_level"),
            info.get("trade_freeze_level"),
        )
        return adjust_sltp(
            is_buy=is_buy,
            price=price,
            sl=sl,
            tp=tp,
            min_distance=distance,
            digits=int(info.get("digits") or 0),
            point=float(info.get("point") or 0),
        )

    def _filling_from_info(self, info: dict[str, Any] | None) -> int:
        if not info:
            if mt5 is None:
                return 2
            return mt5.ORDER_FILLING_RETURN
        return choose_order_filling(int(info.get("filling_mode") or 0))

    def _filling_for(self, symbol: str) -> int:
        return self._filling_from_info(self.symbol_info(symbol))

    def _send_deal(
        self,
        request: dict[str, Any],
        symbol: str,
        purpose: str,
        *,
        with_stops: bool,
    ) -> dict[str, Any]:
        result = self._send_and_log(request, symbol, purpose)
        code = result.get("retcode")
        if code not in RETRY_RETCODES:
            return result
        logger.info(
            "MT5 %s %s retrying once after %s",
            purpose,
            symbol,
            describe_retcode(code),
        )
        if mt5 is None:
            return result
        tick = mt5.symbol_info_tick(symbol)
        if not tick:
            logger.info("MT5 %s %s retry skipped: no fresh tick", purpose, symbol)
            return result
        is_buy = request.get("type") == mt5.ORDER_TYPE_BUY
        fresh = float(tick.ask if is_buy else tick.bid)
        retried = dict(request)
        retried["price"] = fresh
        if with_stops:
            info = self.symbol_info(symbol) or {}
            sl, tp, notes = self._adjust_stops(
                info,
                is_buy,
                fresh,
                float(request.get("sl") or 0),
                float(request.get("tp") or 0),
            )
            retried["sl"] = sl
            retried["tp"] = tp
            for note in notes:
                logger.info("MT5 %s %s retry: %s", purpose, symbol, note)
        logger.info("MT5 %s %s retry price=%s", purpose, symbol, fresh)
        second = self._send_and_log(retried, symbol, f"{purpose}-retry")
        second["retried"] = True
        if with_stops:
            second["applied_sl"] = retried.get("sl")
            second["applied_tp"] = retried.get("tp")
        return second

    def _send_and_log(self, request: dict[str, Any], symbol: str, purpose: str) -> dict[str, Any]:
        if request.get("comment") == SCALP_ORDER_COMMENT:
            sl = float(request.get("sl") or 0)
            if not math.isfinite(sl) or sl <= 0:
                return {"retcode": None, "comment": "Scalp requires a protective stop"}
        logger.info(
            "MT5 %s %s volume=%s price=%s sl=%s tp=%s filling=%s",
            purpose,
            symbol,
            request.get("volume"),
            request.get("price"),
            request.get("sl"),
            request.get("tp"),
            request.get("type_filling"),
        )
        if mt5 is None:
            return {"retcode": None, "order": None, "deal": None, "comment": "MetaTrader5 package is not installed"}
        result = mt5.order_send(request)
        if result is None:
            comment = str(mt5.last_error())
            logger.info("MT5 %s %s retcode=none comment=%s", purpose, symbol, comment)
            return {"retcode": None, "order": None, "deal": None, "comment": comment}
        payload = result._asdict()
        logger.info(
            "MT5 %s %s retcode=%s comment=%s order=%s deal=%s",
            purpose,
            symbol,
            describe_retcode(payload.get("retcode")),
            payload.get("comment"),
            payload.get("order"),
            payload.get("deal"),
        )
        return payload

    def _deals_today(self) -> list[Any] | None:
        if mt5 is None or not self.connected:
            return None
        start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        deals = mt5.history_deals_get(start, datetime.now())
        if deals is None:
            return None
        return list(deals)

    @_on_mt5_thread
    def today_realized_pnl(self) -> float | None:
        """Realised profit, swap, and commission booked today on this copier's magic."""
        deals = self._deals_today()
        if deals is None or mt5 is None:
            return None
        skip = {
            int(getattr(mt5, "DEAL_TYPE_BALANCE", 2)),
            int(getattr(mt5, "DEAL_TYPE_CREDIT", 3)),
        }
        total = 0.0
        for deal in deals:
            if int(getattr(deal, "type", 0) or 0) in skip:
                continue
            if not int(getattr(deal, "position_id", 0) or 0):
                continue
            if not is_app_magic(getattr(deal, "magic", 0)):
                continue
            total += float(getattr(deal, "profit", 0.0) or 0.0)
            total += float(getattr(deal, "swap", 0.0) or 0.0)
            total += float(getattr(deal, "commission", 0.0) or 0.0)
        return total

    @_on_mt5_thread
    def live_app_pnl(self) -> float | None:
        """Today's closed P/L for this copier plus floating P/L on its open positions.

        Read at check time so the daily-loss and drawdown gates are not waiting
        on the 30s history sync. Other magics (manual trades, the scalper) are
        not included.
        """
        closed = self.today_realized_pnl()
        if closed is None:
            return None
        floating = 0.0
        for position in self.app_positions():
            floating += float(position.get("profit") or 0.0)
            floating += float(position.get("swap") or 0.0)
        return closed + floating
