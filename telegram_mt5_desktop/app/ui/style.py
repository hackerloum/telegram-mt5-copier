from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QStyleFactory


def apply_app_style(app: QApplication) -> None:
    app.setStyle(QStyleFactory.create("Fusion"))
    font = QFont("Segoe UI", 10)
    app.setFont(font)
    app.setStyleSheet(
        """
        QWidget {
            background: #0f1720;
            color: #e6edf3;
            font-family: "Segoe UI";
            font-size: 10pt;
        }

        QMainWindow {
            background: #0f1720;
        }

        QFrame#appHeader {
            background: #111c28;
            border-bottom: 1px solid #263443;
        }

        QLabel#appTitle {
            color: #f4f8fb;
            font-size: 18pt;
            font-weight: 700;
        }

        QLabel#appSubtitle {
            color: #8da2b5;
            font-size: 9.5pt;
        }

        QLabel#metricValue {
            color: #f7fbff;
            font-size: 13pt;
            font-weight: 650;
        }

        QLabel#summaryLabel {
            color: #b8c7d6;
            background: #131f2c;
            border: 1px solid #263443;
            border-radius: 6px;
            padding: 8px 10px;
        }

        QLabel[badgeState="good"] {
            color: #b9f6ca;
            background: #12351f;
            border: 1px solid #23693e;
            border-radius: 6px;
            padding: 5px 8px;
            font-weight: 650;
        }

        QLabel[badgeState="bad"] {
            color: #ffb9b9;
            background: #3a1717;
            border: 1px solid #7a2f2f;
            border-radius: 6px;
            padding: 5px 8px;
            font-weight: 650;
        }

        QLabel[badgeState="idle"] {
            color: #ffd98a;
            background: #332b10;
            border: 1px solid #766225;
            border-radius: 6px;
            padding: 5px 8px;
            font-weight: 650;
        }

        QGroupBox {
            background: #121d29;
            border: 1px solid #263443;
            border-radius: 8px;
            margin-top: 16px;
            padding: 16px 12px 12px 12px;
            font-weight: 650;
            color: #d8e2ec;
        }

        QGroupBox::title {
            subcontrol-origin: margin;
            left: 12px;
            padding: 0 8px;
            color: #9fb4c8;
        }

        QTabWidget::pane {
            border: 0;
            background: #0f1720;
        }

        QTabBar::tab {
            background: #121d29;
            color: #9fb4c8;
            border: 1px solid #263443;
            border-bottom: 0;
            padding: 10px 14px;
            margin-right: 3px;
            min-width: 110px;
        }

        QTabBar::tab:selected {
            background: #1a2a3a;
            color: #ffffff;
            border-top: 2px solid #4da3ff;
        }

        QTabBar::tab:hover {
            background: #172637;
            color: #e6edf3;
        }

        QPushButton {
            background: #1a2a3a;
            color: #edf5ff;
            border: 1px solid #33485c;
            border-radius: 7px;
            padding: 8px 14px;
            font-weight: 600;
        }

        QPushButton:hover {
            background: #22364a;
            border-color: #4d6b86;
        }

        QPushButton:pressed {
            background: #142232;
        }

        QPushButton:disabled {
            background: #151c24;
            color: #667789;
            border-color: #25313e;
        }

        QPushButton[role="primary"] {
            background: #0f6cbd;
            border-color: #2c8fe3;
            color: white;
        }

        QPushButton[role="primary"]:hover {
            background: #1579d2;
        }

        QPushButton[role="danger"] {
            background: #7f1d1d;
            border-color: #b33a3a;
            color: #fff4f4;
        }

        QPushButton[role="danger"]:hover {
            background: #982626;
        }

        QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {
            background: #0d141d;
            color: #edf5ff;
            border: 1px solid #314254;
            border-radius: 6px;
            padding: 7px 8px;
            selection-background-color: #0f6cbd;
        }

        QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {
            border-color: #4da3ff;
        }

        QCheckBox {
            color: #d8e2ec;
            spacing: 8px;
        }

        QTableWidget {
            background: #0d141d;
            alternate-background-color: #111c28;
            gridline-color: #263443;
            border: 1px solid #263443;
            border-radius: 8px;
            selection-background-color: #1f4f75;
            selection-color: #ffffff;
        }

        QHeaderView::section {
            background: #182637;
            color: #d8e2ec;
            border: 0;
            border-right: 1px solid #263443;
            border-bottom: 1px solid #263443;
            padding: 8px;
            font-weight: 650;
        }

        QTableCornerButton::section {
            background: #182637;
            border: 0;
        }

        QScrollBar:vertical, QScrollBar:horizontal {
            background: #0d141d;
            width: 12px;
            height: 12px;
        }

        QScrollBar::handle:vertical, QScrollBar::handle:horizontal {
            background: #34495e;
            border-radius: 6px;
            min-height: 28px;
            min-width: 28px;
        }

        QScrollBar::handle:vertical:hover, QScrollBar::handle:horizontal:hover {
            background: #45637f;
        }

        QScrollBar::add-line, QScrollBar::sub-line {
            width: 0;
            height: 0;
        }

        QStatusBar {
            background: #111c28;
            color: #b8c7d6;
            border-top: 1px solid #263443;
            padding: 4px;
        }
        """
    )

