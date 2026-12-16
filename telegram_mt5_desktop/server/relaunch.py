"""Bring the API back after an in-app update if nothing else restarted it.

Tauri's watchdog usually respawns uvicorn. This helper covers plain
`python -m uvicorn` installs: wait for port 8765 to free, then start only
if the port is still empty (so we do not fight a successful Tauri restart).
"""
from __future__ import annotations

import socket
import subprocess
import sys
import time
from pathlib import Path

PORT = 8765


def _listening(host: str = "127.0.0.1", port: int = PORT) -> bool:
    sock = socket.socket()
    sock.settimeout(0.5)
    try:
        sock.connect((host, port))
        return True
    except OSError:
        return False
    finally:
        sock.close()


def _python(base_dir: Path) -> Path:
    windows = base_dir / ".venv" / "Scripts" / "python.exe"
    if windows.exists():
        return windows
    unix = base_dir / ".venv" / "bin" / "python"
    if unix.exists():
        return unix
    return Path(sys.executable)


def main() -> int:
    base_dir = Path(__file__).resolve().parent.parent
    # Wait for the updating process to exit and release the port.
    for _ in range(60):
        if not _listening():
            break
        time.sleep(0.25)
    else:
        return 0

    # The installed desktop shell checks its child only every five seconds.
    # Leave room for two checks plus Python imports on a slow Windows VPS.
    # Winning this race would leave an orphan holding the API port while
    # the shell tries to respawn its own child every five seconds.
    for _ in range(30):
        time.sleep(0.5)
        if _listening():
            return 0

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
            str(PORT),
        ],
        "cwd": str(base_dir),
        "close_fds": True,
    }
    if sys.platform == "win32":
        kwargs["creationflags"] = (
            subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS  # type: ignore[attr-defined]
        )
        # Avoid flashing a console window on Windows VPS installs.
        kwargs["creationflags"] |= getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.Popen(**kwargs)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
