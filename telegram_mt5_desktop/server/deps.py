# server/deps.py
from pathlib import Path
from app.services.database import Database
from app.services.settings_service import SettingsService
from app.services.mt5_service import MT5Service
from app.services.telegram_service import TelegramService
from app.services.risk_manager import RiskManager
from app.services.signal_parser import SignalParser
from app.services.trade_executor import TradeExecutor
from app.services.notification_service import NotificationService
from app.services.report_service import ReportService
from app.services.vps_service import VPSService

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "data" / "copier.sqlite3"
ENV_PATH = BASE_DIR / ".env"

database = Database(DB_PATH)
settings = SettingsService(database, ENV_PATH)
mt5 = MT5Service(settings.mt5_path())
telegram = TelegramService(
    settings.telegram_api_id(),
    settings.telegram_api_hash(),
    settings.telegram_session_name(),
    database,
)
risk = RiskManager(settings, mt5, database)
parser = SignalParser()
executor = TradeExecutor(parser, risk, mt5, database)
notifications = NotificationService(settings)
reports = ReportService(database, BASE_DIR / "exports")
vps = VPSService(BASE_DIR)
