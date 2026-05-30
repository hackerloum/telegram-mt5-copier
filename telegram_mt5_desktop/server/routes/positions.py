from fastapi import APIRouter
from server.deps import mt5

router = APIRouter()


@router.get("/positions")
def list_positions():
    return mt5.open_positions() if mt5.connected else []


@router.post("/positions/close-all")
def close_all():
    return mt5.close_all_positions()


@router.post("/positions/{ticket}/close")
def close_position(ticket: int):
    return mt5.close_position(ticket)


@router.post("/positions/{ticket}/breakeven")
def breakeven(ticket: int):
    return mt5.move_sl_to_breakeven(ticket)
