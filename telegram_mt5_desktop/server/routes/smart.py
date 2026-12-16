import csv

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.scalp_policy import Plan, Policy, policy
from app.services.scalp_replay import replay
from server.deps import database, settings, executor

router = APIRouter(prefix="/smart-scalping")


@router.get("")
def read():
    plans = [Plan.model_validate_json(row) for row in database.smart_states(False)]
    return dict(config=policy(database), cap=settings.get_int("max_open_trades"),
                lot=settings.get_float("default_lot"),
                recent=[p.model_dump(include={"signal_id", "channel", "symbol", "direction",
                                             "tickets", "last_reason", "finished", "be"}) for p in plans])


@router.put("")
def save(config: Policy):
    database.set_setting("smart_scalping", config.model_dump_json())
    if not config.enabled or not config.additions:
        executor.freeze_smart()
    return config


class Replay(BaseModel):
    config: Policy
    quotes: str = Field(max_length=1500000)
    balance: float = Field(10000, gt=0, le=100000000)
    lot: float = Field(0.01, gt=0, le=100)
    cap: int = Field(4, ge=-1, le=10000)


@router.post("/replay")
def backtest(body: Replay):
    try:
        return replay(body.quotes, body.config, body.balance, body.lot, body.cap)
    except (ValueError, csv.Error, OverflowError) as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/demo-check")
def demo_check():
    """Read account and market data only. Never connect, start copying or send a deal."""
    from time import time
    from server.deps import mt5
    from app.services.smart_scalping import positive

    if not mt5.connected:
        return {"checks": {"MT5 connected": False}}
    info = mt5.account_info() or {}
    checks = {
        "MT5 demo account": info.get("trade_mode") == 0 and mt5.is_demo_account(),
        "Demo mode in Risk Settings": settings.get_bool("demo_mode"),
        "Hedging supported": info.get("margin_mode") == 2,
        "Account allows Expert Advisors": bool(info.get("trade_allowed") and info.get("trade_expert")),
    }
    if not checks["MT5 demo account"]:
        return {"checks": checks}
    symbol = database.mapped_symbol("XAUUSD") or "XAUUSD"
    tick = mt5.symbol_tick(symbol) or {}
    spec = mt5.symbol_info(symbol) or {}
    rows = mt5.smart_positions()
    cap = settings.get_int("max_open_trades")
    checks.update({
        "Recent gold quote": positive(tick.get("bid"), tick.get("ask")) and abs(time() - tick.get("time", 0)) <= 30,
        "Gold tick value and volume step": positive(spec.get("trade_tick_value_loss") or spec.get("trade_tick_value"),
                                                   spec.get("trade_tick_size"), spec.get("volume_step")),
        "Available initial slots": rows is not None and (cap < 0 or len(rows) + policy(database).initial <= cap),
        "Kill switch off": not settings.get_bool("kill_switch"),
    })
    return {"checks": checks}
