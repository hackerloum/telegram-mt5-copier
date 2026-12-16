"""Command matching and the full phone report."""

from datetime import datetime, timedelta, timezone

from app.services.alert_format import HELP_TEXT
from app.services.bot_commands import handle_update
from app.services.notification_service import _chunks_within
from app.services.status_report import (
    format_full_report,
    is_full_report,
    pack_sections,
    signal_outcome,
)


class _Actions:
    def __init__(self):
        self.reports = 0
        self.paused = False

    def status_text(self):
        self.reports += 1
        return ["full report"]

    def positions_text(self):
        return "positions"

    def pause(self):
        self.paused = True
        return "paused"

    def resume(self):
        return "resumed"


def _update(chat_id, text):
    return {"message": {"chat": {"id": chat_id}, "text": text}}


def test_status_words_match_any_capitalisation():
    assert is_full_report("status")
    assert is_full_report("STATUS")
    assert is_full_report("  Report  ")
    assert is_full_report("/status")
    assert is_full_report("/Report")
    assert is_full_report("/status@Tgcpybot")
    assert is_full_report("/report@Tgcpybot")
    assert not is_full_report("status please")
    assert not is_full_report("my report")
    assert not is_full_report("/help")
    assert not is_full_report("")


def test_status_from_another_chat_is_ignored():
    actions = _Actions()
    for text in ("status", "REPORT", "/report", "/status"):
        assert handle_update(_update(99, text), "42", actions) is None
    assert actions.reports == 0
    assert actions.paused is False


def test_authorised_chat_gets_one_full_report_for_every_alias():
    actions = _Actions()
    for text in ("status", "StAtUs", "report", "/report", "/status", "/status@Tgcpybot"):
        assert handle_update(_update("42", text), 42, actions) == ["full report"]
    assert actions.reports == 6
    assert handle_update(_update(42, "status please"), "42", actions) is None
    assert actions.reports == 6


def test_help_mentions_the_plain_words():
    text = handle_update(_update(42, "/help"), "42", _Actions())
    assert text == HELP_TEXT
    assert "status" in text
    assert "report" in text
    assert "/positions" in text


def test_signal_outcomes():
    assert signal_outcome("success") == ("executed", "")
    assert signal_outcome("failed", "Parse failed", "No BUY or SELL text found")[0] == "unparsed"
    assert signal_outcome("failed", "Daily loss limit reached", "") == (
        "skipped",
        "Daily loss limit reached",
    )


def _snapshot(**overrides):
    now = datetime(2026, 12, 16, 22, 14, tzinfo=timezone.utc)  # 23:14 Rome
    base = {
        "now": now,
        "version": "0.5.1",
        "copier_running": True,
        "kill_switch": False,
        "started_at": now - timedelta(hours=3, minutes=12),
        "mt5_connected": True,
        "mt5_error": "",
        "telegram_running": True,
        "telegram_ready": True,
        "telegram_error": "",
        "last_signal_at": now - timedelta(minutes=12),
        "last_signal_channel": "Gold VIP",
        "account": {
            "balance": 10250,
            "equity": 10280.4,
            "profit": 30.4,
            "margin_level": 842.2,
        },
        "closed_pnl": 120.5,
        "closed_pnl_source": "mt5",
        "trade_count": 6,
        "wins": 4,
        "losses": 2,
        "daily_loss_limit": 100,
        "daily_loss_used": 0,
        "drawdown_percent": 2,
        "drawdown_limit": 205,
        "drawdown_used": 0,
        "max_daily_risk": 100,
        "risk_used": 40,
        "risk_note": "",
        "positions": [
            {
                "ticket": 12345,
                "symbol": "XAUUSD",
                "type": 0,
                "volume": 0.02,
                "price_open": 2650.5,
                "sl": 2640,
                "tp": 2660,
                "profit": 18.2,
            }
        ],
        "positions_unavailable": False,
        "pending": [
            {
                "channel": "Gold VIP",
                "summary": "BUY XAUUSD ENTRY 2648-2652 SL 2640 TP 2660",
                "at": now - timedelta(minutes=30),
            }
        ],
        "signals": [
            {
                "at": now - timedelta(minutes=12),
                "outcome": "executed",
                "channel": "Gold VIP",
                "summary": "BUY XAUUSD SL 2640 TP 2660",
                "reason": "",
            },
            {
                "at": now - timedelta(minutes=40),
                "outcome": "skipped",
                "channel": "VIP",
                "summary": "SELL EURUSD",
                "reason": "Daily loss limit reached",
            },
            {
                "at": now - timedelta(hours=1),
                "outcome": "unparsed",
                "channel": "VIP",
                "summary": "running",
                "reason": "No BUY or SELL text found",
            },
        ],
        "errors": [],
        "error_window": "in the last hour",
    }
    base.update(overrides)
    return base


def test_report_uses_utc_when_rome_is_unavailable(monkeypatch):
    import app.services.status_report as report

    monkeypatch.setattr(report, "_zone", lambda: None)
    text = "\n".join(report.format_full_report(_snapshot()))
    assert "22:14 UTC" in text
    assert "Rome" not in text.split("\n", 1)[0]
    assert "Balance 10,250.00" in text
    assert "Open positions (1)" in text


def test_import_does_not_need_timezone_data():
    """Windows has no system zoneinfo. Importing the report must not raise."""
    import os
    import subprocess
    import sys

    env = os.environ.copy()
    env["PYTHONTZPATH"] = ""
    env.pop("PYTHONPATH", None)
    # PYTHONTZPATH removes system zones. Also simulate a machine without
    # the tzdata wheel, which zoneinfo otherwise finds via importlib.
    code = (
        "import sys\n"
        "sys.modules['tzdata'] = None\n"
        "from datetime import datetime, timezone\n"
        "from app.services.status_report import format_full_report, note_process_start\n"
        "note_process_start()\n"
        "parts = format_full_report({\n"
        "    'now': datetime(2026, 12, 16, 22, 14, tzinfo=timezone.utc),\n"
        "    'version': '0.5.2',\n"
        "    'positions_unavailable': True,\n"
        "    'closed_pnl': 0,\n"
        "    'closed_pnl_source': 'local',\n"
        "})\n"
        "print(parts[0].splitlines()[0])\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "22:14 UTC" in result.stdout


def test_report_uses_live_fields_and_rome_time():
    text = "\n".join(format_full_report(_snapshot()))
    assert "23:14 Rome" in text
    assert "v0.5.1" in text
    assert "copier running" in text
    assert "kill switch off" in text
    assert "Up 3h 12m" in text
    assert "MT5: connected" in text
    assert "Telegram: listening" in text
    assert "Gold VIP" in text
    assert "Balance 10,250.00" in text
    assert "Equity 10,280.40" in text
    assert "Floating P/L +30.40" in text
    assert "Margin level: 842%" in text
    assert "Closed P/L +120.50" in text
    assert "Trades 6 · wins 4 · losses 2" in text
    assert "Daily loss: 0.00 used of 100.00" in text
    assert "Drawdown: 0.00 used of 205.00 (2% of balance)" in text
    assert "40.00 used · 60.00 left of 100.00" in text
    assert "#12345 XAUUSD BUY lot 0.02 @ 2650.5" in text
    assert "SL 2640 · TP 2660 · P/L +18.20" in text
    assert "Waiting (1)" in text
    assert "executed · Gold VIP" in text
    assert "skipped · VIP" in text
    assert "Daily loss limit reached" in text
    assert "unparsed · VIP" in text
    assert "None in the last hour" in text


def test_report_still_renders_when_mt5_is_down():
    text = "\n".join(
        format_full_report(
            _snapshot(
                mt5_connected=False,
                mt5_error="terminal not logged in",
                account=None,
                closed_pnl=40,
                closed_pnl_source="local",
                positions=[],
                positions_unavailable=True,
                drawdown_limit=None,
                risk_used=None,
                risk_note="MT5 is down, so today's risk was not priced",
                kill_switch=True,
                copier_running=False,
            )
        )
    )
    assert "MT5: down (terminal not logged in)" in text
    assert "MT5 is down — balance, equity, floating P/L, and margin were not read." in text
    assert "MT5 is down — open copier positions were not read." in text
    assert "local log" in text
    assert "kill switch ON" in text
    assert "copier paused" in text
    assert "balance unavailable, MT5 is down" in text
    assert "Waiting (1)" in text
    assert "executed · Gold VIP" in text


def test_long_report_splits_under_telegram_limit():
    positions = [
        {
            "ticket": 1000 + index,
            "symbol": "XAUUSD",
            "type": 0,
            "volume": 0.01,
            "price_open": 2650,
            "sl": 2600,
            "tp": 2700,
            "profit": 1,
        }
        for index in range(30)
    ]
    report = format_full_report(_snapshot(positions=positions))
    assert all(len(part) <= 4096 for part in report)
    assert "and 22 more" in "\n".join(report)
    parts = pack_sections(["header", "Y" * 5000, "tail"], 3900)
    assert len(parts) >= 2
    assert all(len(part) <= 4096 for part in parts)
    assert "header" in parts[0]
    assert "tail" in parts[-1]
    assert parts[0].endswith(f"(1/{len(parts)})")


def test_chunks_are_not_joined_past_the_telegram_limit():
    chunks = _chunks_within(["a" * 3000, "b" * 3000], 4000)
    assert len(chunks) == 2
    assert all(len(chunk) <= 4000 for chunk in chunks)
    assert _chunks_within(["short", "alert"], 4000) == ["short\n\nalert"]
    marked = pack_sections(["one", "two"], 3)
    assert len(marked) == 2
    assert marked[0].startswith("one")
    assert marked[1].startswith("two")
