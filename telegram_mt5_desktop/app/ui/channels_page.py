from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QHeaderView,
    QComboBox,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)


class ChannelsPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.channel_input = QLineEdit()
        self.channel_input.setPlaceholderText("@channelusername or channel title")
        self.add_button = QPushButton("Add")
        self.remove_button = QPushButton("Remove Selected")
        self.save_profiles_button = QPushButton("Save Profiles")
        self.add_button.setProperty("role", "primary")
        self.remove_button.setProperty("role", "danger")
        self.table = QTableWidget(0, 9)
        self.table.setHorizontalHeaderLabels(
            [
                "Enabled",
                "Channel",
                "Lot override",
                "Max trades",
                "Pending min",
                "TP mode",
                "Lot mode",
                "Execution",
                "ID",
            ]
        )
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.setColumnHidden(8, True)
        self.table.setAlternatingRowColors(True)
        self._build()

    def _build(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)

        row = QHBoxLayout()
        row.addWidget(self.channel_input)
        row.addWidget(self.add_button)
        row.addWidget(self.remove_button)
        row.addWidget(self.save_profiles_button)

        layout.addLayout(row)
        layout.addWidget(self.table)

    def selected_channel_id(self) -> int | None:
        selected = self.table.currentRow()
        if selected < 0:
            return None
        item = self.table.item(selected, 8)
        return int(item.text()) if item else None

    def set_channels(self, rows, enabled_changed_callback):
        self.table.setRowCount(0)
        for row in rows:
            index = self.table.rowCount()
            self.table.insertRow(index)

            check = QCheckBox()
            check.setChecked(bool(row["enabled"]))
            channel_id = int(row["id"])
            check.toggled.connect(
                lambda checked, cid=channel_id: enabled_changed_callback(cid, checked)
            )
            self.table.setCellWidget(index, 0, check)
            self.table.setItem(index, 1, QTableWidgetItem(row["identifier"]))
            self.table.setItem(index, 2, QTableWidgetItem("" if row["lot_override"] is None else str(row["lot_override"])))
            self.table.setItem(index, 3, QTableWidgetItem(str(row["max_trades_per_signal"] or 0)))
            self.table.setItem(index, 4, QTableWidgetItem(str(row["pending_expiry_minutes"] or 240)))

            tp_mode = QComboBox()
            tp_mode.addItems(["all", "tp1"])
            tp_mode.setCurrentText(row["tp_mode"] or "all")
            self.table.setCellWidget(index, 5, tp_mode)

            lot_mode = QComboBox()
            lot_mode.addItems(["same_per_tp", "split_total"])
            lot_mode.setCurrentText(row["lot_mode"] or "same_per_tp")
            self.table.setCellWidget(index, 6, lot_mode)

            execution_mode = QComboBox()
            execution_mode.addItems(["multi_order", "partial_close"])
            execution_mode.setCurrentText(row["execution_mode"] or "multi_order")
            self.table.setCellWidget(index, 7, execution_mode)

            self.table.setItem(index, 8, QTableWidgetItem(str(channel_id)))

    def profile_rows(self) -> list[dict]:
        profiles = []
        for index in range(self.table.rowCount()):
            channel_id = int(self.table.item(index, 8).text())
            lot_text = self.table.item(index, 2).text().strip() if self.table.item(index, 2) else ""
            max_text = self.table.item(index, 3).text().strip() if self.table.item(index, 3) else "0"
            expiry_text = self.table.item(index, 4).text().strip() if self.table.item(index, 4) else "240"
            tp_mode = self.table.cellWidget(index, 5).currentText()
            lot_mode = self.table.cellWidget(index, 6).currentText()
            execution_mode = self.table.cellWidget(index, 7).currentText()
            profiles.append(
                {
                    "id": channel_id,
                    "lot_override": float(lot_text) if lot_text else None,
                    "max_trades_per_signal": int(max_text or 0),
                    "pending_expiry_minutes": int(expiry_text or 240),
                    "tp_mode": tp_mode,
                    "lot_mode": lot_mode,
                    "execution_mode": execution_mode,
                }
            )
        return profiles
