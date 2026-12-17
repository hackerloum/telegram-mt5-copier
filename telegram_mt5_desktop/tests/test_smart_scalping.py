from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.services.database import Database
from app.services.risk_manager import RiskManager
from app.services.scalp_policy import Policy, exits, momentum_ok
from app.services.scalp_replay import PaperGold, replay
from app.services.settings_service import SettingsService
from app.services.signal_parser import SignalParser
from app.services.telegram_service import stale_heads_up
from app.services.trade_executor import TradeExecutor

HEAD = "Let's scalping SELL gold slowly"
LEVELS = "XAUUSD SELL ENTRY 3662-3672 SL 3670 TP 3658 TP 3655 TP 3653 TP 3650"
CHANNEL = "@goldvip"


@pytest.fixture
def setup(tmp_path, monkeypatch):
    db = Database(tmp_path / "test.sqlite")
    db.add_channel(CHANNEL)
    settings = SettingsService(db, tmp_path / ".env")
    settings.set("max_open_trades", 4)
    settings.set("daily_loss_limit", 0)
    paper = PaperGold()
    paper.quote(0, 3665, 3665.2)
    reports = []
    monkeypatch.setattr("app.services.trade_executor._notify", lambda *args, **kw: reports.append(args))
    risk = RiskManager(settings, paper, db)

    def launch(**kwargs):
        db.set_setting("smart_scalping", Policy(enabled=True, **kwargs).model_dump_json())
        executor = TradeExecutor(SignalParser(), risk, paper, db)
        executor.smart.clock = lambda: paper.now
        return executor

    yield SimpleNamespace(db=db, settings=settings, paper=paper, reports=reports, launch=launch)
    db.close()


@pytest.mark.parametrize("side", ["BUY", "SELL"])
def test_entry_and_no_levels(setup, side):
    ex = setup.launch()
    paper = setup.paper
    msg = HEAD.replace("SELL", side)
    assert ex.handle_message(msg, CHANNEL, 1).success
    assert not ex.handle_message(msg, CHANNEL, 1).success
    assert not ex.handle_message(msg, CHANNEL, 2).success
    assert paper.count == 2
    for p in paper.positions:
        assert p["sl"] > 0 and p["tp"] == 0
        assert (p["sl"] < p["price_open"]) == (side == "BUY")
    paper.quote(301, 3665, 3665.2)
    ex.poll_smart(lambda: True)
    assert ex.smart.active[CHANNEL].frozen
    assert paper.count == 2 and all(p["sl"] for p in paper.positions)
    assert setup.reports


def test_adaptive_and_restart(setup):
    paper = setup.paper
    ex = setup.launch(momentum=False)
    ex.handle_message(HEAD, CHANNEL, 1)
    paper.quote(6, 3666, 3666.2)
    ex.handle_message(LEVELS, CHANNEL, 2)
    assert paper.count == 2
    assert all(p["sl"] == 3670 for p in paper.positions)
    assert "profitable" in ex.smart.active[CHANNEL].last_reason
    ex = setup.launch(momentum=False)
    assert not ex.handle_message(LEVELS, CHANNEL, 2).success
    paper.quote(12, 3664, 3664.2)
    ex.poll_smart(lambda: False)
    assert paper.count == 2
    ex.poll_smart(lambda: True)
    ex.poll_smart(lambda: True)
    assert paper.count == 3
    paper.quote(18, 3663, 3663.2)
    ex.poll_smart(lambda: True)
    assert [p["tp"] for p in paper.positions] == [3655, 3653, 3653, 3650]
    paper.quote(25, 3657, 3657.2)
    ex.poll_smart(lambda: True)
    assert len(paper.positions) == 4
    assert all(p["sl"] == p["price_open"] for p in paper.positions)
    paper.quote(30, 3654, 3654.2)
    ex.poll_smart(lambda: True)
    assert len(paper.positions) == 3 and paper.count == 4
    paper.quote(35, 3652, 3652.2)
    ex.poll_smart(lambda: True)
    assert len(paper.positions) == 1
    paper.quote(40, 3649, 3649.2)
    ex.poll_smart(lambda: True)
    assert not paper.positions and not ex.smart.active


def test_buy_recovery_and_cap(setup):
    setup.settings.set("max_open_trades", 3)
    ex = setup.launch(momentum=False)
    paper = setup.paper
    ex.handle_message("Scalping BUY gold", CHANNEL, 1)
    paper.quote(6, 3666, 3666.2)
    ex.handle_message("ENTRY 3660-3669 SL 3650 TP 3671 TP 3675 TP 3680 TP 3685", CHANNEL, 2)
    assert paper.count == 3
    assert paper.positions[0]["sl"] == 3656.04
    paper.quote(12, 3667, 3667.2)
    ex.poll_smart(lambda: True)
    assert paper.count == 3
    assert "Max open" in ex.smart.active[CHANNEL].last_reason


@pytest.mark.parametrize("setting,value", [
    ("kill_switch", True), ("max_open_trades", 0), ("max_spread", 0.01),
    ("max_daily_risk", 1), ("max_symbol_lots", 0.001), ("risk_percent", 0.001),
])
def test_risk_blocks(setup, setting, value):
    ex = setup.launch()
    setup.settings.set(setting, value)
    assert not ex.handle_message(HEAD, CHANNEL, 1).success
    assert setup.paper.count == 0


def test_lot_risk_shared(setup):
    setup.settings.set("default_lot", 0.1)
    ex = setup.launch(momentum=False, lot_per_position=0.1)
    ex.handle_message(HEAD, CHANNEL, 1)
    paper = setup.paper
    assert paper.positions[0]["volume"] == 0.02
    for now in [10, 20]:
        paper.quote(now, 3665 - now/10, 3665.2 - now/10)
        if now == 10:
            ex.handle_message(LEVELS, CHANNEL, 2)
        ex.poll_smart(lambda: True)
    assert paper.count == 4
    assert sum(abs(p["sl"] - p["price_open"]) * 100 * p["volume"] for p in paper.positions) <= 100


def test_cancel_prevents_future_entries(setup):
    ex = setup.launch(momentum=False)
    ex.handle_message(HEAD, CHANNEL, 1)
    setup.paper.quote(10, 3664, 3664.2)
    ex.handle_message("cancel this trade", CHANNEL, 2)
    ex.handle_message(LEVELS, CHANNEL, 3)
    assert setup.paper.count == 2
    assert all(p["sl"] == p["price_open"] for p in setup.paper.positions)


def test_failed_modify_blocks_add_then_recovers(setup, monkeypatch):
    ex = setup.launch(momentum=False)
    ex.handle_message(HEAD, CHANNEL, 1)
    setup.paper.quote(10, 3664, 3664.2)
    with monkeypatch.context() as patch:
        patch.setattr(setup.paper, "modify_position_sltp", lambda *a, **k: {"retcode": 10029})
        ex.handle_message(LEVELS, CHANNEL, 2)
        assert setup.paper.count == 2
    ex.poll_smart(lambda: True)
    assert setup.paper.count == 3


def test_no_chase_or_replacement(setup):
    ex = setup.launch(momentum=False)
    ex.handle_message(HEAD, CHANNEL, 1)
    setup.paper.quote(6, 3661.21, 3661.41)
    ex.handle_message(LEVELS, CHANNEL, 2)
    assert "Outside" in ex.smart.active[CHANNEL].last_reason
    setup.paper.positions.pop()
    setup.paper.quote(12, 3664, 3664.2)
    ex.poll_smart(lambda: True)
    assert setup.paper.count == 2 and ex.smart.active[CHANNEL].frozen


def test_streak_and_netting(setup, monkeypatch):
    ex = setup.launch()
    from app.services.order_safety import APP_MAGIC
    setup.paper.deals = [dict(magic=APP_MAGIC, entry=1, profit=-1)] * 3
    assert "Consecutive" in ex.handle_message(HEAD, CHANNEL, 1).message
    setup.paper.deals.clear()
    monkeypatch.setattr(setup.paper, "account_info", lambda: {"margin_mode": 0})
    assert "hedging" in ex.handle_message(HEAD, CHANNEL, 2).message
    assert not setup.paper.positions


def test_policy():
    assert exits([3658, 3653, 3655], -1, [2, 2], 4) == [3655, 3655, 3653, 3653]
    assert exits([3658], -1, [2, 2], 3) == [0, 0, 0]
    for invalid in [dict(initial=5), dict(split=[]), dict(risk_pct=-1), dict(split=[0])]:
        with pytest.raises(ValidationError):
            Policy(**invalid)
    assert not momentum_ok(list(range(1, 41)), 1)
    trend = [100 + i + (i % 2) * 2 for i in range(40)]
    assert momentum_ok(trend, 1) and not momentum_ok(trend, -1)
    assert stale_heads_up(SimpleNamespace(raw_text=HEAD, date=datetime.now(timezone.utc)-timedelta(minutes=2)))


def test_historical_replay_with_warmup():
    # Closed candle history is constructed only from preceding rows.
    series = []
    for i in range(200):
        price = 3709 - 0.2*i - (i % 2) * 1.5
        series.append(f"{i*60},{price},{price + .2}")
    series.extend([f"12000,3665,3665.2,{HEAD}", f"12010,3664,3664.2,{LEVELS}",
                   "12015,3663,3663.2", "12020,3657,3657.2", "12025,3649,3649.2"])
    result = replay("\n".join(series), Policy(), 10000, 0.01, 4)
    assert result["opened"] == 4, result
    assert result["remaining"] == 0 and result["realized"] > 0


def test_no_addition_until_newest_leg_is_profitable(setup):
    ex = setup.launch(momentum=False)
    ex.handle_message(HEAD, CHANNEL, 1)
    setup.paper.quote(10, 3664, 3664.2)
    ex.handle_message(LEVELS, CHANNEL, 2)
    assert setup.paper.count == 3
    setup.paper.quote(20, 3664, 3664.2)
    ex.poll_smart(lambda: True)
    assert setup.paper.count == 3
    assert "profitable" in ex.smart.active[CHANNEL].last_reason


def test_global_loss_and_stale_quote(setup, monkeypatch):
    ex = setup.launch()
    setup.settings.set("daily_loss_limit", 100)
    monkeypatch.setattr(ex.risk, "_today_pnl", lambda: -101)
    monkeypatch.setattr(ex.risk, "_alert_once_today", lambda *a: None)
    assert "Daily loss" in ex.handle_message(HEAD, CHANNEL, 1).message
    setup.settings.set("daily_loss_limit", 0)
    setup.paper.tick["time"] = -31
    assert "Stale" in ex.handle_message(HEAD, CHANNEL, 2).message
    assert setup.paper.count == 0


def test_uncertain_result_does_not_retry_after_restart(setup, monkeypatch):
    ex = setup.launch(momentum=False)
    monkeypatch.setattr(setup.paper, "order_send_market", lambda *a, **k: {"retcode": 10012})
    assert not ex.handle_message(HEAD, CHANNEL, 1).success
    ex = setup.launch(momentum=False)
    setup.paper.quote(10, 3664, 3664.2)
    ex.handle_message(LEVELS, CHANNEL, 2)
    ex.poll_smart(lambda: True)
    assert ex.smart.active[CHANNEL].pending_send
    assert not setup.paper.positions


def test_tp1_then_trailing_only_tightens(setup, monkeypatch):
    ex = setup.launch()
    paper = setup.paper
    ex.handle_message(HEAD, CHANNEL, 1)
    ex.handle_message("SELL GOLD SL 3670 TP 3658", CHANNEL, 2)
    monkeypatch.setattr(paper, "atr", lambda symbol: 2)
    paper.quote(10, 3657, 3657.2)
    ex.poll_smart(lambda: True)
    assert all(p["sl"] == 3665 for p in paper.positions)
    paper.quote(15, 3655, 3655.2)
    ex.poll_smart(lambda: True)
    assert all(p["sl"] == 3658.2 for p in paper.positions)
    paper.quote(20, 3656, 3656.2)
    ex.poll_smart(lambda: True)
    assert len(paper.positions) == 2 and all(p["sl"] == 3658.2 for p in paper.positions)


def test_replay_adverse_stop_and_no_duplicate(setup):
    result = replay(f"0,3665,3665.2,{HEAD}\n10,3675,3675.2,{LEVELS}",
                    Policy(), 10000, 0.01, 4)
    assert result["opened"] == 2 and result["remaining"] == 0
    assert result["drawdown"] > 0 and result["realized"] < 0
    assert not setup.db.smart_states(False)


def test_channel_split_independent_and_manage_when_stopped(setup):
    ex = setup.launch(momentum=False, split=[2, 2])
    ex.handle_message(HEAD, CHANNEL, 1)
    setup.paper.quote(10, 3664, 3664.2)
    ex.handle_message(LEVELS, CHANNEL, 2)
    assert [p["tp"] for p in setup.paper.positions] == [3655, 3655, 3653]
    ex.freeze_smart()
    setup.paper.quote(15, 3663, 3663.2)
    ex.poll_smart(lambda: True)
    assert setup.paper.count == 3
    setup.paper.quote(20, 3657, 3657.2)
    ex.poll_smart(lambda: False)
    assert all(p["sl"] == p["price_open"] for p in setup.paper.positions)


def test_rejected_head_cannot_fall_through_to_regular_copy(setup, monkeypatch):
    ex = setup.launch()
    with monkeypatch.context() as patch:
        patch.setattr(setup.paper, "account_info", lambda: {"margin_mode": 0})
        assert not ex.handle_message(HEAD, CHANNEL, 1).success
    ex = setup.launch()
    assert not ex.handle_message(LEVELS, CHANNEL, 2).success
    assert setup.paper.count == 0
    assert ex.handle_message(HEAD, CHANNEL, 3).success


def test_blocked_when_wrong_account_or_channel(setup, monkeypatch):
    ex = setup.launch(momentum=False)
    ex.handle_message(HEAD, CHANNEL, 1)
    setup.paper.quote(10, 3664, 3664.2)
    assert ex.smart.handle(LEVELS, "@other", 2) is None
    monkeypatch.setattr(setup.paper, "account_info", lambda: dict(server="other", login=1))
    assert not ex.handle_message(LEVELS, CHANNEL, 2).success
    assert len(setup.paper.positions) == 2 and all(p["tp"] == 0 for p in setup.paper.positions)


@pytest.mark.parametrize("balance, expected", [(801, 0), (802, 1), (1603, 1), (1604, 2)])
def test_minimum_lot_uses_only_available_risk(setup, monkeypatch, balance, expected):
    # With a stop 8.02 away, one 0.01 XAUUSD leg risks 8.02 account units.
    paper = setup.paper
    paper.balance = balance
    paper.quote(0, 3681.48, 3681.68)
    monkeypatch.setattr(paper, "atr", lambda symbol: 8.02 / 1.5)
    ex = setup.launch()
    result = ex.handle_message("Let's scalping BUY gold slowly", CHANNEL, 10)
    assert result.success == bool(expected)
    assert len(paper.positions) == expected
    for leg in paper.positions:
        assert leg["volume"] == 0.01 and leg["sl"] == 3673.66
    assert sum(abs(p["price_open"] - p["sl"]) * p["volume"] * 100
               for p in paper.positions) <= balance * 0.01 + 1e-9


@pytest.mark.parametrize("channel", ["-1003684560419", "@bengoldtrader"])
def test_rejected_buy_replay_silent_and_next_signal_rechecked(setup, monkeypatch, channel):
    setup.db.add_channel(channel)
    paper = setup.paper
    paper.balance = 100
    paper.quote(0, 3681.48, 3681.68)
    monkeypatch.setattr(paper, "atr", lambda symbol: 8.02 / 1.5)
    ex = setup.launch()
    text = "Let's scalping BUY gold slowly"
    result = ex.handle_message(text, channel, 10)
    assert not result.success and not paper.positions
    assert "0.01 lot needs 8.02" in result.message and "available 1 of 1" in result.message
    assert len(setup.reports) == 1
    ex = setup.launch()
    for mid in (10, 9):
        assert not ex.handle_message(text, channel, mid).success
    assert len(setup.reports) == 1
    assert not ex.handle_message("BUY GOLD SL 3673.66 TP 3690", channel, 11).success
    assert not paper.positions
    paper.balance = 1000
    assert ex.handle_message(text, channel, 12).success
    assert paper.count == 1


@pytest.mark.parametrize("key, value", [("default_lot", 0.005), ("max_lot", 0.005),
                                        ("risk_percent", 0.05), ("max_daily_risk", 1)])
def test_minimum_fallback_cannot_override_other_limits(setup, key, value):
    setup.paper.balance = 1200
    setup.settings.set(key, value)
    ex = setup.launch()
    result = ex.handle_message(HEAD, CHANNEL, 1)
    assert not result.success and setup.paper.count == 0


def test_minimum_lot_above_step_uses_first_legal_multiple(setup, monkeypatch):
    paper = setup.paper
    paper.balance = 1900
    setup.settings.set("default_lot", 0.1)
    spec = paper.symbol_info("XAUUSD")
    spec.update(volume_min=0.015, volume_step=0.01)
    monkeypatch.setattr(paper, "symbol_info", lambda symbol: spec)
    ex = setup.launch(lot_per_position=0.1)
    assert ex.handle_message(HEAD, CHANNEL, 1).success
    assert [p["volume"] for p in paper.positions] == [0.02]


def test_smart_default_lot_on_existing_settings_and_additions(setup):
    setup.settings.set("default_lot", 0.1)
    ex = setup.launch()
    setup.db.set_setting("smart_scalping", '{"enabled":true,"momentum":false}')
    assert ex.handle_message(HEAD, CHANNEL, 1).success
    setup.paper.quote(10, 3664, 3664.2)
    ex.handle_message(LEVELS, CHANNEL, 2)
    assert [p["volume"] for p in setup.paper.positions] == [0.01] * 3


def test_smart_default_never_rounds_up_to_larger_broker_minimum(setup, monkeypatch):
    setup.settings.set("default_lot", 0.1)
    spec = setup.paper.symbol_info("XAUUSD")
    spec.update(volume_min=0.02)
    monkeypatch.setattr(setup.paper, "symbol_info", lambda symbol: spec)
    result = setup.launch().handle_message(HEAD, CHANNEL, 1)
    assert not result.success and "Lot cap 0.01" in result.message
    assert setup.paper.count == 0
