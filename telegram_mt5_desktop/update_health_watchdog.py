"""Stdlib-only health watchdog for in-app updates.

Launched *before* files are replaced. If 127.0.0.1:8765 is not healthy
within the timeout, restores the backup program files and restarts uvicorn.
Does not import app code so a broken new version cannot stop the rollback.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sqlite3
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

SKIP_DIR_NAMES = {".venv", "data", "__pycache__", ".git", "update_backup"}


def _log(base_dir: Path, message: str) -> None:
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} [update-watchdog] {message}\n"
    try:
        log_dir = base_dir / "data" / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        with (log_dir / "startup.log").open("a", encoding="utf-8") as handle:
            handle.write(line)
    except OSError:
        pass
    try:
        sys.stderr.write(line)
    except OSError:
        pass


def listening(host: str = "127.0.0.1", port: int = 8765) -> bool:
    sock = socket.socket()
    sock.settimeout(0.5)
    try:
        sock.connect((host, port))
        return True
    except OSError:
        return False
    finally:
        sock.close()


def healthy(host: str = "127.0.0.1", port: int = 8765, timeout: float = 3.0) -> bool:
    if not listening(host, port):
        return False
    url = f"http://{host}:{port}/api/status"
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "tg-mt5-update-watchdog"})
        with urllib.request.urlopen(request, timeout=timeout) as response:
            if response.status != 200:
                return False
            body = response.read()
        data = json.loads(body.decode("utf-8"))
        return isinstance(data, dict)
    except Exception:
        return False


def should_skip(relative: Path) -> bool:
    if set(relative.parts) & SKIP_DIR_NAMES:
        return True
    name = relative.name
    if name in {".env"} or name.endswith(".session") or name.endswith(".session-journal"):
        return True
    if name == "update_health_watchdog.py" and relative.parts[:1] == ("data",):
        return True
    return False


def restore_backup(base_dir: Path, backup_dir: Path) -> None:
    if not backup_dir.is_dir():
        raise RuntimeError(f"Backup missing: {backup_dir}")
    for path in backup_dir.rglob("*"):
        if not path.is_file():
            continue
        relative = path.relative_to(backup_dir)
        if should_skip(relative):
            continue
        target = base_dir / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)


def _python(base_dir: Path) -> Path:
    windows = base_dir / ".venv" / "Scripts" / "python.exe"
    if windows.exists():
        return windows
    unix = base_dir / ".venv" / "bin" / "python"
    if unix.exists():
        return unix
    return Path(sys.executable)


def restart_server(base_dir: Path, port: int) -> None:
    python = str(_python(base_dir))
    kwargs: dict = {
        "args": [
            python,
            "-m",
            "uvicorn",
            "server.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
        ],
        "cwd": str(base_dir),
        "close_fds": True,
    }
    if os.name == "nt":
        flags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS  # type: ignore[attr-defined]
        flags |= getattr(subprocess, "CREATE_NO_WINDOW", 0)
        kwargs["creationflags"] = flags
    subprocess.Popen(**kwargs)


def _setting(db_path: Path, key: str) -> str:
    if not db_path.is_file():
        return ""
    try:
        with sqlite3.connect(str(db_path)) as conn:
            row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return str(row[0]) if row and row[0] is not None else ""
    except Exception:
        return ""


def notify_rollback(base_dir: Path, detail: str) -> None:
    db_path = base_dir / "data" / "copier.sqlite3"
    enabled = _setting(db_path, "telegram_alerts_enabled").strip().lower()
    if enabled not in {"1", "true", "yes", "on"}:
        return
    token = _setting(db_path, "telegram_bot_token").strip()
    chat_id = _setting(db_path, "telegram_alert_chat_id").strip()
    if not token or not chat_id:
        return
    text = (
        "🔴 Update rolled back\n"
        f"{detail}\n"
        "The previous version was restored. Open positions stayed in MT5; "
        "management resumes when the copier is running again."
    )
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    data = urllib.parse.urlencode({"chat_id": chat_id, "text": text}).encode()
    try:
        request = urllib.request.Request(url, data=data, method="POST")
        with urllib.request.urlopen(request, timeout=8) as response:
            response.read()
    except Exception:
        pass


def wait_until_healthy(timeout: float, host: str, port: int) -> bool:
    deadline = time.time() + timeout
    # First allow the old process to release the port briefly.
    while time.time() < deadline:
        if healthy(host, port):
            # Require a second successful check so a half-started process is not enough.
            time.sleep(1.0)
            if healthy(host, port):
                return True
        time.sleep(1.0)
    return False


def decide_rollback(healthy_now: bool) -> bool:
    """Pure decision helper for tests: True means restore the backup."""
    return not healthy_now


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Update health watchdog")
    parser.add_argument("--base-dir", required=True)
    parser.add_argument("--backup-dir", required=True)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--timeout", type=float, default=120.0)
    parser.add_argument("--host", default="127.0.0.1")
    args = parser.parse_args(argv)

    base_dir = Path(args.base_dir).resolve()
    backup_dir = Path(args.backup_dir).resolve()
    _log(base_dir, f"Watching {args.host}:{args.port} for {args.timeout:.0f}s")

    if wait_until_healthy(args.timeout, args.host, args.port):
        _log(base_dir, "New version healthy — watchdog done")
        return 0

    if not decide_rollback(False):
        return 0

    detail = f"No healthy response on {args.host}:{args.port} within {args.timeout:.0f}s"
    _log(base_dir, f"ROLLBACK: {detail}")
    try:
        restore_backup(base_dir, backup_dir)
        _log(base_dir, f"Restored program files from {backup_dir}")
    except Exception as exc:
        _log(base_dir, f"Restore failed: {exc}")
        notify_rollback(base_dir, f"{detail}\nRestore failed: {exc}")
        return 1

    try:
        restart_server(base_dir, args.port)
        _log(base_dir, "Restarted previous version")
    except Exception as exc:
        _log(base_dir, f"Restart after rollback failed: {exc}")
        notify_rollback(base_dir, f"{detail}\nRestart failed: {exc}")
        return 1

    notify_rollback(base_dir, detail)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
