from datetime import date, timedelta

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QFormLayout, QGroupBox, QHeaderView, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget


class TrialSummaryPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.refresh_button = QPushButton("Refresh / Sync MT5 History")
        self.refresh_button.setProperty("role", "primary")
        self.today_box = QGroupBox("Today")
        self.week_box = QGroupBox("Last 7 Days")
        self.month_box = QGroupBox("Last 30 Days")
        self.today_form = QFormLayout(self.today_box)
        self.week_form = QFormLayout(self.week_box)
        self.month_form = QFormLayout(self.month_box)
        self.labels = {}
        self.channel_table = QTableWidget(0, 6)
        self.channel_table.setHorizontalHeaderLabels(["Channel", "Signals", "Executed", "Waiting", "Failed", "P/L"])
        self.channel_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.channel_table.setAlternatingRowColors(True)
        self.channel_table.setSortingEnabled(True)
        self._build()

    def _build(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)
        layout.addWidget(self.refresh_button)
        for name, form in [("today", self.today_form), ("week", self.week_form), ("month", self.month_form)]:
            self.labels[name] = {}
            for key in ["P/L", "Trades", "Win rate", "Executed signals", "Waiting", "Failed"]:
                value = QLabel("-")
                self.labels[name][key] = value
                form.addRow(key, value)
        layout.addWidget(self.today_box)
        layout.addWidget(self.week_box)
        layout.addWidget(self.month_box)
        layout.addWidget(self.channel_table)

    def set_summary(self, database):
        ranges = {
            "today": date.today(),
            "week": date.today() - timedelta(days=6),
            "month": date.today() - timedelta(days=29),
        }
        for name, start in ranges.items():
            stats = database.stats_since(start)
            self.labels[name]["P/L"].setText(f"{stats['pnl']:.2f}")
            self.labels[name]["Trades"].setText(str(stats["trade_count"]))
            self.labels[name]["Win rate"].setText(f"{stats['win_rate']:.1f}%")
            self.labels[name]["Executed signals"].setText(str(stats["executed"]))
            self.labels[name]["Waiting"].setText(str(stats["waiting"]))
            self.labels[name]["Failed"].setText(str(stats["failed"]))

        rows = database.channel_performance(ranges["month"])
        self.channel_table.setRowCount(0)
        for row in rows:
            index = self.channel_table.rowCount()
            self.channel_table.insertRow(index)
            values = [
                row["channel"] or "",
                str(row["signals"] or 0),
                str(row["executed"] or 0),
                str(row["waiting"] or 0),
                str(row["failed"] or 0),
                f"{float(row['pnl'] or 0.0):.2f}",
            ]
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                self.channel_table.setItem(index, col, item)
