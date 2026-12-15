from fastapi import APIRouter
from pydantic import BaseModel
from server.deps import database, telegram

router = APIRouter()


class AddChannel(BaseModel):
    identifier: str


class ProfileUpdate(BaseModel):
    id: int
    lot_override: float | None = None
    max_trades_per_signal: int
    pending_expiry_minutes: int
    tp_mode: str
    lot_mode: str
    execution_mode: str
    reverse_signal: bool = False
    disable_sl: bool = False
    disable_tp: bool = False
    tp_distribution: str = ""
    ai_min_score: int | None = None


@router.get("/channels")
def list_channels():
    return [dict(row) for row in database.list_channels()]


@router.post("/channels")
def add_channel(body: AddChannel):
    stored = database.add_channel(body.identifier)
    telegram.reload_requested = True
    return {"ok": True, "identifier": stored}


@router.put("/channels/profiles")
def save_profiles(profiles: list[ProfileUpdate]):
    for p in profiles:
        database.update_channel_profile(
            p.id, p.lot_override, p.max_trades_per_signal,
            p.pending_expiry_minutes, p.tp_mode, p.lot_mode, p.execution_mode,
            p.reverse_signal, p.disable_sl, p.disable_tp, p.tp_distribution,
            p.ai_min_score,
        )
    return {"ok": True}


@router.delete("/channels/{channel_id}")
def remove_channel(channel_id: int):
    database.remove_channel(channel_id)
    telegram.reload_requested = True
    return {"ok": True}


@router.patch("/channels/{channel_id}/enabled")
def set_enabled(channel_id: int, enabled: bool):
    database.set_channel_enabled(channel_id, enabled)
    telegram.reload_requested = True
    return {"ok": True}
