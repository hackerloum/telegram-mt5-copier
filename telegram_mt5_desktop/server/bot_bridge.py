"""Live answers for the alert bot. Imported only when a command arrives."""

from __future__ import annotations

from app.services.alert_format import format_positions, format_status


class CopierActions:
    def status_text(self) -> str:
        from server.deps import database, mt5, telegram
        from server.routes.copier import _copier_should_run

        account = mt5.account_info() if mt5.connected else None
        balance = float(account.get("balance") or 0.0) if account else 0.0
        equity = float(account.get("equity") or 0.0) if account else 0.0
        pnl = None
        if mt5.connected:
            try:
                pnl = mt5.live_app_pnl()
            except Exception:
                pnl = None
        if pnl is None:
            pnl = database.todays_local_pnl()
        positions = mt5.app_positions() if mt5.connected else []
        return format_status(
            mt5_connected=bool(mt5.connected and account),
            telegram_running=bool(telegram.running),
            telegram_ready=bool(telegram.ready),
            copier_running=bool(_copier_should_run),
            balance=balance,
            equity=equity,
            pnl=float(pnl or 0.0),
            open_count=len(positions),
        )

    def positions_text(self) -> str:
        from server.deps import mt5

        rows = mt5.app_positions() if mt5.connected else []
        return format_positions(rows)

    def pause(self) -> str:
        from server.routes.copier import stop_copier

        result = stop_copier()
        return f"⏸ Copier paused\n{result.get('message', '')}".strip()

    def resume(self) -> str:
        from server.routes.copier import start_copier

        result = start_copier()
        head = "▶️ Copier resumed" if result.get("ok") else "❌ Copier did not start"
        return f"{head}\n{result.get('message', '')}".strip()
