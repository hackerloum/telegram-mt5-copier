# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for TG→MT5 Copier backend server
# Run: .venv\Scripts\pyinstaller server.spec

from PyInstaller.utils.hooks import collect_all, collect_submodules

block_cipher = None

# Collect all telethon submodules (it uses dynamic imports internally)
telethon_datas, telethon_binaries, telethon_hiddenimports = collect_all("telethon")

# Collect all cryptg (optional telethon crypto speedup)
try:
    cryptg_datas, cryptg_binaries, cryptg_hiddenimports = collect_all("cryptg")
except Exception:
    cryptg_datas, cryptg_binaries, cryptg_hiddenimports = [], [], []

a = Analysis(
    ["server_entry.py"],
    pathex=["."],
    binaries=telethon_binaries + cryptg_binaries,
    datas=telethon_datas + cryptg_datas,
    hiddenimports=[
        # uvicorn
        "uvicorn.lifespan.on",
        "uvicorn.lifespan.off",
        "uvicorn.protocols.http.h11_impl",
        "uvicorn.protocols.http.httptools_impl",
        "uvicorn.protocols.websockets.websockets_impl",
        "uvicorn.protocols.websockets.wsproto_impl",
        "uvicorn.logging",
        "uvicorn.loops.asyncio",
        "uvicorn.loops.auto",
        # fastapi / starlette
        "anyio._backends._asyncio",
        "anyio._backends._trio",
        "starlette.routing",
        "starlette.middleware.cors",
        # websockets
        "websockets.legacy.server",
        "websockets.legacy.client",
        # telethon extras
        *telethon_hiddenimports,
        *cryptg_hiddenimports,
        # app modules
        "app.services.database",
        "app.services.settings_service",
        "app.services.mt5_service",
        "app.services.telegram_service",
        "app.services.risk_manager",
        "app.services.signal_parser",
        "app.services.trade_executor",
        "app.services.notification_service",
        "app.services.report_service",
        "app.services.vps_service",
        "server.main",
        "server.deps",
        "server.ws_manager",
        "server.routes.copier",
        "server.routes.channels",
        "server.routes.positions",
        "server.routes.signals",
        "server.routes.settings",
        "server.routes.symbols",
        "server.routes.news",
        "server.routes.tools",
        "server.routes.replay",
        "server.routes.history",
        "server.routes.setup",
        "server.routes.auth",
        "app.services.ai_service",
        "anthropic",
        "httpx",
        "httpcore",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # Exclude the PySide6 UI — not needed in the server
        "PySide6",
        "PySide6.QtCore",
        "PySide6.QtWidgets",
        "PySide6.QtGui",
        # Exclude test frameworks
        "pytest",
        "unittest",
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="server",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,         # UPX can cause false-positive AV warnings
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,     # no console window in production
    disable_windowed_traceback=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=None,
)
