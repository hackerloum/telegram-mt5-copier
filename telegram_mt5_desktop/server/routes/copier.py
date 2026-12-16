# server/routes/copier.py
import asyncio
from fastapi import APIRouter
from server.deps import mt5, telegram, executor, database
from server.ws_manager import ws_manager

router = APIRouter()
_copier_should_run = False


def _message_callback(raw_text: str, channel, message_id):
    try:
        result = executor.handle_message(raw_text, channel, message_id)
        if result and result.message:
            try:
                loop = asyncio.get_event_loop()
                asyncio.run_coroutine_threadsafe(
                    ws_manager.broadcast({"type": "signal", "text": result.message}),
                    loop,
                )
            except RuntimeError:
                pass  # no running loop (e.g. during shutdown)
    except Exception as exc:
        database.log_error("message_handler", str(exc))
        from app.services.alerts import loop_failed
        loop_failed("message_handler", exc)


@router.get("/status")
def get_status():
    account = mt5.account_info() if mt5.connected else None
    open_count = mt5.open_positions_count() if mt5.connected else 0
    return {
        "mt5_connected": mt5.connected,
        "mt5_error": mt5.last_error,
        "telegram_running": telegram.running,
        "telegram_listening": telegram.ready,
        "telegram_error": telegram.last_error,
        "copier_running": _copier_should_run,
        "account": account,
        "open_positions": open_count,
        "todays_trades": database.todays_executed_trades_count(),
        "channels": database.channel_board(),
        "telegram_status": telegram.startup_message,
    }


@router.post("/mt5/connect")
def connect_mt5():
    ok = mt5.initialize()
    return {"ok": ok, "error": mt5.last_error}


@router.post("/copier/start")
def start_copier():
    global _copier_should_run
    if not mt5.connected and not mt5.initialize():
        return {"ok": False, "message": mt5.last_error}
    loaded = executor.load_pending_from_database()
    ok, message = telegram.start(_message_callback)
    _copier_should_run = ok
    database.set_setting("copier_autostart", "true" if ok else "false")
    if loaded:
        message = f"{message}; restored {loaded} pending signals"
    return {"ok": ok, "message": message}


@router.post("/copier/stop")
def stop_copier():
    global _copier_should_run
    telegram.stop()
    executor.freeze_smart()
    _copier_should_run = False
    database.set_setting("copier_autostart", "false")
    return {"ok": True, "message": "Copier stopped"}
