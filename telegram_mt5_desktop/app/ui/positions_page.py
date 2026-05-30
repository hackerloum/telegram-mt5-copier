from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QHeaderView, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget


class PositionsPage(QWidget):
    HEADERS = ["Symbol", "Direction", "Lot", "Entry", "SL", "TP", "Profit", "Ticket"]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.refresh_button = QPushButton("Refresh")
        self.close_selected_button = QPushButton("Close Selected")
        self.close_all_button = QPushButton("Close All")
        self.breakeven_button = QPushButton("SL to Breakeven")
        self.close_selected_button.setProperty("role", "danger")
        self.close_all_button.setProperty("role", "danger")
        self.table = QTableWidget(0, len(self.HEADERS))
        self.table.setHorizontalHeaderLabels(self.HEADERS)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setAlternatingRowColors(True)
        self.table.setSortingEnabled(True)
        self._build()

    def _build(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)
        row = QHBoxLayout()
        row.addWidget(self.refresh_button)
        row.addWidget(self.close_selected_button)
        row.addWidget(self.close_all_button)
        row.addWidget(self.breakeven_button)
        row.addStretch(1)
        layout.addLayout(row)
        layout.addWidget(self.table)

    def selected_ticket(self) -> int | None:
        row = self.table.currentRow()
        if row < 0:
            return None
        item = self.table.item(row, 7)
        return int(item.text()) if item and item.text().isdigit() else None

    def set_positions(self, positions):
        self.table.setRowCount(0)
        for position in positions:
            index = self.table.rowCount()
            self.table.insertRow(index)
            direction = "BUY" if int(position.get("type", 0)) == 0 else "SELL"
            values = [
                position.get("symbol", ""),
                direction,
                f"{float(position.get('volume', 0.0)):.2f}",
                f"{float(position.get('price_open', 0.0)):.5f}",
                f"{float(position.get('sl', 0.0)):.5f}",
                f"{float(position.get('tp', 0.0)):.5f}",
                f"{float(position.get('profit', 0.0)):.2f}",
                str(position.get("ticket", "")),
            ]
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                self.table.setItem(index, col, item)
