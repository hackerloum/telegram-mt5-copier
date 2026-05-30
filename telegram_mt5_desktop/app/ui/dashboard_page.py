from PySide6.QtWidgets import (
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class DashboardPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.mt5_status = QLabel("Disconnected")
        self.telegram_status = QLabel("Disconnected")
        self.account_login = QLabel("-")
        self.balance = QLabel("-")
        self.equity = QLabel("-")
        self.open_trades = QLabel("0")
        self.todays_trades = QLabel("0")
        self.copier_status = QLabel("Stopped")
        self.today_pnl = QLabel("0.00")
        self.week_pnl = QLabel("0.00")
        self.month_pnl = QLabel("0.00")
        self.month_win_rate = QLabel("0.0%")

        self.test_mt5_button = QPushButton("Test MT5")
        self.test_telegram_button = QPushButton("Test Telegram")
        self.start_button = QPushButton("Start Copier")
        self.stop_button = QPushButton("Stop Copier")
        self.refresh_button = QPushButton("Refresh")

        self.start_button.setProperty("role", "primary")
        self.stop_button.setProperty("role", "danger")
        self.stop_button.setEnabled(False)
        for label in [
            self.account_login,
            self.balance,
            self.equity,
            self.open_trades,
            self.todays_trades,
            self.today_pnl,
            self.week_pnl,
            self.month_pnl,
            self.month_win_rate,
        ]:
            label.setObjectName("metricValue")
        self._set_badge(self.mt5_status, "Disconnected", "bad")
        self._set_badge(self.telegram_status, "Disconnected", "bad")
        self._set_badge(self.copier_status, "Stopped", "idle")
        self._build()

    def _build(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(14)

        status_box = QGroupBox("Connections")
        status_form = QFormLayout(status_box)
        status_form.addRow("MT5", self.mt5_status)
        status_form.addRow("Telegram", self.telegram_status)
        status_form.addRow("Copier", self.copier_status)

        account_box = QGroupBox("Account")
        account_form = QFormLayout(account_box)
        account_form.addRow("Login", self.account_login)
        account_form.addRow("Balance", self.balance)
        account_form.addRow("Equity", self.equity)
        account_form.addRow("Open trades", self.open_trades)
        account_form.addRow("Today's executed trades", self.todays_trades)

        stats_box = QGroupBox("Trial Stats")
        stats_form = QFormLayout(stats_box)
        stats_form.addRow("Today P/L", self.today_pnl)
        stats_form.addRow("7-day P/L", self.week_pnl)
        stats_form.addRow("30-day P/L", self.month_pnl)
        stats_form.addRow("30-day win rate", self.month_win_rate)

        buttons = QHBoxLayout()
        buttons.addWidget(self.test_mt5_button)
        buttons.addWidget(self.test_telegram_button)
        buttons.addWidget(self.start_button)
        buttons.addWidget(self.stop_button)
        buttons.addWidget(self.refresh_button)
        buttons.addStretch(1)

        layout.addWidget(status_box)
        layout.addWidget(account_box)
        layout.addWidget(stats_box)
        layout.addLayout(buttons)
        layout.addStretch(1)

    def set_mt5_status(self, connected: bool, detail: str = ""):
        text = "Connected" if connected else "Disconnected"
        if detail:
            text += f" - {detail}"
        self._set_badge(self.mt5_status, text, "good" if connected else "bad")

    def set_telegram_status(self, connected: bool, detail: str = ""):
        text = "Connected" if connected else "Disconnected"
        if detail:
            text += f" - {detail}"
        self._set_badge(self.telegram_status, text, "good" if connected else "bad")

    def set_copier_running(self, running: bool):
        self._set_badge(
            self.copier_status,
            "Running" if running else "Stopped",
            "good" if running else "idle",
        )
        self.start_button.setEnabled(not running)
        self.stop_button.setEnabled(running)

    def update_account(self, account: dict | None, open_count: int, todays_count: int):
        if not account:
            self.account_login.setText("-")
            self.balance.setText("-")
            self.equity.setText("-")
        else:
            self.account_login.setText(str(account.get("login", "-")))
            self.balance.setText(f"{float(account.get('balance', 0.0)):.2f}")
            self.equity.setText(f"{float(account.get('equity', 0.0)):.2f}")
        self.open_trades.setText(str(open_count))
        self.todays_trades.setText(str(todays_count))

    def update_stats(self, today: dict, week: dict, month: dict):
        self.today_pnl.setText(f"{today['pnl']:.2f}")
        self.week_pnl.setText(f"{week['pnl']:.2f}")
        self.month_pnl.setText(f"{month['pnl']:.2f}")
        self.month_win_rate.setText(f"{month['win_rate']:.1f}%")

    @staticmethod
    def _set_badge(label: QLabel, text: str, state: str):
        label.setText(text)
        label.setProperty("badgeState", state)
        label.style().unpolish(label)
        label.style().polish(label)
