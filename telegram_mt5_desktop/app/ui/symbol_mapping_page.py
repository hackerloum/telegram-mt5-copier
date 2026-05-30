from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QHeaderView, QLineEdit, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget


class SymbolMappingPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.telegram_symbol = QLineEdit()
        self.telegram_symbol.setPlaceholderText("Telegram symbol, e.g. XAUUSD")
        self.mt5_symbol = QLineEdit()
        self.mt5_symbol.setPlaceholderText("MT5 symbol, e.g. XAUUSDm")
        self.save_button = QPushButton("Save Mapping")
        self.delete_button = QPushButton("Delete Selected")
        self.save_button.setProperty("role", "primary")
        self.delete_button.setProperty("role", "danger")
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["Telegram", "MT5"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self._build()

    def _build(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        row = QHBoxLayout()
        row.addWidget(self.telegram_symbol)
        row.addWidget(self.mt5_symbol)
        row.addWidget(self.save_button)
        row.addWidget(self.delete_button)
        layout.addLayout(row)
        layout.addWidget(self.table)

    def selected_symbol(self) -> str | None:
        row = self.table.currentRow()
        if row < 0:
            return None
        return self.table.item(row, 0).text()

    def set_mappings(self, rows):
        self.table.setRowCount(0)
        for row in rows:
            index = self.table.rowCount()
            self.table.insertRow(index)
            for col, value in enumerate([row["telegram_symbol"], row["mt5_symbol"]]):
                item = QTableWidgetItem(value)
                item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                self.table.setItem(index, col, item)

