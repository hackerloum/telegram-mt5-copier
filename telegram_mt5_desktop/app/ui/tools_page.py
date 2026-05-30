from PySide6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget


class ToolsPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.export_button = QPushButton("Export CSV Reports")
        self.startup_button = QPushButton("Create VPS Startup Script")
        self.export_button.setProperty("role", "primary")
        self.startup_button.setProperty("role", "primary")
        self.result_label = QLabel("")
        self._build()

    def _build(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)
        layout.addWidget(self.export_button)
        layout.addWidget(self.startup_button)
        layout.addWidget(self.result_label)
        layout.addStretch(1)

