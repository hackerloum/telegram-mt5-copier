from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QStyleFactory


def apply_app_style(app: QApplication) -> None:
    app.setStyle(QStyleFactory.create("Fusion"))
    font = QFont("Segoe UI", 10)
    app.setFont(font)
    app.setStyleSheet(
        """
        /* ── Base ─────────────────────────────────────────────────────── */
        QWidget {
            background: #090C10;
            color: #CDD9E5;
            font-family: "Segoe UI", "Inter", "Arial";
            font-size: 10pt;
        }

        QMainWindow {
            background: #090C10;
        }

        QFrame#appBody {
            background: #090C10;
        }

        /* ── Header ───────────────────────────────────────────────────── */
        QFrame#appHeader {
            background: #0D1117;
            border-bottom: 1px solid #21262D;
            min-height: 64px;
            max-height: 64px;
        }

        QLabel#appTitle {
            color: #E6EDF3;
            font-size: 15pt;
            font-weight: 700;
            letter-spacing: 0.3px;
        }

        QLabel#appSubtitle {
            color: #484F58;
            font-size: 8.5pt;
            letter-spacing: 0.1px;
        }

        /* ── Sidebar ──────────────────────────────────────────────────── */
        QListWidget#sideNav {
            background: #0D1117;
            border: 0;
            border-right: 1px solid #21262D;
            padding: 12px 8px;
            outline: 0;
            min-width: 220px;
            max-width: 220px;
        }

        QListWidget#sideNav::item {
            color: #8B949E;
            border-radius: 6px;
            padding: 10px 14px;
            margin: 1px 0;
            font-size: 9.5pt;
            font-weight: 500;
        }

        QListWidget#sideNav::item:hover {
            background: #161B22;
            color: #CDD9E5;
        }

        QListWidget#sideNav::item:selected {
            background: #1C2128;
            color: #E6EDF3;
            border-left: 2px solid #2F81F7;
            padding-left: 12px;
            font-weight: 600;
        }

        /* ── Content area ─────────────────────────────────────────────── */
        QStackedWidget#contentStack {
            background: #090C10;
        }

        /* ── Command / toolbar bar ────────────────────────────────────── */
        QFrame#commandBar {
            background: #0D1117;
            border: 1px solid #21262D;
            border-radius: 8px;
        }

        /* ── KPI metric labels ────────────────────────────────────────── */
        QLabel#metricValue {
            color: #E6EDF3;
            font-size: 22pt;
            font-weight: 700;
            letter-spacing: -0.5px;
        }

        QLabel#metricLabel {
            color: #484F58;
            font-size: 8.5pt;
            font-weight: 500;
            letter-spacing: 0.6px;
            text-transform: uppercase;
        }

        QLabel#sectionHeading {
            color: #8B949E;
            font-size: 8pt;
            font-weight: 600;
            letter-spacing: 0.8px;
        }

        QLabel#summaryLabel {
            color: #8B949E;
            background: #0D1117;
            border: 1px solid #21262D;
            border-radius: 6px;
            padding: 8px 12px;
            font-size: 9.5pt;
        }

        /* ── Status badges ────────────────────────────────────────────── */
        QLabel[badgeState="good"] {
            color: #3FB950;
            background: #0D2818;
            border: 1px solid #1A4A2C;
            border-radius: 12px;
            padding: 4px 12px;
            font-size: 9pt;
            font-weight: 600;
        }

        QLabel[badgeState="bad"] {
            color: #F85149;
            background: #2D0F0E;
            border: 1px solid #5C1F1C;
            border-radius: 12px;
            padding: 4px 12px;
            font-size: 9pt;
            font-weight: 600;
        }

        QLabel[badgeState="idle"] {
            color: #D29922;
            background: #241C00;
            border: 1px solid #4A3800;
            border-radius: 12px;
            padding: 4px 12px;
            font-size: 9pt;
            font-weight: 600;
        }

        /* ── P/L color labels ─────────────────────────────────────────── */
        QLabel[pnlState="positive"] {
            color: #3FB950;
            font-weight: 700;
        }

        QLabel[pnlState="negative"] {
            color: #F85149;
            font-weight: 700;
        }

        QLabel[pnlState="neutral"] {
            color: #8B949E;
            font-weight: 700;
        }

        /* ── Panels / cards ───────────────────────────────────────────── */
        QGroupBox {
            background: #0D1117;
            border: 1px solid #21262D;
            border-radius: 8px;
            margin-top: 0px;
            padding: 20px 16px 16px 16px;
            font-size: 9pt;
            font-weight: 600;
            color: #484F58;
        }

        QGroupBox#dashboardPanel {
            min-height: 140px;
        }

        QGroupBox#kpiCard {
            min-height: 100px;
            padding: 16px;
        }

        QGroupBox::title {
            subcontrol-origin: margin;
            subcontrol-position: top left;
            left: 14px;
            top: -1px;
            padding: 0 6px;
            color: #484F58;
            font-size: 8pt;
            font-weight: 600;
            letter-spacing: 0.7px;
            background: #0D1117;
        }

        /* ── Divider ──────────────────────────────────────────────────── */
        QFrame[frameShape="4"],
        QFrame[frameShape="5"] {
            color: #21262D;
            background: #21262D;
        }

        /* ── Tabs ─────────────────────────────────────────────────────── */
        QTabWidget::pane {
            border: 0;
            background: #090C10;
        }

        QTabBar::tab {
            background: #0D1117;
            color: #8B949E;
            border: 1px solid #21262D;
            border-bottom: 0;
            padding: 9px 16px;
            margin-right: 2px;
            min-width: 100px;
            font-size: 9.5pt;
        }

        QTabBar::tab:selected {
            background: #161B22;
            color: #E6EDF3;
            border-top: 2px solid #2F81F7;
            font-weight: 600;
        }

        QTabBar::tab:hover {
            background: #161B22;
            color: #CDD9E5;
        }

        /* ── Buttons ──────────────────────────────────────────────────── */
        QPushButton {
            background: #21262D;
            color: #CDD9E5;
            border: 1px solid #30363D;
            border-radius: 6px;
            padding: 7px 16px;
            font-weight: 600;
            font-size: 9.5pt;
            min-height: 30px;
        }

        QPushButton:hover {
            background: #30363D;
            border-color: #8B949E;
            color: #E6EDF3;
        }

        QPushButton:pressed {
            background: #1C2128;
            border-color: #30363D;
        }

        QPushButton:disabled {
            background: #161B22;
            color: #484F58;
            border-color: #21262D;
        }

        QPushButton[role="primary"] {
            background: #1F6FEB;
            border-color: #388BFD;
            color: #FFFFFF;
            font-weight: 700;
        }

        QPushButton[role="primary"]:hover {
            background: #388BFD;
            border-color: #58A6FF;
        }

        QPushButton[role="primary"]:pressed {
            background: #1158C7;
        }

        QPushButton[role="danger"] {
            background: #21262D;
            border-color: #F85149;
            color: #F85149;
            font-weight: 600;
        }

        QPushButton[role="danger"]:hover {
            background: #2D1117;
            border-color: #FF7B72;
            color: #FF7B72;
        }

        QPushButton[role="danger"]:pressed {
            background: #3D1512;
        }

        QPushButton[role="success"] {
            background: #238636;
            border-color: #2EA043;
            color: #FFFFFF;
            font-weight: 700;
        }

        QPushButton[role="success"]:hover {
            background: #2EA043;
            border-color: #3FB950;
        }

        /* ── Inputs ───────────────────────────────────────────────────── */
        QLineEdit,
        QSpinBox,
        QDoubleSpinBox,
        QComboBox {
            background: #0D1117;
            color: #E6EDF3;
            border: 1px solid #30363D;
            border-radius: 6px;
            padding: 7px 10px;
            font-size: 9.5pt;
            selection-background-color: #1F6FEB;
            min-height: 28px;
        }

        QLineEdit:focus,
        QSpinBox:focus,
        QDoubleSpinBox:focus,
        QComboBox:focus {
            border-color: #2F81F7;
            background: #0D1117;
        }

        QLineEdit:hover,
        QSpinBox:hover,
        QDoubleSpinBox:hover,
        QComboBox:hover {
            border-color: #484F58;
        }

        QLineEdit::placeholder {
            color: #484F58;
        }

        QComboBox::drop-down {
            border: 0;
            width: 24px;
        }

        QComboBox::down-arrow {
            width: 10px;
            height: 10px;
        }

        QComboBox QAbstractItemView {
            background: #161B22;
            border: 1px solid #30363D;
            border-radius: 6px;
            selection-background-color: #1F6FEB;
            selection-color: #FFFFFF;
            color: #CDD9E5;
            padding: 4px;
        }

        QSpinBox::up-button, QSpinBox::down-button,
        QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {
            background: #21262D;
            border: 0;
            border-left: 1px solid #30363D;
            width: 18px;
        }

        QSpinBox::up-button:hover, QSpinBox::down-button:hover,
        QDoubleSpinBox::up-button:hover, QDoubleSpinBox::down-button:hover {
            background: #30363D;
        }

        /* ── Checkbox ─────────────────────────────────────────────────── */
        QCheckBox {
            color: #CDD9E5;
            spacing: 8px;
            font-size: 9.5pt;
        }

        QCheckBox::indicator {
            width: 16px;
            height: 16px;
            border: 1px solid #30363D;
            border-radius: 4px;
            background: #0D1117;
        }

        QCheckBox::indicator:hover {
            border-color: #2F81F7;
        }

        QCheckBox::indicator:checked {
            background: #1F6FEB;
            border-color: #2F81F7;
        }

        /* ── Tables ───────────────────────────────────────────────────── */
        QTableWidget {
            background: #0D1117;
            alternate-background-color: #0A0E14;
            gridline-color: #21262D;
            border: 1px solid #21262D;
            border-radius: 8px;
            selection-background-color: #1C2D42;
            selection-color: #E6EDF3;
            font-size: 9.5pt;
        }

        QHeaderView::section {
            background: #161B22;
            color: #8B949E;
            border: 0;
            border-right: 1px solid #21262D;
            border-bottom: 1px solid #21262D;
            padding: 8px 12px;
            font-size: 8.5pt;
            font-weight: 600;
            letter-spacing: 0.5px;
        }

        QHeaderView::section:first {
            border-top-left-radius: 7px;
        }

        QHeaderView::section:last {
            border-top-right-radius: 7px;
            border-right: 0;
        }

        QTableCornerButton::section {
            background: #161B22;
            border: 0;
        }

        QTableWidget::item {
            padding: 6px 12px;
            border-bottom: 1px solid #161B22;
        }

        QTableWidget::item:selected {
            background: #1C2D42;
        }

        /* ── Scrollbars ───────────────────────────────────────────────── */
        QScrollBar:vertical {
            background: #090C10;
            width: 8px;
            margin: 0;
            border: 0;
        }

        QScrollBar:horizontal {
            background: #090C10;
            height: 8px;
            margin: 0;
            border: 0;
        }

        QScrollBar::handle:vertical,
        QScrollBar::handle:horizontal {
            background: #30363D;
            border-radius: 4px;
            min-height: 24px;
            min-width: 24px;
        }

        QScrollBar::handle:vertical:hover,
        QScrollBar::handle:horizontal:hover {
            background: #484F58;
        }

        QScrollBar::add-line,
        QScrollBar::sub-line {
            width: 0;
            height: 0;
        }

        QScrollBar::add-page,
        QScrollBar::sub-page {
            background: none;
        }

        /* ── Status bar ───────────────────────────────────────────────── */
        QStatusBar {
            background: #0D1117;
            color: #484F58;
            border-top: 1px solid #21262D;
            padding: 3px 12px;
            font-size: 8.5pt;
        }

        QStatusBar::item {
            border: 0;
        }

        /* ── Tooltip ──────────────────────────────────────────────────── */
        QToolTip {
            background: #161B22;
            color: #CDD9E5;
            border: 1px solid #30363D;
            border-radius: 5px;
            padding: 5px 8px;
            font-size: 9pt;
        }

        /* ── Message box ──────────────────────────────────────────────── */
        QMessageBox {
            background: #161B22;
        }

        QMessageBox QLabel {
            color: #CDD9E5;
        }
        """
    )
