"""Download a newer copy of the copier from GitHub without touching user data."""
import os
import shutil
import subprocess
import tempfile
import threading
import urllib.request
import zipfile
from pathlib import Path

VERSION_URL = "https://raw.githubusercontent.com/hackerloum/telegram-mt5-copier/main/telegram_mt5_desktop/VERSION"
ZIP_URL = "https://github.com/hackerloum/telegram-mt5-copier/archive/refs/heads/main.zip"
_SKIP_DIRS = {".venv", "data", "__pycache__", ".git"}
_lock = threading.Lock()
_apply_started = False


def versions_differ(local: str, remote: str) -> bool:
    remote = (remote or "").strip()
    if not remote:
        return False
    return remote != (local or "").strip()


def local_version(base_dir: Path) -> str:
    path = base_dir / "VERSION"
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8").strip()


def fetch_remote_version() -> str:
    request = urllib.request.Request(VERSION_URL, headers={"User-Agent": "tg-mt5-copier"})
    with urllib.request.urlopen(request, timeout=12) as response:
        return response.read().decode("utf-8").strip()


def check_for_update(base_dir: Path) -> dict:
    current = local_version(base_dir)
    try:
        latest = fetch_remote_version()
        error = ""
    except Exception as exc:
        latest = ""
        error = str(exc)
    return {
        "current": current or "not recorded",
        "latest": latest,
        "update_available": versions_differ(current, latest),
        "error": error,
    }


def should_keep_local(relative: Path) -> bool:
    parts = set(relative.parts)
    if parts & _SKIP_DIRS:
        return True
    name = relative.name
    if name in {".env"} or name.endswith(".session") or name.endswith(".session-journal"):
        return True
    return False


def reset_installed_screens(incoming: Path, destination: Path) -> None:
    """Drop the previous screens so the copied look matches this update exactly."""
    if not (incoming / "ui_dist").is_dir():
        return
    current = destination / "ui_dist"
    if current.exists():
        shutil.rmtree(current)


def copy_update(source: Path, destination: Path) -> None:
    for path in source.rglob("*"):
        relative = path.relative_to(source)
        if should_keep_local(relative):
            continue
        target = destination / relative
        if path.is_dir():
            target.mkdir(parents=True, exist_ok=True)
            continue
        if not path.is_file():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)


def _python(base_dir: Path) -> Path:
    windows = base_dir / ".venv" / "Scripts" / "python.exe"
    if windows.exists():
        return windows
    unix = base_dir / ".venv" / "bin" / "python"
    if unix.exists():
        return unix
    raise FileNotFoundError("The Python environment .venv was not found. Run setup once before updating.")


def apply_update(base_dir: Path) -> dict:
    """Download main and copy it over this install. Caller restarts the process."""
    global _apply_started
    with _lock:
        if _apply_started:
            return {"ok": False, "message": "An update is already running."}
        _apply_started = True
    try:
        base_dir = base_dir.resolve()
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / "update.zip"
            request = urllib.request.Request(ZIP_URL, headers={"User-Agent": "tg-mt5-copier"})
            with urllib.request.urlopen(request, timeout=120) as response:
                archive.write_bytes(response.read())
            extract = Path(tmp) / "src"
            with zipfile.ZipFile(archive) as bundle:
                bundle.extractall(extract)
            roots = [item for item in extract.iterdir() if item.is_dir()]
            if len(roots) != 1:
                raise RuntimeError("Downloaded update did not contain the project.")
            root = roots[0]
            incoming = root / "telegram_mt5_desktop"
            if not incoming.is_dir():
                raise RuntimeError("Downloaded update is missing telegram_mt5_desktop.")
            reset_installed_screens(incoming, base_dir)
            copy_update(incoming, base_dir)
            scripts = root / "scripts"
            if scripts.is_dir():
                copy_update(scripts, base_dir.parent / "scripts")

        subprocess.run(
            [str(_python(base_dir)), "-m", "pip", "install", "-r", str(base_dir / "requirements.txt")],
            check=True,
            cwd=str(base_dir),
            timeout=300,
        )
        return {
            "ok": True,
            "message": "Update installed. The window will reload with the new screens. Your login and settings were kept.",
        }
    except Exception as exc:
        with _lock:
            _apply_started = False
        return {"ok": False, "message": f"Update failed: {exc}"}


def restart_process_soon() -> None:
    def _exit() -> None:
        import time
        time.sleep(1.5)
        os._exit(0)

    threading.Thread(target=_exit, daemon=True).start()
