"""Phone alerts: formatting, dedupe, and who may run bot commands."""

import io
import time
import urllib.error

from app.services.alert_format import (
    format_close,
    format_filled,
    format_order_failures,
    format_skipped,
    retcode_text,
)
from app.services.bot_commands import handle_update
from app.services.notification_service import NotificationService
from app.services.position_monitor import closing_events


class _Settings:
    def __init__(self, **overrides):
        self.values = {
            "telegram_alerts_enabled": True,
            "telegram_bot_token": "test-token",
            "telegram_alert_chat_id": "42",
            "alert_exception": True,
        }
        self.values.update(overrides)

    def all_risk_settings(self):
        return dict(self.values)


class _Actions:
    def __init__(self):
        self.paused = False
        self.resumed = False

    def status_text(self):
        return "status"

    def positions_text(self):
        return "positions"

    def pause(self):
        self.paused = True
        return "paused"

    def resume(self):
        self.resumed = True
        return "resumed"


def test_filled_message_lists_each_order():
    text = format_filled(
        channel="Gold VIP",
        symbol="XAUUSD",
        direction="BUY",
        price=2650.5,
        sl=2640,
        orders=[
            {"tp": 2660, "lot": 0.02, "ticket": 12345, "success": True},
            {"tp": 2670, "lot": 0.01, "ticket": 12346, "success": True},
        ],
    )
    assert text.startswith("✅ Filled · Gold VIP")
    assert "XAUUSD BUY @ 2650.5" in text
    assert "SL 2640" in text
    assert "TP 2660 · lot 0.02 · #12345" in text
    assert "TP 2670 · lot 0.01 · #12346" in text


def test_rejected_order_includes_retcode_meaning():
    assert retcode_text(10016) == "10016 (Invalid stops)"
    assert retcode_text(None).startswith("no retcode")
    text = format_order_failures(
        channel="@gold",
        symbol="XAUUSD",
        direction="SELL",
        price=2650,
        sl=2660,
        failures=[{"tp": 2640, "lot": 0.02, "ticket": None, "retcode": 10019, "comment": "No money"}],
    )
    assert "❌ Order rejected · @gold" in text
    assert "10019 (Not enough money)" in text
    assert "No money" in text
    assert "lot 0.02" in text


def test_skipped_message_keeps_reason_and_snippet():
    raw = "BUY GOLD now " + ("word " * 40)
    text = format_skipped(
        channel="VIP",
        reason="Daily loss limit reached",
        raw_text=raw,
        symbol="XAUUSD",
        direction="BUY",
    )
    assert "🚫 Skipped · VIP" in text
    assert "XAUUSD BUY" in text
    assert "Daily loss limit reached" in text
    assert "BUY GOLD now" in text
    assert text.endswith("”")
    assert len(text) < len(raw) + 80


def test_tp_hit_includes_profit():
    text = format_close(
        kind="tp",
        channel="VIP",
        symbol="XAUUSD",
        direction="BUY",
        lot=0.02,
        price=2660,
        sl=2640,
        tp=2660,
        ticket=99,
        pnl=42.1,
    )
    assert "🎯 TP hit · VIP" in text
    assert "lot 0.02" in text
    assert "P/L +42.10" in text
    assert "#99" in text


def test_sl_hit_shows_a_loss():
    text = format_close(
        kind="sl",
        channel="VIP",
        symbol="EURUSD",
        direction="SELL",
        lot=0.1,
        price=1.08,
        sl=1.08,
        tp=1.07,
        ticket=7,
        pnl=-12.5,
    )
    assert "🛑 SL hit" in text
    assert "P/L -12.50" in text


def test_duplicate_problem_is_suppressed_for_ten_minutes():
    now = {"t": 1000.0}
    service = NotificationService(
        _Settings(),
        clock=lambda: now["t"],
        start_worker=False,
    )
    assert service.send("MT5 down", kind="alert_mt5_status", dedupe_key="mt5-down") is True
    assert service.send("MT5 down", kind="alert_mt5_status", dedupe_key="mt5-down") is False
    now["t"] = 1599.0
    assert service.send("MT5 down", kind="alert_mt5_status", dedupe_key="mt5-down") is False
    now["t"] = 1600.0
    assert service.send("MT5 down", kind="alert_mt5_status", dedupe_key="mt5-down") is True
    assert service.send("listener down", dedupe_key="telegram-down") is True


def test_disabled_kind_is_not_sent():
    service = NotificationService(
        _Settings(alert_order_filled=False),
        start_worker=False,
    )
    assert service.send("filled", kind="alert_order_filled") is False
    assert service.send("other", kind="alert_sl_hit") is True


def test_send_does_not_wait_for_the_network():
    def slow_opener(*_args, **_kwargs):
        time.sleep(2)
        return io.BytesIO(b"{}")

    service = NotificationService(_Settings(), opener=slow_opener)
    started = time.perf_counter()
    assert service.send("hello") is True
    assert time.perf_counter() - started < 0.3
    service.shutdown(timeout=0.01)


def test_retry_uses_retry_after_then_succeeds():
    calls = {"n": 0}
    sleeps = []

    def opener(url, data=None, timeout=None):
        calls["n"] += 1
        if calls["n"] == 1:
            raise urllib.error.HTTPError(
                url, 429, "Too Many Requests", {"Retry-After": "2"}, io.BytesIO(b"")
            )
        return io.BytesIO(b'{"ok":true}')

    service = NotificationService(
        _Settings(),
        opener=opener,
        sleep=sleeps.append,
        start_worker=False,
    )
    assert service.deliver("token", "42", "hi", attempts=3) is True
    assert calls["n"] == 2
    assert sleeps == [2.0]


def test_commands_from_another_chat_are_ignored():
    actions = _Actions()
    update = {"message": {"chat": {"id": 99}, "text": "/pause"}}
    assert handle_update(update, "42", actions) is None
    assert actions.paused is False
    assert handle_update({"message": {"chat": {"id": 99}, "text": "/status"}}, "42", actions) is None


def test_pause_and_help_from_the_configured_chat():
    actions = _Actions()
    assert handle_update({"message": {"chat": {"id": 42}, "text": "/pause"}}, "42", actions) == "paused"
    assert actions.paused is True
    assert handle_update({"message": {"chat": {"id": "42"}, "text": "/resume@MyCopierBot"}}, 42, actions) == "resumed"
    help_text = handle_update({"message": {"chat": {"id": 42}, "text": "/help"}}, "42", actions)
    assert "/status" in help_text
    assert "/positions" in help_text
    assert "/pause" in help_text
    assert "/resume" in help_text
    assert handle_update({"message": {"chat": {"id": 42}, "text": "hello"}}, "42", actions) is None


def test_close_scan_primes_then_reports_only_new_magic_deals():
    old = {
        "ticket": 10,
        "magic": 20260529,
        "entry": 1,
        "reason": 5,
        "position_id": 10,
        "symbol": "XAUUSD",
        "volume": 0.02,
        "price": 2660,
        "profit": 10,
        "swap": 0,
        "commission": -1,
        "type": 1,
    }
    events, watermark = closing_events([old], None)
    assert events == []
    assert watermark == 10
    fresh = dict(old, ticket=11, position_id=11, reason=4, profit=-5, commission=0, type=0)
    other = dict(fresh, ticket=12, magic=1, position_id=12)
    events, watermark = closing_events([old, fresh, other], 10)
    assert watermark == 12
    assert len(events) == 1
    assert events[0]["kind"] == "sl"
    assert events[0]["direction"] == "SELL"
    assert events[0]["pnl"] == -5


def test_alert_toggles_seed_into_sqlite(tmp_path):
    from app.services.database import Database
    from app.services.settings_service import SettingsService

    database = Database(tmp_path / "copier.sqlite3")
    settings = SettingsService(database, tmp_path / "missing.env")
    risk = settings.all_risk_settings()
    assert risk["telegram_alerts_enabled"] is False
    assert risk["alert_order_filled"] is True
    assert risk["alert_kill_switch"] is True
    assert risk["heartbeat_url"] == ""
    assert database.get_setting("alert_order_filled") == "true"
    assert database.get_setting("heartbeat_url") == ""
    database.close()
