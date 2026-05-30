from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QLabel, QHeaderView, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget


class LogsPage(QWidget):
    HEADERS = [
        "Time",
        "Decision",
        "Channel",
        "Raw Telegram message",
        "Parsed signal",
        "Live price",
        "Details",
        "MT5 retcodes",
        "Order tickets",
    ]

    STATUS_STYLES = {
        "success": ("Executed", QColor("#12351f"), QColor("#b8f7c5")),
        "partial_success": ("Partial", QColor("#3b3214"), QColor("#ffe49a")),
        "pending_entry": ("Waiting for entry", QColor("#332b10"), QColor("#ffe08a")),
        "pending": ("Checking", QColor("#17293d"), QColor("#b9dcff")),
        "failed": ("Not executed", QColor("#3a1717"), QColor("#ffb7b7")),
        "info": ("Info", QColor("#242424"), QColor("#dddddd")),
    }

    def __init__(self, parent=None):
        super().__init__(parent)
        self.refresh_button = QPushButton("Refresh")
        self.summary_label = QLabel("Executed: 0 | Waiting: 0 | Not executed: 0 | Partial: 0")
        self.summary_label.setObjectName("summaryLabel")
        self.table = QTableWidget(0, len(self.HEADERS))
        self.table.setHorizontalHeaderLabels(self.HEADERS)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.table.setWordWrap(True)
        self.table.setAlternatingRowColors(True)
        self.table.setSortingEnabled(True)
        self._build()

    def _build(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)
        layout.addWidget(self.refresh_button)
        layout.addWidget(self.summary_label)
        layout.addWidget(self.table)

    def set_logs(self, rows):
        self.table.setRowCount(0)
        counts = {"success": 0, "pending_entry": 0, "failed": 0, "partial_success": 0}
        for row in rows:
            if row["status"] in counts:
                counts[row["status"]] += 1
            index = self.table.rowCount()
            self.table.insertRow(index)
            decision, bg, fg = self._decision(row)
            details = self._details(row)
            values = [
                row["created_at"],
                decision,
                row["telegram_channel"] or "",
                self._compact_text(row["raw_text"] or ""),
                row["parsed_signal"] or "",
                "" if row["live_price"] is None else f"{float(row['live_price']):.5f}",
                details,
                "" if row["mt5_retcode"] is None else str(row["mt5_retcode"]),
                "" if row["order_ticket"] is None else str(row["order_ticket"]),
            ]
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                item.setBackground(bg)
                item.setForeground(fg)
                item.setToolTip(self._tooltip(row, decision, details))
                self.table.setItem(index, col, item)
        self.table.resizeRowsToContents()
        self.summary_label.setText(
            "Executed: {success} | Waiting: {pending_entry} | Not executed: {failed} | Partial: {partial_success}".format(
                **counts
            )
        )

    def _decision(self, row):
        status = row["status"] or ""
        return self.STATUS_STYLES.get(
            status,
            (status.replace("_", " ").title() or "Unknown", QColor("#242424"), QColor("#eeeeee")),
        )

    @staticmethod
    def _details(row) -> str:
        status = row["status"] or ""
        validation = row["validation_result"] or ""
        error = row["error_reason"] or ""
        if status == "success":
            return validation or "All TP orders executed"
        if status == "partial_success":
            return error or validation or "Some TP orders executed"
        if status == "pending_entry":
            return validation or "Waiting for live price to enter message entry range"
        if status == "failed":
            return error or validation or "Rejected"
        return validation or error

    @staticmethod
    def _compact_text(text: str) -> str:
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        return " | ".join(lines)

    @staticmethod
    def _tooltip(row, decision: str, details: str) -> str:
        return (
            f"Decision: {decision}\n"
            f"Channel: {row['telegram_channel'] or ''}\n"
            f"Message ID: {row['telegram_message_id'] or ''}\n\n"
            f"Raw message:\n{row['raw_text'] or ''}\n\n"
            f"Parsed:\n{row['parsed_signal'] or ''}\n\n"
            f"Details:\n{details}"
        )
