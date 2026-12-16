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


def test_heads_up_does_not_trade(fake_mt5, tmp_path):
    fake_mt5.symbols["XAUUSD"] = _xau()
    fake_mt5.ticks["XAUUSD"] = {"bid": 3685.0, "ask": 3685.2}
    _db, _settings, executor = _executor(fake_mt5, tmp_path)
    result = executor.handle_message(SAMPLE_HEADS_UP, "@goldvip", 1)
    assert not result.success
    assert "Scalp setup remembered" in result.message
    assert fake_mt5.orders == []
    setup = executor._scalps.peek_setup("@goldvip")
    assert setup is not None
    assert setup.direction == "SELL"


def test_levels_after_heads_up_enter_inside_zone(fake_mt5, tmp_path):
    fake_mt5.symbols["XAUUSD"] = _xau()
    fake_mt5.ticks["XAUUSD"] = {"bid": 3685.0, "ask": 3685.2}
    _db, _settings, executor = _executor(fake_mt5, tmp_path)
    executor.handle_message(SAMPLE_HEADS_UP, "@goldvip", 1)
    result = executor.handle_message(SAMPLE_LEVELS, "@goldvip", 2)
    assert result.success, result.message
    assert "Scalp" in result.message
    assert fake_mt5.orders
    assert fake_mt5.orders[0]["comment"] == "TG Copier scalp"
    assert fake_mt5.orders[0]["magic"] == APP_MAGIC


def test_levels_after_heads_up_skip_when_past_zone(fake_mt5, tmp_path):
    fake_mt5.symbols["XAUUSD"] = _xau()
    fake_mt5.ticks["XAUUSD"] = {"bid": 3678.0, "ask": 3678.2}
    _db, _settings, executor = _executor(fake_mt5, tmp_path)
    executor.handle_message(SAMPLE_HEADS_UP, "@goldvip", 1)
    result = executor.handle_message(SAMPLE_LEVELS, "@goldvip", 2)
    assert not result.success
    assert "Scalp skipped" in result.message
    assert fake_mt5.orders == []


def test_levels_after_heads_up_wait_when_above_zone(fake_mt5, tmp_path):
    fake_mt5.symbols["XAUUSD"] = _xau()
    fake_mt5.ticks["XAUUSD"] = {"bid": 3695.0, "ask": 3695.2}
    _db, _settings, executor = _executor(fake_mt5, tmp_path)
    executor.handle_message(SAMPLE_HEADS_UP, "@goldvip", 1)
    result = executor.handle_message(SAMPLE_LEVELS, "@goldvip", 2)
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


def test_follow_up_moves_all_scalp_positions_to_breakeven(fake_mt5, tmp_path):
    fake_mt5.symbols["XAUUSD"] = _xau()
    fake_mt5.ticks["XAUUSD"] = {"bid": 3685.0, "ask": 3685.2}
    # Return distinct tickets for each TP leg.
    fake_mt5.send_results = [
        Obj(retcode=10009, order=501, deal=501, comment="done"),
        Obj(retcode=10009, order=502, deal=502, comment="done"),
    ]
    _db, _settings, executor = _executor(fake_mt5, tmp_path)
    executor.handle_message(SAMPLE_HEADS_UP, "@goldvip", 1)
    entered = executor.handle_message(SAMPLE_LEVELS, "@goldvip", 2)
    assert entered.success, entered.message

    # Simulate filled positions still open with original SL.
    fake_mt5.positions = [
        Obj(
            ticket=501,
            symbol="XAUUSD",
            magic=APP_MAGIC,
            volume=0.01,
            type=1,
            sl=3697.0,
            tp=3677.5,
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
    executor._scalps.track_open(
        2,
        channel="@goldvip",
        symbol="XAUUSD",
        direction="SELL",
        tp1=3677.5,
        tickets=[501, 502],
    )

    result = executor.handle_message(SAMPLE_FOLLOW_UP, "@goldvip", 3)
    assert result.success
    assert "breakeven" in result.message.lower()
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
