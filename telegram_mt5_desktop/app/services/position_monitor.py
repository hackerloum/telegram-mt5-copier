"""Detect TP and SL closes for this copier's magic from MT5 deal history."""

from __future__ import annotations

from app.services.order_safety import APP_MAGIC, is_app_magic

# DEAL_ENTRY_OUT, INOUT, OUT_BY
_CLOSING_ENTRIES = {1, 2, 3}
_REASON_SL = 4
_REASON_TP = 5


def closing_events(
    deals: list[dict],
    last_ticket: int | None,
    magic: int = APP_MAGIC,
) -> tuple[list[dict], int]:
    """Return new TP/SL closes and the watermark ticket.

    ``last_ticket is None`` primes the watermark and emits nothing, so the
    first scan after install does not replay old history.
    """
    tickets = [_ticket(deal) for deal in deals]
    highest = max(tickets) if tickets else 0
    if last_ticket is None:
        return [], highest
    floor = int(last_ticket)
    events = []
    for deal in deals:
        ticket = _ticket(deal)
        if ticket <= floor:
            continue
        if not _matches_magic(deal, magic):
            continue
        try:
            entry = int(deal.get("entry") or 0)
            reason = int(deal.get("reason") or 0)
        except (TypeError, ValueError):
            continue
        if entry not in _CLOSING_ENTRIES:
            continue
        if reason == _REASON_TP:
            kind = "tp"
        elif reason == _REASON_SL:
            kind = "sl"
        else:
            continue
        position_id = int(deal.get("position_id") or 0)
        deal_type = int(deal.get("type") or 0)
        events.append(
            {
                "kind": kind,
                "deal_ticket": ticket,
                "position_id": position_id,
                "symbol": deal.get("symbol") or "",
                "volume": float(deal.get("volume") or 0.0),
                "price": float(deal.get("price") or 0.0),
                "pnl": _position_pnl(deals, position_id),
                "direction": "BUY" if deal_type == 1 else "SELL",
            }
        )
    return events, max(floor, highest)


def _ticket(deal: dict) -> int:
    try:
        return int(deal.get("ticket") or 0)
    except (TypeError, ValueError):
        return 0


def _matches_magic(deal: dict, magic: int) -> bool:
    if magic == APP_MAGIC:
        return is_app_magic(deal.get("magic"))
    try:
        return int(deal.get("magic") or 0) == int(magic)
    except (TypeError, ValueError):
        return False


def _position_pnl(deals: list[dict], position_id: int) -> float:
    if not position_id:
        return 0.0
    total = 0.0
    for deal in deals:
        try:
            if int(deal.get("position_id") or 0) != position_id:
                continue
        except (TypeError, ValueError):
            continue
        total += float(deal.get("profit") or 0.0)
        total += float(deal.get("swap") or 0.0)
        total += float(deal.get("commission") or 0.0)
    return total
