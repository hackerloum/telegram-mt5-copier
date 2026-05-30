import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from app.services.database import Database
from app.services.mt5_service import MT5Service
from app.services.notification_service import NotificationService
from app.services.risk_manager import RiskManager
from app.services.report_service import ReportService
from app.services.settings_service import SettingsService
from app.services.signal_parser import SignalParser
from app.services.telegram_service import TelegramService
from app.services.trade_executor import TradeExecutor
from app.services.vps_service import VPSService
from app.ui.main_window import MainWindow
from app.ui.style import apply_app_style
from app.utils.logger import setup_logger


def main():
    app_root = Path(__file__).resolve().parent
    data_dir = app_root / "data"
    logger = setup_logger(data_dir / "logs")
    logger.info("Starting Telegram MT5 desktop copier")

    database = Database(data_dir / "copier.sqlite3")
    settings = SettingsService(database, app_root / ".env")
    mt5_service = MT5Service(settings.mt5_path())
    telegram_service = TelegramService(
        settings.telegram_api_id(),
        settings.telegram_api_hash(),
        settings.telegram_session_name(),
        database,
    )
    parser = SignalParser()
    risk_manager = RiskManager(settings, mt5_service, database)
    executor = TradeExecutor(parser, risk_manager, mt5_service, database)
    notifications = NotificationService(settings)
    reports = ReportService(database, data_dir / "reports")
    vps = VPSService(app_root)

    qt_app = QApplication(sys.argv)
    apply_app_style(qt_app)
    window = MainWindow(
        database,
        settings,
        mt5_service,
        telegram_service,
        executor,
        notifications,
        reports,
        vps,
    )
    window.show()
    exit_code = qt_app.exec()
    telegram_service.stop()
    mt5_service.shutdown()
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
