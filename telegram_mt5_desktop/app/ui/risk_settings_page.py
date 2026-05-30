from PySide6.QtWidgets import (
    QCheckBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)


class RiskSettingsPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.default_lot = QDoubleSpinBox()
        self.default_lot.setRange(0.01, 100.0)
        self.default_lot.setDecimals(2)
        self.default_lot.setSingleStep(0.01)

        self.max_lot = QDoubleSpinBox()
        self.max_lot.setRange(0.01, 100.0)
        self.max_lot.setDecimals(2)
        self.max_lot.setSingleStep(0.01)

        self.max_open_trades = QSpinBox()
        self.max_open_trades.setRange(0, 1000)

        self.daily_loss_limit = QDoubleSpinBox()
        self.daily_loss_limit.setRange(0.0, 1_000_000.0)
        self.daily_loss_limit.setDecimals(2)
        self.daily_loss_limit.setSingleStep(10.0)

        self.pending_expiry_minutes = QSpinBox()
        self.pending_expiry_minutes.setRange(1, 1440)

        self.kill_switch = QCheckBox("Emergency kill switch")
        self.demo_mode = QCheckBox("Demo mode only")
        self.execute_one_signal_per_symbol = QCheckBox("One signal per symbol")
        self.notifications_enabled = QCheckBox("Desktop/status notifications")
        self.watchdog_enabled = QCheckBox("Connection watchdog")
        self.trial_mode = QCheckBox("Trial statistics mode")
        self.max_spread = QDoubleSpinBox()
        self.max_spread.setRange(0.0, 1000.0)
        self.max_spread.setDecimals(2)
        self.session_filter_enabled = QCheckBox("Trading session filter")
        self.session_start = QLineEdit()
        self.session_start.setPlaceholderText("00:00")
        self.session_end = QLineEdit()
        self.session_end.setPlaceholderText("23:59")
        self.news_filter_enabled = QCheckBox("News filter")
        self.news_before = QSpinBox()
        self.news_before.setRange(0, 240)
        self.news_after = QSpinBox()
        self.news_after.setRange(0, 240)
        self.slippage_guard = QDoubleSpinBox()
        self.slippage_guard.setRange(0.0, 1000.0)
        self.slippage_guard.setDecimals(2)
        self.min_sl_distance = QDoubleSpinBox()
        self.min_sl_distance.setRange(0.0, 1000.0)
        self.min_sl_distance.setDecimals(2)
        self.min_tp_distance = QDoubleSpinBox()
        self.min_tp_distance.setRange(0.0, 1000.0)
        self.min_tp_distance.setDecimals(2)
        self.breakeven_enabled = QCheckBox("Auto breakeven")
        self.breakeven_trigger_points = QDoubleSpinBox()
        self.breakeven_trigger_points.setRange(0.0, 1000.0)
        self.breakeven_trigger_points.setDecimals(2)
        self.trailing_enabled = QCheckBox("Trailing stop")
        self.trailing_start_points = QDoubleSpinBox()
        self.trailing_start_points.setRange(0.0, 1000.0)
        self.trailing_start_points.setDecimals(2)
        self.trailing_distance_points = QDoubleSpinBox()
        self.trailing_distance_points.setRange(0.0, 1000.0)
        self.trailing_distance_points.setDecimals(2)
        self.partial_close_enabled = QCheckBox("Partial-close mode")
        self.telegram_alerts_enabled = QCheckBox("Telegram alert bot")
        self.telegram_bot_token = QLineEdit()
        self.telegram_alert_chat_id = QLineEdit()
        self.save_button = QPushButton("Save Settings")
        self.save_button.setProperty("role", "primary")
        self._build()

    def _build(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(14)

        box = QGroupBox("Risk Settings")
        form = QFormLayout(box)
        form.addRow("Default lot", self.default_lot)
        form.addRow("Max lot", self.max_lot)
        form.addRow("Max open trades", self.max_open_trades)
        form.addRow("Daily loss limit", self.daily_loss_limit)
        form.addRow("Default pending expiry minutes", self.pending_expiry_minutes)
        form.addRow("", self.kill_switch)
        form.addRow("", self.demo_mode)
        form.addRow("", self.execute_one_signal_per_symbol)
        form.addRow("", self.notifications_enabled)
        form.addRow("", self.watchdog_enabled)
        form.addRow("", self.trial_mode)
        form.addRow("Max spread", self.max_spread)
        form.addRow("", self.session_filter_enabled)
        form.addRow("Session start", self.session_start)
        form.addRow("Session end", self.session_end)
        form.addRow("", self.news_filter_enabled)
        form.addRow("News pause before min", self.news_before)
        form.addRow("News pause after min", self.news_after)
        form.addRow("Slippage guard", self.slippage_guard)
        form.addRow("Min SL distance", self.min_sl_distance)
        form.addRow("Min TP distance", self.min_tp_distance)
        form.addRow("", self.breakeven_enabled)
        form.addRow("BE trigger points", self.breakeven_trigger_points)
        form.addRow("", self.trailing_enabled)
        form.addRow("Trailing start points", self.trailing_start_points)
        form.addRow("Trailing distance points", self.trailing_distance_points)
        form.addRow("", self.partial_close_enabled)
        form.addRow("", self.telegram_alerts_enabled)
        form.addRow("Bot token", self.telegram_bot_token)
        form.addRow("Alert chat ID", self.telegram_alert_chat_id)

        layout.addWidget(box)
        layout.addWidget(self.save_button)
        layout.addStretch(1)

    def set_values(self, values: dict):
        self.default_lot.setValue(float(values["default_lot"]))
        self.max_lot.setValue(float(values["max_lot"]))
        self.max_open_trades.setValue(int(values["max_open_trades"]))
        self.daily_loss_limit.setValue(float(values["daily_loss_limit"]))
        self.pending_expiry_minutes.setValue(int(values["pending_expiry_minutes"]))
        self.kill_switch.setChecked(bool(values["kill_switch"]))
        self.demo_mode.setChecked(bool(values["demo_mode"]))
        self.execute_one_signal_per_symbol.setChecked(bool(values["execute_one_signal_per_symbol"]))
        self.notifications_enabled.setChecked(bool(values["notifications_enabled"]))
        self.watchdog_enabled.setChecked(bool(values["watchdog_enabled"]))
        self.trial_mode.setChecked(bool(values["trial_mode"]))
        self.max_spread.setValue(float(values["max_spread"]))
        self.session_filter_enabled.setChecked(bool(values["session_filter_enabled"]))
        self.session_start.setText(str(values["session_start"]))
        self.session_end.setText(str(values["session_end"]))
        self.news_filter_enabled.setChecked(bool(values["news_filter_enabled"]))
        self.news_before.setValue(int(values["news_pause_minutes_before"]))
        self.news_after.setValue(int(values["news_pause_minutes_after"]))
        self.slippage_guard.setValue(float(values["slippage_guard"]))
        self.min_sl_distance.setValue(float(values["min_sl_distance"]))
        self.min_tp_distance.setValue(float(values["min_tp_distance"]))
        self.breakeven_enabled.setChecked(bool(values["breakeven_enabled"]))
        self.breakeven_trigger_points.setValue(float(values["breakeven_trigger_points"]))
        self.trailing_enabled.setChecked(bool(values["trailing_enabled"]))
        self.trailing_start_points.setValue(float(values["trailing_start_points"]))
        self.trailing_distance_points.setValue(float(values["trailing_distance_points"]))
        self.partial_close_enabled.setChecked(bool(values["partial_close_enabled"]))
        self.telegram_alerts_enabled.setChecked(bool(values["telegram_alerts_enabled"]))
        self.telegram_bot_token.setText(str(values["telegram_bot_token"]))
        self.telegram_alert_chat_id.setText(str(values["telegram_alert_chat_id"]))

    def values(self) -> dict:
        return {
            "default_lot": self.default_lot.value(),
            "max_lot": self.max_lot.value(),
            "max_open_trades": self.max_open_trades.value(),
            "daily_loss_limit": self.daily_loss_limit.value(),
            "pending_expiry_minutes": self.pending_expiry_minutes.value(),
            "kill_switch": str(self.kill_switch.isChecked()).lower(),
            "demo_mode": str(self.demo_mode.isChecked()).lower(),
            "execute_one_signal_per_symbol": str(self.execute_one_signal_per_symbol.isChecked()).lower(),
            "notifications_enabled": str(self.notifications_enabled.isChecked()).lower(),
            "watchdog_enabled": str(self.watchdog_enabled.isChecked()).lower(),
            "trial_mode": str(self.trial_mode.isChecked()).lower(),
            "max_spread": self.max_spread.value(),
            "session_filter_enabled": str(self.session_filter_enabled.isChecked()).lower(),
            "session_start": self.session_start.text().strip() or "00:00",
            "session_end": self.session_end.text().strip() or "23:59",
            "news_filter_enabled": str(self.news_filter_enabled.isChecked()).lower(),
            "news_pause_minutes_before": self.news_before.value(),
            "news_pause_minutes_after": self.news_after.value(),
            "slippage_guard": self.slippage_guard.value(),
            "min_sl_distance": self.min_sl_distance.value(),
            "min_tp_distance": self.min_tp_distance.value(),
            "breakeven_enabled": str(self.breakeven_enabled.isChecked()).lower(),
            "breakeven_trigger_points": self.breakeven_trigger_points.value(),
            "trailing_enabled": str(self.trailing_enabled.isChecked()).lower(),
            "trailing_start_points": self.trailing_start_points.value(),
            "trailing_distance_points": self.trailing_distance_points.value(),
            "partial_close_enabled": str(self.partial_close_enabled.isChecked()).lower(),
            "telegram_alerts_enabled": str(self.telegram_alerts_enabled.isChecked()).lower(),
            "telegram_bot_token": self.telegram_bot_token.text().strip(),
            "telegram_alert_chat_id": self.telegram_alert_chat_id.text().strip(),
        }
