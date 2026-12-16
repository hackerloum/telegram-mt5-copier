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
CHANGELOG_URL = "https://raw.githubusercontent.com/hackerloum/telegram-mt5-copier/main/telegram_mt5_desktop/CHANGELOG.md"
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


def _http_text(url: str, timeout: int = 12) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": "tg-mt5-copier"})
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
    # When we know the published latest, drop anything listed above it (draft noise).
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
            # Update can still install; notes are optional.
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
        # Ensure the trading copier resumes after the process comes back.
        marker = base_dir / "data" / ".start_copier_after_update"
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text("1", encoding="utf-8")
        return {
            "ok": True,
            "message": (
                "Update installed. The app will restart, the window will reload, "
                "and the copier will start again. Your login and settings were kept."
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
        import time

        time.sleep(1.5)
        if base_dir is not None:
            try:
                _spawn_relauncher(base_dir)
            except Exception:
                pass
        os._exit(0)

    threading.Thread(target=_restart, daemon=True).start()
