from datetime import datetime, timedelta
from typing import Any

try:
    import MetaTrader5 as mt5
except ImportError:  # pragma: no cover - depends on local Windows install
    mt5 = None


class MT5Service:
    SUCCESS_RETCODE = 10009

    def __init__(self, terminal_path: str | None = None):
        self.terminal_path = terminal_path
        self.connected = False
        self.last_error = ""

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

    def shutdown(self) -> None:
        if mt5 is not None:
            mt5.shutdown()
        self.connected = False

    def account_info(self) -> dict[str, Any] | None:
        if mt5 is None:
            return None
        info = mt5.account_info()
        return info._asdict() if info else None

    def is_demo_account(self) -> bool:
        info = self.account_info()
        if not info:
            return False
        haystack = " ".join(
            str(info.get(key, "")) for key in ("server", "company", "name")
        ).lower()
        return "demo" in haystack

    def symbol_tick(self, symbol: str) -> dict[str, Any] | None:
        if mt5 is None:
            return None
        mt5.symbol_select(symbol, True)
        tick = mt5.symbol_info_tick(symbol)
        return tick._asdict() if tick else None

    def symbol_info(self, symbol: str) -> dict[str, Any] | None:
        if mt5 is None:
            return None
        info = mt5.symbol_info(symbol)
        return info._asdict() if info else None

    def open_positions(self) -> list[dict[str, Any]]:
        if mt5 is None:
            return []
        positions = mt5.positions_get()
        if positions is None:
            return []
        return [position._asdict() for position in positions]

    def open_positions_count(self) -> int:
        return len(self.open_positions())

    def close_position(self, ticket: int) -> dict[str, Any]:
        positions = mt5.positions_get(ticket=ticket) if mt5 is not None else None
        if not positions:
            return {"retcode": None, "comment": f"Position {ticket} not found"}
        return self.close_position_volume(ticket, float(positions[0].volume))

    def close_position_volume(self, ticket: int, volume: float) -> dict[str, Any]:
        if mt5 is None:
            return {"retcode": None, "comment": "MetaTrader5 package is not installed"}

        positions = mt5.positions_get(ticket=ticket)
        if not positions:
            return {"retcode": None, "comment": f"Position {ticket} not found"}

        position = positions[0]
        symbol = position.symbol
        tick = mt5.symbol_info_tick(symbol)
        if not tick:
            return {"retcode": None, "comment": f"No live tick found for {symbol}"}

        is_buy = position.type == mt5.POSITION_TYPE_BUY
        close_type = mt5.ORDER_TYPE_SELL if is_buy else mt5.ORDER_TYPE_BUY
        price = tick.bid if is_buy else tick.ask
        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "position": ticket,
            "symbol": symbol,
            "volume": min(float(volume), float(position.volume)),
            "type": close_type,
            "price": price,
            "deviation": 20,
            "magic": 20260529,
            "comment": "Telegram MT5 Copier close",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": mt5.ORDER_FILLING_IOC,
        }
        result = mt5.order_send(request)
        if result is None:
            return {"retcode": None, "comment": str(mt5.last_error())}
        return result._asdict()

    def close_all_positions(self) -> list[dict[str, Any]]:
        return [self.close_position(int(position["ticket"])) for position in self.open_positions()]

    def move_sl_to_breakeven(self, ticket: int) -> dict[str, Any]:
        if mt5 is None:
            return {"retcode": None, "comment": "MetaTrader5 package is not installed"}

        positions = mt5.positions_get(ticket=ticket)
        if not positions:
            return {"retcode": None, "comment": f"Position {ticket} not found"}
        position = positions[0]
        return self.modify_position_sltp(ticket, float(position.price_open), float(position.tp))

    def modify_position_sltp(self, ticket: int, sl: float, tp: float) -> dict[str, Any]:
        if mt5 is None:
            return {"retcode": None, "comment": "MetaTrader5 package is not installed"}
        positions = mt5.positions_get(ticket=ticket)
        if not positions:
            return {"retcode": None, "comment": f"Position {ticket} not found"}
        position = positions[0]
        request = {
            "action": mt5.TRADE_ACTION_SLTP,
            "position": ticket,
            "symbol": position.symbol,
            "sl": sl,
            "tp": tp,
            "magic": 20260529,
            "comment": "Modify SL/TP",
        }
        result = mt5.order_send(request)
        if result is None:
            return {"retcode": None, "comment": str(mt5.last_error())}
        return result._asdict()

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

    def history_deals(self, days: int = 35) -> list[dict[str, Any]]:
        if mt5 is None:
            return []
        end = datetime.now()
        start = end - timedelta(days=days)
        deals = mt5.history_deals_get(start, end)
        if deals is None:
            return []
        return [deal._asdict() for deal in deals]

    def order_send_limit(
        self,
        symbol: str,
        direction: str,
        lot: float,
        sl: float,
        tp: float,
        price: float,
    ) -> dict[str, Any]:
        """Place a pending LIMIT order (used for layered zone entries: deeper
        layers of a scalping range rest at better prices until the market
        pushes into them)."""
        if mt5 is None:
            return {
                "retcode": None,
                "order": None,
                "deal": None,
                "comment": "MetaTrader5 package is not installed",
            }

        order_type = (
            mt5.ORDER_TYPE_BUY_LIMIT if direction == "BUY" else mt5.ORDER_TYPE_SELL_LIMIT
        )
        request = {
            "action": mt5.TRADE_ACTION_PENDING,
            "symbol": symbol,
            "volume": lot,
            "type": order_type,
            "price": price,
            "sl": sl,
            "tp": tp,
            "magic": 20260529,
            "comment": "Telegram MT5 Copier",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": mt5.ORDER_FILLING_RETURN,
        }
        result = mt5.order_send(request)
        if result is None:
            return {
                "retcode": None,
                "order": None,
                "deal": None,
                "comment": str(mt5.last_error()),
            }
        return result._asdict()

    def order_send_market(
        self,
        symbol: str,
        direction: str,
        lot: float,
        sl: float,
        tp: float,
        price: float,
    ) -> dict[str, Any]:
        if mt5 is None:
            return {
                "retcode": None,
                "order": None,
                "deal": None,
                "comment": "MetaTrader5 package is not installed",
            }

        order_type = mt5.ORDER_TYPE_BUY if direction == "BUY" else mt5.ORDER_TYPE_SELL
        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": symbol,
            "volume": lot,
            "type": order_type,
            "price": price,
            "sl": sl,
            "tp": tp,
            "deviation": 20,
            "magic": 20260529,
            "comment": "Telegram MT5 Copier",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": mt5.ORDER_FILLING_IOC,
        }
        result = mt5.order_send(request)
        if result is None:
            return {
                "retcode": None,
                "order": None,
                "deal": None,
                "comment": str(mt5.last_error()),
            }
        return result._asdict()
