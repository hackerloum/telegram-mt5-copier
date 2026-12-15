"""Safety checks that must hold without a live MetaTrader terminal."""

from __future__ import annotations

import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services.database import Database
from app.services.mt5_service import MT5Service, choose_order_filling
from app.services.order_safety import (
    APP_MAGIC,
    adjust_sltp,
    min_stop_distance,
    normalize_volume,
    position_stops_frozen,
)
from app.services.risk_manager import RiskManager
from app.services.settings_service import SettingsService
from app.services.signal_parser import SignalParser
from app.services.trade_executor import TradeExecutor
import app.services.mt5_service as mt5_module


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
    ORDER_FILLING_FOK = 0
    ORDER_FILLING_IOC = 1
    ORDER_FILLING_RETURN = 2
    TRADE_ACTION_DEAL = 1
    TRADE_ACTION_SLTP = 6
    ORDER_TIME_GTC = 0
    DEAL_TYPE_BALANCE = 2
    DEAL_TYPE_CREDIT = 3
    TIMEFRAME_M15 = 15

    def __init__(self):
        self.orders: list[dict] = []
        self.positions: list[Obj] = []
        self.symbols: dict[str, dict] = {}
        self.ticks: dict[str, dict] = {}
        self.account = Obj(balance=10_000, equity=10_000, profit=0)
        self.deals: list[Obj] = []
        self.send_results: list[Obj] = []
        self.threads: list[int] = []

    def initialize(self, path=None):
        self.threads.append(threading.get_ident())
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
        if tick is None:
            return None
        if callable(tick):
            tick = tick()
        return Obj(**tick) if tick else None

    def account_info(self):
        return self.account

    def positions_get(self, ticket=None):
        rows = self.positions
        if ticket is not None:
            rows = [row for row in rows if int(row.ticket) == int(ticket)]
        return rows

    def order_send(self, request):
        self.threads.append(threading.get_ident())
        self.orders.append(dict(request))
        if self.send_results:
            return self.send_results.pop(0)
        return Obj(retcode=10009, order=request.get("position") or 11, deal=11, comment="done")

    def history_deals_get(self, start, end):
        return self.deals


@pytest.fixture
def fake_mt5(monkeypatch):
    fake = FakeMT5()
    monkeypatch.setattr(mt5_module, "mt5", fake)
    return fake


def _eurusd(**overrides):
    spec = {
        "filling_mode": 1,
        "volume_min": 0.01,
        "volume_max": 50.0,
        "volume_step": 0.01,
        "point": 0.00001,
        "digits": 5,
        "trade_stops_level": 0,
        "trade_freeze_level": 0,
        "trade_tick_value": 1.0,
        "trade_tick_size": 1.0,
    }
    spec.update(overrides)
    return spec


def test_filling_mode_prefers_ioc_then_fok_then_return():
    assert choose_order_filling(2) == 1
    assert choose_order_filling(1) == 0
    assert choose_order_filling(0) == 2
    assert choose_order_filling(3) == 1


def test_order_uses_symbol_filling_mode(fake_mt5):
    fake_mt5.symbols["EURUSD"] = _eurusd(filling_mode=1)
    fake_mt5.ticks["EURUSD"] = {"bid": 1.1000, "ask": 1.1002}
    service = MT5Service()
    result = service.order_send_market("EURUSD", "BUY", 0.10, 1.0900, 1.1200, 1.1002)
    assert result["retcode"] == 10009
    assert fake_mt5.orders[0]["type_filling"] == 0  # FOK only

    fake_mt5.orders.clear()
    fake_mt5.symbols["EURUSD"]["filling_mode"] = 0
    service.order_send_market("EURUSD", "BUY", 0.10, 1.0900, 1.1200, 1.1002)
    assert fake_mt5.orders[0]["type_filling"] == 2  # RETURN


def test_lot_snapping_and_clamps():
    snapped, reason = normalize_volume(0.015, 0.01, 1.0, 0.01, allow_raise_to_min=True)
    assert reason == ""
    assert snapped == 0.01

    snapped, reason = normalize_volume(1.25, 0.01, 1.0, 0.01, allow_raise_to_min=True)
    assert snapped == 1.0

    snapped, reason = normalize_volume(0.009, 0.01, 1.0, 0.01, allow_raise_to_min=True)
    assert snapped == 0.01

    snapped, reason = normalize_volume(0.009, 0.01, 1.0, 0.01, allow_raise_to_min=False)
    assert snapped is None
    assert "volume_min" in reason


def test_fixed_lots_are_snapped_before_send(fake_mt5, tmp_path):
    fake_mt5.symbols["EURUSD"] = _eurusd(volume_step=0.01, volume_min=0.01, volume_max=0.5)
    db, settings, executor = _executor(fake_mt5, tmp_path)
    signal = SimpleNamespace(symbol="EURUSD", sl=1.0)
    lots, reason = executor._snap_lot_plan("EURUSD", [0.015, 1.2], allow_raise_to_min=True)
    assert reason is None
    assert lots == [0.01, 0.5]
    assert settings.get_float("max_symbol_lots") == 0.0
    assert db is not None


def test_risk_percent_snaps_down_and_skips_when_min_lot_exceeds(fake_mt5, tmp_path):
    fake_mt5.symbols["EURUSD"] = _eurusd()
    fake_mt5.account = Obj(balance=1000)
    _db, settings, executor = _executor(fake_mt5, tmp_path)
    signal = SimpleNamespace(symbol="EURUSD", sl=90.0)

    settings.set("risk_percent", "0.019")
    lots, reason = executor._risk_percent_lot_plan(
        signal, 100.0, 1, settings.all_risk_settings()
    )
    assert reason is None
    assert lots == [0.01]
    # 0.01 lot * 10 distance * $1 = $0.10, under the $0.19 budget.
    assert 0.01 * 10 <= 0.19

    settings.set("risk_percent", "0.001")
    lots, reason = executor._risk_percent_lot_plan(
        signal, 100.0, 1, settings.all_risk_settings()
    )
    assert lots is None
    assert reason is not None
    assert "minimum lot" in reason
    assert "Skipped signal" in reason


def test_stop_level_pushes_sl_and_tp_out():
    distance = min_stop_distance(0.00001, 10, 20)
    assert distance == 0.00020
    sl, tp, notes = adjust_sltp(
        is_buy=True,
        price=1.10000,
        sl=1.09995,
        tp=1.10010,
        min_distance=distance,
        digits=5,
        point=0.00001,
    )
    assert sl <= 1.10000 - distance + 1e-9
    assert tp >= 1.10000 + distance - 1e-9
    assert notes

    sl, tp, notes = adjust_sltp(
        is_buy=False,
        price=1.10000,
        sl=1.10005,
        tp=1.09990,
        min_distance=0.00010,
        digits=5,
        point=0.00001,
    )
    assert sl >= 1.10010 - 1e-9
    assert tp <= 1.09990 + 1e-9
    assert notes

    assert position_stops_frozen(1.10000, 1.09995, 0, 0.00010)

    # A stop on the wrong side is not dragged through the market.
    sl, tp, notes = adjust_sltp(
        is_buy=True,
        price=1.10000,
        sl=1.11000,
        tp=1.09000,
        min_distance=0.00010,
        digits=5,
        point=0.00001,
    )
    assert sl == pytest.approx(1.11000)
    assert tp == pytest.approx(1.09000)
    assert notes == []


def test_order_adjusts_stops_before_send(fake_mt5):
    fake_mt5.symbols["EURUSD"] = _eurusd(trade_stops_level=10, trade_freeze_level=0, point=0.00001, digits=5)
    fake_mt5.ticks["EURUSD"] = {"bid": 1.10000, "ask": 1.10000}
    service = MT5Service()
    service.order_send_market("EURUSD", "BUY", 0.10, 1.09995, 1.10005, 1.10000)
    sent = fake_mt5.orders[0]
    assert sent["sl"] <= 1.09990 + 1e-9
    assert sent["tp"] >= 1.10010 - 1e-9


def test_modify_refuses_frozen_and_foreign_magic(fake_mt5):
    fake_mt5.symbols["EURUSD"] = _eurusd(trade_freeze_level=20, point=0.00001, digits=5)
    fake_mt5.ticks["EURUSD"] = {"bid": 1.10000, "ask": 1.10002}
    fake_mt5.positions = [
        Obj(
            ticket=7,
            symbol="EURUSD",
            magic=APP_MAGIC,
            volume=0.1,
            type=0,
            sl=1.09995,
            tp=1.1200,
            price_open=1.1000,
            price_current=1.1000,
            profit=0,
            swap=0,
        )
    ]
    service = MT5Service()
    frozen = service.modify_position_sltp(7, 1.09900, 1.1200)
    assert frozen["retcode"] == 10029
    assert fake_mt5.orders == []

    fake_mt5.positions[0].sl = 1.0900
    fake_mt5.positions[0].magic = 778899
    refused = service.modify_position_sltp(7, 1.0950, 1.1200)
    assert refused["retcode"] is None
    assert "Refusing" in refused["comment"]
    assert fake_mt5.orders == []


def test_close_all_only_closes_copier_magic(fake_mt5):
    fake_mt5.symbols["EURUSD"] = _eurusd()
    fake_mt5.ticks["EURUSD"] = {"bid": 1.1, "ask": 1.1002}
    fake_mt5.positions = [
        Obj(ticket=1, symbol="EURUSD", magic=APP_MAGIC, volume=0.2, type=0, sl=1.0, tp=1.2,
            price_open=1.1, price_current=1.1, profit=1, swap=0),
        Obj(ticket=2, symbol="EURUSD", magic=778899, volume=0.3, type=0, sl=1.0, tp=1.2,
            price_open=1.1, price_current=1.1, profit=1, swap=0),
    ]
    service = MT5Service()
    results = service.close_all_positions()
    assert len(results) == 1
    assert [order["position"] for order in fake_mt5.orders] == [1]
    assert fake_mt5.orders[0]["magic"] == APP_MAGIC


def test_requote_retries_once_with_fresh_price(fake_mt5):
    prices = [{"bid": 1.10, "ask": 1.1002}, {"bid": 1.11, "ask": 1.1102}]

    def next_tick():
        return prices.pop(0)

    fake_mt5.symbols["EURUSD"] = _eurusd(filling_mode=2)
    fake_mt5.ticks["EURUSD"] = next_tick
    fake_mt5.send_results = [
        Obj(retcode=10020, order=0, deal=0, comment="price changed"),
        Obj(retcode=10009, order=42, deal=42, comment="done"),
    ]
    service = MT5Service()
    result = service.order_send_market("EURUSD", "BUY", 0.10, 1.09, 1.12, 1.1002)
    assert result["retcode"] == 10009
    assert result.get("retried") is True
    assert len(fake_mt5.orders) == 2
    assert fake_mt5.orders[0]["price"] == pytest.approx(1.1002)
    assert fake_mt5.orders[1]["price"] == pytest.approx(1.1102)
    assert len(set(fake_mt5.threads)) == 1


def test_live_pnl_uses_copier_magic_and_floating(fake_mt5):
    fake_mt5.deals = [
        Obj(type=0, position_id=5, magic=APP_MAGIC, profit=-20, swap=-1, commission=-1),
        Obj(type=1, position_id=9, magic=778899, profit=-100, swap=0, commission=0),
        Obj(type=2, position_id=0, magic=0, profit=500, swap=0, commission=0),
    ]
    fake_mt5.positions = [
        Obj(ticket=5, symbol="EURUSD", magic=APP_MAGIC, volume=0.1, type=0, sl=1, tp=2,
            price_open=1, price_current=1, profit=-4, swap=-1),
        Obj(ticket=9, symbol="EURUSD", magic=778899, volume=1, type=0, sl=1, tp=2,
            price_open=1, price_current=1, profit=-50, swap=0),
    ]
    service = MT5Service()
    assert service.initialize() is True
    assert service.today_realized_pnl() == pytest.approx(-22)
    assert service.live_app_pnl() == pytest.approx(-27)


def test_daily_loss_uses_live_pnl_not_the_lagging_database(fake_mt5, tmp_path):
    db, settings, _executor_unused = _executor(fake_mt5, tmp_path)
    settings.set("daily_loss_limit", "10")
    settings.set("demo_mode", "false")
    db.log_trade(None, "EURUSD", "BUY", 0.1, 1.1, 1.0, 1.2, 10009, 5, "success")
    db.update_trade_profit(5, -100)
    service = _executor_unused.mt5
    service.live_app_pnl = lambda: -5.0
    service.open_positions = lambda: []
    service.open_positions_count = lambda: 0
    service.account_info = lambda: {"balance": 1000}
    service.is_demo_account = lambda: True
    service.app_positions = lambda: []
    service.symbol_info = lambda symbol: _eurusd()
    risk = RiskManager(settings, service, db)
    signal = SimpleNamespace(
        direction="BUY", symbol="EURUSD", sl=1.0, tp=1.2, tp_levels=[1.2],
        entry_low=None, entry_high=None,
    )
    result = risk.validate(signal, 1.1, order_count=1, lot=0.01, lots=[0.01])
    assert result.ok, result.reason


def test_symbol_exposure_and_daily_risk_default_off_and_can_block(fake_mt5, tmp_path):
    db, settings, _executor_unused = _executor(fake_mt5, tmp_path)
    assert settings.all_risk_settings()["max_daily_risk"] == 0.0
    assert settings.all_risk_settings()["max_symbol_lots"] == 0.0
    settings.set("demo_mode", "false")
    service = _executor_unused.mt5
    service.live_app_pnl = lambda: 0.0
    service.open_positions = lambda: []
    service.open_positions_count = lambda: 0
    service.account_info = lambda: {"balance": 1000}
    service.is_demo_account = lambda: True
    service.app_positions = lambda: [
        {"symbol": "EURUSD", "volume": 0.40, "magic": APP_MAGIC}
    ]
    service.symbol_info = lambda symbol: _eurusd()
    risk = RiskManager(settings, service, db)
    signal = SimpleNamespace(
        direction="BUY", symbol="EURUSD", sl=90.0, tp=120.0, tp_levels=[120.0],
        entry_low=None, entry_high=None,
    )
    # Caps off: the open 0.40 lots do not block.
    open_ok = risk.validate(signal, 100.0, order_count=1, lot=0.10, lots=[0.10])
    assert open_ok.ok, open_ok.reason

    settings.set("max_symbol_lots", "0.40")
    blocked = risk.validate(signal, 100.0, order_count=1, lot=0.10, lots=[0.10])
    assert not blocked.ok
    assert "Max lots" in blocked.reason

    settings.set("max_symbol_lots", "0")
    settings.set("max_daily_risk", "0.50")
    db.log_trade(None, "EURUSD", "BUY", 1.0, 100.0, 90.0, 120.0, 10009, 8, "success")
    blocked = risk.validate(signal, 100.0, order_count=1, lot=0.10, lots=[0.10])
    assert not blocked.ok
    assert "Max daily risk" in blocked.reason


def test_partial_plans_reload_and_ignore_other_magic(fake_mt5, tmp_path):
    db, _settings, executor = _executor(fake_mt5, tmp_path)
    db.save_partial_plan(
        5,
        {"direction": "BUY", "levels": [1.1, 1.2], "closed": {0}, "initial_lot": 0.20},
    )
    reloaded = TradeExecutor(SignalParser(), executor.risk, executor.mt5, db)
    assert reloaded._partial_close_plans[5]["closed"] == {0}
    assert reloaded._partial_close_plans[5]["levels"] == [1.1, 1.2]

    fake_mt5.positions = [
        Obj(ticket=5, symbol="EURUSD", magic=778899, volume=0.2, type=0, sl=1.0, tp=1.3,
            price_open=1.0, price_current=1.25, profit=1, swap=0),
    ]
    results = reloaded.process_partial_closes(executor.mt5)
    assert results == []
    assert fake_mt5.orders == []
    assert 5 in reloaded._partial_close_plans


def test_edited_signal_updates_only_copier_positions(fake_mt5, tmp_path):
    fake_mt5.symbols["EURUSD"] = _eurusd()
    fake_mt5.ticks["EURUSD"] = {"bid": 1.10, "ask": 1.1002}
    db, _settings, executor = _executor(fake_mt5, tmp_path)
    signal_id = db.log_signal(
        "@gold", 10, "BUY EURUSD SL 1.00 TP 1.20", "BUY EURUSD SL 1 TP 1.2",
        1.1, "Trade success", 10009, 555, None, "success",
    )
    db.log_trade(signal_id, "EURUSD", "BUY", 0.10, 1.10, 1.00, 1.20, 10009, 555, "success")
    fake_mt5.positions = [
        Obj(ticket=555, symbol="EURUSD", magic=778899, volume=0.1, type=0, sl=1.0, tp=1.2,
            price_open=1.1, price_current=1.1, profit=0, swap=0),
    ]
    ignored = executor.handle_message("BUY EURUSD SL 1.05 TP 1.30", "@gold", 10)
    assert ignored.message == "Duplicate Telegram message ignored"
    assert fake_mt5.orders == []

    fake_mt5.positions[0].magic = APP_MAGIC
    edited = executor.handle_message("BUY EURUSD SL 1.05 TP 1.30", "@gold", 10)
    assert edited.success
    assert "Edited signal" in edited.message
    assert fake_mt5.orders[-1]["action"] == fake_mt5.TRADE_ACTION_SLTP
    assert fake_mt5.orders[-1]["position"] == 555
    assert fake_mt5.orders[-1]["sl"] == pytest.approx(1.05)
    assert fake_mt5.orders[-1]["tp"] == pytest.approx(1.30)
    assert "Edited signal" in db.get_signal(signal_id)["validation_result"]


def _executor(fake_mt5, tmp_path: Path):
    db = Database(tmp_path / "copier.sqlite3")
    settings = SettingsService(db, tmp_path / ".env")
    service = MT5Service()
    risk = RiskManager(settings, service, db)
    executor = TradeExecutor(SignalParser(), risk, service, db)
    return db, settings, executor
