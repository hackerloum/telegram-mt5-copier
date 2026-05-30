from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QHeaderView, QLineEdit, QPushButton, QSpinBox, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget


class ReplayPage(QWidget):
    HEADERS = ["Channel", "Message ID", "Decision", "Parsed", "Live price / Reason"]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.channel_input = QLineEdit()
        self.channel_input.setPlaceholderText("@channel")
        self.limit_input = QSpinBox()
        self.limit_input.setRange(1, 200)
        self.limit_input.setValue(25)
        self.run_button = QPushButton("Replay Recent")
        self.run_button.setProperty("role", "primary")
        self.table = QTableWidget(0, len(self.HEADERS))
        self.table.setHorizontalHeaderLabels(self.HEADERS)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self._build()

    def _build(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        row = QHBoxLayout()
        row.addWidget(self.channel_input)
        row.addWidget(self.limit_input)
        row.addWidget(self.run_button)
        row.addStretch(1)
        layout.addLayout(row)
        layout.addWidget(self.table)

    def set_results(self, rows):
        self.table.setRowCount(0)
        for row in rows:
            index = self.table.rowCount()
            self.table.insertRow(index)
            for col, value in enumerate(row):
                item = QTableWidgetItem(str(value))
                item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                self.table.setItem(index, col, item)

