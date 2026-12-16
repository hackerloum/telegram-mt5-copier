from fastapi import APIRouter

from app.services.auto_update import get_controller
from app.services.updater import apply_update, check_for_update, restart_process_soon
from server.deps import BASE_DIR

router = APIRouter()


@router.get("/updates")
def update_status():
    info = check_for_update(BASE_DIR)
    auto = get_controller(BASE_DIR).status()
    info["auto"] = auto
    # Prefer live countdown notes when a pending auto-update is armed.
    if auto.get("pending") and auto.get("changes"):
        info["changes"] = auto["changes"]
        info["latest"] = auto.get("target_version") or info.get("latest")
        info["update_available"] = True
    return info


@router.post("/updates/check")
def update_check():
    controller = get_controller(BASE_DIR)
    auto = controller.force_check()
    info = check_for_update(BASE_DIR)
    info["auto"] = auto
    return info


@router.post("/updates/postpone")
def update_postpone():
    """Not now — skip auto-install until the next periodic check (~30 minutes)."""
    return {"ok": True, "auto": get_controller(BASE_DIR).postpone("not now")}


@router.post("/updates/apply")
def update_apply():
    result = apply_update(BASE_DIR)
    if result.get("ok"):
        try:
            from server.deps import database

            database.set_setting("copier_autostart", "true")
        except Exception:
            pass
        try:
            from app.services.alerts import app_stopped

            app_stopped()
        except Exception:
            pass
        restart_process_soon(BASE_DIR)
    return result
