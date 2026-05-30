from fastapi import APIRouter
from pydantic import BaseModel
from server.deps import telegram, executor, mt5

router = APIRouter()


class ReplayRequest(BaseModel):
    channel: str
    limit: int = 25


@router.post("/replay")
def run_replay(body: ReplayRequest):
    messages = telegram.fetch_recent_messages(body.channel, body.limit)
    results = []
    for msg in messages:
        try:
            signal = executor.parser.parse(msg["text"], body.channel, msg["id"])
            executor._apply_symbol_mapping(signal)
            tick = mt5.symbol_tick(signal.symbol) if mt5.connected else None
            if tick:
                live_price = float(tick["ask"] if signal.direction == "BUY" else tick["bid"])
                validation = executor.risk.validate(
                    signal, live_price,
                    order_count=len(signal.tp_levels or [signal.tp]),
                    tick=tick,
                )
                decision = "Would execute" if validation.ok else "Would wait/reject"
                detail = f"{live_price:.5f} | {validation.reason}"
            else:
                decision = "Parsed"
                detail = "No MT5 tick available"
            results.append({
                "channel": body.channel,
                "message_id": msg["id"],
                "decision": decision,
                "signal": signal.summary(),
                "detail": detail,
            })
        except Exception as exc:
            results.append({
                "channel": body.channel,
                "message_id": msg["id"],
                "decision": "Rejected",
                "signal": "",
                "detail": str(exc),
            })
    return results
