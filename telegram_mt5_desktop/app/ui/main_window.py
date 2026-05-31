from PySide6.QtCore import QObject, QSize, QTimer, Signal, Slot
from datetime import date, timedelta
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QMainWindow,
    QMessageBox,
    QStatusBar,
    QStackedWidget,
    QWidget,
)

from app.ui.channels_page import ChannelsPage
from app.ui.dashboard_page import DashboardPage
from app.ui.logs_page import LogsPage
from app.ui.news_page import NewsPage
from app.ui.pending_page import PendingPage
from app.ui.positions_page import PositionsPage
from app.ui.replay_page import ReplayPage
from app.ui.risk_settings_page import RiskSettingsPage
from app.ui.symbol_mapping_page import SymbolMappingPage
from app.ui.tools_page import ToolsPage
from app.ui.trial_summary_page import TrialSummaryPage


class AppSignals(QObject):
    message_processed = Signal(str)
    service_error = Signal(str)


class MainWindow(QMainWindow):
    def __init__(self, database, settings, mt5, telegram, executor, notifications, reports, vps, parent=None):
        super().__init__(parent)
        self.database = database
        self.settings = settings
        self.mt5 = mt5
        self.telegram = telegram
        self.executor = executor
        self.notifications = notifications
        self.reports = reports
        self.vps = vps
        self.signals = AppSignals()
        self.copier_should_run = False

        self.setWindowTitle("Telegram to MetaTrader 5 Copier")
        self.resize(1320, 820)
        self.setStatusBar(QStatusBar())

        self.nav = QListWidget()
        self.nav.setObjectName("sideNav")
        self.stack = QStackedWidget()
        self.stack.setObjectName("contentStack")
        self.dashboard = DashboardPage()
        self.channels = ChannelsPage()
        self.risk_settings = RiskSettingsPage()
        self.logs = LogsPage()
        self.pending = PendingPage()
        self.positions = PositionsPage()
        self.trial_summary = TrialSummaryPage()
        self.replay = ReplayPage()
        self.symbol_mapping = SymbolMappingPage()
        self.news = NewsPage()
        self.tools = ToolsPage()

        self._add_page("Dashboard", self.dashboard)
        self._add_page("Channels", self.channels)
        self._add_page("Risk Settings", self.risk_settings)
        self._add_page("Signal Log", self.logs)
        self._add_page("Pending Signals", self.pending)
        self._add_page("Open Positions", self.positions)
        self._add_page("Trial Summary", self.trial_summary)
        self._add_page("Replay", self.replay)
        self._add_page("Symbols", self.symbol_mapping)
        self._add_page("News", self.news)
        self._add_page("Tools", self.tools)
        self.nav.currentRowChanged.connect(self.stack.setCurrentIndex)
        self.nav.setCurrentRow(0)

        root = QWidget()
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        header = QFrame()
        header.setObjectName("appHeader")
        header_layout = QVBoxLayout(header)
        header_layout.setContentsMargins(24, 10, 24, 10)
        header_layout.setSpacing(2)
        title = QLabel("TG → MT5 Copier")
        title.setObjectName("appTitle")
        subtitle = QLabel("Enterprise signal copier · entry zones · multi-TP · risk controls · analytics")
        subtitle.setObjectName("appSubtitle")
        header_layout.addWidget(title)
        header_layout.addWidget(subtitle)

        root_layout.addWidget(header)
        body = QFrame()
        body.setObjectName("appBody")
        body_layout = QHBoxLayout(body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(0)
        body_layout.addWidget(self.nav)
        body_layout.addWidget(self.stack, 1)
        root_layout.addWidget(body, 1)
        self.setCentralWidget(root)

        self._wire_events()
        self._load_initial_state()

        self.refresh_timer = QTimer(self)
        self.refresh_timer.timeout.connect(self.refresh_dashboard)
        self.refresh_timer.start(5000)

        self.pending_timer = QTimer(self)
        self.pending_timer.timeout.connect(self.process_pending_entries)
        self.pending_timer.start(3000)

        self.watchdog_timer = QTimer(self)
        self.watchdog_timer.timeout.connect(self.run_watchdog)
        self.watchdog_timer.start(30000)

        self.automation_timer = QTimer(self)
        self.automation_timer.timeout.connect(self.manage_open_positions)
        self.automation_timer.start(5000)

    def _add_page(self, title: str, widget: QWidget):
        item = QListWidgetItem(title)
        item.setSizeHint(QSize(210, 44))
        self.nav.addItem(item)
        self.stack.addWidget(widget)

    def _wire_events(self):
        self.dashboard.test_mt5_button.clicked.connect(self.test_mt5_connection)
        self.dashboard.test_telegram_button.clicked.connect(self.test_telegram_connection)
        self.dashboard.start_button.clicked.connect(self.start_copier)
        self.dashboard.stop_button.clicked.connect(self.stop_copier)
        self.dashboard.refresh_button.clicked.connect(self.refresh_all)

        self.channels.add_button.clicked.connect(self.add_channel)
        self.channels.remove_button.clicked.connect(self.remove_channel)
        self.channels.save_profiles_button.clicked.connect(self.save_channel_profiles)

        self.risk_settings.save_button.clicked.connect(self.save_risk_settings)
        self.logs.refresh_button.clicked.connect(self.refresh_logs)
        self.pending.refresh_button.clicked.connect(self.refresh_pending)
        self.pending.cancel_button.clicked.connect(self.cancel_pending_signal)
        self.positions.refresh_button.clicked.connect(self.refresh_positions)
        self.positions.close_selected_button.clicked.connect(self.close_selected_position)
        self.positions.close_all_button.clicked.connect(self.close_all_positions)
        self.positions.breakeven_button.clicked.connect(self.move_selected_to_breakeven)
        self.trial_summary.refresh_button.clicked.connect(self.sync_history_and_refresh_summary)
        self.replay.run_button.clicked.connect(self.run_replay)
        self.symbol_mapping.save_button.clicked.connect(self.save_symbol_mapping)
        self.symbol_mapping.delete_button.clicked.connect(self.delete_symbol_mapping)
        self.news.add_button.clicked.connect(self.add_news_window)
        self.news.delete_button.clicked.connect(self.delete_news_window)
        self.tools.export_button.clicked.connect(self.export_reports)
        self.tools.startup_button.clicked.connect(self.create_vps_startup)

        self.signals.message_processed.connect(self._on_message_processed)
        self.signals.service_error.connect(self._show_error)

    def _load_initial_state(self):
        self.risk_settings.set_values(self.settings.all_risk_settings())
        self.refresh_channels()
        self.refresh_symbol_mappings()
        self.refresh_news_windows()
        self.refresh_all()

    @Slot()
    def test_mt5_connection(self):
        ok = self.mt5.initialize()
        if ok:
            self.dashboard.set_mt5_status(True, "account_info OK")
            self.statusBar().showMessage("MT5 connection OK", 5000)
        else:
            self.dashboard.set_mt5_status(False, self.mt5.last_error)
            QMessageBox.warning(self, "MT5 connection failed", self.mt5.last_error)
        self.refresh_dashboard()

    @Slot()
    def test_telegram_connection(self):
        ok, message = self.telegram.test_connection()
        self.dashboard.set_telegram_status(ok, message)
        if not ok:
            QMessageBox.warning(self, "Telegram connection failed", message)
        else:
            self.statusBar().showMessage(message, 5000)

    @Slot()
    def start_copier(self):
        if not self.mt5.connected and not self.mt5.initialize():
            QMessageBox.warning(self, "MT5 connection failed", self.mt5.last_error)
            return
        loaded = self.executor.load_pending_from_database()
        ok, message = self.telegram.start(self._handle_telegram_message)
        self.copier_should_run = ok
        self.dashboard.set_telegram_status(ok, message)
        self.dashboard.set_copier_running(ok)
        if loaded:
            message = f"{message}; restored {loaded} pending signals"
        self.statusBar().showMessage(message, 5000)
        self.refresh_logs()
        if not ok:
            QMessageBox.warning(self, "Copier not started", message)

    @Slot()
    def stop_copier(self):
        self.telegram.stop()
        self.copier_should_run = False
        self.dashboard.set_copier_running(False)
        self.statusBar().showMessage("Copier stopped", 5000)

    def _handle_telegram_message(self, raw_text: str, channel: str | None, message_id: int | None):
        try:
            result = self.executor.handle_message(raw_text, channel, message_id)
            self.signals.message_processed.emit(result.message)
        except Exception as exc:
            self.database.log_error("message_handler", str(exc))
            self.signals.service_error.emit(str(exc))

    @Slot(str)
    def _on_message_processed(self, message: str):
        self._notify(message)
        self.refresh_logs()
        self.refresh_pending()
        self.refresh_dashboard()
        self.refresh_positions()
        self.refresh_trial_summary()

    @Slot(str)
    def _show_error(self, message: str):
        QMessageBox.warning(self, "Copier error", message)
        self.refresh_logs()

    @Slot()
    def add_channel(self):
        identifier = self.channels.channel_input.text().strip()
        if not identifier:
            return
        self.database.add_channel(identifier)
        self.channels.channel_input.clear()
        self.refresh_channels()

    @Slot()
    def remove_channel(self):
        channel_id = self.channels.selected_channel_id()
        if channel_id is None:
            return
        self.database.remove_channel(channel_id)
        self.refresh_channels()

    def set_channel_enabled(self, channel_id: int, enabled: bool):
        self.database.set_channel_enabled(channel_id, enabled)
        self.refresh_channels()

    @Slot()
    def save_risk_settings(self):
        for key, value in self.risk_settings.values().items():
            self.settings.set(key, value)
        self.statusBar().showMessage("Risk settings saved", 5000)

    @Slot()
    def save_channel_profiles(self):
        try:
            for profile in self.channels.profile_rows():
                self.database.update_channel_profile(
                    profile["id"],
                    profile["lot_override"],
                    profile["max_trades_per_signal"],
                    profile["pending_expiry_minutes"],
                    profile["tp_mode"],
                    profile["lot_mode"],
                    profile["execution_mode"],
                )
            self.statusBar().showMessage("Channel profiles saved", 5000)
            self.refresh_channels()
        except ValueError as exc:
            QMessageBox.warning(self, "Invalid channel profile", str(exc))

    @Slot()
    def refresh_channels(self):
        self.channels.set_channels(self.database.list_channels(), self.set_channel_enabled)

    @Slot()
    def refresh_logs(self):
        self.logs.set_logs(self.database.recent_signals())

    @Slot()
    def refresh_pending(self):
        self.pending.set_pending(self.database.pending_signals())

    @Slot()
    def refresh_positions(self):
        if not self.mt5.connected:
            self.positions.set_positions([])
            return
        self.positions.set_positions(self.mt5.open_positions())

    @Slot()
    def close_selected_position(self):
        ticket = self.positions.selected_ticket()
        if ticket is None:
            return
        result = self.mt5.close_position(ticket)
        self._notify(f"Close position {ticket}: retcode={result.get('retcode')} {result.get('comment', '')}")
        self.refresh_positions()

    @Slot()
    def close_all_positions(self):
        results = self.mt5.close_all_positions()
        self._notify(f"Close all requested for {len(results)} positions")
        self.refresh_positions()

    @Slot()
    def move_selected_to_breakeven(self):
        ticket = self.positions.selected_ticket()
        if ticket is None:
            return
        result = self.mt5.move_sl_to_breakeven(ticket)
        self._notify(f"Breakeven {ticket}: retcode={result.get('retcode')} {result.get('comment', '')}")
        self.refresh_positions()

    @Slot()
    def cancel_pending_signal(self):
        signal_id = self.pending.selected_signal_id()
        if signal_id is None:
            return
        self.database.cancel_pending_signal(signal_id)
        self.refresh_pending()
        self.refresh_logs()
        self._notify(f"Pending signal {signal_id} cancelled")

    @Slot()
    def refresh_dashboard(self):
        if not self.telegram.running:
            self.dashboard.set_copier_running(False)
        account = self.mt5.account_info() if self.mt5.connected else None
        open_count = self.mt5.open_positions_count() if self.mt5.connected else 0
        today_count = self.database.todays_executed_trades_count()
        self.dashboard.update_account(account, open_count, today_count)
        self.dashboard.update_stats(
            self.database.stats_since(date.today()),
            self.database.stats_since(date.today() - timedelta(days=6)),
            self.database.stats_since(date.today() - timedelta(days=29)),
        )

    @Slot()
    def refresh_all(self):
        self.refresh_dashboard()
        self.refresh_logs()
        self.refresh_pending()
        self.refresh_positions()
        self.refresh_trial_summary()
        self.refresh_symbol_mappings()
        self.refresh_news_windows()

    @Slot()
    def process_pending_entries(self):
        if not self.telegram.running:
            return
        results = self.executor.process_pending_entries()
        if not results:
            return
        latest = results[-1]
        self._notify(latest.message)
        self.refresh_logs()
        self.refresh_pending()
        self.refresh_dashboard()
        self.refresh_positions()
        self.refresh_trial_summary()

    @Slot()
    def refresh_trial_summary(self):
        self.trial_summary.set_summary(self.database)

    @Slot()
    def sync_history_and_refresh_summary(self):
        self.sync_mt5_history()
        self.refresh_trial_summary()
        self.refresh_logs()

    def sync_mt5_history(self):
        if not self.mt5.connected:
            return
        profits = {}
        for deal in self.mt5.history_deals(days=35):
            order = deal.get("order")
            if order is None:
                continue
            profit = float(deal.get("profit", 0.0) or 0.0)
            profit += float(deal.get("swap", 0.0) or 0.0)
            profit += float(deal.get("commission", 0.0) or 0.0)
            profits[int(order)] = profits.get(int(order), 0.0) + profit
        for ticket, profit in profits.items():
            self.database.update_trade_profit(ticket, profit)

    @Slot()
    def run_watchdog(self):
        risk = self.settings.all_risk_settings()
        if not risk["watchdog_enabled"]:
            return
        if self.mt5.connected and self.mt5.account_info() is None:
            self.mt5.connected = False
        if not self.mt5.connected:
            self.mt5.initialize()
        if self.copier_should_run and not self.telegram.running:
            ok, message = self.telegram.start(self._handle_telegram_message)
            self.dashboard.set_telegram_status(ok, message)
            self.dashboard.set_copier_running(ok)
            self._notify(f"Watchdog: {message}")
        self.sync_mt5_history()
        self.refresh_trial_summary()

    def _notify(self, message: str):
        self.statusBar().showMessage(message, 8000)
        self.notifications.send(message)

    @Slot()
    def save_symbol_mapping(self):
        source = self.symbol_mapping.telegram_symbol.text().strip()
        target = self.symbol_mapping.mt5_symbol.text().strip()
        if not source or not target:
            return
        self.database.set_symbol_mapping(source, target)
        self.symbol_mapping.telegram_symbol.clear()
        self.symbol_mapping.mt5_symbol.clear()
        self.refresh_symbol_mappings()

    @Slot()
    def delete_symbol_mapping(self):
        symbol = self.symbol_mapping.selected_symbol()
        if not symbol:
            return
        self.database.delete_symbol_mapping(symbol)
        self.refresh_symbol_mappings()

    @Slot()
    def refresh_symbol_mappings(self):
        self.symbol_mapping.set_mappings(self.database.list_symbol_mappings())

    @Slot()
    def add_news_window(self):
        title = self.news.title_input.text().strip()
        start = self.news.start_input.text().strip()
        end = self.news.end_input.text().strip()
        if not title or not start or not end:
            return
        self.database.add_news_window(title, start, end)
        self.news.title_input.clear()
        self.news.start_input.clear()
        self.news.end_input.clear()
        self.refresh_news_windows()

    @Slot()
    def delete_news_window(self):
        news_id = self.news.selected_news_id()
        if news_id is None:
            return
        self.database.delete_news_window(news_id)
        self.refresh_news_windows()

    @Slot()
    def refresh_news_windows(self):
        self.news.set_windows(self.database.list_news_windows())

    @Slot()
    def export_reports(self):
        signals_path, trades_path = self.reports.export_csv()
        self.tools.result_label.setText(f"Exported:\n{signals_path}\n{trades_path}")
        self._notify("CSV reports exported")

    @Slot()
    def create_vps_startup(self):
        path = self.vps.create_startup_script()
        self.tools.result_label.setText(f"Startup script created:\n{path}")
        self._notify("VPS startup script created")

    @Slot()
    def run_replay(self):
        channel = self.replay.channel_input.text().strip()
        if not channel:
            return
        messages = self.telegram.fetch_recent_messages(channel, self.replay.limit_input.value())
        results = []
        for message in messages:
            try:
                signal = self.executor.parser.parse(
                    message["text"],
                    channel,
                    message["id"],
                )
                self.executor._apply_symbol_mapping(signal)
                tick = self.mt5.symbol_tick(signal.symbol) if self.mt5.connected else None
                if tick:
                    live_price = float(tick["ask"] if signal.direction == "BUY" else tick["bid"])
                    validation = self.executor.risk.validate(
                        signal,
                        live_price,
                        order_count=len(signal.tp_levels or [signal.tp]),
                        tick=tick,
                    )
                    decision = "Would execute" if validation.ok else "Would wait/reject"
                    detail = f"{live_price:.5f} | {validation.reason}"
                else:
                    decision = "Parsed"
                    detail = "No MT5 tick available"
                results.append([channel, message["id"], decision, signal.summary(), detail])
            except Exception as exc:
                results.append([channel, message["id"], "Rejected", "", str(exc)])
        self.replay.set_results(results)

    @Slot()
    def manage_open_positions(self):
        risk = self.settings.all_risk_settings()
        if not self.mt5.connected:
            return
        partial_results = self.executor.process_partial_closes(self.mt5)
        if partial_results:
            self._notify(partial_results[-1].message)
        for position in self.mt5.open_positions():
            ticket = int(position.get("ticket", 0))
            symbol = position.get("symbol", "")
            open_price = float(position.get("price_open", 0.0))
            current = float(position.get("price_current", 0.0))
            sl = float(position.get("sl", 0.0))
            tp = float(position.get("tp", 0.0))
            is_buy = int(position.get("type", 0)) == 0
            profit_distance = current - open_price if is_buy else open_price - current

            if risk["breakeven_enabled"] and profit_distance >= risk["breakeven_trigger_points"]:
                should_move = (is_buy and sl < open_price) or ((not is_buy) and (sl == 0 or sl > open_price))
                if should_move:
                    self.mt5.modify_position_sltp(ticket, open_price, tp)

            if risk["trailing_enabled"] and profit_distance >= risk["trailing_start_points"]:
                new_sl = current - risk["trailing_distance_points"] if is_buy else current + risk["trailing_distance_points"]
                should_trail = (is_buy and new_sl > sl) or ((not is_buy) and (sl == 0 or new_sl < sl))
                if should_trail:
                    self.mt5.modify_position_sltp(ticket, new_sl, tp)
