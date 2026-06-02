"""Thin MetaTrader 5 wrapper for the scalping bot."""
from typing import Any

import MetaTrader5 as mt5

_TF = {
    "M1": mt5.TIMEFRAME_M1,
    "M5": mt5.TIMEFRAME_M5,
    "M15": mt5.TIMEFRAME_M15,
    "M30": mt5.TIMEFRAME_M30,
    "H1": mt5.TIMEFRAME_H1,
}

MAGIC = 778899  # identifies this bot's trades
SUCCESS = mt5.TRADE_RETCODE_DONE


class MT5Client:
    def __init__(self, config):
        self.c = config
        self.last_error = ""

    def connect(self) -> bool:
        import time as _t
        for attempt in range(5):
            ok = mt5.initialize(path=self.c.mt5_path) if self.c.mt5_path else mt5.initialize()
            if ok:
                mt5.symbol_select(self.c.symbol, True)
                return True
            self.last_error = str(mt5.last_error())
            _t.sleep(2)
        return False

    def shutdown(self):
        mt5.shutdown()

    def account(self) -> dict[str, Any] | None:
        info = mt5.account_info()
        return info._asdict() if info else None

    def is_demo(self) -> bool:
        info = self.account()
        if not info:
            return False
        return int(info.get("trade_mode", 0)) == 0  # 0 = ACCOUNT_TRADE_MODE_DEMO

    def timeframe(self):
        return _TF.get(self.c.timeframe.upper(), mt5.TIMEFRAME_M1)

    def rates(self, count: int = 200):
        """Closed candles (drop the still-forming current bar)."""
        data = mt5.copy_rates_from_pos(self.c.symbol, self.timeframe(), 0, count + 1)
        if data is None or len(data) < 2:
            return None
        return data[:-1]  # exclude the in-progress candle

    def tick(self) -> dict[str, Any] | None:
        t = mt5.symbol_info_tick(self.c.symbol)
        return t._asdict() if t else None

    def spread(self) -> float:
        t = self.tick()
        return float(t["ask"] - t["bid"]) if t else 999.0

    def positions(self) -> list[dict[str, Any]]:
        pos = mt5.positions_get(symbol=self.c.symbol)
        return [p._asdict() for p in pos] if pos else []

    def my_positions(self) -> list[dict[str, Any]]:
        return [p for p in self.positions() if int(p.get("magic", 0)) == MAGIC]

    def open_market(self, direction: str, lot: float, sl_dist: float, tp_dist: float) -> dict[str, Any]:
        t = self.tick()
        if not t:
            return {"retcode": None, "comment": "no tick"}
        if direction == "BUY":
            price = t["ask"]
            sl = price - sl_dist
            tp = price + tp_dist
            order_type = mt5.ORDER_TYPE_BUY
        else:
            price = t["bid"]
            sl = price + sl_dist
            tp = price - tp_dist
            order_type = mt5.ORDER_TYPE_SELL

        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": self.c.symbol,
            "volume": float(lot),
            "type": order_type,
            "price": price,
            "sl": round(sl, 3),
            "tp": round(tp, 3),
            "deviation": 20,
            "magic": MAGIC,
            "comment": "scalper",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": mt5.ORDER_FILLING_IOC,
        }
        result = mt5.order_send(request)
        return result._asdict() if result else {"retcode": None, "comment": str(mt5.last_error())}

    def modify_sl(self, ticket: int, sl: float, tp: float) -> dict[str, Any]:
        request = {
            "action": mt5.TRADE_ACTION_SLTP,
            "position": ticket,
            "symbol": self.c.symbol,
            "sl": round(sl, 3),
            "tp": round(tp, 3),
            "magic": MAGIC,
        }
        result = mt5.order_send(request)
        return result._asdict() if result else {"retcode": None, "comment": str(mt5.last_error())}

    def closed_profit_today(self) -> float:
        """Sum of profit from this bot's deals since midnight (server time)."""
        from datetime import datetime, time
        start = datetime.combine(datetime.now().date(), time.min)
        deals = mt5.history_deals_get(start, datetime.now())
        if not deals:
            return 0.0
        total = 0.0
        for d in deals:
            if getattr(d, "magic", 0) == MAGIC:
                total += float(d.profit) + float(d.swap) + float(d.commission)
        return total

    def trades_today(self) -> int:
        from datetime import datetime, time
        start = datetime.combine(datetime.now().date(), time.min)
        deals = mt5.history_deals_get(start, datetime.now())
        if not deals:
            return 0
        # count entry deals (DEAL_ENTRY_IN == 0) by this bot
        return sum(1 for d in deals if getattr(d, "magic", 0) == MAGIC and getattr(d, "entry", 1) == 0)
