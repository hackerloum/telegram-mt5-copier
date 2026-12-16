from fastapi import APIRouter

from server.deps import notifications

router = APIRouter()


@router.post("/alerts/test")
def send_test_alert():
    ok, message = notifications.send_test()
    if ok:
        return {"ok": True}
    return {"ok": False, "error": message}
