"""
Setup routes — check if first-run config is needed and save it.
"""
import os
from pathlib import Path
from fastapi import APIRouter
from pydantic import BaseModel
from server.deps import ENV_PATH

router = APIRouter()


def _read_env() -> dict:
    env = {}
    if ENV_PATH.exists():
        # utf-8-sig strips a BOM if one was added (e.g. by PowerShell Set-Content)
        for line in ENV_PATH.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip().lstrip("﻿")
            if line and not line.startswith("#") and "=" in line:
                k, _, v = line.partition("=")
                env[k.strip().lstrip("﻿")] = v.strip()
    return env


def _write_env(data: dict) -> None:
    ENV_PATH.parent.mkdir(parents=True, exist_ok=True)
    existing = _read_env()
    existing.update(data)
    lines = [f"{k}={v}" for k, v in existing.items()]
    ENV_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


@router.get("/setup/status")
def setup_status():
    """Returns whether the app is configured enough to run."""
    env = _read_env()
    configured = bool(
        env.get("TELEGRAM_API_ID") and
        env.get("TELEGRAM_API_HASH")
    )
    return {
        "configured": configured,
        "has_api_id": bool(env.get("TELEGRAM_API_ID")),
        "has_api_hash": bool(env.get("TELEGRAM_API_HASH")),
        "has_mt5_path": bool(env.get("MT5_PATH")),
        "session_name": env.get("TELEGRAM_SESSION_NAME", "tg_mt5_copier"),
    }


class SetupPayload(BaseModel):
    telegram_api_id: str
    telegram_api_hash: str
    mt5_path: str = ""
    session_name: str = "tg_mt5_copier"


@router.post("/setup/save")
def save_setup(body: SetupPayload):
    """Write credentials to .env file."""
    data = {
        "TELEGRAM_API_ID": body.telegram_api_id.strip(),
        "TELEGRAM_API_HASH": body.telegram_api_hash.strip(),
        "TELEGRAM_SESSION_NAME": body.session_name.strip() or "tg_mt5_copier",
    }
    if body.mt5_path.strip():
        data["MT5_PATH"] = body.mt5_path.strip()
    _write_env(data)
    from dotenv import load_dotenv
    from server.deps import mt5, settings, telegram
    load_dotenv(ENV_PATH, override=True)
    telegram.apply_credentials(
        settings.telegram_api_id(),
        settings.telegram_api_hash(),
        settings.telegram_session_name(),
    )
    if body.mt5_path.strip():
        mt5.terminal_path = body.mt5_path.strip()
    return {"ok": True}
