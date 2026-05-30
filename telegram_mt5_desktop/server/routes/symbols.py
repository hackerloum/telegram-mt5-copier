from fastapi import APIRouter
from pydantic import BaseModel
from server.deps import database

router = APIRouter()


class SymbolMapping(BaseModel):
    telegram_symbol: str
    mt5_symbol: str


@router.get("/symbols")
def list_symbols():
    return [dict(row) for row in database.list_symbol_mappings()]


@router.post("/symbols")
def add_symbol(body: SymbolMapping):
    database.set_symbol_mapping(body.telegram_symbol, body.mt5_symbol)
    return {"ok": True}


@router.delete("/symbols/{telegram_symbol}")
def delete_symbol(telegram_symbol: str):
    database.delete_symbol_mapping(telegram_symbol)
    return {"ok": True}
