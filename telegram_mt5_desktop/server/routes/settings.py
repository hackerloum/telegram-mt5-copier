from fastapi import APIRouter
from server.deps import settings as svc

router = APIRouter()


@router.get("/settings")
def get_settings():
    return svc.all_risk_settings()


@router.put("/settings")
def save_settings(body: dict):
    previous_kill = svc.get_bool("kill_switch", False)
    for key, value in body.items():
        svc.set(key, value)
    incoming = body.get("kill_switch")
    turned_on = str(incoming).strip().lower() in {"1", "true", "yes", "on"}
    if "kill_switch" in body and turned_on and not previous_kill:
        from app.services.alerts import kill_switch_on
        kill_switch_on()
    return {"ok": True}
