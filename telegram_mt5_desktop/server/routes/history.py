from datetime import date, timedelta
from fastapi import APIRouter
from server.deps import mt5, database

router = APIRouter()


@router.post("/history/sync")
def sync_history():
    if not mt5.connected:
        return {"ok": False, "message": "MT5 not connected"}
    profits: dict[int, float] = {}
    for deal in mt5.history_deals(days=35):
        order = deal.get("order")
        if order is None:
            continue
        profit = float(deal.get("profit", 0.0) or 0.0)
        profit += float(deal.get("swap", 0.0) or 0.0)
        profit += float(deal.get("commission", 0.0) or 0.0)
        profits[int(order)] = profits.get(int(order), 0.0) + profit
    for ticket, profit in profits.items():
        database.update_trade_profit(ticket, profit)
    return {"ok": True, "synced": len(profits)}


@router.get("/stats/daily")
def get_daily_stats(days: int = 30):
    return database.daily_pnl(days)


@router.get("/stats")
def get_stats():
    today = date.today()
    return {
        "today": database.stats_since(today),
        "week": database.stats_since(today - timedelta(days=6)),
        "month": database.stats_since(today - timedelta(days=29)),
        "channel_performance": [dict(r) for r in database.channel_performance(today - timedelta(days=29))],
    }
