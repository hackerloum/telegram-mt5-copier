"""
PyInstaller entry point for the TG→MT5 Copier backend server.

When running as a frozen bundle (server.exe), resolves BASE_DIR from:
  1. COPIER_BASE_DIR environment variable (set by Tauri at launch)
  2. Directory next to server.exe itself (for standalone use)

When running as a plain Python script, falls back to the normal
relative-path logic in deps.py.
"""
import os
import sys
import shutil
from pathlib import Path


def _resolve_base_dir() -> Path:
    if "COPIER_BASE_DIR" in os.environ:
        return Path(os.environ["COPIER_BASE_DIR"])
    # Standalone: data lives next to the exe
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    # Script mode: not used, deps.py handles it
    return Path(__file__).parent


def _first_run_migration(base_dir: Path) -> None:
    """
    If base_dir has no .env, try to copy one from the sibling
    telegram_mt5_desktop directory (upgrading from the old venv setup).
    """
    env_target = base_dir / ".env"
    if env_target.exists():
        return

    # Look for existing .env alongside the exe or one level up
    candidates = [
        Path(sys.executable).parent / ".env",
        Path(sys.executable).parent.parent / ".env",
        Path(sys.executable).parent.parent / "telegram_mt5_desktop" / ".env",
    ]
    for candidate in candidates:
        if candidate.exists():
            shutil.copy2(candidate, env_target)
            break
    else:
        # Create a template so the app at least starts
        env_target.write_text(
            "# TG → MT5 Copier configuration\n"
            "TELEGRAM_API_ID=\n"
            "TELEGRAM_API_HASH=\n"
            "TELEGRAM_SESSION_NAME=tg_mt5_copier\n",
            encoding="utf-8",
        )

    # Migrate existing database if present
    db_target = base_dir / "data" / "copier.sqlite3"
    if not db_target.exists():
        (base_dir / "data").mkdir(parents=True, exist_ok=True)
        db_candidates = [
            Path(sys.executable).parent / "data" / "copier.sqlite3",
            Path(sys.executable).parent.parent / "data" / "copier.sqlite3",
            Path(sys.executable).parent.parent / "telegram_mt5_desktop" / "data" / "copier.sqlite3",
        ]
        for candidate in db_candidates:
            if candidate.exists():
                shutil.copy2(candidate, db_target)
                break


if __name__ == "__main__":
    import uvicorn

    if getattr(sys, "frozen", False):
        base_dir = _resolve_base_dir()
        base_dir.mkdir(parents=True, exist_ok=True)
        os.environ["COPIER_BASE_DIR"] = str(base_dir)
        _first_run_migration(base_dir)

    # log_config=None prevents uvicorn from touching sys.stdout/stderr
    # which are None when running as a noconsole PyInstaller bundle.
    uvicorn.run(
        "server.main:app",
        host="127.0.0.1",
        port=8765,
        log_config=None,
    )
