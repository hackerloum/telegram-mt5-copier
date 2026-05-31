from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)


class DashboardPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)

        # Status badges
        self.mt5_status = QLabel("Disconnected")
        self.telegram_status = QLabel("Disconnected")
        self.copier_status = QLabel("Stopped")

        # Account metrics
        self.account_login = QLabel("—")
        self.balance = QLabel("—")
        self.equity = QLabel("—")

        # Exposure metrics
        self.open_trades = QLabel("0")
        self.todays_trades = QLabel("0")

        # P/L metrics
        self.today_pnl = QLabel("0.00")
        self.week_pnl = QLabel("0.00")
        self.month_pnl = QLabel("0.00")
        self.month_win_rate = QLabel("0.0%")

        # Buttons
        self.test_mt5_button = QPushButton("Test MT5")
        self.test_telegram_button = QPushButton("Test Telegram")
        self.start_button = QPushButton("▶  Start Copier")
        self.stop_button = QPushButton("■  Stop Copier")
        self.refresh_button = QPushButton("↻  Refresh")

        self.start_button.setProperty("role", "primary")
        self.stop_button.setProperty("role", "danger")
        self.stop_button.setEnabled(False)

        for label in (
            self.account_login,
            self.balance,
            self.equity,
            self.open_trades,
            self.todays_trades,
            self.today_pnl,
            self.week_pnl,
            self.month_pnl,
            self.month_win_rate,
        ):
            label.setObjectName("metricValue")

        self._set_badge(self.mt5_status, "Disconnected", "bad")
        self._set_badge(self.telegram_status, "Disconnected", "bad")
        self._set_badge(self.copier_status, "Stopped", "idle")

        self._build()

    # ── Layout ──────────────────────────────────────────────────────────

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(16)

        root.addWidget(self._toolbar())
        root.addWidget(self._status_strip())
        root.addLayout(self._kpi_row())
        root.addLayout(self._detail_row())
        root.addStretch(1)

    def _toolbar(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("commandBar")
        bar.setFixedHeight(52)
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(12, 8, 12, 8)
        lay.setSpacing(8)

        lay.addWidget(self.test_mt5_button)
        lay.addWidget(self.test_telegram_button)
        lay.addStretch(1)
        lay.addWidget(self.refresh_button)
        lay.addWidget(self._vsep())
        lay.addWidget(self.stop_button)
        lay.addWidget(self.start_button)
        return bar

    def _status_strip(self) -> QFrame:
        strip = QFrame()
        strip.setObjectName("commandBar")
        lay = QHBoxLayout(strip)
        lay.setContentsMargins(16, 10, 16, 10)
        lay.setSpacing(24)

        for caption, badge in (
            ("MT5", self.mt5_status),
            ("TELEGRAM", self.telegram_status),
            ("COPIER", self.copier_status),
        ):
            lbl = QLabel(caption)
            lbl.setObjectName("sectionHeading")
            lay.addWidget(lbl)
            lay.addWidget(badge)
            if caption != "COPIER":
                lay.addWidget(self._vsep())

        lay.addStretch(1)
        return strip

    def _kpi_row(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(12)

        row.addWidget(self._kpi_card("BALANCE", self.balance))
        row.addWidget(self._kpi_card("EQUITY", self.equity))
        row.addWidget(self._kpi_card("TODAY P/L", self.today_pnl))
        row.addWidget(self._kpi_card("7-DAY P/L", self.week_pnl))
        row.addWidget(self._kpi_card("30-DAY P/L", self.month_pnl))
        row.addWidget(self._kpi_card("WIN RATE (30D)", self.month_win_rate))
        return row

    def _detail_row(self) -> QGridLayout:
        grid = QGridLayout()
        grid.setSpacing(12)
        grid.addWidget(self._account_panel(), 0, 0)
        grid.addWidget(self._exposure_panel(), 0, 1)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        return grid

    # ── Panel builders ───────────────────────────────────────────────────

    def _kpi_card(self, heading: str, value_label: QLabel) -> QGroupBox:
        card = QGroupBox()
        card.setObjectName("kpiCard")
        card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 10, 14, 14)
        lay.setSpacing(4)

        h = QLabel(heading)
        h.setObjectName("metricLabel")
        h.setAlignment(Qt.AlignLeft)

        value_label.setAlignment(Qt.AlignLeft)
        value_label.setObjectName("metricValue")

        lay.addWidget(h)
        lay.addWidget(value_label)
        return card

    def _account_panel(self) -> QGroupBox:
        box = QGroupBox()
        box.setObjectName("dashboardPanel")
        lay = QVBoxLayout(box)
        lay.setContentsMargins(16, 12, 16, 14)
        lay.setSpacing(0)

        lay.addWidget(self._panel_heading("ACCOUNT"))
        lay.addSpacing(10)
        lay.addLayout(self._detail_row_item("Login", self.account_login))
        lay.addWidget(self._hdivider())
        lay.addLayout(self._detail_row_item("Balance", self.balance))
        lay.addWidget(self._hdivider())
        lay.addLayout(self._detail_row_item("Equity", self.equity))
        lay.addStretch(1)
        return box

    def _exposure_panel(self) -> QGroupBox:
        box = QGroupBox()
        box.setObjectName("dashboardPanel")
        lay = QVBoxLayout(box)
        lay.setContentsMargins(16, 12, 16, 14)
        lay.setSpacing(0)

        lay.addWidget(self._panel_heading("EXPOSURE"))
        lay.addSpacing(10)
        lay.addLayout(self._detail_row_item("Open trades", self.open_trades))
        lay.addWidget(self._hdivider())
        lay.addLayout(self._detail_row_item("Executed today", self.todays_trades))
        lay.addStretch(1)
        return box

    # ── Small helpers ────────────────────────────────────────────────────

    @staticmethod
    def _panel_heading(text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setObjectName("sectionHeading")
        return lbl

    @staticmethod
    def _detail_row_item(caption: str, value_widget: QWidget) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setContentsMargins(0, 8, 0, 8)
        cap = QLabel(caption)
        cap.setStyleSheet("color: #8B949E; font-size: 9.5pt;")
        value_widget.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        row.addWidget(cap)
        row.addStretch(1)
        row.addWidget(value_widget)
        return row

    @staticmethod
    def _hdivider() -> QFrame:
        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setFixedHeight(1)
        line.setStyleSheet("background: #21262D; border: none;")
        return line

    @staticmethod
    def _vsep() -> QFrame:
        sep = QFrame()
        sep.setFrameShape(QFrame.VLine)
        sep.setFixedWidth(1)
        sep.setFixedHeight(24)
        sep.setStyleSheet("background: #21262D; border: none;")
        return sep

    # ── Public update API (logic untouched) ──────────────────────────────

    def set_mt5_status(self, connected: bool, detail: str = ""):
        text = "Connected" if connected else "Disconnected"
        if detail:
            text += f"  {detail}"
        self._set_badge(self.mt5_status, text, "good" if connected else "bad")

    def set_telegram_status(self, connected: bool, detail: str = ""):
        text = "Connected" if connected else "Disconnected"
        if detail:
            text += f"  {detail}"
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
            self.account_login.setText("—")
            self.balance.setText("—")
            self.equity.setText("—")
        else:
            self.account_login.setText(str(account.get("login", "—")))
            self.balance.setText(f"{float(account.get('balance', 0.0)):,.2f}")
            self.equity.setText(f"{float(account.get('equity', 0.0)):,.2f}")
        self.open_trades.setText(str(open_count))
        self.todays_trades.setText(str(todays_count))

    def update_stats(self, today: dict, week: dict, month: dict):
        self._set_pnl(self.today_pnl, today["pnl"])
        self._set_pnl(self.week_pnl, week["pnl"])
        self._set_pnl(self.month_pnl, month["pnl"])
        wr = month["win_rate"]
        self.month_win_rate.setText(f"{wr:.1f}%")
        self._apply_pnl_state(self.month_win_rate, wr - 50)

    # ── Internals ────────────────────────────────────────────────────────

    @staticmethod
    def _set_pnl(label: QLabel, value: float):
        label.setText(f"{value:+,.2f}")
        DashboardPage._apply_pnl_state(label, value)

    @staticmethod
    def _apply_pnl_state(label: QLabel, value: float):
        state = "positive" if value > 0 else ("negative" if value < 0 else "neutral")
        label.setProperty("pnlState", state)
        label.style().unpolish(label)
        label.style().polish(label)

    @staticmethod
    def _set_badge(label: QLabel, text: str, state: str):
        label.setText(text)
        label.setProperty("badgeState", state)
        label.style().unpolish(label)
        label.style().polish(label)
