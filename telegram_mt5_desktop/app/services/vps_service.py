import os
from pathlib import Path


class VPSService:
    def __init__(self, app_root: Path):
        self.app_root = app_root

    def create_startup_script(self) -> Path:
        startup = Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
        startup.mkdir(parents=True, exist_ok=True)
        script = startup / "TelegramMT5Copier.bat"
        script.write_text(
            f'@echo off\ncd /d "{self.app_root}"\nstart "" "{self.app_root / ".venv" / "Scripts" / "pythonw.exe"}" "{self.app_root / "main.py"}"\n',
            encoding="utf-8",
        )
        return script

