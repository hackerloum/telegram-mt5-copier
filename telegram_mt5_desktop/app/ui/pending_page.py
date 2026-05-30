from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QHeaderView, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget


class PendingPage(QWidget):
    HEADERS = ["Time", "Channel", "Message ID", "Parsed signal", "Live price", "Reason", "ID"]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.refresh_button = QPushButton("Refresh")
        self.cancel_button = QPushButton("Cancel Selected")
        self.cancel_button.setProperty("role", "danger")
        self.table = QTableWidget(0, len(self.HEADERS))
        self.table.setHorizontalHeaderLabels(self.HEADERS)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.table.setColumnHidden(6, True)
        self.table.setAlternatingRowColors(True)
        self.table.setSortingEnabled(True)
        self._build()

    def _build(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)
        row = QHBoxLayout()
        row.addWidget(self.refresh_button)
        row.addWidget(self.cancel_button)
        row.addStretch(1)
        layout.addLayout(row)
        layout.addWidget(self.table)

    def selected_signal_id(self) -> int | None:
        row = self.table.currentRow()
        if row < 0:
            return None
        item = self.table.item(row, 6)
        return int(item.text()) if item else None

    def set_pending(self, rows):
        self.table.setRowCount(0)
        for row in rows:
            index = self.table.rowCount()
            self.table.insertRow(index)
            values = [
                row["created_at"],
                row["telegram_channel"] or "",
                "" if row["telegram_message_id"] is None else str(row["telegram_message_id"]),
                row["parsed_signal"] or "",
                "" if row["live_price"] is None else f"{float(row['live_price']):.5f}",
                row["validation_result"] or "",
                str(row["id"]),
            ]
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                self.table.setItem(index, col, item)
        self.table.resizeRowsToContents()
