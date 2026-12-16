"""Live answers for the alert bot. Imported only when a command arrives."""

from __future__ import annotations

from app.services.alert_format import format_positions
from app.services.status_report import collect_snapshot, format_full_report


class CopierActions:
    def status_text(self) -> list[str]:
        try:
            return format_full_report(collect_snapshot())
        except Exception as exc:
            return [f"Report could not be built: {type(exc).__name__}: {exc}"]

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
