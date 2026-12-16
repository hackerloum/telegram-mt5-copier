from fastapi import APIRouter

from app.services.updater import apply_update, check_for_update, restart_process_soon
from server.deps import BASE_DIR

router = APIRouter()


@router.get("/updates")
def update_status():
    return check_for_update(BASE_DIR)


@router.post("/updates/apply")
def update_apply():
    result = apply_update(BASE_DIR)
    if result.get("ok"):
        try:
            from app.services.alerts import app_stopped
            app_stopped()
        except Exception:
            pass
        restart_process_soon()
    return result
