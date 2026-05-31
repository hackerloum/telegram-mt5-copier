# TG→MT5 Copier — All Improvements Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add 10 production-quality improvements: build script, app icon + branding, system tray, server watchdog, Windows toasts, per-channel reverse/SL/TP rules, first-run credentials wizard, Telegram session login UI, and auto-updater.

**Architecture:** The app is a Tauri 2 shell (Rust `lib.rs`) wrapping a React/TypeScript frontend that communicates with a FastAPI Python backend (`server.exe`) over `localhost:8765`. Data lives at `%APPDATA%\tg-mt5-copier\`. Tauri plugins are added to `Cargo.toml` + `lib.rs`. Python routes go in `telegram_mt5_desktop/server/routes/`. React pages/components go in `ui/src/`.

**Tech Stack:** Rust/Tauri 2, React 18 + TypeScript, TanStack Query v5, Tailwind CSS + shadcn/ui, FastAPI + Python 3.13, SQLite (via `database.py`), PyInstaller for bundling.

---

## File Map

### Modified
- `ui/src-tauri/Cargo.toml` — add `tauri-plugin-updater`, `tauri-plugin-notification`, `tauri-plugin-tray`
- `ui/src-tauri/src/lib.rs` — watchdog thread, tray icon, updater init, notification init
- `ui/src-tauri/tauri.conf.json` — updater config, tray config, installer branding
- `ui/src-tauri/icons/*` — replace with branded icons
- `ui/src/App.tsx` — wrap with `<SetupGuard>` (shows wizard if unconfigured)
- `ui/src/api/queries.ts` — add setup/auth hooks
- `telegram_mt5_desktop/app/services/database.py` — add `reverse_signal`, `disable_sl`, `disable_tp` columns migration
- `telegram_mt5_desktop/server/routes/channels.py` — expose new fields
- `telegram_mt5_desktop/server/routes/settings.py` — add `GET /setup/status`, `POST /setup/save`, `GET /setup/env`
- `telegram_mt5_desktop/server/deps.py` — no change needed

### Created
- `scripts/build.ps1` — one-command full rebuild
- `ui/src/pages/Setup.tsx` — first-run wizard (4-step: welcome, Telegram creds, MT5 path, done)
- `ui/src/components/SetupGuard.tsx` — checks setup status, renders wizard or children
- `ui/src/components/TelegramAuthModal.tsx` — phone + OTP flow
- `telegram_mt5_desktop/server/routes/auth.py` — Telegram session auth endpoints
- `telegram_mt5_desktop/server/routes/setup.py` — first-run config endpoints

---

## Task 1: Build Script

**Files:**
- Create: `scripts/build.ps1`

- [ ] **Step 1: Create the build script**

```powershell
# scripts/build.ps1
# One-command rebuild: PyInstaller → copy binary → Tauri build
param(
    [switch]$SkipPyInstaller  # pass -SkipPyInstaller to reuse existing server.exe
)

$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
$desktop = Join-Path $root "telegram_mt5_desktop"
$tauri   = Join-Path $root "ui"
$binDir  = Join-Path $tauri "src-tauri\binaries"

Write-Host "`n=== TG-MT5 Copier Build ===" -ForegroundColor Cyan

if (-not $SkipPyInstaller) {
    Write-Host "`n[1/3] Building server.exe with PyInstaller..." -ForegroundColor Yellow
    Push-Location $desktop
    .venv\Scripts\pyinstaller server.spec --distpath dist --workpath build_tmp --noconfirm
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }
    Pop-Location
    Write-Host "      Done." -ForegroundColor Green
} else {
    Write-Host "`n[1/3] Skipping PyInstaller (using existing server.exe)" -ForegroundColor DarkGray
}

Write-Host "`n[2/3] Copying server.exe to Tauri binaries..." -ForegroundColor Yellow
New-Item -ItemType Directory -Force $binDir | Out-Null
Copy-Item (Join-Path $desktop "dist\server.exe") `
          (Join-Path $binDir "server-x86_64-pc-windows-msvc.exe") -Force
Write-Host "      Done." -ForegroundColor Green

Write-Host "`n[3/3] Building Tauri installer..." -ForegroundColor Yellow
$env:PATH = "$env:USERPROFILE\.cargo\bin;$env:PATH"
Push-Location $tauri
bun run tauri build
if ($LASTEXITCODE -ne 0) { throw "Tauri build failed" }
Pop-Location
Write-Host "      Done." -ForegroundColor Green

$nsis = Get-Item (Join-Path $tauri "src-tauri\target\release\bundle\nsis\*.exe")
Write-Host "`n=== Build complete ===" -ForegroundColor Cyan
Write-Host "Installer: $($nsis.FullName)  ($([math]::Round($nsis.Length/1MB,1)) MB)" -ForegroundColor White
```

- [ ] **Step 2: Test the script (quick path only)**

```powershell
cd "C:\Users\Ghost\Documents\telgram copier"
.\scripts\build.ps1 -SkipPyInstaller
```
Expected: Copies `server.exe`, builds Tauri, prints installer path. Exit 0.

- [ ] **Step 3: Commit**

```powershell
git add scripts/build.ps1
git commit -m "feat: add build.ps1 one-command build script"
```

---

## Task 2: App Icon + Installer Branding

**Files:**
- Modify: `ui/src-tauri/tauri.conf.json`
- Modify: `ui/src-tauri/icons/` — generate icon using Python

- [ ] **Step 1: Generate a branded icon using Python + Pillow**

```powershell
cd "C:\Users\Ghost\Documents\telgram copier\telegram_mt5_desktop"
.venv\Scripts\pip install Pillow --quiet
.venv\Scripts\python - << 'EOF'
from PIL import Image, ImageDraw, ImageFont
import os, struct, zlib

def make_icon(size):
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    # Dark background circle
    d.ellipse([2, 2, size-3, size-3], fill=(15, 23, 42))
    # Green accent ring
    d.ellipse([2, 2, size-3, size-3], outline=(34, 197, 94), width=max(2, size//20))
    # "TG" text
    font_size = size // 3
    try:
        font = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", font_size)
    except Exception:
        font = ImageFont.load_default()
    text = "TG"
    bbox = d.textbbox((0, 0), text, font=font)
    tw, th = bbox[2]-bbox[0], bbox[3]-bbox[1]
    d.text(((size-tw)//2, (size-th)//2 - size//20), text, fill=(34, 197, 94), font=font)
    return img

out = "../ui/src-tauri/icons"
os.makedirs(out, exist_ok=True)

make_icon(32).save(f"{out}/32x32.png")
make_icon(128).save(f"{out}/128x128.png")
make_icon(256).save(f"{out}/128x128@2x.png")
make_icon(256).save(f"{out}/icon.png")

# ICO (multi-size)
sizes = [16, 32, 48, 64, 128, 256]
imgs = [make_icon(s) for s in sizes]
imgs[0].save(f"{out}/icon.ico", format="ICO", sizes=[(s,s) for s in sizes], append_images=imgs[1:])

print("Icons generated OK")
EOF
```
Expected: prints "Icons generated OK", icons in `ui/src-tauri/icons/`.

- [ ] **Step 2: Update `tauri.conf.json` with branding**

Edit `ui/src-tauri/tauri.conf.json` — add `publisher`, `copyright`, `longDescription` inside `bundle`:

```json
{
  "$schema": "https://schema.tauri.app/config/2",
  "productName": "TG-MT5 Copier",
  "version": "0.1.0",
  "identifier": "com.tg-mt5-copier.app",
  "build": {
    "frontendDist": "../dist",
    "devUrl": "http://localhost:1420",
    "beforeDevCommand": "bun run dev",
    "beforeBuildCommand": "bun run build"
  },
  "app": {
    "windows": [
      {
        "title": "TG → MT5 Copier",
        "width": 1400,
        "height": 860,
        "minWidth": 1100,
        "minHeight": 700,
        "resizable": true,
        "decorations": true
      }
    ],
    "security": {
      "csp": null
    }
  },
  "bundle": {
    "active": true,
    "targets": "all",
    "externalBin": ["binaries/server"],
    "publisher": "TG-MT5 Copier",
    "copyright": "Copyright © 2026",
    "longDescription": "Automatically copy Telegram trading signals to MetaTrader 5.",
    "icon": [
      "icons/32x32.png",
      "icons/128x128.png",
      "icons/128x128@2x.png",
      "icons/icon.icns",
      "icons/icon.ico"
    ],
    "windows": {
      "nsis": {
        "displayLanguageSelector": false,
        "installMode": "currentUser"
      }
    }
  }
}
```

- [ ] **Step 3: Commit**

```powershell
git add ui/src-tauri/icons/ ui/src-tauri/tauri.conf.json
git commit -m "feat: add branded app icon and installer metadata"
```

---

## Task 3: Server Watchdog in Rust

**Files:**
- Modify: `ui/src-tauri/src/lib.rs`

The watchdog spawns a background thread that polls the child process every 5 seconds. If it has exited and a global `RUNNING` flag is true, it restarts it.

- [ ] **Step 1: Replace `lib.rs` with watchdog version**

```rust
use std::process::{Child, Command};
use std::sync::{Arc, Mutex, atomic::{AtomicBool, Ordering}};
use tauri::Manager;

struct ServerState {
    child: Mutex<Option<Child>>,
    running: Arc<AtomicBool>,
}

fn build_server_command(app_data_dir: &std::path::Path) -> Option<Command> {
    if cfg!(debug_assertions) {
        let server_dir = std::path::PathBuf::from("../telegram_mt5_desktop");
        let python = server_dir.join(".venv").join("Scripts").join("python.exe");
        let mut cmd = Command::new(&python);
        cmd.args(["-m", "uvicorn", "server.main:app", "--port", "8765", "--host", "127.0.0.1"])
           .current_dir(&server_dir);
        Some(cmd)
    } else {
        let server_exe = std::env::current_exe().ok()?.parent()?.join("server.exe");
        let mut cmd = Command::new(&server_exe);
        cmd.env("COPIER_BASE_DIR", app_data_dir);
        Some(cmd)
    }
}

fn start_watchdog(
    app_data_dir: std::path::PathBuf,
    state: Arc<ServerState>,
) {
    std::thread::spawn(move || {
        loop {
            std::thread::sleep(std::time::Duration::from_secs(5));
            if !state.running.load(Ordering::SeqCst) {
                break;
            }
            let exited = {
                let mut lock = state.child.lock().unwrap();
                match lock.as_mut() {
                    None => true,
                    Some(child) => matches!(child.try_wait(), Ok(Some(_))),
                }
            };
            if exited && state.running.load(Ordering::SeqCst) {
                eprintln!("[watchdog] server.exe exited — restarting…");
                if let Some(mut cmd) = build_server_command(&app_data_dir) {
                    match cmd.spawn() {
                        Ok(child) => {
                            *state.child.lock().unwrap() = Some(child);
                            eprintln!("[watchdog] server.exe restarted OK");
                        }
                        Err(e) => eprintln!("[watchdog] restart failed: {e}"),
                    }
                }
            }
        }
    });
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_opener::init())
        .setup(|app| {
            let app_data_dir = app
                .handle()
                .path()
                .app_data_dir()
                .unwrap_or_else(|_| std::path::PathBuf::from("."));
            std::fs::create_dir_all(&app_data_dir).ok();

            let state = Arc::new(ServerState {
                child: Mutex::new(None),
                running: Arc::new(AtomicBool::new(true)),
            });

            // Initial spawn
            if let Some(mut cmd) = build_server_command(&app_data_dir) {
                match cmd.spawn() {
                    Ok(child) => { *state.child.lock().unwrap() = Some(child); }
                    Err(e) => eprintln!("[setup] Failed to spawn server: {e}"),
                }
            }

            // Wait for server to bind
            std::thread::sleep(std::time::Duration::from_millis(1500));

            // Start watchdog
            start_watchdog(app_data_dir, Arc::clone(&state));

            app.manage(state);
            Ok(())
        })
        .on_window_event(|window, event| {
            if let tauri::WindowEvent::CloseRequested { .. } = event {
                if let Some(state) = window.try_state::<Arc<ServerState>>() {
                    state.running.store(false, Ordering::SeqCst);
                    if let Some(mut child) = state.child.lock().unwrap().take() {
                        let _ = child.kill();
                    }
                }
            }
        })
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}
```

- [ ] **Step 2: Verify it compiles**

```powershell
$env:PATH = "$env:USERPROFILE\.cargo\bin;$env:PATH"
cd "C:\Users\Ghost\Documents\telgram copier\ui\src-tauri"
cargo check
```
Expected: `Finished` with no errors.

- [ ] **Step 3: Commit**

```powershell
git add ui/src-tauri/src/lib.rs
git commit -m "feat: server watchdog — auto-restart server.exe on crash"
```

---

## Task 4: System Tray Icon + Minimize-to-Tray

**Files:**
- Modify: `ui/src-tauri/Cargo.toml` — add `tauri-plugin-tray`
- Modify: `ui/src-tauri/src/lib.rs` — tray setup
- Modify: `ui/src-tauri/tauri.conf.json` — tray permission

- [ ] **Step 1: Add the tray plugin to `Cargo.toml`**

```toml
[dependencies]
tauri = { version = "2", features = [] }
tauri-plugin-opener = "2"
tauri-plugin-tray = "2"
serde = { version = "1", features = ["derive"] }
serde_json = "1"
```

- [ ] **Step 2: Add tray capability — create `ui/src-tauri/capabilities/tray.json`**

```json
{
  "$schema": "../gen/schemas/desktop-schema.json",
  "identifier": "tray",
  "description": "System tray access",
  "windows": ["main"],
  "permissions": [
    "tray:default"
  ]
}
```

- [ ] **Step 3: Update `lib.rs` — add tray after the existing watchdog setup inside `setup`**

Add at the top of `lib.rs`:
```rust
use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
use tauri::menu::{Menu, MenuItem};
```

Inside `.setup(|app| { ... })`, after `app.manage(state);`, add:

```rust
            // ── System tray ──────────────────────────────────────────────
            let show_item = MenuItem::with_id(app, "show", "Show Window", true, None::<&str>)?;
            let quit_item = MenuItem::with_id(app, "quit", "Quit", true, None::<&str>)?;
            let menu = Menu::with_items(app, &[&show_item, &quit_item])?;

            let _tray = TrayIconBuilder::new()
                .icon(app.default_window_icon().unwrap().clone())
                .menu(&menu)
                .tooltip("TG → MT5 Copier")
                .on_menu_event(|app, event| match event.id.as_ref() {
                    "show" => {
                        if let Some(win) = app.get_webview_window("main") {
                            let _ = win.show();
                            let _ = win.set_focus();
                        }
                    }
                    "quit" => app.exit(0),
                    _ => {}
                })
                .on_tray_icon_event(|tray, event| {
                    if let TrayIconEvent::Click {
                        button: MouseButton::Left,
                        button_state: MouseButtonState::Up,
                        ..
                    } = event {
                        let app = tray.app_handle();
                        if let Some(win) = app.get_webview_window("main") {
                            let _ = win.show();
                            let _ = win.set_focus();
                        }
                    }
                })
                .build(app)?;
```

Change `CloseRequested` handler to hide instead of close:
```rust
        .on_window_event(|window, event| {
            if let tauri::WindowEvent::CloseRequested { api, .. } = event {
                api.prevent_close();
                let _ = window.hide();
            }
        })
```

> **Note:** Move the shutdown logic to the `quit` menu item handler instead.

- [ ] **Step 4: Cargo check**

```powershell
$env:PATH = "$env:USERPROFILE\.cargo\bin;$env:PATH"
cd "C:\Users\Ghost\Documents\telgram copier\ui\src-tauri"
cargo check
```
Expected: `Finished` with no errors.

- [ ] **Step 5: Commit**

```powershell
git add ui/src-tauri/Cargo.toml ui/src-tauri/src/lib.rs ui/src-tauri/capabilities/
git commit -m "feat: system tray with minimize-to-tray and quit menu"
```

---

## Task 5: Windows Toast Notifications via Tauri Plugin

**Files:**
- Modify: `ui/src-tauri/Cargo.toml` — add `tauri-plugin-notification`
- Modify: `ui/src-tauri/src/lib.rs` — init plugin
- Modify: `ui/src/api/queries.ts` — expose a `sendNotification` helper
- Create: `ui/src-tauri/capabilities/notification.json`

- [ ] **Step 1: Add plugin to `Cargo.toml`**

```toml
[dependencies]
tauri = { version = "2", features = [] }
tauri-plugin-opener = "2"
tauri-plugin-tray = "2"
tauri-plugin-notification = "2"
serde = { version = "1", features = ["derive"] }
serde_json = "1"
```

- [ ] **Step 2: Create capability file `ui/src-tauri/capabilities/notification.json`**

```json
{
  "$schema": "../gen/schemas/desktop-schema.json",
  "identifier": "notification",
  "description": "Native notifications",
  "windows": ["main"],
  "permissions": [
    "notification:default"
  ]
}
```

- [ ] **Step 3: Init plugin in `lib.rs`**

In `tauri::Builder::default()`, add:
```rust
        .plugin(tauri_plugin_notification::init())
```

- [ ] **Step 4: Install the JS package**

```powershell
cd "C:\Users\Ghost\Documents\telgram copier\ui"
bun add @tauri-apps/plugin-notification
```

- [ ] **Step 5: Create `ui/src/lib/notify.ts`**

```typescript
import { sendNotification as tauriNotify, isPermissionGranted, requestPermission } from "@tauri-apps/plugin-notification";

export async function notify(title: string, body: string) {
  let granted = await isPermissionGranted();
  if (!granted) {
    const permission = await requestPermission();
    granted = permission === "granted";
  }
  if (granted) {
    tauriNotify({ title, body });
  }
}
```

- [ ] **Step 6: Wire notifications into the copier start/stop and signal mutations**

In `ui/src/api/queries.ts`, import and call `notify` in the `onSuccess` callbacks of the copier start/stop mutations:

```typescript
import { notify } from "@/lib/notify";

// In useStartCopier:
export function useStartCopier() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api.post("/copier/start"),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["status"] });
      notify("TG-MT5 Copier", "Copier started — monitoring channels");
    },
  });
}

// In useStopCopier:
export function useStopCopier() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api.post("/copier/stop"),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["status"] });
      notify("TG-MT5 Copier", "Copier stopped");
    },
  });
}
```

- [ ] **Step 7: Commit**

```powershell
git add ui/src-tauri/Cargo.toml ui/src-tauri/src/lib.rs ui/src-tauri/capabilities/ ui/src/lib/notify.ts ui/src/api/queries.ts ui/package.json bun.lock
git commit -m "feat: Windows toast notifications for copier start/stop"
```

---

## Task 6: Per-Channel Reverse Signal + Disable SL/TP

**Files:**
- Modify: `telegram_mt5_desktop/app/services/database.py` — add 3 columns + migration
- Modify: `telegram_mt5_desktop/server/routes/channels.py` — expose in API
- Modify: `ui/src/pages/Channels.tsx` — add 3 toggle columns

- [ ] **Step 1: Add migration to `database.py` `initialize()` method**

After the `CREATE TABLE IF NOT EXISTS channels` block, inside `cur.executescript(...)`, add these ALTER statements (SQLite ignores them if the column already exists when wrapped in a try):

Replace the `initialize` method body with:

```python
    def initialize(self) -> None:
        with self._lock:
            cur = self._conn.cursor()
            cur.executescript("""
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS channels (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    identifier TEXT NOT NULL UNIQUE,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    lot_override REAL,
                    max_trades_per_signal INTEGER NOT NULL DEFAULT 0,
                    pending_expiry_minutes INTEGER NOT NULL DEFAULT 240,
                    tp_mode TEXT NOT NULL DEFAULT 'all',
                    lot_mode TEXT NOT NULL DEFAULT 'same_per_tp',
                    execution_mode TEXT NOT NULL DEFAULT 'multi_order',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
            """)
            # Non-destructive migrations for new columns
            for col, definition in [
                ("reverse_signal", "INTEGER NOT NULL DEFAULT 0"),
                ("disable_sl",     "INTEGER NOT NULL DEFAULT 0"),
                ("disable_tp",     "INTEGER NOT NULL DEFAULT 0"),
            ]:
                try:
                    cur.execute(f"ALTER TABLE channels ADD COLUMN {col} {definition}")
                except Exception:
                    pass  # column already exists

            cur.executescript("""
                CREATE TABLE IF NOT EXISTS signals ( ... );  -- unchanged
            """)
            # ... rest of tables unchanged
```

> **Important:** Copy the full `executescript` from the existing file. Only add the ALTER TABLE loop. Do NOT rewrite the rest of the method.

- [ ] **Step 2: Update `channels.py` route — add new fields to `ProfileUpdate` and `list_channels`**

```python
from fastapi import APIRouter
from pydantic import BaseModel
from server.deps import database

router = APIRouter()


class AddChannel(BaseModel):
    identifier: str


class ProfileUpdate(BaseModel):
    id: int
    lot_override: float | None = None
    max_trades_per_signal: int
    pending_expiry_minutes: int
    tp_mode: str
    lot_mode: str
    execution_mode: str
    reverse_signal: bool = False
    disable_sl: bool = False
    disable_tp: bool = False


@router.get("/channels")
def list_channels():
    return [dict(row) for row in database.list_channels()]


@router.post("/channels")
def add_channel(body: AddChannel):
    database.add_channel(body.identifier)
    return {"ok": True}


@router.put("/channels/profiles")
def save_profiles(profiles: list[ProfileUpdate]):
    for p in profiles:
        database.update_channel_profile(
            p.id, p.lot_override, p.max_trades_per_signal,
            p.pending_expiry_minutes, p.tp_mode, p.lot_mode, p.execution_mode,
            p.reverse_signal, p.disable_sl, p.disable_tp,
        )
    return {"ok": True}


@router.delete("/channels/{channel_id}")
def remove_channel(channel_id: int):
    database.remove_channel(channel_id)
    return {"ok": True}


@router.patch("/channels/{channel_id}/enabled")
def set_enabled(channel_id: int, enabled: bool):
    database.set_channel_enabled(channel_id, enabled)
    return {"ok": True}
```

- [ ] **Step 3: Update `database.py` `update_channel_profile` method**

Find and replace the `update_channel_profile` method:

```python
    def update_channel_profile(
        self,
        channel_id: int,
        lot_override,
        max_trades_per_signal: int,
        pending_expiry_minutes: int,
        tp_mode: str,
        lot_mode: str,
        execution_mode: str,
        reverse_signal: bool = False,
        disable_sl: bool = False,
        disable_tp: bool = False,
    ) -> None:
        with self._lock:
            self._conn.execute(
                """UPDATE channels SET
                     lot_override=?, max_trades_per_signal=?, pending_expiry_minutes=?,
                     tp_mode=?, lot_mode=?, execution_mode=?,
                     reverse_signal=?, disable_sl=?, disable_tp=?
                   WHERE id=?""",
                (lot_override, max_trades_per_signal, pending_expiry_minutes,
                 tp_mode, lot_mode, execution_mode,
                 int(reverse_signal), int(disable_sl), int(disable_tp),
                 channel_id),
            )
            self._conn.commit()
```

- [ ] **Step 4: Update `ui/src/pages/Channels.tsx` — add the 3 toggle columns**

Add to the `Channel` type:
```typescript
type Channel = {
  id: number;
  identifier: string;
  enabled: number;
  lot_override: number | null;
  max_trades_per_signal: number;
  pending_expiry_minutes: number;
  tp_mode: string;
  lot_mode: string;
  execution_mode: string;
  reverse_signal: number;
  disable_sl: number;
  disable_tp: number;
};
```

In `handleSave`, add to each profile object:
```typescript
reverse_signal: !!(edits[ch.id]?.reverse_signal ?? ch.reverse_signal),
disable_sl:     !!(edits[ch.id]?.disable_sl ?? ch.disable_sl),
disable_tp:     !!(edits[ch.id]?.disable_tp ?? ch.disable_tp),
```

Add three `Switch` columns to the channel table — after the `lot_mode` column and before the delete button:

```tsx
{/* Reverse */}
<td className="px-3 py-2 text-center">
  <Switch
    checked={!!(edits[ch.id]?.reverse_signal ?? ch.reverse_signal)}
    onCheckedChange={v => patch(ch.id, "reverse_signal", v ? 1 : 0)}
  />
</td>
{/* No SL */}
<td className="px-3 py-2 text-center">
  <Switch
    checked={!!(edits[ch.id]?.disable_sl ?? ch.disable_sl)}
    onCheckedChange={v => patch(ch.id, "disable_sl", v ? 1 : 0)}
  />
</td>
{/* No TP */}
<td className="px-3 py-2 text-center">
  <Switch
    checked={!!(edits[ch.id]?.disable_tp ?? ch.disable_tp)}
    onCheckedChange={v => patch(ch.id, "disable_tp", v ? 1 : 0)}
  />
</td>
```

Add matching `<th>` headers: `Reverse`, `No SL`, `No TP`.

- [ ] **Step 5: Wire `reverse_signal`/`disable_sl`/`disable_tp` in `trade_executor.py`**

In `telegram_mt5_desktop/app/services/trade_executor.py`, find where the signal is executed. After loading channel config, apply overrides:

```python
# Apply per-channel overrides
if channel.get("reverse_signal"):
    signal["direction"] = "SELL" if signal["direction"] == "BUY" else "BUY"
if channel.get("disable_sl"):
    signal["sl"] = None
if channel.get("disable_tp"):
    signal["tps"] = []
```

> **Note:** The exact field names depend on `signal_parser.py` output. Check `parsed_signal` JSON keys and map accordingly.

- [ ] **Step 6: Commit**

```powershell
git add telegram_mt5_desktop/app/services/database.py \
        telegram_mt5_desktop/server/routes/channels.py \
        telegram_mt5_desktop/app/services/trade_executor.py \
        ui/src/pages/Channels.tsx
git commit -m "feat: per-channel reverse signal, disable SL, disable TP"
```

---

## Task 7: First-Run Credentials Wizard

**Files:**
- Create: `telegram_mt5_desktop/server/routes/setup.py`
- Modify: `telegram_mt5_desktop/server/main.py` — register router
- Create: `ui/src/pages/Setup.tsx`
- Create: `ui/src/components/SetupGuard.tsx`
- Modify: `ui/src/App.tsx`
- Modify: `ui/src/api/queries.ts`

- [ ] **Step 1: Create `telegram_mt5_desktop/server/routes/setup.py`**

```python
"""
Setup routes — check if first-run config is needed and save it.
"""
import os
import re
from pathlib import Path
from fastapi import APIRouter
from pydantic import BaseModel
from server.deps import ENV_PATH

router = APIRouter()


def _read_env() -> dict:
    env = {}
    if ENV_PATH.exists():
        for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, _, v = line.partition("=")
                env[k.strip()] = v.strip()
    return env


def _write_env(data: dict) -> None:
    ENV_PATH.parent.mkdir(parents=True, exist_ok=True)
    lines = []
    existing = _read_env()
    existing.update(data)
    for k, v in existing.items():
        lines.append(f"{k}={v}")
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
    # Reload env in-process so Telethon picks up new values immediately
    from dotenv import load_dotenv
    load_dotenv(ENV_PATH, override=True)
    return {"ok": True}
```

- [ ] **Step 2: Register the setup router in `server/main.py`**

Open `telegram_mt5_desktop/server/main.py` and add:
```python
from server.routes.setup import router as setup_router
# ...
app.include_router(setup_router)
```

- [ ] **Step 3: Add `useSetupStatus` and `useSaveSetup` hooks to `ui/src/api/queries.ts`**

```typescript
// Setup
export function useSetupStatus() {
  return useQuery({
    queryKey: ["setup-status"],
    queryFn: () => api.get("/setup/status").then(r => r.data as {
      configured: boolean;
      has_api_id: boolean;
      has_api_hash: boolean;
      has_mt5_path: boolean;
      session_name: string;
    }),
    staleTime: 30_000,
  });
}

export function useSaveSetup() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: {
      telegram_api_id: string;
      telegram_api_hash: string;
      mt5_path: string;
      session_name: string;
    }) => api.post("/setup/save", body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["setup-status"] }),
  });
}
```

- [ ] **Step 4: Create `ui/src/pages/Setup.tsx`**

```tsx
import { useState } from "react";
import { useSaveSetup } from "@/api/queries";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { CheckCircle, ArrowRight } from "lucide-react";

type Step = "welcome" | "telegram" | "mt5" | "done";

export default function Setup({ onComplete }: { onComplete: () => void }) {
  const [step, setStep] = useState<Step>("welcome");
  const [apiId, setApiId] = useState("");
  const [apiHash, setApiHash] = useState("");
  const [mt5Path, setMt5Path] = useState("");
  const [sessionName, setSessionName] = useState("tg_mt5_copier");
  const saveSetup = useSaveSetup();

  function handleSave() {
    saveSetup.mutate(
      { telegram_api_id: apiId, telegram_api_hash: apiHash, mt5_path: mt5Path, session_name: sessionName },
      { onSuccess: () => setStep("done") }
    );
  }

  return (
    <div className="flex items-center justify-center h-screen bg-background">
      <Card className="w-full max-w-md border-border">
        {step === "welcome" && (
          <>
            <CardHeader>
              <CardTitle className="text-xl">Welcome to TG → MT5 Copier</CardTitle>
              <CardDescription>Let's set up your credentials. This only takes a minute.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <p className="text-sm text-muted-foreground">
                You'll need your <strong>Telegram API credentials</strong> from{" "}
                <span className="text-primary">my.telegram.org</span> and optionally your{" "}
                <strong>MetaTrader 5 terminal path</strong>.
              </p>
              <Button className="w-full" onClick={() => setStep("telegram")}>
                Get Started <ArrowRight className="ml-2 h-4 w-4" />
              </Button>
            </CardContent>
          </>
        )}

        {step === "telegram" && (
          <>
            <CardHeader>
              <CardTitle className="text-base">Telegram API Credentials</CardTitle>
              <CardDescription>
                Get these from <strong>my.telegram.org</strong> → API Development Tools
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="space-y-1">
                <Label>API ID</Label>
                <Input
                  placeholder="12345678"
                  value={apiId}
                  onChange={e => setApiId(e.target.value)}
                />
              </div>
              <div className="space-y-1">
                <Label>API Hash</Label>
                <Input
                  placeholder="0123456789abcdef0123456789abcdef"
                  value={apiHash}
                  onChange={e => setApiHash(e.target.value)}
                />
              </div>
              <div className="space-y-1">
                <Label>Session Name <span className="text-muted-foreground text-xs">(optional)</span></Label>
                <Input value={sessionName} onChange={e => setSessionName(e.target.value)} />
              </div>
              <Button
                className="w-full"
                disabled={!apiId || !apiHash}
                onClick={() => setStep("mt5")}
              >
                Next <ArrowRight className="ml-2 h-4 w-4" />
              </Button>
            </CardContent>
          </>
        )}

        {step === "mt5" && (
          <>
            <CardHeader>
              <CardTitle className="text-base">MetaTrader 5 Path</CardTitle>
              <CardDescription>Optional — leave blank to use the default MT5 installation.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="space-y-1">
                <Label>MT5 Terminal Path <span className="text-muted-foreground text-xs">(optional)</span></Label>
                <Input
                  placeholder="C:\Program Files\MetaTrader 5\terminal64.exe"
                  value={mt5Path}
                  onChange={e => setMt5Path(e.target.value)}
                />
              </div>
              <Button className="w-full" onClick={handleSave} disabled={saveSetup.isPending}>
                {saveSetup.isPending ? "Saving…" : "Save & Continue"}
                <ArrowRight className="ml-2 h-4 w-4" />
              </Button>
            </CardContent>
          </>
        )}

        {step === "done" && (
          <>
            <CardHeader>
              <CardTitle className="text-base flex items-center gap-2">
                <CheckCircle className="text-green-500 h-5 w-5" />
                You're all set!
              </CardTitle>
              <CardDescription>Your credentials have been saved. You can update them anytime in Settings.</CardDescription>
            </CardHeader>
            <CardContent>
              <Button className="w-full" onClick={onComplete}>
                Open Dashboard <ArrowRight className="ml-2 h-4 w-4" />
              </Button>
            </CardContent>
          </>
        )}
      </Card>
    </div>
  );
}
```

- [ ] **Step 5: Create `ui/src/components/SetupGuard.tsx`**

```tsx
import { useSetupStatus } from "@/api/queries";
import Setup from "@/pages/Setup";
import { useQueryClient } from "@tanstack/react-query";

export function SetupGuard({ children }: { children: React.ReactNode }) {
  const { data, isLoading } = useSetupStatus();
  const qc = useQueryClient();

  if (isLoading) {
    return (
      <div className="flex items-center justify-center h-screen text-muted-foreground text-sm">
        Starting server…
      </div>
    );
  }

  if (!data?.configured) {
    return (
      <Setup onComplete={() => qc.invalidateQueries({ queryKey: ["setup-status"] })} />
    );
  }

  return <>{children}</>;
}
```

- [ ] **Step 6: Wrap `App.tsx` with `SetupGuard`**

```tsx
import { SetupGuard } from "@/components/SetupGuard";

export default function App() {
  return (
    <SetupGuard>
      <div className="flex h-screen overflow-hidden bg-background">
        <Sidebar />
        <div className="flex flex-col flex-1 overflow-hidden">
          <Header />
          <main className="flex-1 overflow-y-auto p-6">
            <Suspense fallback={<PageLoader />}>
              <Routes>
                {/* ... existing routes unchanged */}
              </Routes>
            </Suspense>
          </main>
        </div>
        <Toaster position="bottom-right" theme="dark" richColors />
      </div>
    </SetupGuard>
  );
}
```

- [ ] **Step 7: Commit**

```powershell
git add telegram_mt5_desktop/server/routes/setup.py \
        telegram_mt5_desktop/server/main.py \
        ui/src/pages/Setup.tsx \
        ui/src/components/SetupGuard.tsx \
        ui/src/App.tsx \
        ui/src/api/queries.ts
git commit -m "feat: first-run credentials wizard with SetupGuard"
```

---

## Task 8: Telegram Session Login UI

**Files:**
- Create: `telegram_mt5_desktop/server/routes/auth.py`
- Modify: `telegram_mt5_desktop/server/main.py`
- Create: `ui/src/components/TelegramAuthModal.tsx`
- Modify: `ui/src/api/queries.ts`
- Modify: `ui/src/components/layout/Header.tsx` — show auth button if not connected

- [ ] **Step 1: Create `telegram_mt5_desktop/server/routes/auth.py`**

```python
"""
Telegram authentication flow endpoints.
Telethon requires an interactive sign-in: phone → code → (maybe password).
These endpoints drive that flow from the React UI.
"""
import asyncio
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from server.deps import telegram

router = APIRouter()


class PhoneRequest(BaseModel):
    phone: str  # e.g. "+447911123456"


class CodeRequest(BaseModel):
    phone: str
    code: str
    phone_code_hash: str  # returned by send_code step


class PasswordRequest(BaseModel):
    password: str


@router.get("/auth/status")
async def auth_status():
    try:
        connected = await telegram.client.is_user_authorized()
    except Exception:
        connected = False
    return {"authorized": connected}


@router.post("/auth/send_code")
async def send_code(body: PhoneRequest):
    """Start the sign-in flow — sends OTP to the phone number."""
    try:
        result = await telegram.client.send_code_request(body.phone)
        return {"phone_code_hash": result.phone_code_hash}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/auth/sign_in")
async def sign_in(body: CodeRequest):
    """Complete sign-in with the OTP code received via Telegram."""
    try:
        await telegram.client.sign_in(
            phone=body.phone,
            code=body.code,
            phone_code_hash=body.phone_code_hash,
        )
        return {"ok": True, "authorized": True}
    except Exception as e:
        # SessionPasswordNeededError → 2FA required
        if "password" in str(e).lower() or "two" in str(e).lower():
            return {"ok": False, "needs_password": True}
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/auth/sign_in_2fa")
async def sign_in_2fa(body: PasswordRequest):
    """Complete 2FA sign-in."""
    try:
        await telegram.client.sign_in(password=body.password)
        return {"ok": True, "authorized": True}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/auth/sign_out")
async def sign_out():
    try:
        await telegram.client.log_out()
    except Exception:
        pass
    return {"ok": True}
```

- [ ] **Step 2: Register auth router in `server/main.py`**

```python
from server.routes.auth import router as auth_router
app.include_router(auth_router)
```

- [ ] **Step 3: Add auth hooks to `ui/src/api/queries.ts`**

```typescript
// Telegram auth
export function useAuthStatus() {
  return useQuery({
    queryKey: ["auth-status"],
    queryFn: () => api.get("/auth/status").then(r => r.data as { authorized: boolean }),
    refetchInterval: 15_000,
  });
}

export function useSendCode() {
  return useMutation({
    mutationFn: (phone: string) =>
      api.post("/auth/send_code", { phone }).then(r => r.data as { phone_code_hash: string }),
  });
}

export function useSignIn() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { phone: string; code: string; phone_code_hash: string }) =>
      api.post("/auth/sign_in", body).then(r => r.data as { ok: boolean; needs_password?: boolean }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["auth-status"] }),
  });
}

export function useSignIn2FA() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (password: string) =>
      api.post("/auth/sign_in_2fa", { password }).then(r => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["auth-status"] }),
  });
}
```

- [ ] **Step 4: Create `ui/src/components/TelegramAuthModal.tsx`**

```tsx
import { useState } from "react";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useSendCode, useSignIn, useSignIn2FA } from "@/api/queries";
import { toast } from "sonner";

type Step = "phone" | "code" | "password" | "done";

export function TelegramAuthModal({
  open,
  onClose,
}: {
  open: boolean;
  onClose: () => void;
}) {
  const [step, setStep] = useState<Step>("phone");
  const [phone, setPhone] = useState("");
  const [codeHash, setCodeHash] = useState("");
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");

  const sendCode = useSendCode();
  const signIn = useSignIn();
  const signIn2FA = useSignIn2FA();

  function handleSendCode() {
    sendCode.mutate(phone, {
      onSuccess: data => { setCodeHash(data.phone_code_hash); setStep("code"); },
      onError: (e: any) => toast.error(e.response?.data?.detail ?? "Failed to send code"),
    });
  }

  function handleSignIn() {
    signIn.mutate({ phone, code, phone_code_hash: codeHash }, {
      onSuccess: data => {
        if (data.needs_password) { setStep("password"); }
        else { setStep("done"); toast.success("Telegram connected!"); }
      },
      onError: (e: any) => toast.error(e.response?.data?.detail ?? "Sign-in failed"),
    });
  }

  function handleSignIn2FA() {
    signIn2FA.mutate(password, {
      onSuccess: () => { setStep("done"); toast.success("Telegram connected!"); },
      onError: (e: any) => toast.error(e.response?.data?.detail ?? "2FA failed"),
    });
  }

  return (
    <Dialog open={open} onOpenChange={v => !v && onClose()}>
      <DialogContent className="sm:max-w-sm">
        <DialogHeader>
          <DialogTitle>Connect Telegram Account</DialogTitle>
        </DialogHeader>

        {step === "phone" && (
          <div className="space-y-4 pt-2">
            <div className="space-y-1">
              <Label>Phone Number</Label>
              <Input
                placeholder="+447911123456"
                value={phone}
                onChange={e => setPhone(e.target.value)}
              />
            </div>
            <Button className="w-full" onClick={handleSendCode} disabled={!phone || sendCode.isPending}>
              {sendCode.isPending ? "Sending…" : "Send Code"}
            </Button>
          </div>
        )}

        {step === "code" && (
          <div className="space-y-4 pt-2">
            <p className="text-sm text-muted-foreground">
              Enter the code Telegram sent to <strong>{phone}</strong>
            </p>
            <div className="space-y-1">
              <Label>Verification Code</Label>
              <Input
                placeholder="12345"
                value={code}
                onChange={e => setCode(e.target.value)}
              />
            </div>
            <Button className="w-full" onClick={handleSignIn} disabled={!code || signIn.isPending}>
              {signIn.isPending ? "Signing in…" : "Sign In"}
            </Button>
          </div>
        )}

        {step === "password" && (
          <div className="space-y-4 pt-2">
            <p className="text-sm text-muted-foreground">
              Your account has two-step verification enabled.
            </p>
            <div className="space-y-1">
              <Label>Cloud Password</Label>
              <Input
                type="password"
                value={password}
                onChange={e => setPassword(e.target.value)}
              />
            </div>
            <Button className="w-full" onClick={handleSignIn2FA} disabled={!password || signIn2FA.isPending}>
              {signIn2FA.isPending ? "Verifying…" : "Submit"}
            </Button>
          </div>
        )}

        {step === "done" && (
          <div className="pt-2 text-center space-y-3">
            <p className="text-sm text-green-500 font-medium">✓ Telegram connected</p>
            <Button className="w-full" onClick={onClose}>Close</Button>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}
```

- [ ] **Step 5: Add auth status indicator + modal trigger to `Header.tsx`**

In `ui/src/components/layout/Header.tsx`, import and add:

```tsx
import { useAuthStatus } from "@/api/queries";
import { TelegramAuthModal } from "@/components/TelegramAuthModal";
import { useState } from "react";

// Inside the component:
const { data: authStatus } = useAuthStatus();
const [showAuth, setShowAuth] = useState(false);

// In JSX, add before the closing header tag:
{!authStatus?.authorized && (
  <button
    onClick={() => setShowAuth(true)}
    className="text-xs px-2 py-1 rounded bg-yellow-500/10 text-yellow-400 border border-yellow-500/30 hover:bg-yellow-500/20 transition-colors"
  >
    ⚠ Telegram not connected
  </button>
)}
{authStatus?.authorized && (
  <span className="text-xs text-green-500">● Telegram</span>
)}
<TelegramAuthModal open={showAuth} onClose={() => setShowAuth(false)} />
```

- [ ] **Step 6: Commit**

```powershell
git add telegram_mt5_desktop/server/routes/auth.py \
        telegram_mt5_desktop/server/main.py \
        ui/src/components/TelegramAuthModal.tsx \
        ui/src/components/layout/Header.tsx \
        ui/src/api/queries.ts
git commit -m "feat: Telegram session login UI with phone/OTP/2FA flow"
```

---

## Task 9: Auto-Updater

**Files:**
- Modify: `ui/src-tauri/Cargo.toml`
- Modify: `ui/src-tauri/src/lib.rs`
- Modify: `ui/src-tauri/tauri.conf.json`
- Create: `ui/src-tauri/capabilities/updater.json`
- Create: `ui/src/components/UpdateChecker.tsx`
- Modify: `ui/src/App.tsx`

The Tauri updater checks a JSON endpoint (GitHub releases or a static URL you control) on startup.

- [ ] **Step 1: Add updater plugin to `Cargo.toml`**

```toml
[dependencies]
tauri = { version = "2", features = [] }
tauri-plugin-opener = "2"
tauri-plugin-tray = "2"
tauri-plugin-notification = "2"
tauri-plugin-updater = "2"
tauri-plugin-process = "2"
serde = { version = "1", features = ["derive"] }
serde_json = "1"
```

- [ ] **Step 2: Install JS packages**

```powershell
cd "C:\Users\Ghost\Documents\telgram copier\ui"
bun add @tauri-apps/plugin-updater @tauri-apps/plugin-process
```

- [ ] **Step 3: Create capability `ui/src-tauri/capabilities/updater.json`**

```json
{
  "$schema": "../gen/schemas/desktop-schema.json",
  "identifier": "updater",
  "description": "Auto-updater",
  "windows": ["main"],
  "permissions": [
    "updater:default",
    "process:default"
  ]
}
```

- [ ] **Step 4: Add updater config to `tauri.conf.json`**

Inside `"app"`:
```json
"updater": {
  "active": true,
  "endpoints": [
    "https://raw.githubusercontent.com/YOUR_GITHUB_USERNAME/YOUR_REPO/main/releases/latest.json"
  ],
  "dialog": false,
  "pubkey": ""
}
```

> **Note:** Replace `YOUR_GITHUB_USERNAME/YOUR_REPO` with your actual GitHub repo. The `pubkey` field gets filled after running `tauri signer generate` (see Step 7).

- [ ] **Step 5: Init plugin in `lib.rs`**

Add to `tauri::Builder::default()`:
```rust
.plugin(tauri_plugin_updater::Builder::new().build())
.plugin(tauri_plugin_process::init())
```

- [ ] **Step 6: Create `ui/src/components/UpdateChecker.tsx`**

```tsx
import { useEffect, useState } from "react";
import { check } from "@tauri-apps/plugin-updater";
import { relaunch } from "@tauri-apps/plugin-process";
import { toast } from "sonner";

export function UpdateChecker() {
  const [updating, setUpdating] = useState(false);

  useEffect(() => {
    async function checkForUpdate() {
      try {
        const update = await check();
        if (!update?.available) return;

        toast.info(`Update v${update.version} available`, {
          description: update.body ?? "New version available",
          action: {
            label: "Install & Restart",
            onClick: async () => {
              setUpdating(true);
              toast.loading("Downloading update…", { id: "update" });
              await update.downloadAndInstall();
              toast.success("Update installed — restarting…", { id: "update" });
              await relaunch();
            },
          },
          duration: 30_000,
        });
      } catch {
        // Silently ignore — updater endpoint may not be set up yet
      }
    }
    // Check 3 seconds after app load
    const t = setTimeout(checkForUpdate, 3000);
    return () => clearTimeout(t);
  }, []);

  return null;
}
```

- [ ] **Step 7: Add `UpdateChecker` to `App.tsx`**

```tsx
import { UpdateChecker } from "@/components/UpdateChecker";

// Inside <SetupGuard>, before <Sidebar>:
<UpdateChecker />
```

- [ ] **Step 8: Generate signing keys**

```powershell
$env:PATH = "$env:USERPROFILE\.cargo\bin;$env:PATH"
cd "C:\Users\Ghost\Documents\telgram copier\ui"
bunx tauri signer generate -w ~/.tauri/tg-mt5-copier.key
```

This outputs a **public key** and a **private key path**. Copy the public key into the `"pubkey"` field in `tauri.conf.json`. Keep the private key safe — you'll need it to sign future releases.

- [ ] **Step 9: Create the `releases/latest.json` update manifest (template)**

Create `releases/latest.json` in your repo root. Update this file whenever you publish a new version:

```json
{
  "version": "0.1.0",
  "notes": "Initial release",
  "pub_date": "2026-05-31T00:00:00Z",
  "platforms": {
    "windows-x86_64": {
      "signature": "",
      "url": "https://github.com/YOUR_USERNAME/YOUR_REPO/releases/download/v0.1.0/tg-mt5-copier_0.1.0_x64-setup.exe"
    }
  }
}
```

- [ ] **Step 10: Commit**

```powershell
git add ui/src-tauri/Cargo.toml ui/src-tauri/src/lib.rs ui/src-tauri/tauri.conf.json \
        ui/src-tauri/capabilities/updater.json \
        ui/src/components/UpdateChecker.tsx ui/src/App.tsx \
        releases/latest.json \
        ui/package.json bun.lock
git commit -m "feat: auto-updater with toast prompt and one-click install"
```

---

## Final: Full Rebuild

- [ ] **Step 1: Run the full build script**

```powershell
cd "C:\Users\Ghost\Documents\telgram copier"
.\scripts\build.ps1
```

Expected: PyInstaller builds `server.exe`, copies it, Tauri builds installer. Final line shows installer path + size.

- [ ] **Step 2: Migrate data (already done, but verify)**

```powershell
Test-Path "$env:APPDATA\tg-mt5-copier\.env"         # should be True
Test-Path "$env:APPDATA\tg-mt5-copier\data\copier.sqlite3"  # should be True
```

- [ ] **Step 3: Install and smoke test**

1. Uninstall old version from Start Menu if present
2. Run new installer
3. Launch from Start Menu
4. Verify: setup wizard does NOT appear (already configured)
5. Verify: header shows "● Telegram" or "⚠ Telegram not connected"
6. Verify: closing window hides to tray; tray menu shows Show/Quit
7. Verify: Channels page has Reverse / No SL / No TP columns

---

## Self-Review

### Spec coverage
| Item | Task |
|---|---|
| Build script | Task 1 ✅ |
| App icon + installer branding | Task 2 ✅ |
| Server watchdog | Task 3 ✅ |
| System tray | Task 4 ✅ |
| Windows toast notifications | Task 5 ✅ |
| Per-channel reverse/SL/TP | Task 6 ✅ |
| First-run credentials wizard | Task 7 ✅ |
| Telegram session login UI | Task 8 ✅ |
| Auto-updater | Task 9 ✅ |
| Code signing | Skipped (requires cert purchase) |

### Type consistency
- `Channel` type in `Channels.tsx` matches new `ProfileUpdate` model (reverse_signal, disable_sl, disable_tp as bool/number)
- `useSetupStatus` return type matches `GET /setup/status` response
- `useSendCode` return type `{ phone_code_hash: string }` matches `POST /auth/send_code` response
- `useSignIn` body type matches `POST /auth/sign_in` payload

### Known prerequisites
- Task 9 (auto-updater) requires a public GitHub repo and signing key setup before it goes live. The UI degrades gracefully if the endpoint returns 404.
- Task 4 (tray) `on_window_event` change means the X button hides rather than quits — users quit via tray menu. This is intentional.
