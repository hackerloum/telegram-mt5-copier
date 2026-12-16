"""Full phone snapshot. Formatting is pure; collecting live data is separate."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

_ZONE_UNSET = object()
_zone_cache: object = _ZONE_UNSET
TELEGRAM_SAFE_LIMIT = 3900
POSITION_CAP = 8
SIGNAL_CAP = 5
ERROR_CAP = 8

_UNPARSED_MARKERS = (
    "parse failed",
    "not a trading signal",
    "not parsed",
    "no buy or sell",
    "classified as non-signal",
    "message too short",
    "invalid direction",
    "empty symbol",
)

_started_at: datetime | None = None
_last_report_at: datetime | None = None


def note_process_start(when: datetime | None = None) -> None:
    global _started_at
    if _started_at is None:
        _started_at = _aware(when or datetime.now(timezone.utc))


def process_started_at() -> datetime | None:
    return _started_at


def last_report_at() -> datetime | None:
    return _last_report_at


def mark_report_sent(when: datetime | None = None) -> None:
    global _last_report_at
    _last_report_at = _aware(when or datetime.now(timezone.utc))


def is_full_report(text: str) -> bool:
    """True for a bare status/report word, or /status and /report (any case)."""
    raw = (text or "").strip()
    if not raw:
        return False
    parts = raw.split()
    token = parts[0].split("@", 1)[0].lower()
    if token in {"/status", "/report"}:
        return True
    return len(parts) == 1 and token in {"status", "report"}


def signal_outcome(status: str, validation: str = "", error: str = "") -> tuple[str, str]:
    state = (status or "").strip().lower()
    reason = (error or validation or "").strip()
    blob = f"{validation} {error}".lower()
    if state == "success":
        return "executed", ""
    if state == "partial_success":
        return "partial", reason
    if state == "pending_entry":
        return "waiting", reason
    if state == "cancelled":
        return "cancelled", reason
    if any(marker in blob for marker in _UNPARSED_MARKERS):
        return "unparsed", reason or "not parsed"
    return "skipped", reason or "rejected"


def format_full_report(snapshot: dict) -> list[str]:
    """One or more Telegram messages. Each stays under the message limit."""
    now, place = _local_now(snapshot.get("now"))
    sections = [
        _header(snapshot, now, place),
        _connections(snapshot),
        _account(snapshot),
        _today(snapshot),
        _positions(snapshot),
        _pending(snapshot),
        _signals(snapshot),
        _errors(snapshot),
    ]
    return pack_sections(sections, TELEGRAM_SAFE_LIMIT)


def pack_sections(sections: list[str], limit: int = TELEGRAM_SAFE_LIMIT) -> list[str]:
    messages: list[str] = []
    current: list[str] = []
    size = 0
    for section in sections:
        block = (section or "").strip("\n")
        if not block:
            continue
        if len(block) > limit:
            if current:
                messages.append("\n\n".join(current))
                current, size = [], 0
            messages.extend(_split_lines(block, limit))
            continue
        extra = len(block) + (2 if current else 0)
        if current and size + extra > limit:
            messages.append("\n\n".join(current))
            current = [block]
            size = len(block)
        else:
            current.append(block)
            size += extra
    if current:
        messages.append("\n\n".join(current))
    if len(messages) <= 1:
        return messages or [""]
    total = len(messages)
    marked = []
    for index, message in enumerate(messages, 1):
        suffix = f"\n({index}/{total})"
        room = 4096 - len(suffix)
        if len(message) > room:
            message = message[: room - 1] + "…"
        marked.append(message + suffix)
    return marked


def collect_snapshot() -> dict:
    """Read the running app. Missing MT5 data is left empty instead of raising."""
    from server.deps import BASE_DIR, database, mt5, settings, telegram
    from server.routes.copier import _copier_should_run
    from app.services.updater import local_version

    now = datetime.now(timezone.utc)
    today = now.astimezone().date()
    note_process_start(now)
    risk = settings.all_risk_settings()
    previous = last_report_at()
    window_start = previous or (now - timedelta(hours=1))
    window_label = "since the last report" if previous else "in the last hour"

    account = None
    mt5_connected = bool(getattr(mt5, "connected", False))
    if mt5_connected:
        try:
            account = mt5.account_info()
        except Exception:
            account = None
            mt5_connected = False
    if account is None:
        mt5_connected = False

    closed, source = _closed_pnl(mt5, database, mt5_connected)
    stats = database.stats_since(today)
    loss_used = max(0.0, -float(closed or 0.0))
    balance = float(account.get("balance") or 0.0) if account else None
    drawdown_percent = float(risk.get("drawdown_pause_percent") or 0.0)
    drawdown_limit = None
    if drawdown_percent > 0 and balance and balance > 0:
        drawdown_limit = balance * drawdown_percent / 100.0
    risk_cap = float(risk.get("max_daily_risk") or 0.0)
    risk_used, risk_note = (None, "")
    if risk_cap > 0:
        risk_used, risk_note = _risk_used(database, mt5, today, mt5_connected)

    positions = []
    positions_unavailable = not mt5_connected
    if mt5_connected:
        try:
            positions = list(mt5.app_positions() or [])
        except Exception:
            positions = []
            positions_unavailable = True

    latest = database.recent_signals(1)
    last_signal = dict(latest[0]) if latest else None
    pending_rows = [dict(row) for row in database.pending_signals()]
    signal_rows = [dict(row) for row in database.recent_signals(SIGNAL_CAP)]
    since_text = window_start.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    error_rows = [dict(row) for row in database.recent_errors(since_text, ERROR_CAP)]

    snapshot = {
        "now": now,
        "version": local_version(BASE_DIR) or "unknown",
        "copier_running": bool(_copier_should_run),
        "kill_switch": bool(risk.get("kill_switch")),
        "started_at": process_started_at(),
        "mt5_connected": mt5_connected,
        "mt5_error": str(getattr(mt5, "last_error", "") or ""),
        "telegram_running": bool(getattr(telegram, "running", False)),
        "telegram_ready": bool(getattr(telegram, "ready", False)),
        "telegram_error": str(getattr(telegram, "last_error", "") or ""),
        "last_signal_at": _parse_time(last_signal.get("created_at") if last_signal else None),
        "last_signal_channel": (last_signal or {}).get("telegram_channel"),
        "account": account,
        "closed_pnl": closed,
        "closed_pnl_source": source,
        "trade_count": int(stats.get("trade_count") or 0),
        "wins": int(stats.get("wins") or 0),
        "losses": int(stats.get("losses") or 0),
        "daily_loss_limit": float(risk.get("daily_loss_limit") or 0.0),
        "daily_loss_used": loss_used,
        "drawdown_percent": drawdown_percent,
        "drawdown_limit": drawdown_limit,
        "drawdown_used": loss_used,
        "max_daily_risk": risk_cap,
        "risk_used": risk_used,
        "risk_note": risk_note,
        "positions": positions,
        "positions_unavailable": positions_unavailable,
        "pending": [
            {
                "channel": row.get("telegram_channel"),
                "summary": row.get("parsed_signal") or row.get("raw_text") or "",
                "at": _parse_time(row.get("created_at")),
            }
            for row in pending_rows
        ],
        "signals": [
            _signal_line(row) for row in signal_rows
        ],
        "errors": [
            {
                "at": _parse_time(row.get("created_at")),
                "context": row.get("context") or "",
                "message": row.get("message") or "",
            }
            for row in error_rows
        ],
        "error_window": window_label,
    }
    mark_report_sent(now)
    return snapshot


def _signal_line(row: dict) -> dict:
    outcome, reason = signal_outcome(
        str(row.get("status") or ""),
        str(row.get("validation_result") or ""),
        str(row.get("error_reason") or ""),
    )
    summary = row.get("parsed_signal") or row.get("raw_text") or ""
    return {
        "at": _parse_time(row.get("created_at")),
        "outcome": outcome,
        "channel": row.get("telegram_channel"),
        "summary": summary,
        "reason": reason,
    }


def _closed_pnl(mt5, database, connected: bool) -> tuple[float, str]:
    if connected:
        try:
            live = mt5.today_realized_pnl()
        except Exception:
            live = None
        if live is not None:
            return float(live), "mt5"
    return float(database.todays_local_pnl() or 0.0), "local"


def _risk_used(database, mt5, day, connected: bool) -> tuple[float | None, str]:
    from app.services.order_safety import money_risk

    if not connected:
        return None, "MT5 is down, so today's risk was not priced"
    total = 0.0
    missing = 0
    for trade in database.trades_opened_on(day):
        info = None
        try:
            info = mt5.symbol_info(trade["symbol"])
        except Exception:
            info = None
        if not info:
            missing += 1
            continue
        part = money_risk(
            float(trade["entry"] or 0.0),
            float(trade["sl"] or 0.0),
            float(trade["lot"] or 0.0),
            float(info.get("trade_tick_value") or 0.0),
            float(info.get("trade_tick_size") or 0.0),
        )
        if part is None:
            missing += 1
            continue
        total += part
    note = f"{missing} trade(s) could not be priced" if missing else ""
    return total, note


def _header(snapshot: dict, now: datetime, place: str) -> str:
    version = snapshot.get("version") or "unknown"
    copier = "running" if snapshot.get("copier_running") else "paused"
    kill = "ON" if snapshot.get("kill_switch") else "off"
    up = _uptime(snapshot.get("started_at"), snapshot.get("now"))
    return "\n".join(
        [
            f"📋 Report · {now.strftime('%d %b %H:%M')} {place}",
            f"v{version} · copier {copier} · kill switch {kill}",
            f"Up {up}",
        ]
    )


def _connections(snapshot: dict) -> str:
    if snapshot.get("mt5_connected"):
        mt5_line = "MT5: connected"
    else:
        detail = snapshot.get("mt5_error") or "terminal not logged in"
        mt5_line = f"MT5: down ({detail})"
    if snapshot.get("telegram_running") and snapshot.get("telegram_ready"):
        telegram_line = "Telegram: listening"
    elif snapshot.get("telegram_running"):
        telegram_line = "Telegram: connecting"
    else:
        detail = snapshot.get("telegram_error") or "listener stopped"
        telegram_line = f"Telegram: down ({detail})"
    last = _clock(snapshot.get("last_signal_at"))
    channel = snapshot.get("last_signal_channel") or ""
    last_line = f"Last signal: {last}" + (f" · {channel}" if channel else "")
    if snapshot.get("last_signal_at") is None:
        last_line = "Last signal: none logged"
    return "\n".join(["Connections", mt5_line, telegram_line, last_line])


def _account(snapshot: dict) -> str:
    account = snapshot.get("account")
    if not account:
        return "Account\nMT5 is down — balance, equity, floating P/L, and margin were not read."
    margin = account.get("margin_level")
    try:
        margin_value = float(margin) if margin is not None else None
    except (TypeError, ValueError):
        margin_value = None
    if margin_value is None:
        margin_line = "Margin level: —"
    elif margin_value <= 0:
        margin_line = "Margin level: no margin in use"
    else:
        margin_line = f"Margin level: {margin_value:.0f}%"
    return "\n".join(
        [
            "Account",
            f"Balance {_plain(account.get('balance'))}",
            f"Equity {_plain(account.get('equity'))}",
            f"Floating P/L {_signed(account.get('profit'))}",
            margin_line,
        ]
    )


def _today(snapshot: dict) -> str:
    source = snapshot.get("closed_pnl_source")
    closed = f"Closed P/L {_signed(snapshot.get('closed_pnl'))}"
    if source == "local":
        closed += " (local log; MT5 history was not read)"
    trades = (
        f"Trades {int(snapshot.get('trade_count') or 0)} · "
        f"wins {int(snapshot.get('wins') or 0)} · "
        f"losses {int(snapshot.get('losses') or 0)}"
    )
    return "\n".join(
        [
            "Today",
            closed,
            trades,
            _limit_line(
                "Daily loss",
                snapshot.get("daily_loss_used"),
                snapshot.get("daily_loss_limit"),
                off_label="Daily loss limit: off",
            ),
            _drawdown_line(snapshot),
            _risk_line(snapshot),
        ]
    )


def _positions(snapshot: dict) -> str:
    if snapshot.get("positions_unavailable"):
        return "Open positions\nMT5 is down — open copier positions were not read."
    rows = list(snapshot.get("positions") or [])
    if not rows:
        return "Open positions\nNone for this copier."
    shown = rows[:POSITION_CAP]
    lines = [f"Open positions ({len(rows)})"]
    floating = 0.0
    for row in rows:
        try:
            floating += float(row.get("profit") or 0.0)
        except (TypeError, ValueError):
            pass
    for row in shown:
        direction = "BUY" if int(row.get("type") or 0) == 0 else "SELL"
        lines.append(
            f"#{row.get('ticket')} {row.get('symbol')} {direction} "
            f"lot {_num(row.get('volume'))} @ {_num(row.get('price_open'))}"
        )
        lines.append(
            f"SL {_num(row.get('sl'))} · TP {_num(row.get('tp'))} · P/L {_signed(row.get('profit'))}"
        )
    if len(rows) > POSITION_CAP:
        lines.append(f"and {len(rows) - POSITION_CAP} more")
    lines.append(f"Floating on these positions {_signed(floating)}")
    return "\n".join(lines)


def _pending(snapshot: dict) -> str:
    rows = list(snapshot.get("pending") or [])
    if not rows:
        return "Waiting\nNone."
    lines = [f"Waiting ({len(rows)})"]
    for row in rows[:SIGNAL_CAP]:
        when = _clock(row.get("at"))
        channel = row.get("channel") or "unknown channel"
        lines.append(f"{when} · {channel}")
        lines.append(_clip(row.get("summary") or "", 90))
    if len(rows) > SIGNAL_CAP:
        lines.append(f"and {len(rows) - SIGNAL_CAP} more")
    return "\n".join(lines)


def _signals(snapshot: dict) -> str:
    rows = list(snapshot.get("signals") or [])
    if not rows:
        return "Last signals\nNone logged."
    lines = ["Last signals"]
    for row in rows[:SIGNAL_CAP]:
        when = _clock(row.get("at"))
        channel = row.get("channel") or "unknown channel"
        lines.append(f"{when} {row.get('outcome')} · {channel}")
        lines.append(_clip(row.get("summary") or "", 90))
        reason = (row.get("reason") or "").strip()
        if reason and row.get("outcome") in {"skipped", "unparsed", "partial", "cancelled", "waiting"}:
            lines.append(_clip(reason, 140))
    return "\n".join(lines)


def _errors(snapshot: dict) -> str:
    window = snapshot.get("error_window") or "in the last hour"
    rows = list(snapshot.get("errors") or [])
    if not rows:
        return f"Recent errors\nNone {window}."
    lines = [f"Recent errors ({window})"]
    for row in rows[:ERROR_CAP]:
        when = _clock(row.get("at"))
        context = row.get("context") or "error"
        lines.append(f"{when} {context}: {_clip(row.get('message') or '', 160)}")
    return "\n".join(lines)


def _limit_line(label: str, used, limit, off_label: str) -> str:
    try:
        cap = float(limit or 0.0)
    except (TypeError, ValueError):
        cap = 0.0
    if cap <= 0:
        return off_label
    return f"{label}: {_plain(used)} used of {_plain(cap)}"


def _drawdown_line(snapshot: dict) -> str:
    try:
        percent = float(snapshot.get("drawdown_percent") or 0.0)
    except (TypeError, ValueError):
        percent = 0.0
    if percent <= 0:
        return "Drawdown pause: off"
    limit = snapshot.get("drawdown_limit")
    if limit is None:
        return f"Drawdown pause: {percent:g}% (balance unavailable, MT5 is down)"
    return (
        f"Drawdown: {_plain(snapshot.get('drawdown_used'))} used of {_plain(limit)} "
        f"({percent:g}% of balance)"
    )


def _risk_line(snapshot: dict) -> str:
    try:
        cap = float(snapshot.get("max_daily_risk") or 0.0)
    except (TypeError, ValueError):
        cap = 0.0
    if cap <= 0:
        return "Max risk today: off"
    used = snapshot.get("risk_used")
    if used is None:
        return f"Max risk today: cap {_plain(cap)} ({snapshot.get('risk_note') or 'not priced'})"
    left = cap - float(used)
    line = f"Max risk today: {_plain(used)} used · {_plain(left)} left of {_plain(cap)}"
    note = snapshot.get("risk_note") or ""
    if note:
        line = f"{line} · {note}"
    return line


def _split_lines(block: str, limit: int) -> list[str]:
    parts: list[str] = []
    chunk: list[str] = []
    size = 0
    for line in block.split("\n"):
        if len(line) > limit:
            line = line[: limit - 1] + "…"
        extra = len(line) + (1 if chunk else 0)
        if chunk and size + extra > limit:
            parts.append("\n".join(chunk))
            chunk = [line]
            size = len(line)
        else:
            chunk.append(line)
            size += extra
    if chunk:
        parts.append("\n".join(chunk))
    return parts


def _uptime(started, now) -> str:
    start = _aware(started) if started else None
    moment = _aware(now) if now else None
    if start is None or moment is None:
        return "unknown"
    seconds = int((moment - start).total_seconds())
    if seconds < 0:
        seconds = 0
    days, rem = divmod(seconds, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, _secs = divmod(rem, 60)
    if days:
        return f"{days}d {hours}h"
    if hours:
        return f"{hours}h {minutes}m"
    if minutes:
        return f"{minutes}m"
    return f"{seconds}s"


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if not isinstance(value, datetime):
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def _zone():
    """Europe/Rome when the machine has timezone data. None on a bare Windows install."""
    global _zone_cache
    if _zone_cache is not _ZONE_UNSET:
        return _zone_cache
    try:
        from zoneinfo import ZoneInfo

        _zone_cache = ZoneInfo("Europe/Rome")
    except Exception:
        _zone_cache = None
    return _zone_cache


def _local_now(value) -> tuple[datetime, str]:
    moment = _aware(value) or datetime.now(timezone.utc)
    zone = _zone()
    if zone is None:
        return moment.astimezone(timezone.utc), "UTC"
    return moment.astimezone(zone), "Rome"


def _parse_time(value) -> datetime | None:
    if isinstance(value, datetime):
        return _aware(value)
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace(" ", "T"))
    except ValueError:
        return None
    return _aware(parsed)


def _clock(value) -> str:
    moment = _parse_time(value) if not isinstance(value, datetime) else _aware(value)
    if moment is None:
        return "—"
    zone = _zone()
    if zone is None:
        return moment.astimezone(timezone.utc).strftime("%d %b %H:%M")
    return moment.astimezone(zone).strftime("%d %b %H:%M")


def _plain(value) -> str:
    try:
        return f"{float(value):,.2f}"
    except (TypeError, ValueError):
        return "—"


def _signed(value) -> str:
    try:
        return f"{float(value):+,.2f}"
    except (TypeError, ValueError):
        return "—"


def _num(value) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "—"
    text = f"{number:.8f}".rstrip("0").rstrip(".")
    return text or "0"


def _clip(text: str, limit: int) -> str:
    compact = " ".join(str(text or "").split())
    if len(compact) <= limit:
        return compact
    return compact[: limit - 1] + "…"
