from fastapi import APIRouter
from server.deps import settings as svc

router = APIRouter()


@router.get("/settings")
def get_settings():
    return svc.all_risk_settings()


@router.put("/settings")
def save_settings(body: dict):
    for key, value in body.items():
        svc.set(key, value)
    return {"ok": True}
