"""Plain-text Telegram alerts. No network and no settings."""

from __future__ import annotations


RETCODE_MEANING = {
    10004: "Requote",
    10006: "Rejected",
    10008: "Order placed",
    10009: "Done",
    10010: "Partially filled",
    10013: "Invalid request",
    10014: "Invalid volume",
    10015: "Invalid price",
    10016: "Invalid stops",
    10017: "Trading disabled",
    10018: "Market closed",
    10019: "Not enough money",
    10020: "Price changed",
    10021: "No quotes",
    10025: "No changes",
    10026: "Autotrading disabled by server",
    10027: "Autotrading disabled",
    10028: "Order locked",
    10029: "Frozen",
    10030: "Invalid fill",
    10031: "No connection",
    10032: "Only real accounts",
    10033: "Order limit reached",
    10034: "Volume limit reached",
    10035: "Invalid order",
    10036: "Position already closed",
    10038: "Invalid close volume",
    10040: "Position limit reached",
    10041: "Reject cancel",
    10042: "Long only",
    10043: "Short only",
    10044: "Close only",
    10045: "FIFO close",
}

HELP_TEXT = "\n".join(
    [
        "ℹ️ Commands",
        "/status, status, report, or /report — full snapshot (account, today, open trades, pending, recent signals)",
        "/positions — open positions for this copier",
        "/pause — stop copying",
        "/resume — start copying",
        "/help — this list",
    ]
)


def num(value) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "—"
    text = f"{number:.8f}".rstrip("0").rstrip(".")
    return text or "0"


def money(value) -> str:
    try:
        return f"{float(value):+.2f}"
    except (TypeError, ValueError):
        return "—"


def snippet(text: str | None, limit: int = 140) -> str:
    compact = " ".join((text or "").split())
    if len(compact) <= limit:
        return compact
    return compact[: limit - 1] + "…"


def channel_name(name) -> str:
    text = str(name or "").strip()
    return text or "unknown channel"


def retcode_text(code) -> str:
    if code is None or code == "":
        return "no retcode (terminal did not answer)"
    try:
        number = int(code)
    except (TypeError, ValueError):
        return str(code)
    meaning = RETCODE_MEANING.get(number, "Unknown")
    return f"{number} ({meaning})"


def _header(emoji: str, title: str, channel) -> str:
    return f"{emoji} {title} · {channel_name(channel)}"


def _levels(sl, tps) -> str:
    if isinstance(tps, (list, tuple)):
        tp_text = ", ".join(num(level) for level in tps) if tps else "—"
    else:
        tp_text = num(tps)
    return f"SL {num(sl)} · TP {tp_text}"


def format_filled(
    *,
    channel,
    symbol,
    direction,
    price,
    sl,
    orders: list[dict],
    pending: bool = False,
) -> str:
    title = "Pending filled" if pending else "Filled"
    lines = [
        _header("✅", title, channel),
        f"{symbol} {direction} @ {num(price)}",
        f"SL {num(sl)}",
    ]
    shown = [order for order in orders if order.get("success")] or list(orders)
    for order in shown:
        ticket = order.get("ticket") or "—"
        lines.append(
            f"TP {num(order.get('tp'))} · lot {num(order.get('lot'))} · #{ticket}"
        )
    return "\n".join(lines)


def format_pending_waiting(
    *,
    channel,
    symbol,
    direction,
    entry_low,
    entry_high,
    sl,
    tps,
    live_price,
    until: str,
    lots: list[float] | None = None,
) -> str:
    lot_line = ""
    if lots:
        if len(set(lots)) == 1:
            lot_line = f"Lot {num(lots[0])}"
        else:
            lot_line = "Lots " + ", ".join(num(lot) for lot in lots)
    lines = [
        _header("⏳", "Waiting", channel),
        f"{symbol} {direction}",
        f"Entry {num(entry_low)}–{num(entry_high)} · live {num(live_price)}",
        _levels(sl, tps),
    ]
    if lot_line:
        lines.append(lot_line)
    lines.append(f"Until {until} · ticket —")
    return "\n".join(lines)


def format_pending_expired(*, channel, symbol, direction, sl, tps, reason: str) -> str:
    return "\n".join(
        [
            _header("⌛", "Pending expired", channel),
            f"{symbol} {direction}",
            _levels(sl, tps),
            reason,
        ]
    )


def format_close(
    *,
    kind: str,
    channel,
    symbol,
    direction,
    lot,
    price,
    sl,
    tp,
    ticket,
    pnl,
) -> str:
    emoji = "🎯" if kind == "tp" else "🛑"
    title = "TP hit" if kind == "tp" else "SL hit"
    return "\n".join(
        [
            _header(emoji, title, channel),
            f"{symbol} {direction} lot {num(lot)} @ {num(price)}",
            f"SL {num(sl)} · TP {num(tp)} · #{ticket}",
            f"P/L {money(pnl)}",
        ]
    )


def format_stop_moved(*, kind: str, channel, symbol, direction, ticket, sl, tp) -> str:
    if kind == "trail":
        emoji, title = "📈", "Trailing SL"
    else:
        emoji, title = "🔒", "Break-even"
    return "\n".join(
        [
            _header(emoji, title, channel),
            f"{symbol} {direction} · #{ticket}",
            f"SL → {num(sl)} · TP {num(tp)}",
        ]
    )


def format_partial_close(*, channel, symbol, direction, lot, price, sl, tp, ticket) -> str:
    return "\n".join(
        [
            _header("✂️", "Partial close", channel),
            f"{symbol} {direction} lot {num(lot)} @ {num(price)}",
            f"SL {num(sl)} · TP {num(tp)} · #{ticket}",
        ]
    )


def format_order_failures(*, channel, symbol, direction, price, sl, failures: list[dict]) -> str:
    lines = [
        _header("❌", "Order rejected", channel),
        f"{symbol} {direction} @ {num(price)}",
        f"SL {num(sl)}",
    ]
    for failure in failures:
        lines.append(
            f"TP {num(failure.get('tp'))} · lot {num(failure.get('lot'))} · "
            f"#{failure.get('ticket') or '—'} · {retcode_text(failure.get('retcode'))}"
        )
        comment = str(failure.get("comment") or "").strip()
        if comment:
            lines.append(comment)
    return "\n".join(lines)


def format_order_rejected(*, channel, symbol, direction, price, sl, reason: str) -> str:
    return "\n".join(
        [
            _header("❌", "Order rejected", channel),
            f"{symbol} {direction} @ {num(price)}",
            f"SL {num(sl)}",
            reason,
        ]
    )


def format_not_parsed(*, channel, reason: str, raw_text: str) -> str:
    return "\n".join(
        [
            _header("⚠️", "Not parsed", channel),
            reason,
            f"“{snippet(raw_text)}”",
        ]
    )


def format_skipped(*, channel, reason: str, raw_text: str, symbol=None, direction=None) -> str:
    lines = [_header("🚫", "Skipped", channel)]
    if symbol and direction:
        lines.append(f"{symbol} {direction}")
    lines.append(reason)
    lines.append(f"“{snippet(raw_text)}”")
    return "\n".join(lines)


def format_scalp_setup(*, channel, direction, symbol, until, raw_text: str) -> str:
    lines = [
        _header("⚡", "Scalp setup", channel),
        f"{symbol or '?'} {direction or '?'}",
        f"Waiting for levels · expires {until}",
        f"“{snippet(raw_text)}”",
    ]
    return "\n".join(lines)


def format_scalp_skipped(*, channel, symbol, direction, live_price, reason: str) -> str:
    return "\n".join(
        [
            _header("⚡", "Scalp skipped", channel),
            f"{symbol} {direction} · live {num(live_price)}",
            reason,
        ]
    )


def format_scalp_breakeven(*, channel, symbol, direction, count: int, reason: str) -> str:
    return "\n".join(
        [
            _header("⚡", "Scalp break-even", channel),
            f"{symbol} {direction} · {count} position(s)",
            "SL → entry on all legs (positions kept open)",
            reason,
        ]
    )


def format_status(
    *,
    mt5_connected: bool,
    telegram_running: bool,
    telegram_ready: bool,
    copier_running: bool,
    balance: float,
    equity: float,
    pnl: float,
    open_count: int,
) -> str:
    if telegram_running and telegram_ready:
        telegram = "listening"
    elif telegram_running:
        telegram = "connecting"
    else:
        telegram = "down"
    return "\n".join(
        [
            "📡 Status",
            f"MT5: {'connected' if mt5_connected else 'disconnected'}",
            f"Telegram: {telegram}",
            f"Copier: {'running' if copier_running else 'paused'}",
            f"Balance: {float(balance):.2f}",
            f"Equity: {float(equity):.2f}",
            f"P/L today: {money(pnl)}",
            f"Open (this app): {open_count}",
        ]
    )


def format_positions(rows: list[dict]) -> str:
    if not rows:
        return "📌 Positions\nNo open copier positions."
    lines = ["📌 Positions"]
    for row in rows:
        direction = "BUY" if int(row.get("type") or 0) == 0 else "SELL"
        lines.append(
            f"#{row.get('ticket')} {row.get('symbol')} {direction} "
            f"lot {num(row.get('volume'))} @ {num(row.get('price_open'))}"
        )
        lines.append(
            f"SL {num(row.get('sl'))} · TP {num(row.get('tp'))} · P/L {money(row.get('profit'))}"
        )
    return "\n".join(lines)


def format_test() -> str:
    return "🧪 Test alert\nTelegram alerts are reaching this chat."
