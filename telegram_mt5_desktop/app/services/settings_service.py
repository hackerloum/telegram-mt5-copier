import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv


DEFAULT_SETTINGS = {
    "default_lot": "0.01",
    "max_lot": "0.10",
    "max_open_trades": "3",
    "daily_loss_limit": "100.00",
    "kill_switch": "false",
    "demo_mode": "true",
    "pending_expiry_minutes": "240",
    "execute_one_signal_per_symbol": "false",
    "notifications_enabled": "true",
    "watchdog_enabled": "true",
    "trial_mode": "true",
    "max_spread": "0.0",
    "session_filter_enabled": "false",
    "session_start": "00:00",
    "session_end": "23:59",
    "news_filter_enabled": "false",
    "news_pause_minutes_before": "15",
    "news_pause_minutes_after": "15",
    "slippage_guard": "1.0",
    "min_sl_distance": "0.0",
    "min_tp_distance": "0.0",
    "entry_chase_max": "0.0",
    "withdrawal_alert_amount": "0.0",
    "tp_buffer": "0.0",
    "risk_percent": "0.0",
    "max_daily_risk": "0.0",
    "max_symbol_lots": "0.0",
    "drawdown_pause_percent": "0.0",
    "price_sanity_percent": "15.0",
    "daily_report_enabled": "true",
    "daily_report_hour": "20",
    "downtime_alerts_enabled": "true",
    "breakeven_enabled": "false",
    "breakeven_trigger_points": "5.0",
    "breakeven_after_tp1": "true",
    "breakeven_mode": "fixed",
    "breakeven_atr_period": "14",
    "breakeven_atr_multiplier": "1.0",
    "breakeven_lock_atr": "0.1",
    "trailing_enabled": "false",
    "trailing_start_points": "8.0",
    "trailing_distance_points": "3.0",
    "partial_close_enabled": "false",
    "telegram_alerts_enabled": "false",
    "telegram_bot_token": "",
    "telegram_alert_chat_id": "",
    "heartbeat_url": "",
    "alert_order_filled": "true",
    "alert_pending_placed": "true",
    "alert_pending_filled": "true",
    "alert_pending_expired": "true",
    "alert_tp_hit": "true",
    "alert_sl_hit": "true",
    "alert_breakeven": "true",
    "alert_trailing": "true",
    "alert_partial_close": "true",
    "alert_order_failed": "true",
    "alert_parse_failed": "true",
    "alert_risk_skip": "true",
    "alert_mt5_status": "true",
    "alert_telegram_status": "true",
    "alert_daily_loss": "true",
    "alert_drawdown": "true",
    "alert_kill_switch": "true",
    "alert_exception": "true",
    "alert_lifecycle": "true",
    "ai_enabled": "false",
    "claude_api_key": "",
    "ai_min_score": "6",
    "auto_update_enabled": "true",
    "telegram_proxy_enabled": "false",
    "telegram_proxy_type": "socks5",
    "telegram_proxy_host": "",
    "telegram_proxy_port": "0",
    "telegram_proxy_secret": "",
    "telegram_proxy_user": "",
    "telegram_proxy_password": "",
}


class SettingsService:
    def __init__(self, database, env_path: Path):
        self.database = database
        # encoding="utf-8-sig" strips a BOM if the .env was saved with one
        # (e.g. by PowerShell's Set-Content -Encoding UTF8).
        load_dotenv(env_path, encoding="utf-8-sig")
        self._seed_defaults()

    def _seed_defaults(self) -> None:
        env_overrides = {
            "default_lot": os.getenv("DEFAULT_LOT"),
            "max_lot": os.getenv("MAX_LOT"),
            "max_open_trades": os.getenv("MAX_OPEN_TRADES"),
            "daily_loss_limit": os.getenv("DAILY_LOSS_LIMIT"),
            "kill_switch": os.getenv("KILL_SWITCH"),
            "demo_mode": os.getenv("DEMO_MODE"),
            "pending_expiry_minutes": os.getenv("PENDING_EXPIRY_MINUTES"),
            "execute_one_signal_per_symbol": os.getenv("EXECUTE_ONE_SIGNAL_PER_SYMBOL"),
            "notifications_enabled": os.getenv("NOTIFICATIONS_ENABLED"),
            "watchdog_enabled": os.getenv("WATCHDOG_ENABLED"),
            "trial_mode": os.getenv("TRIAL_MODE"),
            "max_spread": os.getenv("MAX_SPREAD"),
            "session_filter_enabled": os.getenv("SESSION_FILTER_ENABLED"),
            "session_start": os.getenv("SESSION_START"),
            "session_end": os.getenv("SESSION_END"),
            "news_filter_enabled": os.getenv("NEWS_FILTER_ENABLED"),
            "news_pause_minutes_before": os.getenv("NEWS_PAUSE_MINUTES_BEFORE"),
            "news_pause_minutes_after": os.getenv("NEWS_PAUSE_MINUTES_AFTER"),
            "slippage_guard": os.getenv("SLIPPAGE_GUARD"),
            "min_sl_distance": os.getenv("MIN_SL_DISTANCE"),
            "min_tp_distance": os.getenv("MIN_TP_DISTANCE"),
            "breakeven_enabled": os.getenv("BREAKEVEN_ENABLED"),
            "breakeven_trigger_points": os.getenv("BREAKEVEN_TRIGGER_POINTS"),
            "trailing_enabled": os.getenv("TRAILING_ENABLED"),
            "trailing_start_points": os.getenv("TRAILING_START_POINTS"),
            "trailing_distance_points": os.getenv("TRAILING_DISTANCE_POINTS"),
            "partial_close_enabled": os.getenv("PARTIAL_CLOSE_ENABLED"),
            "telegram_alerts_enabled": os.getenv("TELEGRAM_ALERTS_ENABLED"),
            "telegram_bot_token": os.getenv("TELEGRAM_BOT_TOKEN"),
            "telegram_alert_chat_id": os.getenv("TELEGRAM_ALERT_CHAT_ID"),
            "ai_enabled": os.getenv("AI_ENABLED"),
            "claude_api_key": os.getenv("CLAUDE_API_KEY"),
            "ai_min_score": os.getenv("AI_MIN_SCORE"),
        }
        for key, default in DEFAULT_SETTINGS.items():
            current = self.database.get_setting(key)
            if current is None:
                self.database.set_setting(key, env_overrides.get(key) or default)

    def get(self, key: str, default: Any = None) -> str:
        value = self.database.get_setting(key)
        if value is None:
            return default
        return value

    def set(self, key: str, value: Any) -> None:
        self.database.set_setting(key, str(value))

    def get_float(self, key: str, default: float = 0.0) -> float:
        try:
            return float(self.get(key, default))
        except (TypeError, ValueError):
            return default

    def get_int(self, key: str, default: int = 0) -> int:
        try:
            return int(float(self.get(key, default)))
        except (TypeError, ValueError):
            return default

    def get_bool(self, key: str, default: bool = False) -> bool:
        value = str(self.get(key, default)).strip().lower()
        return value in {"1", "true", "yes", "on"}

    def all_risk_settings(self) -> dict:
        return {
            "default_lot": self.get_float("default_lot", 0.01),
            "max_lot": self.get_float("max_lot", 0.10),
            "max_open_trades": self.get_int("max_open_trades", 3),
            "daily_loss_limit": self.get_float("daily_loss_limit", 100.0),
            "kill_switch": self.get_bool("kill_switch", False),
            "demo_mode": self.get_bool("demo_mode", True),
            "pending_expiry_minutes": self.get_int("pending_expiry_minutes", 240),
            "execute_one_signal_per_symbol": self.get_bool("execute_one_signal_per_symbol", False),
            "notifications_enabled": self.get_bool("notifications_enabled", True),
            "watchdog_enabled": self.get_bool("watchdog_enabled", True),
            "trial_mode": self.get_bool("trial_mode", True),
            "max_spread": self.get_float("max_spread", 0.0),
            "session_filter_enabled": self.get_bool("session_filter_enabled", False),
            "session_start": self.get("session_start", "00:00"),
            "session_end": self.get("session_end", "23:59"),
            "news_filter_enabled": self.get_bool("news_filter_enabled", False),
            "news_pause_minutes_before": self.get_int("news_pause_minutes_before", 15),
            "news_pause_minutes_after": self.get_int("news_pause_minutes_after", 15),
            "slippage_guard": self.get_float("slippage_guard", 1.0),
            "min_sl_distance": self.get_float("min_sl_distance", 0.0),
            "min_tp_distance": self.get_float("min_tp_distance", 0.0),
            "entry_chase_max": self.get_float("entry_chase_max", 0.0),
            "withdrawal_alert_amount": self.get_float("withdrawal_alert_amount", 0.0),
            "tp_buffer": self.get_float("tp_buffer", 0.0),
            "risk_percent": self.get_float("risk_percent", 0.0),
            "max_daily_risk": self.get_float("max_daily_risk", 0.0),
            "max_symbol_lots": self.get_float("max_symbol_lots", 0.0),
            "drawdown_pause_percent": self.get_float("drawdown_pause_percent", 0.0),
            "price_sanity_percent": self.get_float("price_sanity_percent", 15.0),
            "daily_report_enabled": self.get_bool("daily_report_enabled", True),
            "daily_report_hour": self.get_int("daily_report_hour", 20),
            "downtime_alerts_enabled": self.get_bool("downtime_alerts_enabled", True),
            "breakeven_enabled": self.get_bool("breakeven_enabled", False),
            "breakeven_trigger_points": self.get_float("breakeven_trigger_points", 5.0),
            "breakeven_after_tp1": self.get_bool("breakeven_after_tp1", True),
            "breakeven_mode": self.get("breakeven_mode", "fixed"),
            "breakeven_atr_period": self.get_int("breakeven_atr_period", 14),
            "breakeven_atr_multiplier": self.get_float("breakeven_atr_multiplier", 1.0),
            "breakeven_lock_atr": self.get_float("breakeven_lock_atr", 0.1),
            "trailing_enabled": self.get_bool("trailing_enabled", False),
            "trailing_start_points": self.get_float("trailing_start_points", 8.0),
            "trailing_distance_points": self.get_float("trailing_distance_points", 3.0),
            "partial_close_enabled": self.get_bool("partial_close_enabled", False),
            "telegram_alerts_enabled": self.get_bool("telegram_alerts_enabled", False),
            "telegram_bot_token": self.get("telegram_bot_token", ""),
            "telegram_alert_chat_id": self.get("telegram_alert_chat_id", ""),
            "heartbeat_url": self.get("heartbeat_url", "") or "",
            "auto_update_enabled": self.get_bool("auto_update_enabled", True),
            "alert_order_filled": self.get_bool("alert_order_filled", True),
            "alert_pending_placed": self.get_bool("alert_pending_placed", True),
            "alert_pending_filled": self.get_bool("alert_pending_filled", True),
            "alert_pending_expired": self.get_bool("alert_pending_expired", True),
            "alert_tp_hit": self.get_bool("alert_tp_hit", True),
            "alert_sl_hit": self.get_bool("alert_sl_hit", True),
            "alert_breakeven": self.get_bool("alert_breakeven", True),
            "alert_trailing": self.get_bool("alert_trailing", True),
            "alert_partial_close": self.get_bool("alert_partial_close", True),
            "alert_order_failed": self.get_bool("alert_order_failed", True),
            "alert_parse_failed": self.get_bool("alert_parse_failed", True),
            "alert_risk_skip": self.get_bool("alert_risk_skip", True),
            "alert_mt5_status": self.get_bool("alert_mt5_status", True),
            "alert_telegram_status": self.get_bool("alert_telegram_status", True),
            "alert_daily_loss": self.get_bool("alert_daily_loss", True),
            "alert_drawdown": self.get_bool("alert_drawdown", True),
            "alert_kill_switch": self.get_bool("alert_kill_switch", True),
            "alert_exception": self.get_bool("alert_exception", True),
            "alert_lifecycle": self.get_bool("alert_lifecycle", True),
            "ai_enabled": self.get_bool("ai_enabled", False),
            "claude_api_key": self.get("claude_api_key", ""),
            "ai_min_score": self.get_int("ai_min_score", 6),
            "telegram_proxy_enabled": self.get_bool("telegram_proxy_enabled", False),
            "telegram_proxy_type": self.get("telegram_proxy_type", "socks5"),
            "telegram_proxy_host": self.get("telegram_proxy_host", ""),
            "telegram_proxy_port": self.get_int("telegram_proxy_port", 0),
            "telegram_proxy_secret": self.get("telegram_proxy_secret", ""),
            "telegram_proxy_user": self.get("telegram_proxy_user", ""),
            "telegram_proxy_password": self.get("telegram_proxy_password", ""),
        }

    @staticmethod
    def telegram_api_id() -> int | None:
        value = os.getenv("TELEGRAM_API_ID")
        try:
            return int(value) if value else None
        except ValueError:
            return None

    @staticmethod
    def telegram_api_hash() -> str | None:
        return os.getenv("TELEGRAM_API_HASH") or None

    @staticmethod
    def telegram_session_name() -> str:
        return os.getenv("TELEGRAM_SESSION_NAME") or "telegram_mt5_copier"

    @staticmethod
    def mt5_path() -> str | None:
        return os.getenv("MT5_PATH") or None
