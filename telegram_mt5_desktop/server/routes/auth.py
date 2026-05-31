"""
Telegram authentication flow endpoints.
Telethon requires an interactive sign-in: phone → code → (maybe password).
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from server.deps import telegram

router = APIRouter()


class PhoneRequest(BaseModel):
    phone: str


class CodeRequest(BaseModel):
    phone: str
    code: str
    phone_code_hash: str


class PasswordRequest(BaseModel):
    password: str


async def _ensure_client():
    """Ensure Telethon client is instantiated and connected (but not signed in)."""
    from telethon import TelegramClient
    if telegram.client is None:
        telegram.client = TelegramClient(
            telegram.session_name, telegram.api_id, telegram.api_hash
        )
    if not telegram.client.is_connected():
        await telegram.client.connect()


@router.get("/auth/status")
async def auth_status():
    try:
        await _ensure_client()
        connected = await telegram.client.is_user_authorized()
    except Exception:
        connected = False
    return {"authorized": connected}


@router.post("/auth/send_code")
async def send_code(body: PhoneRequest):
    try:
        await _ensure_client()
        result = await telegram.client.send_code_request(body.phone)
        return {"phone_code_hash": result.phone_code_hash}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/auth/sign_in")
async def sign_in(body: CodeRequest):
    try:
        await _ensure_client()
        await telegram.client.sign_in(
            phone=body.phone,
            code=body.code,
            phone_code_hash=body.phone_code_hash,
        )
        return {"ok": True, "authorized": True}
    except Exception as e:
        err = str(e).lower()
        if "password" in err or "two" in err or "2fa" in err:
            return {"ok": False, "needs_password": True}
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/auth/sign_in_2fa")
async def sign_in_2fa(body: PasswordRequest):
    try:
        await _ensure_client()
        await telegram.client.sign_in(password=body.password)
        return {"ok": True, "authorized": True}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/auth/sign_out")
async def sign_out():
    try:
        if telegram.client is not None:
            await telegram.client.log_out()
    except Exception:
        pass
    return {"ok": True}
