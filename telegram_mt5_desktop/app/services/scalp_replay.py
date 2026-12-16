"""Offline XAUUSD quote replay. Uses the production planner with an isolated ledger."""
import csv
import io
from pathlib import Path

from app.services.database import Database
from app.services.order_safety import APP_MAGIC
from app.services.risk_manager import RiskManager
from app.services.settings_service import SettingsService
from app.services.signal_parser import SignalParser
from app.services.smart_scalping import SmartScalping, positive


class PaperGold:
    connected = True
    SUCCESS_RETCODE = 10009

    def __init__(self, balance=10000):
        self.balance = balance
        self.positions = []
        self.deals = []
        self.events = []
        self.frames = {60: {}, 300: {}, 900: {}}
        self.now = 0
        self.count = 0

    def quote(self, timestamp, bid, ask):
        if timestamp < self.now or not positive(bid, ask) or ask < bid:
            raise ValueError("Use ascending seconds and positive bid ≤ ask")
        self.now = timestamp
        self.tick = dict(bid=bid, ask=ask)
        for seconds, series in self.frames.items():
            key = timestamp // seconds
            high, low, _ = series.get(key, (bid, bid, bid))
            series[key] = max(high, bid), min(low, bid), bid
            if len(series) > 42:
                del series[next(iter(series))]
        for p in self.positions.copy():
            sign = 1 if p["type"] == 0 else -1
            live = bid if sign > 0 else ask
            p["profit"] = sign * (live - p["price_open"]) * p["volume"] * 100
            if sign * (live - p["sl"]) <= 0 or (p["tp"] and sign * (live - p["tp"]) >= 0):
                self.positions.remove(p)
                self.deals.append(dict(magic=APP_MAGIC, entry=1, profit=p["profit"]))
                self.balance += p["profit"]
                self.events.append(f"{timestamp} · Exit #{p['ticket']} at {live:g} · {p['profit']:+.2f}")

    def smart_frames(self, symbol):
        return {name: [v[2] for v in list(self.frames[seconds].values())[:-1]]
                for seconds, name in [(60, "M1"), (300, "M5")]}

    def atr(self, symbol):
        bars = list(self.frames[900].values())[-15:]
        if len(bars) < 15:
            return None
        return sum(max(h, prev[2]) - min(l, prev[2])
                   for prev, (h, l, _) in zip(bars, bars[1:])) / 14

    def account_info(self):
        return dict(login=1, server="paper", balance=self.balance, margin_mode=2, trade_mode=0)

    def symbol_info(self, symbol):
        if symbol == "XAUUSD":
            return dict(point=0.01, digits=2, trade_tick_value=1, trade_tick_size=0.01,
                        volume_min=0.01, volume_max=100, volume_step=0.01)

    def symbol_tick(self, symbol):
        return self.tick

    def smart_positions(self):
        return self.positions

    app_positions = open_positions = smart_positions

    def open_positions_count(self):
        return len(self.positions)

    def smart_deals(self):
        return self.deals

    def is_demo_account(self):
        return True

    def order_send_market(self, symbol, direction, volume, sl, tp, price, **kwargs):
        self.count += 1
        spread_cost = (self.tick["ask"] - self.tick["bid"]) * volume * 100
        self.positions.append(dict(ticket=self.count, magic=APP_MAGIC, symbol=symbol,
                                   type=int(direction == "SELL"), volume=volume, price_open=price,
                                   sl=sl, tp=tp, profit=-spread_cost))
        self.events.append(f"{self.now} · Open #{self.count} {direction} {volume:g} at {price:g} · SL {sl:g}")
        return dict(retcode=10009, order=self.count)

    def modify_position_sltp(self, ticket, sl, tp, **kwargs):
        pos = next(p for p in self.positions if p["ticket"] == ticket)
        pos.update(sl=sl, tp=tp)
        self.events.append(f"{self.now} · #{ticket} SL {sl:g} · TP {tp:g}")
        return dict(retcode=10009)


def replay(source, cfg, balance, lot, cap):
    paper = PaperGold(balance)
    db = Database(Path(":memory:"))
    try:
        db.add_channel("@paper")
        db.set_setting("smart_scalping", cfg.model_copy(update={"enabled": True}).model_dump_json())
        # No .env or account bindings, no live MT5 calls, no external alerts.
        class PaperSettings(SettingsService):
            def __init__(self):
                self.database = db

        settings = PaperSettings()
        for key, value in dict(default_lot=lot, max_lot=lot, max_open_trades=cap,
                               daily_loss_limit=0).items():
            settings.set(key, value)
        engine = SmartScalping(db, paper, RiskManager(settings, paper, db), SignalParser(),
                               lambda *_: None, clock=lambda: paper.now)
        peak, drawdown, count = balance, 0, 0
        for count, row in enumerate(csv.reader(io.StringIO(source)), 1):
            if count > 20000 or len(row) not in (3, 4):
                raise ValueError("Use up to 20,000 rows of seconds,bid,ask,message")
            paper.quote(int(row[0]), float(row[1]), float(row[2]))
            if len(row) == 4 and row[3].strip():
                result = engine.handle(row[3], "@paper", count)
                if result:
                    paper.events.append(f"{paper.now} · {result.message}")
            if engine.active:
                engine.poll(engine.active["@paper"], True)
            equity = paper.balance + sum(p["profit"] for p in paper.positions)
            peak = max(peak, equity)
            drawdown = max(drawdown, peak - equity)
        if not count:
            raise ValueError("Provide at least one quote")
        return dict(rows=count, opened=paper.count, remaining=len(paper.positions),
                    realized=round(paper.balance - balance, 2), equity=round(equity, 2),
                    drawdown=round(drawdown, 2), events=paper.events[-100:])
    finally:
        db.close()
