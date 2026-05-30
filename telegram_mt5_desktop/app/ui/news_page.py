from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QHeaderView, QLineEdit, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget


class NewsPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.title_input = QLineEdit()
        self.title_input.setPlaceholderText("News title, e.g. NFP")
        self.start_input = QLineEdit()
        self.start_input.setPlaceholderText("Start ISO time, e.g. 2026-06-05 15:30")
        self.end_input = QLineEdit()
        self.end_input.setPlaceholderText("End ISO time, e.g. 2026-06-05 15:45")
        self.add_button = QPushButton("Add Window")
        self.delete_button = QPushButton("Delete Selected")
        self.add_button.setProperty("role", "primary")
        self.delete_button.setProperty("role", "danger")
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Title", "Start", "End", "Enabled", "ID"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.setColumnHidden(4, True)
        self._build()

    def _build(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        row = QHBoxLayout()
        row.addWidget(self.title_input)
        row.addWidget(self.start_input)
        row.addWidget(self.end_input)
        row.addWidget(self.add_button)
        row.addWidget(self.delete_button)
        layout.addLayout(row)
        layout.addWidget(self.table)

    def selected_news_id(self) -> int | None:
        row = self.table.currentRow()
        if row < 0:
            return None
        return int(self.table.item(row, 4).text())

    def set_windows(self, rows):
        self.table.setRowCount(0)
        for row in rows:
            index = self.table.rowCount()
            self.table.insertRow(index)
            values = [row["title"], row["starts_at"], row["ends_at"], "Yes" if row["enabled"] else "No", str(row["id"])]
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                self.table.setItem(index, col, item)

