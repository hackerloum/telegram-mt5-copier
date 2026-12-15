import os
from pathlib import Path


class VPSService:
    def __init__(self, app_root: Path):
        self.app_root = app_root

    def create_startup_script(self) -> Path:
        startup = Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
        startup.mkdir(parents=True, exist_ok=True)
        mt5 = self._find_mt5()
        copier = self._find_copier_exe()
        lines = ["@echo off"]
        if mt5:
            lines.append(f'start "" "{mt5}"')
            lines.append("timeout /t 20 /nobreak >nul")
        else:
            lines.append("echo MetaTrader 5 was not found. Open it yourself, then this script starts the copier.")
        if copier:
            lines.append(f'start "" "{copier}"')
        else:
            lines.append("echo TG-MT5 Copier.exe was not found. Install the app, then run this tool again.")
        script = startup / "TelegramMT5Copier.bat"
        script.write_text("\r\n".join(lines) + "\r\n", encoding="utf-8")
        return script

    def _find_mt5(self) -> Path | None:
        candidates = []
        env_path = self.app_root / ".env"
        if env_path.exists():
            for line in env_path.read_text(encoding="utf-8-sig").splitlines():
                if line.startswith("MT5_PATH="):
                    value = line.split("=", 1)[1].strip().strip('"')
                    if value:
                        candidates.append(Path(value))
        candidates.extend([
            Path(r"C:\Program Files\MetaTrader 5\terminal64.exe"),
            Path(r"C:\Program Files (x86)\MetaTrader 5\terminal64.exe"),
        ])
        for candidate in candidates:
            if candidate.is_file():
                return candidate
        return None

    def _find_copier_exe(self) -> Path | None:
        local = Path(os.environ.get("LOCALAPPDATA", ""))
        names = ("TG-MT5 Copier.exe", "tg-mt5-copier.exe")
        direct = [
            local / "TG-MT5 Copier" / "TG-MT5 Copier.exe",
            local / "Programs" / "TG-MT5 Copier" / "TG-MT5 Copier.exe",
        ]
        for candidate in direct:
            if candidate.is_file():
                return candidate
        roots = [local, local / "Programs"]
        for root in roots:
            if not root.is_dir():
                continue
            for name in names:
                for match in root.glob(f"*/{name}"):
                    if match.is_file():
                        return match
        return None
