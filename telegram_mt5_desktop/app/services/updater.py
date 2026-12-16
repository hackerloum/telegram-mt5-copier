"""Download a newer copy of the copier from GitHub without touching user data."""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.request
import zipfile
from pathlib import Path

VERSION_URL = "https://raw.githubusercontent.com/hackerloum/telegram-mt5-copier/main/telegram_mt5_desktop/VERSION"
CHANGELOG_URL = "https://raw.githubusercontent.com/hackerloum/telegram-mt5-copier/main/telegram_mt5_desktop/CHANGELOG.md"
ZIP_URL = "https://github.com/hackerloum/telegram-mt5-copier/archive/refs/heads/main.zip"
_SKIP_DIRS = {".venv", "data", "__pycache__", ".git"}
_BACKUP_ROOT_NAME = "update_backup"
_WATCHDOG_TIMEOUT_SECONDS = 120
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


def _cache_busted(url: str) -> str:
    """Bypass CDN/browser caches so a just-pushed VERSION is visible quickly.

    raw.githubusercontent.com serves VERSION with max-age=300; without a bust,
    an install can sit on a stale 'no update' result for several minutes.
    """
    sep = "&" if "?" in url else "?"
    return f"{url}{sep}t={int(time.time())}"


def _http_text(url: str, timeout: int = 12) -> str:
    request = urllib.request.Request(
        _cache_busted(url),
        headers={
            "User-Agent": "tg-mt5-copier",
            "Cache-Control": "no-cache",
            "Pragma": "no-cache",
        },
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read().decode("utf-8")


def fetch_remote_version() -> str:
    return _http_text(VERSION_URL).strip()


def fetch_remote_changelog() -> str:
    return _http_text(CHANGELOG_URL, timeout=12)


def parse_changelog(text: str) -> list[dict]:
    """Newest-first sections from a markdown changelog (`## 0.5.3` then bullet lines)."""
    sections: list[dict] = []
    current: dict | None = None
    for raw in (text or "").splitlines():
        line = raw.rstrip()
        if line.startswith("## "):
            version = line[3:].strip()
            if version.lower().startswith("version "):
                version = version[8:].strip()
            current = {"version": version, "notes": []}
            sections.append(current)
            continue
        if current is None:
            continue
        note = line.lstrip()
        if note.startswith(("- ", "* ")):
            note = note[2:].strip()
        elif note.startswith("+ "):
            note = note[2:].strip()
        else:
            continue
        if note:
            current["notes"].append(note)
    return sections


def changes_since(changelog_text: str, current: str, latest: str = "") -> list[dict]:
    """Newest-first sections newer than the installed version."""
    current = (current or "").strip()
    selected: list[dict] = []
    for section in parse_changelog(changelog_text):
        version = str(section.get("version") or "").strip()
        if not version:
            continue
        if current and version == current:
            break
        selected.append({"version": version, "notes": list(section.get("notes") or [])})
    latest = (latest or "").strip()
    if latest and selected:
        start = 0
        for index, section in enumerate(selected):
            if section["version"] == latest:
                start = index
                break
        selected = selected[start:]
    return selected


def check_for_update(base_dir: Path) -> dict:
    current = local_version(base_dir)
    changes: list[dict] = []
    try:
        latest = fetch_remote_version()
        error = ""
    except Exception as exc:
        latest = ""
        error = str(exc)
    available = versions_differ(current, latest)
    if available and latest:
        try:
            changes = changes_since(fetch_remote_changelog(), current, latest)
        except Exception as exc:
            if not error:
                error = f"Could not load what is in this update: {exc}"
    return {
        "current": current or "not recorded",
        "latest": latest,
        "update_available": available,
        "changes": changes,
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


def should_backup(relative: Path) -> bool:
    """Program files only — not env, sessions, data, or the venv."""
    return not should_keep_local(relative)


def backup_dir_for(base_dir: Path) -> Path:
    return base_dir / "data" / _BACKUP_ROOT_NAME / "files"


def create_program_backup(base_dir: Path) -> Path:
    """Copy current program files into data/update_backup/files."""
    destination = backup_dir_for(base_dir)
    if destination.exists():
        shutil.rmtree(destination)
    destination.mkdir(parents=True, exist_ok=True)
    for path in base_dir.rglob("*"):
        if not path.is_file():
            continue
        relative = path.relative_to(base_dir)
        if not should_backup(relative):
            continue
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
    return destination


def restore_program_backup(base_dir: Path, backup_dir: Path | None = None) -> None:
    backup = Path(backup_dir) if backup_dir is not None else backup_dir_for(base_dir)
    if not backup.is_dir():
        raise RuntimeError("No update backup to restore.")
    for path in backup.rglob("*"):
        if not path.is_file():
            continue
        relative = path.relative_to(backup)
        target = base_dir / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)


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


def preflight_incoming(python: Path, incoming: Path, timeout: int = 90) -> tuple[bool, str]:
    """Import server.main from the extracted tree using the installed venv.

    Cheap gate so a broken download is refused before files are replaced.
    """
    env = os.environ.copy()
    env["PYTHONPATH"] = str(incoming)
    # Avoid picking up a half-written local package during the check.
    env.setdefault("PYTHONDONTWRITEBYTECODE", "1")
    try:
        completed = subprocess.run(
            [str(python), "-c", "import server.main"],
            cwd=str(incoming),
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return False, "Pre-flight timed out while importing server.main"
    except Exception as exc:
        return False, f"Pre-flight failed to start: {exc}"
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip()
        if len(detail) > 500:
            detail = detail[-500:]
        return False, detail or f"Pre-flight exited with code {completed.returncode}"
    return True, ""


def wait_for_mt5_queue_idle(timeout: float = 60.0, settle: float = 0.25) -> bool:
    """Block until the MetaTrader worker queue is empty (no in-flight order IPC)."""
    try:
        from server.deps import mt5
    except Exception:
        return True
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            idle = mt5.worker_queue_idle()
        except Exception:
            return True
        if idle:
            time.sleep(settle)
            try:
                if mt5.worker_queue_idle():
                    return True
            except Exception:
                return True
        time.sleep(0.1)
    try:
        return bool(mt5.worker_queue_idle())
    except Exception:
        return True


def _install_watchdog_script(base_dir: Path) -> Path:
    """Copy the stdlib watchdog into data/ so it survives a bad program swap."""
    source = base_dir / "update_health_watchdog.py"
    if not source.is_file():
        # Dev / package layout fallback.
        source = Path(__file__).resolve().parents[2] / "update_health_watchdog.py"
    destination = base_dir / "data" / "update_health_watchdog.py"
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)
    return destination


def spawn_health_watchdog(base_dir: Path, backup_dir: Path, timeout: int = _WATCHDOG_TIMEOUT_SECONDS) -> None:
    script = _install_watchdog_script(base_dir)
    python = str(_python(base_dir))
    args = [
        python,
        str(script),
        "--base-dir",
        str(base_dir),
        "--backup-dir",
        str(backup_dir),
        "--timeout",
        str(int(timeout)),
        "--port",
        "8765",
    ]
    kwargs: dict = {"args": args, "cwd": str(base_dir), "close_fds": True}
    if os.name == "nt":
        flags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS  # type: ignore[attr-defined]
        flags |= getattr(subprocess, "CREATE_NO_WINDOW", 0)
        kwargs["creationflags"] = flags
    subprocess.Popen(**kwargs)


def _download_incoming(tmp: Path) -> tuple[Path, Path]:
    archive = tmp / "update.zip"
    request = urllib.request.Request(ZIP_URL, headers={"User-Agent": "tg-mt5-copier"})
    with urllib.request.urlopen(request, timeout=120) as response:
        archive.write_bytes(response.read())
    extract = tmp / "src"
    with zipfile.ZipFile(archive) as bundle:
        bundle.extractall(extract)
    roots = [item for item in extract.iterdir() if item.is_dir()]
    if len(roots) != 1:
        raise RuntimeError("Downloaded update did not contain the project.")
    root = roots[0]
    incoming = root / "telegram_mt5_desktop"
    if not incoming.is_dir():
        raise RuntimeError("Downloaded update is missing telegram_mt5_desktop.")
    return incoming, root


def apply_update(base_dir: Path) -> dict:
    """Download main, pre-flight, back up, swap, and arm the health watchdog."""
    global _apply_started
    with _lock:
        if _apply_started:
            return {"ok": False, "message": "An update is already running."}
        _apply_started = True
    try:
        base_dir = base_dir.resolve()
        python = _python(base_dir)
        if not wait_for_mt5_queue_idle(timeout=60.0):
            with _lock:
                _apply_started = False
            return {
                "ok": False,
                "message": "Update postponed: an MT5 order is still in progress. Try again in a moment.",
            }

        with tempfile.TemporaryDirectory() as tmp:
            incoming, root = _download_incoming(Path(tmp))
            ok, detail = preflight_incoming(python, incoming)
            if not ok:
                with _lock:
                    _apply_started = False
                return {
                    "ok": False,
                    "message": f"Update refused — pre-flight import failed. {detail}",
                }

            backup = create_program_backup(base_dir)
            spawn_health_watchdog(base_dir, backup)

            reset_installed_screens(incoming, base_dir)
            copy_update(incoming, base_dir)
            scripts = root / "scripts"
            if scripts.is_dir():
                copy_update(scripts, base_dir.parent / "scripts")

        subprocess.run(
            [str(python), "-m", "pip", "install", "-r", str(base_dir / "requirements.txt")],
            check=True,
            cwd=str(base_dir),
            timeout=300,
        )
        marker = base_dir / "data" / ".start_copier_after_update"
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text("1", encoding="utf-8")
        return {
            "ok": True,
            "message": (
                "Update installed. The app will restart, wait for any in-flight order to finish, "
                "reload the screens, and start the copier again. Open positions stay in MT5; "
                "management resumes after restart. Your login and settings were kept. "
                "If the new version fails to start within about two minutes, the previous "
                "version is restored automatically."
            ),
        }
    except Exception as exc:
        with _lock:
            _apply_started = False
        return {"ok": False, "message": f"Update failed: {exc}"}


def _spawn_relauncher(base_dir: Path) -> None:
    """Detached helper: start uvicorn again if the desktop shell does not."""
    python = str(_python(base_dir))
    kwargs: dict = {
        "args": [python, "-m", "server.relaunch"],
        "cwd": str(base_dir),
        "close_fds": True,
    }
    if os.name == "nt":
        kwargs["creationflags"] = (
            subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS  # type: ignore[attr-defined]
        )
        kwargs["creationflags"] |= getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.Popen(**kwargs)


def restart_process_soon(base_dir: Path | None = None) -> None:
    def _restart() -> None:
        time.sleep(1.5)
        if base_dir is not None:
            try:
                _spawn_relauncher(base_dir)
            except Exception:
                pass
        os._exit(0)

    threading.Thread(target=_restart, daemon=True).start()
