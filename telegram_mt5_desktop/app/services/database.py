import json
import sqlite3
import threading
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Iterable, Optional

from app.utils.channel_identifier import normalize_channel_identifier


class Database:
    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self.initialize()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def initialize(self) -> None:
        with self._lock:
            cur = self._conn.cursor()
            cur.executescript(
                """
                CREATE TABLE IF NOT EXISTS smart_scalps (
                    signal_id INTEGER PRIMARY KEY,
                    channel TEXT NOT NULL,
                    state TEXT NOT NULL,
                    active INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS channels (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    identifier TEXT NOT NULL UNIQUE,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    lot_override REAL,
                    max_trades_per_signal INTEGER NOT NULL DEFAULT 0,
                    pending_expiry_minutes INTEGER NOT NULL DEFAULT 240,
                    tp_mode TEXT NOT NULL DEFAULT 'all',
                    lot_mode TEXT NOT NULL DEFAULT 'same_per_tp',
                    execution_mode TEXT NOT NULL DEFAULT 'multi_order',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS signals (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    telegram_channel TEXT,
                    telegram_message_id INTEGER,
                    raw_text TEXT NOT NULL,
                    parsed_signal TEXT,
                    live_price REAL,
                    validation_result TEXT,
                    mt5_retcode INTEGER,
                    order_ticket INTEGER,
                    error_reason TEXT,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(telegram_channel, telegram_message_id)
                );

                CREATE TABLE IF NOT EXISTS trades (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    signal_id INTEGER,
                    symbol TEXT NOT NULL,
                    direction TEXT NOT NULL,
                    lot REAL NOT NULL,
                    entry REAL,
                    sl REAL,
                    tp REAL,
                    mt5_retcode INTEGER,
                    order_ticket INTEGER,
                    status TEXT NOT NULL,
                    profit REAL DEFAULT 0,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS errors (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    context TEXT NOT NULL,
                    message TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS symbol_mappings (
                    telegram_symbol TEXT PRIMARY KEY,
                    mt5_symbol TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS news_windows (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    starts_at TEXT NOT NULL,
                    ends_at TEXT NOT NULL,
                    enabled INTEGER NOT NULL DEFAULT 1
                );

                CREATE TABLE IF NOT EXISTS partial_close_plans (
                    ticket INTEGER PRIMARY KEY,
                    direction TEXT NOT NULL,
                    levels TEXT NOT NULL,
                    closed TEXT NOT NULL,
                    initial_lot REAL NOT NULL,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                """
            )
            self._ensure_schema_columns(cur)
            self._conn.commit()

    def _ensure_schema_columns(self, cur: sqlite3.Cursor) -> None:
        self._add_column(cur, "channels", "lot_override", "REAL")
        self._add_column(
            cur,
            "channels",
            "max_trades_per_signal",
            "INTEGER NOT NULL DEFAULT 0",
        )
        self._add_column(
            cur,
            "channels",
            "pending_expiry_minutes",
            "INTEGER NOT NULL DEFAULT 240",
        )
        self._add_column(cur, "channels", "tp_mode", "TEXT NOT NULL DEFAULT 'all'")
        self._add_column(
            cur,
            "channels",
            "lot_mode",
            "TEXT NOT NULL DEFAULT 'same_per_tp'",
        )
        self._add_column(
            cur,
            "channels",
            "execution_mode",
            "TEXT NOT NULL DEFAULT 'multi_order'",
        )
        self._add_column(cur, "channels", "reverse_signal", "INTEGER NOT NULL DEFAULT 0")
        self._add_column(cur, "channels", "disable_sl", "INTEGER NOT NULL DEFAULT 0")
        self._add_column(cur, "channels", "disable_tp", "INTEGER NOT NULL DEFAULT 0")
        self._add_column(cur, "channels", "tp_distribution", "TEXT NOT NULL DEFAULT ''")
        self._add_column(cur, "channels", "ai_min_score", "INTEGER")
        # NULL = ordinary trade, [] = instant scalp awaiting channel levels.
        self._add_column(cur, "trades", "scalp_levels", "TEXT")
        self._add_column(cur, "signals", "ai_score", "INTEGER")
        self._add_column(cur, "signals", "ai_reason", "TEXT")
        self._add_column(cur, "channels", "display_name", "TEXT NOT NULL DEFAULT ''")
        self._add_column(cur, "channels", "resolve_status", "TEXT NOT NULL DEFAULT ''")
        self._add_column(cur, "channels", "resolve_error", "TEXT NOT NULL DEFAULT ''")

    def _add_column(self, cur: sqlite3.Cursor, table: str, column: str, definition: str) -> None:
        columns = [
            row["name"]
            for row in cur.execute(f"PRAGMA table_info({table})").fetchall()
        ]
        if column not in columns:
            cur.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")

    def get_setting(self, key: str) -> Optional[str]:
        with self._lock:
            row = self._conn.execute(
                "SELECT value FROM settings WHERE key = ?", (key,)
            ).fetchone()
            return row["value"] if row else None

    def set_setting(self, key: str, value: str) -> None:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO settings(key, value) VALUES(?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (key, value),
            )
            self._conn.commit()

    def add_channel(self, identifier: str) -> str:
        stored = normalize_channel_identifier(identifier)
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO channels(identifier, enabled) VALUES(?, 1)
                ON CONFLICT(identifier) DO UPDATE SET enabled = 1
                """,
                (stored,),
            )
            self._conn.commit()
        return stored

    def set_channel_resolution(self, identifier: str, display_name: str, status: str, error: str = "") -> None:
        with self._lock:
            self._conn.execute(
                """
                UPDATE channels
                SET display_name = ?, resolve_status = ?, resolve_error = ?
                WHERE identifier = ?
                """,
                (display_name, status, error, identifier),
            )
            self._conn.commit()

    def remove_channel(self, channel_id: int) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM channels WHERE id = ?", (channel_id,))
            self._conn.commit()

    def set_channel_enabled(self, channel_id: int, enabled: bool) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE channels SET enabled = ? WHERE id = ?",
                (1 if enabled else 0, channel_id),
            )
            self._conn.commit()

    def update_channel_profile(
        self,
        channel_id: int,
        lot_override,
        max_trades_per_signal: int,
        pending_expiry_minutes: int,
        tp_mode: str,
        lot_mode: str,
        execution_mode: str,
        reverse_signal: bool = False,
        disable_sl: bool = False,
        disable_tp: bool = False,
        tp_distribution: str = "",
        ai_min_score=None,
    ) -> None:
        with self._lock:
            self._conn.execute(
                """UPDATE channels SET
                     lot_override=?, max_trades_per_signal=?, pending_expiry_minutes=?,
                     tp_mode=?, lot_mode=?, execution_mode=?,
                     reverse_signal=?, disable_sl=?, disable_tp=?, tp_distribution=?,
                     ai_min_score=?
                   WHERE id=?""",
                (lot_override, max_trades_per_signal, pending_expiry_minutes,
                 tp_mode, lot_mode, execution_mode,
                 int(reverse_signal), int(disable_sl), int(disable_tp),
                 str(tp_distribution or ""),
                 ai_min_score,
                 channel_id),
            )
            self._conn.commit()

    def list_channels(self, enabled_only: bool = False) -> list[sqlite3.Row]:
        sql = """
            SELECT id, identifier, enabled, lot_override, max_trades_per_signal,
                   pending_expiry_minutes, tp_mode, lot_mode, execution_mode,
                   reverse_signal, disable_sl, disable_tp, tp_distribution,
                   ai_min_score, display_name, resolve_status, resolve_error
            FROM channels
        """
        params: Iterable = ()
        if enabled_only:
            sql += " WHERE enabled = 1"
        sql += " ORDER BY identifier"
        with self._lock:
            return list(self._conn.execute(sql, params).fetchall())

    def get_channel_profile(self, identifier: str | None) -> sqlite3.Row | None:
        if not identifier:
            return None
        normalized = identifier.strip()
        variants = {normalized, normalized.lstrip("@"), f"@{normalized.lstrip('@')}"}
        placeholders = ",".join("?" for _ in variants)
        with self._lock:
            return self._conn.execute(
                f"""
                SELECT id, identifier, enabled, lot_override, max_trades_per_signal,
                       pending_expiry_minutes, tp_mode, lot_mode, execution_mode,
                       reverse_signal, disable_sl, disable_tp, tp_distribution,
                       ai_min_score
                FROM channels
                WHERE identifier IN ({placeholders})
                LIMIT 1
                """,
                tuple(variants),
            ).fetchone()

    def is_duplicate_signal(self, channel: str | None, message_id: int | None) -> bool:
        if not channel or message_id is None:
            return False
        with self._lock:
            row = self._conn.execute(
                """
                SELECT id FROM signals
                WHERE telegram_channel = ? AND telegram_message_id = ?
                """,
                (channel, message_id),
            ).fetchone()
            return row is not None

    def get_signal_by_message(
        self, channel: str | None, message_id: int | None
    ) -> sqlite3.Row | None:
        if not channel or message_id is None:
            return None
        with self._lock:
            return self._conn.execute(
                """
                SELECT * FROM signals
                WHERE telegram_channel = ? AND telegram_message_id = ?
                """,
                (channel, message_id),
            ).fetchone()

    def get_signal(self, signal_id: int) -> sqlite3.Row | None:
        with self._lock:
            return self._conn.execute(
                "SELECT * FROM signals WHERE id = ?",
                (signal_id,),
            ).fetchone()

    def is_duplicate_text_recent(self, raw_text: str, minutes: int = 180) -> bool:
        cutoff = (datetime.now() - timedelta(minutes=minutes)).isoformat(sep=" ")
        with self._lock:
            row = self._conn.execute(
                """
                SELECT id FROM signals
                WHERE raw_text = ? AND created_at >= ?
                LIMIT 1
                """,
                (raw_text, cutoff),
            ).fetchone()
            return row is not None

    def update_signal_raw_parse(
        self,
        signal_id: int,
        raw_text: str,
        parsed_signal: str,
        validation_result: str = "Pending validation",
    ) -> None:
        with self._lock:
            self._conn.execute(
                """
                UPDATE signals
                SET raw_text = ?, parsed_signal = ?, validation_result = ?,
                    error_reason = NULL, status = 'pending'
                WHERE id = ?
                """,
                (raw_text, parsed_signal, validation_result, signal_id),
            )
            self._conn.commit()

    def log_signal(
        self,
        telegram_channel: str | None,
        telegram_message_id: int | None,
        raw_text: str,
        parsed_signal: str | None,
        live_price: float | None,
        validation_result: str | None,
        mt5_retcode: int | None,
        order_ticket: int | None,
        error_reason: str | None,
        status: str,
        ai_score: int | None = None,
        ai_reason: str | None = None,
    ) -> int:
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT OR IGNORE INTO signals(
                    telegram_channel, telegram_message_id, raw_text, parsed_signal,
                    live_price, validation_result, mt5_retcode, order_ticket,
                    error_reason, status, ai_score, ai_reason
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    telegram_channel,
                    telegram_message_id,
                    raw_text,
                    parsed_signal,
                    live_price,
                    validation_result,
                    mt5_retcode,
                    order_ticket,
                    error_reason,
                    status,
                    ai_score,
                    ai_reason,
                ),
            )
            self._conn.commit()
            return cur.lastrowid

    def update_signal_result(
        self,
        signal_id: int,
        live_price: float | None,
        validation_result: str,
        mt5_retcode: int | None,
        order_ticket: int | None,
        error_reason: str | None,
        status: str,
    ) -> None:
        with self._lock:
            self._conn.execute(
                """
                UPDATE signals
                SET live_price = ?, validation_result = ?, mt5_retcode = ?,
                    order_ticket = ?, error_reason = ?, status = ?
                WHERE id = ?
                """,
                (
                    live_price,
                    validation_result,
                    mt5_retcode,
                    order_ticket,
                    error_reason,
                    status,
                    signal_id,
                ),
            )
            self._conn.commit()

    def log_trade(
        self,
        signal_id: int | None,
        symbol: str,
        direction: str,
        lot: float,
        entry: float | None,
        sl: float,
        tp: float,
        mt5_retcode: int | None,
        order_ticket: int | None,
        status: str,
        scalp_levels: str | None = None,
    ) -> None:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO trades(
                    signal_id, symbol, direction, lot, entry, sl, tp,
                    mt5_retcode, order_ticket, status, scalp_levels
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    signal_id,
                    symbol,
                    direction,
                    lot,
                    entry,
                    sl,
                    tp,
                    mt5_retcode,
                    order_ticket,
                    status,
                    scalp_levels,
                ),
            )
            self._conn.commit()

    def signals_for_tickets(self, tickets: set[int]) -> list[sqlite3.Row]:
        if not tickets:
            return []
        placeholders = ",".join("?" for _ in tickets)
        with self._lock:
            return self._conn.execute(
                f"""SELECT DISTINCT s.* FROM signals s JOIN trades t ON t.signal_id = s.id
                    WHERE t.order_ticket IN ({placeholders}) AND t.status = 'success'""",
                tuple(tickets),
            ).fetchall()

    def waiting_scalps(self, channel: str) -> list[sqlite3.Row]:
        with self._lock:
            return self._conn.execute(
                """SELECT t.*, s.telegram_message_id,
                          t.created_at >= datetime('now', '-15 minutes') AS recent
                   FROM trades t
                   JOIN signals s ON s.id = t.signal_id
                   WHERE s.telegram_channel = ? AND t.scalp_levels = '[]'
                     AND t.status = 'success' ORDER BY t.id DESC""",
                (channel,),
            ).fetchall()

    def record_scalp_levels(self, trade_id: int, levels: list[float], sl: float, tp: float) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE trades SET scalp_levels = ?, sl = ?, tp = ? WHERE id = ?",
                (json.dumps(levels), sl, tp, trade_id),
            )
            self._conn.commit()

    def log_error(self, context: str, message: str) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO errors(context, message) VALUES(?, ?)",
                (context, message),
            )
            self._conn.commit()

    def recent_errors(self, since: str | None = None, limit: int = 20) -> list[sqlite3.Row]:
        """Newest errors first. `since` is a UTC `YYYY-MM-DD HH:MM:SS` timestamp."""
        with self._lock:
            if since:
                return list(
                    self._conn.execute(
                        """
                        SELECT context, message, created_at
                        FROM errors
                        WHERE created_at >= ?
                        ORDER BY id DESC
                        LIMIT ?
                        """,
                        (since, int(limit)),
                    ).fetchall()
                )
            return list(
                self._conn.execute(
                    """
                    SELECT context, message, created_at
                    FROM errors
                    ORDER BY id DESC
                    LIMIT ?
                    """,
                    (int(limit),),
                ).fetchall()
            )

    def cancel_pending_signal(self, signal_id: int, reason: str = "Cancelled by user") -> None:
        with self._lock:
            self._conn.execute(
                """
                UPDATE signals
                SET status = 'cancelled', error_reason = ?, validation_result = ?
                WHERE id = ? AND status = 'pending_entry'
                """,
                (reason, reason, signal_id),
            )
            self._conn.commit()

    def pending_signals(self) -> list[sqlite3.Row]:
        with self._lock:
            return list(
                self._conn.execute(
                    """
                    SELECT * FROM signals
                    WHERE status = 'pending_entry'
                    ORDER BY created_at DESC, id DESC
                    """
                ).fetchall()
            )

    def recent_signals(self, limit: int = 200) -> list[sqlite3.Row]:
        with self._lock:
            return list(
                self._conn.execute(
                    """
                    SELECT * FROM signals
                    ORDER BY created_at DESC, id DESC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
            )

    def todays_executed_trades_count(self) -> int:
        with self._lock:
            row = self._conn.execute(
                """
                SELECT COUNT(*) AS count
                FROM trades
                WHERE DATE(created_at) = ? AND status IN ('success', 'partial_success')
                """,
                (date.today().isoformat(),),
            ).fetchone()
            return int(row["count"] or 0)

    def todays_local_pnl(self) -> float:
        with self._lock:
            row = self._conn.execute(
                """
                SELECT COALESCE(SUM(profit), 0) AS pnl
                FROM trades
                WHERE DATE(created_at) = ?
                """,
                (date.today().isoformat(),),
            ).fetchone()
            return float(row["pnl"] or 0.0)

    def stats_since(self, start_date: date) -> dict:
        with self._lock:
            trades = self._conn.execute(
                """
                SELECT COUNT(*) AS trade_count,
                       COALESCE(SUM(profit), 0) AS pnl,
                       SUM(CASE WHEN profit > 0 THEN 1 ELSE 0 END) AS wins,
                       SUM(CASE WHEN profit < 0 THEN 1 ELSE 0 END) AS losses
                FROM trades
                WHERE DATE(created_at) >= ?
                """,
                (start_date.isoformat(),),
            ).fetchone()
            signals = self._conn.execute(
                """
                SELECT status, COUNT(*) AS count
                FROM signals
                WHERE DATE(created_at) >= ?
                GROUP BY status
                """,
                (start_date.isoformat(),),
            ).fetchall()
            by_status = {row["status"]: int(row["count"]) for row in signals}
            trade_count = int(trades["trade_count"] or 0)
            wins = int(trades["wins"] or 0)
            losses = int(trades["losses"] or 0)
            closed = wins + losses
            return {
                "trade_count": trade_count,
                "pnl": float(trades["pnl"] or 0.0),
                "wins": wins,
                "losses": losses,
                "win_rate": (wins / closed * 100.0) if closed else 0.0,
                "executed": by_status.get("success", 0) + by_status.get("partial_success", 0),
                "waiting": by_status.get("pending_entry", 0),
                "failed": by_status.get("failed", 0),
                "cancelled": by_status.get("cancelled", 0),
            }

    def channel_performance(self, start_date: date) -> list[sqlite3.Row]:
        with self._lock:
            return list(
                self._conn.execute(
                    """
                    SELECT s.telegram_channel AS channel,
                           COUNT(DISTINCT s.id) AS signals,
                           COALESCE(SUM(t.profit), 0) AS pnl,
                           SUM(CASE WHEN s.status IN ('success', 'partial_success') THEN 1 ELSE 0 END) AS executed,
                           SUM(CASE WHEN s.status = 'pending_entry' THEN 1 ELSE 0 END) AS waiting,
                           SUM(CASE WHEN s.status = 'failed' THEN 1 ELSE 0 END) AS failed,
                           SUM(CASE WHEN t.profit > 0 THEN 1 ELSE 0 END) AS wins,
                           SUM(CASE WHEN t.profit < 0 THEN 1 ELSE 0 END) AS losses,
                           COALESCE(AVG(CASE WHEN t.profit > 0 THEN t.profit END), 0) AS avg_win,
                           COALESCE(AVG(CASE WHEN t.profit < 0 THEN t.profit END), 0) AS avg_loss
                    FROM signals s
                    LEFT JOIN trades t ON t.signal_id = s.id
                    WHERE DATE(s.created_at) >= ?
                    GROUP BY s.telegram_channel
                    ORDER BY pnl DESC
                    """,
                    (start_date.isoformat(),),
                ).fetchall()
            )

    def trades_for_signal(self, signal_id: int) -> list[sqlite3.Row]:
        with self._lock:
            return list(
                self._conn.execute(
                    "SELECT * FROM trades WHERE signal_id = ? ORDER BY id",
                    (int(signal_id),),
                ).fetchall()
            )

    def trades_opened_on(self, day: date) -> list[sqlite3.Row]:
        with self._lock:
            return list(
                self._conn.execute(
                    """
                    SELECT symbol, lot, entry, sl, order_ticket, status
                    FROM trades
                    WHERE DATE(created_at) = ? AND status = 'success'
                    """,
                    (day.isoformat(),),
                ).fetchall()
            )

    def update_trade_stops(self, ticket: int, sl: float, tp: float) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE trades SET sl = ?, tp = ? WHERE order_ticket = ?",
                (sl, tp, int(ticket)),
            )
            self._conn.commit()

    def note_signal(self, signal_id: int, note: str) -> None:
        with self._lock:
            row = self._conn.execute(
                "SELECT validation_result FROM signals WHERE id = ?",
                (int(signal_id),),
            ).fetchone()
            current = (row["validation_result"] if row else "") or ""
            updated = f"{current} | {note}" if current else note
            self._conn.execute(
                "UPDATE signals SET validation_result = ? WHERE id = ?",
                (updated, int(signal_id)),
            )
            self._conn.commit()

    def trade_by_ticket(self, ticket: int) -> sqlite3.Row | None:
        with self._lock:
            return self._conn.execute(
                """
                SELECT t.*, s.telegram_channel AS channel
                FROM trades t
                LEFT JOIN signals s ON s.id = t.signal_id
                WHERE t.order_ticket = ?
                ORDER BY t.id DESC
                LIMIT 1
                """,
                (int(ticket),),
            ).fetchone()

    def update_trade_profit(self, ticket: int, profit: float) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE trades SET profit = ? WHERE order_ticket = ?",
                (profit, ticket),
            )
            self._conn.commit()

    def recent_trades(self, limit: int = 100) -> list[sqlite3.Row]:
        with self._lock:
            return list(
                self._conn.execute(
                    """
                    SELECT * FROM trades
                    ORDER BY created_at DESC, id DESC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
            )

    def set_symbol_mapping(self, telegram_symbol: str, mt5_symbol: str) -> None:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO symbol_mappings(telegram_symbol, mt5_symbol) VALUES(?, ?)
                ON CONFLICT(telegram_symbol) DO UPDATE SET mt5_symbol = excluded.mt5_symbol
                """,
                (telegram_symbol.strip().upper(), mt5_symbol.strip()),
            )
            self._conn.commit()

    def delete_symbol_mapping(self, telegram_symbol: str) -> None:
        with self._lock:
            self._conn.execute(
                "DELETE FROM symbol_mappings WHERE telegram_symbol = ?",
                (telegram_symbol.strip().upper(),),
            )
            self._conn.commit()

    def list_symbol_mappings(self) -> list[sqlite3.Row]:
        with self._lock:
            return list(
                self._conn.execute(
                    "SELECT telegram_symbol, mt5_symbol FROM symbol_mappings ORDER BY telegram_symbol"
                ).fetchall()
            )

    def mapped_symbol(self, telegram_symbol: str) -> str | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT mt5_symbol FROM symbol_mappings WHERE telegram_symbol = ?",
                (telegram_symbol.strip().upper(),),
            ).fetchone()
            return row["mt5_symbol"] if row else None

    def add_news_window(self, title: str, starts_at: str, ends_at: str) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO news_windows(title, starts_at, ends_at, enabled) VALUES(?, ?, ?, 1)",
                (title, starts_at, ends_at),
            )
            self._conn.commit()

    def delete_news_window(self, news_id: int) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM news_windows WHERE id = ?", (news_id,))
            self._conn.commit()

    def list_news_windows(self, enabled_only: bool = False) -> list[sqlite3.Row]:
        sql = "SELECT id, title, starts_at, ends_at, enabled FROM news_windows"
        if enabled_only:
            sql += " WHERE enabled = 1"
        sql += " ORDER BY starts_at DESC"
        with self._lock:
            return list(self._conn.execute(sql).fetchall())

    def daily_pnl(self, days: int = 30) -> list[dict]:
        """Return daily P/L totals for the last `days` days, oldest first."""
        from datetime import date, timedelta
        start = (date.today() - timedelta(days=days - 1)).isoformat()
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT DATE(created_at) AS day,
                       COALESCE(SUM(profit), 0) AS pnl,
                       COUNT(*) AS trades
                FROM trades
                WHERE DATE(created_at) >= ?
                GROUP BY DATE(created_at)
                ORDER BY DATE(created_at) ASC
                """,
                (start,),
            ).fetchall()
        return [
            {"day": row["day"], "pnl": float(row["pnl"]), "trades": int(row["trades"])}
            for row in rows
        ]

    def export_signals_and_trades(self) -> tuple[list[sqlite3.Row], list[sqlite3.Row]]:
        with self._lock:
            signals = list(self._conn.execute("SELECT * FROM signals ORDER BY id").fetchall())
            trades = list(self._conn.execute("SELECT * FROM trades ORDER BY id").fetchall())
            return signals, trades

    def channel_board(self) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT c.identifier, c.display_name, c.enabled, c.lot_override,
                       c.resolve_status, c.resolve_error,
                       (
                           SELECT s.status FROM signals s
                           WHERE s.telegram_channel = c.identifier
                           ORDER BY s.id DESC LIMIT 1
                       ) AS last_status,
                       (
                           SELECT s.created_at FROM signals s
                           WHERE s.telegram_channel = c.identifier
                           ORDER BY s.id DESC LIMIT 1
                       ) AS last_at
                FROM channels c
                ORDER BY c.identifier
                """
            ).fetchall()
        return [dict(row) for row in rows]

    def load_partial_plans(self) -> dict[int, dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT ticket, direction, levels, closed, initial_lot FROM partial_close_plans"
            ).fetchall()
        plans = {}
        for row in rows:
            try:
                levels = json.loads(row["levels"])
                closed = json.loads(row["closed"])
            except (TypeError, json.JSONDecodeError):
                continue
            plans[int(row["ticket"])] = {
                "direction": row["direction"],
                "levels": [float(level) for level in levels],
                "closed": {int(index) for index in closed},
                "initial_lot": float(row["initial_lot"] or 0),
            }
        return plans

    def save_partial_plan(self, ticket: int, plan: dict) -> None:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO partial_close_plans(ticket, direction, levels, closed, initial_lot, updated_at)
                VALUES(?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(ticket) DO UPDATE SET
                    direction = excluded.direction,
                    levels = excluded.levels,
                    closed = excluded.closed,
                    initial_lot = excluded.initial_lot,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (
                    int(ticket),
                    plan["direction"],
                    json.dumps(list(plan["levels"])),
                    json.dumps(sorted(int(index) for index in plan["closed"])),
                    float(plan.get("initial_lot") or 0),
                ),
            )
            self._conn.commit()

    def delete_partial_plan(self, ticket: int) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM partial_close_plans WHERE ticket = ?", (int(ticket),))
            self._conn.commit()

    def store_smart(self, plan):
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO smart_scalps VALUES (?, ?, ?, ?)",
                (plan.signal_id, plan.channel, plan.model_dump_json(), int(not plan.finished)),
            )

    def smart_states(self, active_only=True):
        query = "SELECT state FROM smart_scalps "
        query += "WHERE active = 1" if active_only else "ORDER BY signal_id DESC LIMIT 20"
        with self._lock:
            return [r[0] for r in self._conn.execute(query)]
