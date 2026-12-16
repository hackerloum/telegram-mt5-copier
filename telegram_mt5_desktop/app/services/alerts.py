"""Phone-alert hooks. Call these from trading and background loops.

Sending is queued, so a hook returns without waiting on Telegram. A hook
that fails is logged and does not change the trade.
"""

from __future__ import annotations

import logging

from app.services.alert_format import (
    format_close,
    format_filled,
    format_not_parsed,
    format_order_failures,
    format_order_rejected,
    format_partial_close,
    format_pending_expired,
    format_pending_waiting,
    format_scalp_breakeven,
    format_scalp_setup,
    format_scalp_skipped,
    format_skipped,
    format_stop_moved,
)
from app.services.heartbeat import Heartbeat
from app.services.position_monitor import closing_events

logger = logging.getLogger("telegram_mt5_copier.alerts")

_notifier = None
_poller = None
_heartbeat = Heartbeat()
_kill_primed = False
_kill_on = False


def bind(service) -> None:
    global _notifier
    _notifier = service


def _service():
    if _notifier is not None:
        return _notifier
    from server.deps import notifications

    return notifications


def emit(kind: str | None, message: str, dedupe_key: str | None = None) -> bool:
    try:
        return bool(_service().send(message, kind=kind, dedupe_key=dedupe_key))
    except Exception:
        logger.exception("Alert emit failed")
        return False


def _trade(ticket):
    try:
        from server.deps import database

        return database.trade_by_ticket(int(ticket))
    except Exception:
        logger.exception("Could not look up trade %s for an alert", ticket)
        return None


def _direction(position: dict, trade=None) -> str:
    if trade is not None:
        try:
            text = trade["direction"]
            if text:
                return str(text)
        except (KeyError, IndexError, TypeError):
            pass
    return "BUY" if int(position.get("type") or 0) == 0 else "SELL"


def _channel(trade, fallback=None):
    if trade is not None:
        try:
            if trade["channel"]:
                return trade["channel"]
        except (KeyError, IndexError, TypeError):
            pass
    return fallback


def orders_placed(signal, price, orders: list[dict], from_pending: bool = False) -> None:
    ok = [order for order in orders if order.get("success")]
    bad = [order for order in orders if not order.get("success")]
    if ok:
        kind = "alert_pending_filled" if from_pending else "alert_order_filled"
        emit(
            kind,
            format_filled(
                channel=signal.source_channel,
                symbol=signal.symbol,
                direction=signal.direction,
                price=price,
                sl=signal.sl,
                orders=orders,
                pending=from_pending,
            ),
        )
    if bad:
        emit(
            "alert_order_failed",
            format_order_failures(
                channel=signal.source_channel,
                symbol=signal.symbol,
                direction=signal.direction,
                price=price,
                sl=signal.sl,
                failures=bad,
            ),
        )


def order_rejected(signal, price, reason: str) -> None:
    emit(
        "alert_order_failed",
        format_order_rejected(
            channel=signal.source_channel,
            symbol=signal.symbol,
            direction=signal.direction,
            price=price,
            sl=signal.sl,
            reason=reason,
        ),
        dedupe_key=f"order-rejected:{signal.source_channel}:{reason}",
    )


def pending_waiting(signal, live_price, expires_at, reason: str, lots=None) -> None:
    until = expires_at.strftime("%H:%M") if hasattr(expires_at, "strftime") else str(expires_at)
    emit(
        "alert_pending_placed",
        format_pending_waiting(
            channel=signal.source_channel,
            symbol=signal.symbol,
            direction=signal.direction,
            entry_low=signal.entry_low,
            entry_high=signal.entry_high,
            sl=signal.sl,
            tps=signal.tp_levels or [signal.tp],
            live_price=live_price,
            until=until,
            lots=list(lots) if lots else None,
        ),
    )


def pending_expired(signal, reason: str) -> None:
    emit(
        "alert_pending_expired",
        format_pending_expired(
            channel=signal.source_channel,
            symbol=signal.symbol,
            direction=signal.direction,
            sl=signal.sl,
            tps=signal.tp_levels or [signal.tp],
            reason=reason,
        ),
    )


def parse_failed(channel, raw_text: str, reason: str) -> None:
    emit(
        "alert_parse_failed",
        format_not_parsed(channel=channel, reason=reason, raw_text=raw_text),
        dedupe_key=f"parse:{channel}:{reason}:{_short(raw_text)}",
    )


def risk_skipped(channel, raw_text: str, reason: str, symbol=None, direction=None) -> None:
    emit(
        "alert_risk_skip",
        format_skipped(
            channel=channel,
            reason=reason,
            raw_text=raw_text,
            symbol=symbol,
            direction=direction,
        ),
        dedupe_key=f"skip:{channel}:{reason}:{_short(raw_text)}",
    )


def breakeven_moved(position: dict, new_sl: float) -> None:
    _stop_moved("be", "alert_breakeven", position, new_sl)


def scalp_setup(channel, direction, symbol, expires_at, raw_text: str) -> None:
    until = expires_at.strftime("%H:%M") if hasattr(expires_at, "strftime") else str(expires_at)
    emit(
        "alert_lifecycle",
        format_scalp_setup(
            channel=channel,
            direction=direction,
            symbol=symbol,
            until=until,
            raw_text=raw_text,
        ),
        dedupe_key=f"scalp-setup:{channel}:{direction}:{symbol}:{until}",
    )


def scalp_waiting(signal, live_price, expires_at) -> None:
    until = expires_at.strftime("%H:%M") if hasattr(expires_at, "strftime") else str(expires_at)
    emit(
        "alert_pending_placed",
        "\n".join(
            [
                f"⚡ Scalp waiting · {signal.source_channel or ''}".strip(),
                f"{signal.symbol} {signal.direction} · live {live_price:g}",
                f"Zone {signal.entry_low:g}–{signal.entry_high:g} · until {until}",
            ]
        ),
    )


def scalp_entered(signal, price, orders: list[dict]) -> None:
    tickets = [
        str(order.get("ticket"))
        for order in orders
        if order.get("success") and order.get("ticket")
    ]
    emit(
        "alert_order_filled",
        "\n".join(
            [
                f"⚡ Scalp entered · {signal.source_channel or ''}".strip(),
                f"{signal.symbol} {signal.direction} @ {price:g}",
                f"SL {signal.sl:g} · tickets {', '.join(tickets) or '—'}",
            ]
        ),
    )


def scalp_skipped(signal, live_price, reason: str) -> None:
    emit(
        "alert_risk_skip",
        format_scalp_skipped(
            channel=signal.source_channel,
            symbol=signal.symbol,
            direction=signal.direction,
            live_price=live_price,
            reason=reason,
        ),
        dedupe_key=f"scalp-skip:{signal.source_channel}:{reason}",
    )


def scalp_breakeven(channel, symbol, direction, count: int, reason: str) -> None:
    emit(
        "alert_breakeven",
        format_scalp_breakeven(
            channel=channel,
            symbol=symbol,
            direction=direction,
            count=count,
            reason=reason,
        ),
        dedupe_key=f"scalp-be:{channel}:{symbol}:{count}:{_short(reason)}",
    )


def trailing_moved(position: dict, new_sl: float) -> None:
    _stop_moved("trail", "alert_trailing", position, new_sl)


def _stop_moved(kind: str, toggle: str, position: dict, new_sl: float) -> None:
    ticket = int(position.get("ticket") or 0)
    trade = _trade(ticket)
    emit(
        toggle,
        format_stop_moved(
            kind=kind,
            channel=_channel(trade),
            symbol=position.get("symbol") or (trade["symbol"] if trade is not None else ""),
            direction=_direction(position, trade),
            ticket=ticket,
            sl=new_sl,
            tp=position.get("tp"),
        ),
        dedupe_key=f"{kind}:{ticket}:{new_sl:.5f}",
    )


def partial_close(position: dict, ticket: int, volume: float, level: float, direction: str) -> None:
    trade = _trade(ticket)
    emit(
        "alert_partial_close",
        format_partial_close(
            channel=_channel(trade),
            symbol=position.get("symbol") or "",
            direction=direction,
            lot=volume,
            price=level,
            sl=position.get("sl"),
            tp=level,
            ticket=ticket,
        ),
    )


def partial_close_failed(position: dict, ticket: int, result: dict) -> None:
    emit(
        "alert_order_failed",
        "\n".join(
            [
                "❌ Partial close rejected",
                f"{position.get('symbol') or ''} · #{ticket}",
                str(result.get("comment") or result.get("retcode") or "rejected"),
            ]
        ),
        dedupe_key=f"partial-fail:{ticket}:{result.get('retcode')}",
    )


def report_closes(deals: list[dict]) -> None:
    try:
        from server.deps import database
    except Exception:
        logger.exception("Close alerts skipped; database is unavailable")
        return
    raw = database.get_setting("alert_last_deal_ticket")
    last = None if raw is None or str(raw).strip() == "" else int(raw)
    events, watermark = closing_events(deals, last)
    if raw is None or str(watermark) != str(raw):
        database.set_setting("alert_last_deal_ticket", str(watermark))
    for event in events:
        trade = None
        if event["position_id"]:
            trade = _trade(event["position_id"])
        channel = _channel(trade)
        symbol = event["symbol"]
        direction = event["direction"]
        sl = None
        tp = None
        lot = event["volume"]
        if trade is not None:
            symbol = trade["symbol"] or symbol
            direction = trade["direction"] or direction
            sl = trade["sl"]
            tp = trade["tp"]
            lot = trade["lot"] or lot
        kind = "alert_tp_hit" if event["kind"] == "tp" else "alert_sl_hit"
        emit(
            kind,
            format_close(
                kind=event["kind"],
                channel=channel,
                symbol=symbol,
                direction=direction,
                lot=lot,
                price=event["price"],
                sl=sl,
                tp=tp,
                ticket=event["position_id"] or event["deal_ticket"],
                pnl=event["pnl"],
            ),
        )


def mt5_down() -> bool:
    return emit(
        "alert_mt5_status",
        "🔴 MT5 disconnected\nOpen MetaTrader on the VPS and log in. "
        "No trades will be placed until it is back.",
        dedupe_key="mt5-down",
    )


def mt5_up() -> bool:
    return emit(
        "alert_mt5_status",
        "🟢 MT5 connected\nThe terminal is logged in again.",
        dedupe_key="mt5-up",
    )


def telegram_down(detail: str) -> bool:
    try:
        risk = _service().settings.all_risk_settings()
    except Exception:
        logger.exception("Could not read downtime alert setting")
        return False
    if not risk.get("downtime_alerts_enabled", True):
        return False
    return emit(
        "alert_telegram_status",
        f"🔴 Telegram listener down\nRestart failed: {detail}",
        dedupe_key="telegram-down",
    )


def telegram_restarted(detail: str) -> bool:
    return emit(
        "alert_telegram_status",
        f"🟢 Telegram listener restarted\n{detail}",
        dedupe_key="telegram-up",
    )


def withdrawal_reached(text: str) -> None:
    body = text if str(text).startswith("💰") else f"💰 Withdrawal target\n{text}"
    emit(None, body, dedupe_key="withdrawal-target")


def kill_switch_on() -> None:
    global _kill_on, _kill_primed
    _kill_primed = True
    _kill_on = True
    emit(
        "alert_kill_switch",
        "🛑 Kill switch ON\nNew signals will be rejected.",
        dedupe_key="kill-switch-on",
    )


def watch_runtime(risk: dict, *, mt5_connected: bool, telegram_running: bool, telegram_ready: bool) -> None:
    global _kill_primed, _kill_on
    current = bool(risk.get("kill_switch"))
    if not _kill_primed:
        _kill_primed = True
        _kill_on = current
    elif current and not _kill_on:
        kill_switch_on()
    else:
        _kill_on = current
    _heartbeat.ping_if_due(
        str(risk.get("heartbeat_url") or ""),
        bool(mt5_connected and telegram_running and telegram_ready),
    )


def loop_failed(name: str, exc: BaseException) -> None:
    logger.exception("Unhandled error in %s", name)
    detail = f"{type(exc).__name__}: {exc}"
    if len(detail) > 300:
        detail = detail[:299] + "…"
    emit(
        "alert_exception",
        f"💥 Error in {name}\n{detail}",
        dedupe_key=f"exception:{name}:{type(exc).__name__}:{str(exc)[:160]}",
    )


def app_started(version: str, kill_switch: bool = False) -> None:
    lines = ["🟢 Copier started", f"Version {version}"]
    if kill_switch:
        lines.append("Kill switch is ON")
    emit("alert_lifecycle", "\n".join(lines))


def app_stopped() -> None:
    emit("alert_lifecycle", "⚪ Copier stopped\nClean shutdown.")
    try:
        _service().shutdown(timeout=3)
    except Exception:
        logger.exception("Alert flush on shutdown failed")


def update_available(*, current: str, latest: str, changes: list | None, minutes: int) -> bool:
    lines = [
        f"⬆️ Update {latest} available",
        f"You are on {current or 'unknown'}.",
        f"Installs automatically in about {minutes} minute(s) unless you choose Not now in the app.",
        "Open positions stay in MT5; trade management resumes after restart.",
    ]
    for section in changes or []:
        version = section.get("version") or latest
        notes = section.get("notes") or []
        if notes:
            lines.append(f"\n{version}:")
            for note in notes[:8]:
                lines.append(f"• {note}")
    return emit(
        "alert_lifecycle",
        "\n".join(lines),
        dedupe_key=f"update-available:{latest}",
    )


def update_installing(version: str) -> bool:
    return emit(
        "alert_lifecycle",
        f"⬇️ Installing update {version}\n"
        "The app will restart when the copy finishes. Open positions stay in MT5.",
        dedupe_key=f"update-installing:{version}",
    )


def update_failed(detail: str) -> bool:
    text = (detail or "Update failed").strip()
    if len(text) > 400:
        text = text[:399] + "…"
    return emit(
        "alert_lifecycle",
        "🔴 Automatic update failed\n"
        f"{text}\n"
        "Will retry. You can also open Tools → Update now. Open positions stayed in MT5.",
        dedupe_key=f"update-failed:{_short(text)}",
    )


def update_rolled_back(detail: str) -> bool:
    return emit(
        "alert_lifecycle",
        "🔴 Update rolled back\n"
        f"{detail}\n"
        "The previous version was restored. Open positions stayed in MT5.",
        dedupe_key=f"update-rollback:{_short(detail)}",
    )


def start_command_bot() -> None:
    global _poller
    if _poller is not None:
        return
    from app.services.bot_poller import BotPoller
    from server.bot_bridge import CopierActions
    from server.deps import notifications, settings

    _poller = BotPoller(settings, CopierActions(), notifications)
    _poller.start()


def stop_command_bot() -> None:
    global _poller
    if _poller is not None:
        _poller.stop()
        _poller = None


def _short(text: str) -> str:
    compact = " ".join((text or "").split())
    return compact[:80]
