from fastapi import APIRouter
from server.deps import database

router = APIRouter()


@router.get("/signals")
def list_signals(limit: int = 200):
    return [dict(row) for row in database.recent_signals(limit)]


@router.get("/signals/pending")
def list_pending():
    return [dict(row) for row in database.pending_signals()]


@router.delete("/signals/pending/{signal_id}")
def cancel_pending(signal_id: int):
    database.cancel_pending_signal(signal_id)
    return {"ok": True}
