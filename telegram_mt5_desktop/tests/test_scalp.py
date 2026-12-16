"""Scalping heads-up, short wait / skip, and breakeven-on-TP1 behaviour."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

import pytest

from app.services.database import Database
from app.services.mt5_service import MT5Service
from app.services.order_safety import APP_MAGIC
from app.services.risk_manager import RiskManager
from app.services.scalp import (
    entry_decision,
    is_management_message,
    parse_heads_up,
    skip_reason,
)
from app.services.settings_service import SettingsService
from app.services.signal_parser import SignalParser
from app.services.trade_executor import TradeExecutor
import app.services.mt5_service as mt5_module


SAMPLE_HEADS_UP = "Lets scalping SELL gold slowly high risk (SCALPING SETUP)"
SAMPLE_LEVELS = """Gold Short Zone:3681.6-3691.7
Stop: 3697
Target 1: 3677.5
Target 2: 3672
Ease in — layer your entries with proper risk management."""
SAMPLE_FOLLOW_UP = (
    "Round 1 TOUCH TP1//50PIPS✅ / Let’s CLOSE our trade now and set breakeven "
    "if you wish to hold now‼️"
)


class Obj:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)

    def _asdict(self):
        return dict(self.__dict__)


class FakeMT5:
    TIMEFRAME_M15 = 15

    def copy_rates_from_pos(self, *args):
        return None

    ORDER_TYPE_BUY = 0
    ORDER_TYPE_SELL = 1
    POSITION_TYPE_BUY = 0
    POSITION_TYPE_SELL = 1
    TRADE_ACTION_DEAL = 1
    TRADE_ACTION_SLTP = 6
    ORDER_FILLING_FOK = 0
    ORDER_FILLING_IOC = 1
    ORDER_FILLING_RETURN = 2
    ORDER_TIME_GTC = 0

    def __init__(self):
        self.orders: list[dict] = []
        self.positions: list[Obj] = []
        self.symbols: dict[str, dict] = {}
        self.ticks: dict[str, dict] = {}
        self.account = Obj(balance=10_000, equity=10_000, profit=0)
        self.deals: list[Obj] = []
        self.send_results: list[Obj] = []

    def initialize(self, path=None):
        return True

    def shutdown(self):
        return None

    def last_error(self):
        return (1, "fake error")

    def symbol_select(self, symbol, enable):
        return True

    def symbol_info(self, symbol):
        data = self.symbols.get(symbol)
        return Obj(**data) if data else None

    def symbol_info_tick(self, symbol):
        tick = self.ticks.get(symbol)
        return Obj(**tick) if tick else None

    def account_info(self):
        return self.account

    def positions_get(self, ticket=None):
        rows = self.positions
        if ticket is not None:
            rows = [row for row in rows if int(row.ticket) == int(ticket)]
        return rows

    def order_send(self, request):
        self.orders.append(dict(request))
        if self.send_results:
            return self.send_results.pop(0)
        return Obj(retcode=10009, order=request.get("position") or 11, deal=11, comment="done")

    def history_deals_get(self, start, end):
        return self.deals


def _xau(**overrides):
    spec = {
        "filling_mode": 1,
        "volume_min": 0.01,
        "volume_max": 50.0,
        "volume_step": 0.01,
        "point": 0.01,
        "digits": 2,
        "trade_stops_level": 0,
        "trade_freeze_level": 0,
        "trade_tick_value": 1.0,
        "trade_tick_size": 0.01,
    }
    spec.update(overrides)
    return spec


@pytest.fixture
def fake_mt5(monkeypatch):
    fake = FakeMT5()
    monkeypatch.setattr(mt5_module, "mt5", fake)
    return fake


def _executor(fake_mt5, tmp_path: Path):
    db = Database(tmp_path / "copier.sqlite3")
    settings = SettingsService(db, tmp_path / ".env")
    settings.set("demo_mode", "false")
    settings.set("max_open_trades", "20")
    settings.set("daily_loss_limit", "0")
    settings.set("price_sanity_percent", "0")
    service = MT5Service()
    service.connected = True
    risk = RiskManager(settings, service, db)
    executor = TradeExecutor(SignalParser(), risk, service, db)
    return db, settings, executor


def test_parse_heads_up_and_management():
    assert parse_heads_up(SAMPLE_HEADS_UP) == ("SELL", "XAUUSD")
    assert parse_heads_up(SAMPLE_LEVELS) is None
    assert is_management_message(SAMPLE_FOLLOW_UP)
    assert not is_management_message(SAMPLE_LEVELS)


def test_entry_decision_sell_zone():
    assert entry_decision("SELL", 3685.0, 3681.6, 3691.7, 3677.5) == "enter"
    assert entry_decision("SELL", 3695.0, 3681.6, 3691.7, 3677.5) == "wait"
    assert entry_decision("SELL", 3680.0, 3681.6, 3691.7, 3677.5) == "skip"
    assert entry_decision("SELL", 3677.0, 3681.6, 3691.7, 3677.5) == "skip"
    assert "TP1" in skip_reason("SELL", 3677.0, 3681.6, 3691.7, 3677.5)


@pytest.mark.parametrize("side", ["SELL", "BUY"])
def test_instant_protected_market_order(fake_mt5, tmp_path, side):
    fake_mt5.symbols["XAUUSD"] = _xau()
    fake_mt5.ticks["XAUUSD"] = {"bid": 3665.0, "ask": 3665.2}
    db, settings, executor = _executor(fake_mt5, tmp_path)
    settings.set("max_open_trades", "3")
    settings.set("tp_buffer", "1")
    text = f"Let's scalping {side} gold slowly"
    result = executor.handle_message(text, "@goldvip", 1)
    assert result.success, result.message
    assert not executor.handle_message(text, "@goldvip", 1).success
    assert not executor.handle_message(text, "@goldvip", 2).success
    assert not executor.process_scalp_tp1_breakeven()
    order, = fake_mt5.orders
    assert order["type"] == (1 if side == "SELL" else 0)
    assert order["action"] == fake_mt5.TRADE_ACTION_DEAL
    assert order["comment"] == "TG Copier scalp"
    assert order["magic"] == APP_MAGIC
    assert order["tp"] == 0
    assert order["sl"] == (3674.16 if side == "SELL" else 3656.04)
    assert db.waiting_scalps("@goldvip")[0]["order_ticket"] == 11


def _open_sell(fake_mt5, tmp_path):
    fake_mt5.symbols["XAUUSD"] = _xau()
    fake_mt5.ticks["XAUUSD"] = {"bid": 3665.0, "ask": 3665.2}
    db, settings, executor = _executor(fake_mt5, tmp_path)
    settings.set("max_open_trades", "3")
    result = executor.handle_message(SAMPLE_HEADS_UP, "@goldvip", 1)
    assert result.success, result.message
    fake_mt5.positions = [Obj(
        ticket=11, symbol="XAUUSD", type=1, magic=APP_MAGIC, volume=0.01,
        price_open=3665, price_current=3665, sl=fake_mt5.orders[0]["sl"], tp=0,
    )]
    return db, executor


@pytest.mark.parametrize("prefix", ["XAUUSD SELL ", ""])
def test_levels_update_after_zone_and_restart(fake_mt5, tmp_path, prefix):
    db, executor = _open_sell(fake_mt5, tmp_path)
    executor = TradeExecutor(SignalParser(), executor.risk, executor.mt5, db)
    fake_mt5.ticks["XAUUSD"] = {"bid": 3661.21, "ask": 3661.41}
    levels = prefix + "ENTRY 3662-3672 SL 3673 TP 3658 TP 3653 TP 3655 TP 3650"
    result = executor.handle_message(levels, "@goldvip", 2)
    assert result.success, result.message
    assert not executor.handle_message(levels, "@goldvip", 2).success
    deal, change = fake_mt5.orders
    assert change["action"] == fake_mt5.TRADE_ACTION_SLTP
    assert deal["action"] == fake_mt5.TRADE_ACTION_DEAL
    assert change["position"] == 11
    assert change["sl"] == 3673
    assert change["tp"] == 3650
    assert not db.waiting_scalps("@goldvip")
    fake_mt5.positions[0].sl = change["sl"]
    fake_mt5.positions[0].tp = change["tp"]
    executor.mt5.connected = False
    executor = TradeExecutor(SignalParser(), executor.risk, executor.mt5, db)
    executor.mt5.connected = True
    fake_mt5.ticks["XAUUSD"] = {"bid": 3657, "ask": 3657.2}
    assert executor.process_scalp_tp1_breakeven()
    assert fake_mt5.orders[-1]["action"] == fake_mt5.TRADE_ACTION_SLTP
    assert fake_mt5.orders[-1]["sl"] == 3665
    assert fake_mt5.orders[-1]["tp"] == 3650


def test_levels_never_increase_risk_or_close_at_tp1(fake_mt5, tmp_path):
    db, executor = _open_sell(fake_mt5, tmp_path)
    result = executor.handle_message("XAUUSD SELL SL 3676 TP 3658", "@goldvip", 1)
    assert result.success, result.message
    assert fake_mt5.orders[-1]["sl"] == fake_mt5.orders[0]["sl"]
    assert fake_mt5.orders[-1]["tp"] == 0
    assert len(fake_mt5.orders) == 2


@pytest.mark.parametrize("key,value,reason", [
    ("kill_switch", "true", "Kill switch"),
    ("max_open_trades", "0", "Max open trades"),
    ("daily_loss_limit", "10", "Daily loss"),
])
def test_risk_blocks_instant(fake_mt5, tmp_path, monkeypatch, key, value, reason):
    fake_mt5.symbols["XAUUSD"] = _xau()
    fake_mt5.ticks["XAUUSD"] = {"bid": 3665.0, "ask": 3665.2}
    db, settings, executor = _executor(fake_mt5, tmp_path)
    monkeypatch.setattr(executor.risk, "_today_pnl", lambda: -20)
    settings.set(key, value)
    result = executor.handle_message(SAMPLE_HEADS_UP, "@goldvip", 1)
    assert not result.success and reason in result.message
    assert not fake_mt5.orders
    assert not db.waiting_scalps("@goldvip")


def test_standalone_scalp_skip_when_past_zone(fake_mt5, tmp_path):
    fake_mt5.symbols["XAUUSD"] = _xau()
    fake_mt5.ticks["XAUUSD"] = {"bid": 3678.0, "ask": 3678.2}
    _, _, executor = _executor(fake_mt5, tmp_path)
    result = executor.handle_message(SAMPLE_LEVELS + " scalping", "@goldvip", 2)
    assert not result.success
    assert "Scalp skipped" in result.message
    assert fake_mt5.orders == []


def test_standalone_scalp_wait_when_above_zone(fake_mt5, tmp_path):
    fake_mt5.symbols["XAUUSD"] = _xau()
    fake_mt5.ticks["XAUUSD"] = {"bid": 3695.0, "ask": 3695.2}
    _db, _settings, executor = _executor(fake_mt5, tmp_path)
    result = executor.handle_message(SAMPLE_LEVELS + " scalping", "@goldvip", 2)
    assert not result.success
    assert "Scalp waiting" in result.message
    pending = list(executor._pending_entry_signals.values())
    assert pending
    assert pending[0].expires_at is not None
    assert pending[0].expires_at - datetime.now() <= timedelta(minutes=3, seconds=5)


def test_normal_signal_unchanged_without_heads_up(fake_mt5, tmp_path):
    fake_mt5.symbols["XAUUSD"] = _xau()
    fake_mt5.ticks["XAUUSD"] = {"bid": 3695.0, "ask": 3695.2}
    _db, _settings, executor = _executor(fake_mt5, tmp_path)
    result = executor.handle_message(SAMPLE_LEVELS, "@goldvip", 3)
    assert not result.success
    assert "Scalp" not in result.message
    assert "Waiting for entry range" in result.message or "waiting" in result.message.lower()


@pytest.mark.parametrize("trigger", ["message", "price"])
def test_follow_up_moves_all_scalp_positions_to_breakeven(fake_mt5, tmp_path, trigger):
    fake_mt5.symbols["XAUUSD"] = _xau()
    fake_mt5.ticks["XAUUSD"] = {"bid": 3685.0, "ask": 3685.2}
    # Return distinct tickets for each TP leg.
    fake_mt5.send_results = [
        Obj(retcode=10009, order=501, deal=501, comment="done"),
        Obj(retcode=10009, order=502, deal=502, comment="done"),
    ]
    _db, _settings, executor = _executor(fake_mt5, tmp_path)
    entered = executor.handle_message(SAMPLE_LEVELS + " scalping", "@goldvip", 2)
    assert entered.success, entered.message

    assert [order["tp"] for order in fake_mt5.orders] == [3672, 3672]
    # Simulate filled positions still open with original SL.
    fake_mt5.positions = [
        Obj(
            ticket=501,
            symbol="XAUUSD",
            magic=APP_MAGIC,
            volume=0.01,
            type=1,
            sl=3697.0,
            tp=3672.0,
            price_open=3685.0,
            price_current=3677.0,
            profit=8,
            swap=0,
            comment="TG Copier scalp",
        ),
        Obj(
            ticket=502,
            symbol="XAUUSD",
            magic=APP_MAGIC,
            volume=0.01,
            type=1,
            sl=3697.0,
            tp=3672.0,
            price_open=3685.0,
            price_current=3677.0,
            profit=8,
            swap=0,
            comment="TG Copier scalp",
        ),
    ]
    fake_mt5.ticks["XAUUSD"] = {"bid": 3677.0, "ask": 3677.2}
    if trigger == "message":
        result = executor.handle_message(SAMPLE_FOLLOW_UP, "@goldvip", 3)
    else:
        result, = executor.process_scalp_tp1_breakeven()
    assert result.success
    assert len(fake_mt5.orders) == 4
    sltp = [
        order
        for order in fake_mt5.orders
        if order.get("action") == fake_mt5.TRADE_ACTION_SLTP
    ]
    assert len(sltp) >= 2
    assert {order["position"] for order in sltp} >= {501, 502}
    for order in sltp:
        assert order["sl"] == pytest.approx(3685.0)
    # Positions stay open (we never close on the follow-up).
    assert len(fake_mt5.positions) == 2


def test_late_levels_when_tp1_already_passed(fake_mt5, tmp_path):
    _, executor = _open_sell(fake_mt5, tmp_path)
    fake_mt5.ticks["XAUUSD"] = {"bid": 3657.0, "ask": 3657.2}
    levels = "XAUUSD SELL ENTRY 3662-3672 SL 3676 TP 3658 TP 3653 TP 3655 GOLD SNIPERS VIP"
    result = executor.handle_message(levels, "@goldvip", 2)
    assert result.success
    assert len(fake_mt5.orders) == 2
    assert fake_mt5.orders[-1]["position"] == 11
    assert fake_mt5.orders[-1]["sl"] == 3665
    assert fake_mt5.orders[-1]["tp"] == 3653


def test_closed_or_foreign_ticket_never_replaced(fake_mt5, tmp_path):
    db, executor = _open_sell(fake_mt5, tmp_path)
    fake_mt5.positions[0].magic = 0
    levels = "XAUUSD SELL SL 3673 TP 3658 TP 3653"
    assert not executor.handle_message(levels, "@goldvip", 2).success
    fake_mt5.positions.clear()
    assert not executor.handle_message(levels, "@goldvip", 3).success
    assert len(fake_mt5.orders) == 1
    assert not db.waiting_scalps("@another")


def test_buy_atr_floor_and_partial_plan_excludes_tp1(fake_mt5, tmp_path, monkeypatch):
    fake_mt5.symbols["XAUUSD"] = _xau()
    fake_mt5.ticks["XAUUSD"] = {"bid": 3665, "ask": 3665.2}
    _, settings, executor = _executor(fake_mt5, tmp_path)
    settings.set("partial_close_enabled", "true")
    monkeypatch.setattr(executor.mt5, "atr", lambda symbol: 2.0)
    assert executor.handle_message("Scalping BUY gold", "@vip", 1).success
    assert fake_mt5.orders[0]["sl"] == 3660.2
    fake_mt5.positions = [Obj(
        ticket=11, symbol="XAUUSD", type=0, magic=APP_MAGIC, volume=0.1,
        price_open=3665.2, price_current=3665, sl=3660.2, tp=0,
    )]
    assert executor.handle_message("Gold BUY SL 3662 TP 3670 TP 3675 TP 3680", "@vip", 2).success
    assert fake_mt5.orders[-1]["sl"] == 3662
    assert fake_mt5.orders[-1]["tp"] == 3680
    assert executor._partial_close_plans[11]["levels"] == [3675, 3680]


def test_broker_minimum_distance_keeps_scalp_awaiting_levels(fake_mt5, tmp_path):
    fake_mt5.symbols["XAUUSD"] = _xau(trade_stops_level=1200)
    fake_mt5.ticks["XAUUSD"] = {"bid": 3665.0, "ask": 3665.2}
    db, _, executor = _executor(fake_mt5, tmp_path)
    assert executor.handle_message(SAMPLE_HEADS_UP, "@goldvip", 1).success
    assert fake_mt5.orders[0]["sl"] >= 3677
    assert db.waiting_scalps("@goldvip")[0]["order_ticket"] == 11


def test_smart_orders_through_mt5_worker(fake_mt5, tmp_path, monkeypatch):
    from app.services.scalp_policy import Policy

    fake_mt5.account = Obj(balance=10000, login=42, server="demo", margin_mode=2, trade_mode=0)
    fake_mt5.symbols["XAUUSD"] = _xau()
    fake_mt5.ticks["XAUUSD"] = {"bid": 3665, "ask": 3665.2}
    db, settings, executor = _executor(fake_mt5, tmp_path)
    db.add_channel("@goldvip")
    settings.set("demo_mode", "true")
    db.set_setting("smart_scalping", Policy(enabled=True, reports=False).model_dump_json())

    def fill(request):
        fake_mt5.orders.append(request)
        ticket = 100 + len(fake_mt5.orders)
        fake_mt5.positions.append(Obj(
            ticket=ticket, symbol=request["symbol"], price_open=request["price"],
            sl=request["sl"], tp=request["tp"], magic=request["magic"],
            volume=request["volume"], type=request["type"],
        ))
        return Obj(retcode=10009, order=ticket, deal=ticket, price=request["price"])

    monkeypatch.setattr(fake_mt5, "order_send", fill)
    result = executor.handle_message(SAMPLE_HEADS_UP, "@goldvip", 1)
    assert result.success, result.message
    assert len(fake_mt5.orders) == 2
    for order in fake_mt5.orders:
        assert order["tp"] == 0 and order["sl"] > order["price"]
        assert order["magic"] == APP_MAGIC and order["deviation"] == 0
