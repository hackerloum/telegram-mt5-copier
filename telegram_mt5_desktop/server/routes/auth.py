"""
Telegram authentication flow endpoints.
Telethon requires an interactive sign-in: phone → code → (maybe password).
All network calls are wrapped in timeouts so a blocked/slow Telegram network
never freezes the UI.
"""
import asyncio
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from server.deps import telegram, settings as svc

router = APIRouter()

# Telethon connect can hang on DPI-blocked networks — cap every call.
CONNECT_TIMEOUT = 12


class PhoneRequest(BaseModel):
    phone: str


class CodeRequest(BaseModel):
    phone: str
    code: str
    phone_code_hash: str


class PasswordRequest(BaseModel):
    password: str


def _load_proxy_into_service() -> None:
    """Read proxy settings from the DB and attach them to the telegram service."""
    if not svc.get_bool("telegram_proxy_enabled", False):
        telegram.proxy_settings = None
        return
    telegram.proxy_settings = {
        "enabled": True,
        "type": svc.get("telegram_proxy_type", "socks5"),
        "host": svc.get("telegram_proxy_host", ""),
        "port": svc.get_int("telegram_proxy_port", 0),
        "secret": svc.get("telegram_proxy_secret", ""),
        "user": svc.get("telegram_proxy_user", ""),
        "password": svc.get("telegram_proxy_password", ""),
    }


async def _ensure_client():
    """Ensure a Telethon client exists and is connected (proxy-aware, timed out).
    Rebuilds the client when disconnected so freshly-saved proxy settings apply.

    CRITICAL: never touch the client while the listener is running. The
    listener owns it on its own thread/event loop; using or rebuilding it
    from FastAPI's loop breaks Telethon ('event loop must not change after
    connection') and silently deafens the listener — missed signals."""
    from fastapi import HTTPException as _HTTPException
    if telegram.running:
        raise _HTTPException(
            status_code=409,
            detail="Copier is running — stop the copier before changing Telegram login.",
        )
    _load_proxy_into_service()
    # If there's a stale, disconnected client, drop it so we rebuild with
    # the latest proxy settings.
    if telegram.client is not None and not telegram.client.is_connected():
        try:
            await telegram.client.disconnect()
        except Exception:
            pass
        telegram.client = None
    if telegram.client is None:
        telegram.client = telegram._build_client()
    if not telegram.client.is_connected():
        await asyncio.wait_for(telegram.client.connect(), timeout=CONNECT_TIMEOUT)


@router.get("/auth/status")
async def auth_status():
    # While the listener runs it OWNS the Telegram client on its own event
    # loop — we must not touch it from here. Report from listener state.
    if telegram.running:
        return {"authorized": True, "reachable": True, "listening": telegram.ready}
    try:
        await _ensure_client()
        connected = await asyncio.wait_for(
            telegram.client.is_user_authorized(), timeout=CONNECT_TIMEOUT
        )
        return {"authorized": connected, "reachable": True}
    except asyncio.TimeoutError:
        # Network can't reach Telegram (often DPI blocking) — report cleanly
        return {"authorized": False, "reachable": False,
                "error": "Cannot reach Telegram — network may be blocking it. Try a proxy or VPN."}
    except Exception as e:
        return {"authorized": False, "reachable": False, "error": str(e)}


@router.post("/auth/send_code")
async def send_code(body: PhoneRequest):
    try:
        await _ensure_client()
        result = await asyncio.wait_for(
            telegram.client.send_code_request(body.phone), timeout=CONNECT_TIMEOUT
        )
        return {"phone_code_hash": result.phone_code_hash}
    except asyncio.TimeoutError:
        raise HTTPException(
            status_code=504,
            detail="Cannot reach Telegram (network may be blocking it). Configure a proxy in Settings or use a VPN.",
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/auth/sign_in")
async def sign_in(body: CodeRequest):
    try:
        await _ensure_client()
        await asyncio.wait_for(
            telegram.client.sign_in(
                phone=body.phone,
                code=body.code,
                phone_code_hash=body.phone_code_hash,
            ),
            timeout=CONNECT_TIMEOUT,
        )
        return {"ok": True, "authorized": True}
    except asyncio.TimeoutError:
        raise HTTPException(status_code=504, detail="Telegram timed out during sign-in.")
    except Exception as e:
        err = str(e).lower()
        if "password" in err or "two" in err or "2fa" in err:
            return {"ok": False, "needs_password": True}
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/auth/sign_in_2fa")
async def sign_in_2fa(body: PasswordRequest):
    try:
        await _ensure_client()
        await asyncio.wait_for(
            telegram.client.sign_in(password=body.password), timeout=CONNECT_TIMEOUT
        )
        return {"ok": True, "authorized": True}
    except asyncio.TimeoutError:
        raise HTTPException(status_code=504, detail="Telegram timed out during 2FA.")
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/auth/sign_out")
async def sign_out():
    if telegram.running:
        raise HTTPException(
            status_code=409,
            detail="Copier is running — stop the copier before signing out of Telegram.",
        )
    try:
        if telegram.client is not None:
            await asyncio.wait_for(telegram.client.log_out(), timeout=CONNECT_TIMEOUT)
    except Exception:
        pass
    return {"ok": True}
