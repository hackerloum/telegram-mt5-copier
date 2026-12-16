# server/main.py
import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from server.ws_manager import ws_manager
from server.routes import copier, channels, positions, signals, settings, symbols, news, tools, replay, history, smart
from server.routes.setup import router as setup_router
from server.routes.auth import router as auth_router
from server.routes.updates import router as updates_router
from server.routes.alerts import router as alerts_router
from server.deps import telegram, mt5, executor, database, settings as svc, BASE_DIR
from app.services.notification_service import NotificationService
from app.services.order_safety import is_app_magic

notifier = NotificationService(svc)


def _record_startup_failure() -> None:
    """Keep a traceback even when the window hides the Python console."""
    import traceback

    try:
        log_dir = BASE_DIR / "data" / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        with (log_dir / "startup.log").open("a", encoding="utf-8") as handle:
            handle.write(traceback.format_exc())
            handle.write("\n")
    except Exception:
        pass


try:
    from app.services.status_report import note_process_start

    note_process_start()
except Exception:
    _record_startup_failure()


async def _pending_loop():
    """Re-validate pending-entry signals every 3 s and execute when price enters zone."""
    while True:
        await asyncio.sleep(3)
        try:
            if not telegram.running:
                continue
            loop = asyncio.get_event_loop()
            results = await loop.run_in_executor(None, executor.process_pending_entries)
            for result in results:
                await ws_manager.broadcast({"type": "signal", "text": result.message})
        except Exception as exc:
            database.log_error("pending_loop", str(exc))
            from app.services.alerts import loop_failed
            loop_failed("pending_loop", exc)


# Per-symbol ATR cache: symbol -> (atr_value, computed_at_monotonic)
_atr_cache: dict[str, tuple[float, float]] = {}
_ATR_TTL = 60.0  # seconds — recompute volatility at most once a minute per symbol


def _cached_atr(symbol: str, period: int) -> float | None:
    """Return a recent ATR for the symbol, recomputing at most once per minute."""
    import time as _time
    now = _time.monotonic()
    cached = _atr_cache.get(symbol)
    if cached and (now - cached[1]) < _ATR_TTL:
        return cached[0]
    value = mt5.atr(symbol, period=period)
    if value is not None and value > 0:
        _atr_cache[symbol] = (value, now)
        return value
    return cached[0] if cached else None


def _protect_after_first_tp(open_positions: list) -> None:
    """
    For each multi-order signal: if at least one order has already closed
    (TP1 hit) while others remain open, move the remaining orders' stop loss
    to their entry price (break-even). Only acts when price is on the
    favourable side of entry, so it never locks a loss or sets an invalid SL.
    """
    from collections import defaultdict

    open_by_ticket = {int(p.get("ticket", 0)): p for p in open_positions}
    groups: dict = defaultdict(list)
    for row in database.recent_trades(200):
        if row["status"] == "success" and row["signal_id"] is not None and row["order_ticket"]:
            groups[row["signal_id"]].append(int(row["order_ticket"]))

    for _signal_id, tickets in groups.items():
        if len(tickets) < 2:
            continue  # single-order signal — nothing to protect
        open_in_group = [open_by_ticket[t] for t in tickets if t in open_by_ticket]
        # trigger only when SOME closed and SOME remain (a TP was hit)
        if not (0 < len(open_in_group) < len(tickets)):
            continue
        for p in open_in_group:
            if not is_app_magic(p.get("magic")):
                continue
            ticket = int(p.get("ticket", 0))
            entry = float(p.get("price_open", 0.0))
            current = float(p.get("price_current", 0.0))
            sl = float(p.get("sl", 0.0))
            tp = float(p.get("tp", 0.0))
            is_buy = int(p.get("type", 0)) == 0
            # Only move to break-even if price is in profit and SL isn't there yet
            if is_buy and current > entry and sl < entry:
                moved = mt5.modify_position_sltp(ticket, entry, tp)
                if _stop_modified(moved):
                    from app.services.alerts import breakeven_moved
                    breakeven_moved(p, entry)
            elif (not is_buy) and current < entry and (sl == 0 or sl > entry):
                moved = mt5.modify_position_sltp(ticket, entry, tp)
                if _stop_modified(moved):
                    from app.services.alerts import breakeven_moved
                    breakeven_moved(p, entry)


async def _automation_loop():
    """Apply breakeven, trailing stop, and partial closes every 5 s."""
    while True:
        await asyncio.sleep(5)
        try:
            if not mt5.connected:
                continue
            loop = asyncio.get_event_loop()

            smart_tickets = await loop.run_in_executor(
                None, executor.poll_smart, lambda: telegram.running and telegram.ready
            )
            # Partial closes
            partial_results = await loop.run_in_executor(
                None, lambda: executor.process_partial_closes(mt5)
            )
            for result in partial_results:
                await ws_manager.broadcast({"type": "signal", "text": result.message})

            # Breakeven + trailing stop
            risk = svc.all_risk_settings()
            open_positions = await loop.run_in_executor(None, mt5.app_positions)

            for position in open_positions:
                ticket = int(position.get("ticket", 0))
                if ticket in smart_tickets:
                    continue
                symbol = str(position.get("symbol", ""))
                open_price = float(position.get("price_open", 0.0))
                current = float(position.get("price_current", 0.0))
                sl = float(position.get("sl", 0.0))
                tp = float(position.get("tp", 0.0))
                is_buy = int(position.get("type", 0)) == 0
                profit_distance = current - open_price if is_buy else open_price - current

                if risk["breakeven_enabled"]:
                    # Determine trigger distance and the profit buffer to lock in.
                    if str(risk["breakeven_mode"]).lower() == "adaptive":
                        atr = await loop.run_in_executor(
                            None,
                            lambda s=symbol: _cached_atr(s, int(risk["breakeven_atr_period"])),
                        )
                        if atr and atr > 0:
                            be_trigger = atr * float(risk["breakeven_atr_multiplier"])
                            be_lock = atr * float(risk["breakeven_lock_atr"])
                        else:
                            # Volatility unavailable — fall back to the fixed trigger
                            be_trigger = float(risk["breakeven_trigger_points"])
                            be_lock = 0.0
                    else:
                        be_trigger = float(risk["breakeven_trigger_points"])
                        be_lock = 0.0

                    if profit_distance >= be_trigger and be_trigger > 0:
                        # Lock entry (+ a small volatility-scaled buffer in profit direction)
                        be_sl = open_price + be_lock if is_buy else open_price - be_lock
                        should_move = (is_buy and sl < be_sl) or (
                            (not is_buy) and (sl == 0 or sl > be_sl)
                        )
                        if should_move:
                            moved = await loop.run_in_executor(
                                None,
                                lambda t=ticket, ns=be_sl, tp_=tp: mt5.modify_position_sltp(t, ns, tp_),
                            )
                            if _stop_modified(moved):
                                from app.services.alerts import breakeven_moved
                                breakeven_moved(position, float((moved or {}).get("applied_sl", be_sl)))

                if risk["trailing_enabled"] and profit_distance >= risk["trailing_start_points"]:
                    dist = risk["trailing_distance_points"]
                    new_sl = current - dist if is_buy else current + dist
                    should_trail = (is_buy and new_sl > sl) or (
                        (not is_buy) and (sl == 0 or new_sl < sl)
                    )
                    if should_trail:
                        moved = await loop.run_in_executor(
                            None,
                            lambda t=ticket, ns=new_sl, tp_=tp: mt5.modify_position_sltp(t, ns, tp_),
                        )
                        if _stop_modified(moved):
                            from app.services.alerts import trailing_moved
                            trailing_moved(position, float((moved or {}).get("applied_sl", new_sl)))

            # Break-even after first TP: once one order of a multi-TP signal
            # closes in profit, move the remaining orders' SL to entry so they
            # can no longer turn into losses.
            if risk.get("breakeven_after_tp1", True):
                await loop.run_in_executor(
                    None, lambda: _protect_after_first_tp(
                        [p for p in mt5.app_positions() if p["ticket"] not in smart_tickets]
                    )
                )

            # Scalps: BE all legs when TP1 is touched by price (do not close).
            scalp_results = await loop.run_in_executor(
                None, executor.process_scalp_tp1_breakeven
            )
            for result in scalp_results:
                await ws_manager.broadcast({"type": "signal", "text": result.message})
        except Exception as exc:
            database.log_error("automation_loop", str(exc))
            from app.services.alerts import loop_failed
            loop_failed("automation_loop", exc)


_withdrawal_alerted = False
_downtime_alerted = False
_last_report_date: str | None = None


def _build_daily_report() -> str:
    """One-paragraph evening summary: P/L, trades, best/worst channel, balance."""
    from datetime import date
    today = date.today()
    stats = database.stats_since(today)
    perf = [dict(r) for r in database.channel_performance(today)]
    traded = [p for p in perf if (p.get("pnl") or 0) != 0]
    best = max(traded, key=lambda p: p["pnl"]) if traded else None
    worst = min(traded, key=lambda p: p["pnl"]) if traded else None
    info = mt5.account_info() or {}
    balance = float(info.get("balance", 0.0) or 0.0)
    equity = float(info.get("equity", 0.0) or 0.0)

    lines = [
        f"📊 Daily report — {today.isoformat()}",
        f"P/L today: {float(stats.get('pnl', 0.0) or 0.0):+.2f} USD",
        f"Signals executed: {stats.get('executed', 0)} | failed: {stats.get('failed', 0)}",
    ]
    if best:
        lines.append(f"Best channel: {best['channel']} ({best['pnl']:+.2f})")
    if worst and worst is not best:
        lines.append(f"Worst channel: {worst['channel']} ({worst['pnl']:+.2f})")
    lines.append(f"Balance: {balance:.2f} | Equity: {equity:.2f}")
    return "\n".join(lines)


def _maybe_send_daily_report(risk: dict) -> None:
    """Send the summary once per day at the configured hour (default 20:00)."""
    global _last_report_date
    if not risk.get("daily_report_enabled", True):
        return
    from datetime import datetime as _dt
    now = _dt.now()
    today_key = now.date().isoformat()
    if _last_report_date == today_key:
        return
    if now.hour < int(risk.get("daily_report_hour", 20) or 20):
        return
    _last_report_date = today_key
    try:
        notifier.send(_build_daily_report())
    except Exception as exc:
        database.log_error("daily_report", str(exc))


def _check_withdrawal_target(risk: dict) -> str | None:
    """When equity reaches the user's withdrawal target, alert once.
    Re-arms after equity falls 10% below the target (e.g. after withdrawing)."""
    global _withdrawal_alerted
    target = float(risk.get("withdrawal_alert_amount", 0.0) or 0.0)
    if target <= 0:
        _withdrawal_alerted = False
        return None
    info = mt5.account_info()
    if not info:
        return None
    equity = float(info.get("equity", 0.0) or 0.0)
    if equity >= target and not _withdrawal_alerted:
        _withdrawal_alerted = True
        return (
            f"WITHDRAWAL TARGET REACHED: equity {equity:.2f} >= {target:.2f}. "
            f"Consider withdrawing profit — protect what you made."
        )
    if equity < target * 0.9:
        _withdrawal_alerted = False
    return None


def _stop_modified(result) -> bool:
    try:
        return int((result or {}).get("retcode")) in {10009, 10025}
    except (TypeError, ValueError):
        return False


async def _watchdog_loop():
    """Reconnect MT5/Telegram if they drop; sync MT5 history every 30 s."""
    while True:
        await asyncio.sleep(30)
        try:
            risk = svc.all_risk_settings()
            loop = asyncio.get_event_loop()
            if not risk["watchdog_enabled"]:
                await loop.run_in_executor(None, _phone_runtime)
                continue

            # Withdrawal target alert (protect profits)
            alert = await loop.run_in_executor(None, lambda: _check_withdrawal_target(risk))
            if alert:
                await ws_manager.broadcast({"type": "signal", "text": alert})
                database.log_signal(
                    None, None, alert, None, None,
                    "Withdrawal alert", None, None, None, "info",
                )
                from app.services.alerts import withdrawal_reached
                withdrawal_reached(alert)

            # Daily Telegram report (once per day at the configured hour)
            await loop.run_in_executor(None, lambda: _maybe_send_daily_report(risk))

            # Reconnect MT5 if account_info returns None (connection dropped)
            if mt5.connected and mt5.account_info() is None:
                mt5.connected = False
            if not mt5.connected:
                if database.get_setting("alert_mt5_down") != "1":
                    from app.services.alerts import mt5_down
                    sent = await loop.run_in_executor(None, mt5_down)
                    if sent:
                        database.set_setting("alert_mt5_down", "1")
                await loop.run_in_executor(None, mt5.initialize)
            elif database.get_setting("alert_mt5_down") == "1":
                database.set_setting("alert_mt5_down", "0")
                from app.services.alerts import mt5_up
                await loop.run_in_executor(None, mt5_up)

            # Restart Telegram if copier should be running but isn't
            from server.routes.copier import _copier_should_run, _message_callback
            from app.services.alerts import telegram_down, telegram_restarted
            global _downtime_alerted
            if _copier_should_run and not telegram.running:
                ok, message = await loop.run_in_executor(
                    None, lambda: telegram.start(_message_callback)
                )
                await ws_manager.broadcast({"type": "signal", "text": f"Watchdog: {message}"})
                # Downtime alert: listener died. Tell the phone instead of failing silently.
                if ok:
                    await loop.run_in_executor(None, lambda: telegram_restarted(message))
                    _downtime_alerted = False
                elif not _downtime_alerted:
                    sent = await loop.run_in_executor(None, lambda: telegram_down(message))
                    if sent:
                        _downtime_alerted = True
            elif telegram.running and telegram.ready:
                _downtime_alerted = False  # healthy again — re-arm the alert

            # Sync MT5 history into DB.
            # Realised P/L lands on the CLOSING deal, which has a different
            # order id than the opening order we stored — so we aggregate by
            # position_id (which equals the stored order_ticket for market
            # entries) and sum open+close deals. Skip position 0 (balance ops).
            if mt5.connected:
                deals = mt5.history_deals(days=35)
                profits: dict[int, float] = {}
                for deal in deals:
                    pos = deal.get("position_id")
                    if not pos:
                        continue
                    profit = float(deal.get("profit", 0.0) or 0.0)
                    profit += float(deal.get("swap", 0.0) or 0.0)
                    profit += float(deal.get("commission", 0.0) or 0.0)
                    profits[int(pos)] = profits.get(int(pos), 0.0) + profit
                for ticket, profit in profits.items():
                    database.update_trade_profit(ticket, profit)
                from app.services.alerts import report_closes
                report_closes(deals)
            await loop.run_in_executor(None, _phone_runtime)
        except Exception as exc:
            database.log_error("watchdog_loop", str(exc))
            from app.services.alerts import loop_failed
            loop_failed("watchdog_loop", exc)


def _phone_runtime() -> None:
    """Heartbeat and kill-switch edge. Safe to call when the watchdog is off."""
    from app.services.alerts import watch_runtime

    connected = bool(mt5.connected and mt5.account_info())
    watch_runtime(
        svc.all_risk_settings(),
        mt5_connected=connected,
        telegram_running=bool(telegram.running),
        telegram_ready=bool(telegram.ready),
    )


async def _resume_copier():
    await asyncio.sleep(2)
    marker = BASE_DIR / "data" / ".start_copier_after_update"
    force_after_update = marker.exists()
    if force_after_update:
        try:
            marker.unlink()
        except OSError:
            pass
        database.set_setting("copier_autostart", "true")
    if not force_after_update and database.get_setting("copier_autostart") != "true":
        return
    from server.routes.copier import start_copier
    loop = asyncio.get_event_loop()
    await loop.run_in_executor(None, start_copier)


async def _auto_update_loop():
    """Periodic update check + countdown ticks (works even when the window is in the tray)."""
    from app.services.auto_update import get_controller
    from app.services.alerts import loop_failed

    controller = get_controller(BASE_DIR)
    # Short delay so startup is not competing with MT5/Telegram bring-up.
    await asyncio.sleep(20)
    while True:
        try:
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(None, controller.tick)
        except Exception as exc:
            try:
                loop_failed("auto_update", exc)
            except Exception:
                pass
        await asyncio.sleep(5)


@asynccontextmanager
async def lifespan(app: FastAPI):
    from app.services.alerts import app_started, app_stopped, start_command_bot, stop_command_bot
    from app.services.updater import local_version

    # Uvicorn runs ASGI startup BEFORE binding its socket. A failed bind
    # immediately runs shutdown too. Keep that path free of bot, copier,
    # updater and MT5 side effects, including shutdown notifications.
    workers = []
    activated = False

    async def activate():
        nonlocal activated
        await asyncio.sleep(1)
        activated = True
        try:
            app_started(local_version(BASE_DIR) or "unknown", kill_switch=svc.get_bool("kill_switch", False))
            start_command_bot()
        except Exception:
            _record_startup_failure()
        for worker in (_pending_loop, _automation_loop, _watchdog_loop, _resume_copier, _auto_update_loop):
            workers.append(asyncio.create_task(worker()))

    startup = asyncio.create_task(activate())
    try:
        yield
    finally:
        startup.cancel()
        for worker in workers:
            worker.cancel()
        await asyncio.gather(startup, *workers, return_exceptions=True)
        if activated:
            stop_command_bot()
            app_stopped()
            telegram.stop()
            mt5.shutdown()


app = FastAPI(title="TG MT5 Copier API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    # Allow all origins — this is a localhost-only desktop app, and the Tauri v2
    # webview origin differs by platform (http://tauri.localhost on Windows,
    # tauri://localhost on macOS). "*" covers them all safely.
    allow_origins=["*"],
    allow_origin_regex=".*",
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(smart.router, prefix="/api")
app.include_router(copier.router, prefix="/api")
app.include_router(channels.router, prefix="/api")
app.include_router(positions.router, prefix="/api")
app.include_router(signals.router, prefix="/api")
app.include_router(settings.router, prefix="/api")
app.include_router(symbols.router, prefix="/api")
app.include_router(news.router, prefix="/api")
app.include_router(tools.router, prefix="/api")
app.include_router(replay.router, prefix="/api")
app.include_router(history.router, prefix="/api")
app.include_router(setup_router, prefix="/api")
app.include_router(auth_router, prefix="/api")
app.include_router(updates_router, prefix="/api")
app.include_router(alerts_router, prefix="/api")


class _AppScreens(StaticFiles):
    """Serve the built screens. index.html is not cached, so an update shows up on reload."""

    async def get_response(self, path: str, scope):
        response = await super().get_response(path, scope)
        if path in {"", ".", "index.html"} or path.endswith("index.html"):
            response.headers["Cache-Control"] = "no-cache"
        return response


_ui_dir = BASE_DIR / "ui_dist"
if _ui_dir.is_dir():
    app.mount("/ui", _AppScreens(directory=str(_ui_dir), html=True), name="ui")


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await ws_manager.connect(ws)
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(ws)
