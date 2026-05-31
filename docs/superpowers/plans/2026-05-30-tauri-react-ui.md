# Tauri + React UI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the PySide6 desktop UI with a Tauri + React/TypeScript frontend that communicates with the existing Python trading logic via a local FastAPI server and WebSocket.

**Architecture:** The existing Python services (Telegram, MT5, executor, database, risk manager) are wrapped in a FastAPI HTTP+WebSocket server. Tauri launches this server as a sidecar on startup and shows a React app that calls the API. All trading logic stays untouched.

**Tech Stack:** Python 3.11+, FastAPI, uvicorn, Tauri 2, React 18, TypeScript, Tailwind CSS v4, shadcn/ui, TanStack Query, Recharts, Bun (package manager)

---

## Prerequisites — install tooling

- [ ] Install Rust: https://rustup.rs
- [ ] Install Bun: `powershell -c "irm bun.sh/install.ps1 | iex"`
- [ ] Install Tauri CLI: `cargo install tauri-cli --version "^2"`
- [ ] Add FastAPI deps to Python env:
  ```
  cd telegram_mt5_desktop
  .venv\Scripts\pip install fastapi uvicorn[standard] websockets
  ```

---

## File map

```
telegram_mt5_desktop/
  server/
    __init__.py
    main.py                  ← FastAPI app + lifespan (starts services)
    ws_manager.py            ← WebSocket broadcast hub
    routes/
      copier.py              ← GET /status, POST /start, POST /stop
      channels.py            ← CRUD /channels
      positions.py           ← GET /positions, POST /positions/{ticket}/close, /breakeven, /close-all
      signals.py             ← GET /signals, GET /pending, DELETE /pending/{id}
      settings.py            ← GET/PUT /settings
      symbols.py             ← GET/POST/DELETE /symbols
      news.py                ← GET/POST/DELETE /news
      tools.py               ← POST /tools/export, /tools/vps-script
      replay.py              ← POST /replay
      history.py             ← POST /history/sync, GET /stats
    deps.py                  ← FastAPI dependency: get shared service instances

ui/                          ← Tauri + React project root
  src-tauri/
    tauri.conf.json
    Cargo.toml
    src/
      main.rs                ← Tauri entry, spawn Python sidecar
  src/
    main.tsx
    App.tsx                  ← Router + layout shell
    api/
      client.ts              ← axios base client (baseURL = localhost:8765)
      queries.ts             ← TanStack Query hooks for every endpoint
      ws.ts                  ← WebSocket singleton + event emitter
    components/
      layout/
        Sidebar.tsx
        Header.tsx
        StatusBar.tsx
      ui/                    ← shadcn/ui primitive re-exports
    pages/
      Dashboard.tsx
      Channels.tsx
      RiskSettings.tsx
      SignalLog.tsx
      PendingSignals.tsx
      Positions.tsx
      TrialSummary.tsx
      Replay.tsx
      Symbols.tsx
      News.tsx
      Tools.tsx
  package.json
  tailwind.config.ts
  tsconfig.json
  index.html
```

---

## Task 1: FastAPI app skeleton + service wiring

**Files:**
- Create: `telegram_mt5_desktop/server/__init__.py`
- Create: `telegram_mt5_desktop/server/deps.py`
- Create: `telegram_mt5_desktop/server/ws_manager.py`
- Create: `telegram_mt5_desktop/server/main.py`

- [ ] **Step 1: Create `server/__init__.py`** (empty)

```python
```

- [ ] **Step 2: Create `server/deps.py`** — holds singleton service instances

```python
# server/deps.py
from pathlib import Path
from app.services.database import Database
from app.services.settings_service import SettingsService
from app.services.mt5_service import MT5Service
from app.services.telegram_service import TelegramService
from app.services.risk_manager import RiskManager
from app.services.signal_parser import SignalParser
from app.services.trade_executor import TradeExecutor
from app.services.notification_service import NotificationService
from app.services.report_service import ReportService
from app.services.vps_service import VpsService

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "data" / "copier.db"
ENV_PATH = BASE_DIR / ".env"

database = Database(DB_PATH)
settings = SettingsService(database, ENV_PATH)
mt5 = MT5Service(settings.mt5_path())
telegram = TelegramService(
    settings.telegram_api_id(),
    settings.telegram_api_hash(),
    settings.telegram_session_name(),
    database,
)
risk = RiskManager(settings, mt5, database)
parser = SignalParser()
executor = TradeExecutor(parser, risk, mt5, database)
notifications = NotificationService(settings, database)
reports = ReportService(database, BASE_DIR / "exports")
vps = VpsService(BASE_DIR)
```

- [ ] **Step 3: Create `server/ws_manager.py`** — broadcast hub

```python
# server/ws_manager.py
import asyncio
from fastapi import WebSocket


class WSManager:
    def __init__(self):
        self._clients: list[WebSocket] = []

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self._clients.append(ws)

    def disconnect(self, ws: WebSocket):
        self._clients = [c for c in self._clients if c is not ws]

    async def broadcast(self, data: dict):
        dead = []
        for client in self._clients:
            try:
                await client.send_json(data)
            except Exception:
                dead.append(client)
        for d in dead:
            self.disconnect(d)


ws_manager = WSManager()
```

- [ ] **Step 4: Create `server/main.py`** — FastAPI app with lifespan

```python
# server/main.py
import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from server.ws_manager import ws_manager
from server.routes import copier, channels, positions, signals, settings, symbols, news, tools, replay, history


@asynccontextmanager
async def lifespan(app: FastAPI):
    # startup: nothing extra needed, services are module-level singletons
    yield
    # shutdown
    from server.deps import telegram, mt5
    telegram.stop()
    mt5.shutdown()


app = FastAPI(title="TG MT5 Copier API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(copier.router, prefix="/api")
app.include_router(channels.router, prefix="/api")
app.include_router(positions.router, prefix="/api")
app.include_router(signals.router, prefix="/api")
app.include_router(settings.router, prefix="/api")
app.include_router(symbols.router, prefix="/api")
app.include_router(news.router, prefix="/api")
app.include_router(tools.router, prefix="/api")
app.include_router(replay.router, prefix="/api")
app.include_router(history.router, prefix="/api")


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await ws_manager.connect(ws)
    try:
        while True:
            await ws.receive_text()  # keep alive
    except WebSocketDisconnect:
        ws_manager.disconnect(ws)
```

- [ ] **Step 5: Create empty routes package**

Create `telegram_mt5_desktop/server/routes/__init__.py` (empty).

- [ ] **Step 6: Verify the server imports without error**

```bash
cd telegram_mt5_desktop
.venv\Scripts\python -c "from server.main import app; print('OK')"
```

Expected: `OK`

- [ ] **Step 7: Commit**

```bash
git add telegram_mt5_desktop/server/
git commit -m "feat: add FastAPI server skeleton with service wiring"
```

---

## Task 2: Copier + status routes

**Files:**
- Create: `telegram_mt5_desktop/server/routes/copier.py`

- [ ] **Step 1: Create `routes/copier.py`**

```python
# server/routes/copier.py
import asyncio
import threading
from fastapi import APIRouter
from pydantic import BaseModel
from server.deps import mt5, telegram, executor, database, settings
from server.ws_manager import ws_manager

router = APIRouter()
_copier_should_run = False


def _broadcast(msg: str):
    asyncio.run(ws_manager.broadcast({"type": "message", "text": msg}))


def _message_callback(raw_text: str, channel, message_id):
    try:
        result = executor.handle_message(raw_text, channel, message_id)
        threading.Thread(
            target=lambda: asyncio.run(ws_manager.broadcast({"type": "signal", "text": result.message})),
            daemon=True,
        ).start()
    except Exception as exc:
        database.log_error("message_handler", str(exc))


@router.get("/status")
def get_status():
    account = mt5.account_info() if mt5.connected else None
    open_count = mt5.open_positions_count() if mt5.connected else 0
    return {
        "mt5_connected": mt5.connected,
        "mt5_error": mt5.last_error,
        "telegram_running": telegram.running,
        "telegram_error": telegram.last_error,
        "copier_running": telegram.running,
        "account": account,
        "open_positions": open_count,
        "todays_trades": database.todays_executed_trades_count(),
    }


@router.post("/mt5/connect")
def connect_mt5():
    ok = mt5.initialize()
    return {"ok": ok, "error": mt5.last_error}


@router.post("/copier/start")
def start_copier():
    global _copier_should_run
    if not mt5.connected and not mt5.initialize():
        return {"ok": False, "message": mt5.last_error}
    loaded = executor.load_pending_from_database()
    ok, message = telegram.start(_message_callback)
    _copier_should_run = ok
    if loaded:
        message = f"{message}; restored {loaded} pending signals"
    return {"ok": ok, "message": message}


@router.post("/copier/stop")
def stop_copier():
    global _copier_should_run
    telegram.stop()
    _copier_should_run = False
    return {"ok": True, "message": "Copier stopped"}
```

- [ ] **Step 2: Smoke-test the route**

```bash
cd telegram_mt5_desktop
.venv\Scripts\python -c "
from server.routes.copier import router
print([r.path for r in router.routes])
"
```

Expected: `['/status', '/mt5/connect', '/copier/start', '/copier/stop']`

- [ ] **Step 3: Commit**

```bash
git add telegram_mt5_desktop/server/routes/copier.py
git commit -m "feat: add copier start/stop and status API routes"
```

---

## Task 3: Channels, signals, positions, settings, symbols, news routes

**Files:**
- Create: `telegram_mt5_desktop/server/routes/channels.py`
- Create: `telegram_mt5_desktop/server/routes/signals.py`
- Create: `telegram_mt5_desktop/server/routes/positions.py`
- Create: `telegram_mt5_desktop/server/routes/settings.py`
- Create: `telegram_mt5_desktop/server/routes/symbols.py`
- Create: `telegram_mt5_desktop/server/routes/news.py`

- [ ] **Step 1: `routes/channels.py`**

```python
# server/routes/channels.py
from fastapi import APIRouter
from pydantic import BaseModel
from server.deps import database

router = APIRouter()


class AddChannel(BaseModel):
    identifier: str


class ProfileUpdate(BaseModel):
    id: int
    lot_override: float | None
    max_trades_per_signal: int
    pending_expiry_minutes: int
    tp_mode: str
    lot_mode: str
    execution_mode: str


@router.get("/channels")
def list_channels():
    return [dict(row) for row in database.list_channels()]


@router.post("/channels")
def add_channel(body: AddChannel):
    database.add_channel(body.identifier)
    return {"ok": True}


@router.delete("/channels/{channel_id}")
def remove_channel(channel_id: int):
    database.remove_channel(channel_id)
    return {"ok": True}


@router.patch("/channels/{channel_id}/enabled")
def set_enabled(channel_id: int, enabled: bool):
    database.set_channel_enabled(channel_id, enabled)
    return {"ok": True}


@router.put("/channels/profiles")
def save_profiles(profiles: list[ProfileUpdate]):
    for p in profiles:
        database.update_channel_profile(
            p.id, p.lot_override, p.max_trades_per_signal,
            p.pending_expiry_minutes, p.tp_mode, p.lot_mode, p.execution_mode,
        )
    return {"ok": True}
```

- [ ] **Step 2: `routes/signals.py`**

```python
# server/routes/signals.py
from fastapi import APIRouter
from server.deps import database

router = APIRouter()


@router.get("/signals")
def list_signals(limit: int = 200):
    return [dict(row) for row in database.recent_signals(limit)]


@router.get("/signals/pending")
def list_pending():
    return [dict(row) for row in database.pending_signals()]


@router.delete("/signals/pending/{signal_id}")
def cancel_pending(signal_id: int):
    database.cancel_pending_signal(signal_id)
    return {"ok": True}
```

- [ ] **Step 3: `routes/positions.py`**

```python
# server/routes/positions.py
from fastapi import APIRouter
from server.deps import mt5

router = APIRouter()


@router.get("/positions")
def list_positions():
    return mt5.open_positions() if mt5.connected else []


@router.post("/positions/{ticket}/close")
def close_position(ticket: int):
    result = mt5.close_position(ticket)
    return result


@router.post("/positions/close-all")
def close_all():
    results = mt5.close_all_positions()
    return results


@router.post("/positions/{ticket}/breakeven")
def breakeven(ticket: int):
    result = mt5.move_sl_to_breakeven(ticket)
    return result
```

- [ ] **Step 4: `routes/settings.py`**

```python
# server/routes/settings.py
from fastapi import APIRouter
from server.deps import settings as svc

router = APIRouter()


@router.get("/settings")
def get_settings():
    return svc.all_risk_settings()


@router.put("/settings")
def save_settings(body: dict):
    for key, value in body.items():
        svc.set(key, value)
    return {"ok": True}
```

- [ ] **Step 5: `routes/symbols.py`**

```python
# server/routes/symbols.py
from fastapi import APIRouter
from pydantic import BaseModel
from server.deps import database

router = APIRouter()


class SymbolMapping(BaseModel):
    telegram_symbol: str
    mt5_symbol: str


@router.get("/symbols")
def list_symbols():
    return [dict(row) for row in database.list_symbol_mappings()]


@router.post("/symbols")
def add_symbol(body: SymbolMapping):
    database.set_symbol_mapping(body.telegram_symbol, body.mt5_symbol)
    return {"ok": True}


@router.delete("/symbols/{telegram_symbol}")
def delete_symbol(telegram_symbol: str):
    database.delete_symbol_mapping(telegram_symbol)
    return {"ok": True}
```

- [ ] **Step 6: `routes/news.py`**

```python
# server/routes/news.py
from fastapi import APIRouter
from pydantic import BaseModel
from server.deps import database

router = APIRouter()


class NewsWindow(BaseModel):
    title: str
    starts_at: str
    ends_at: str


@router.get("/news")
def list_news():
    return [dict(row) for row in database.list_news_windows()]


@router.post("/news")
def add_news(body: NewsWindow):
    database.add_news_window(body.title, body.starts_at, body.ends_at)
    return {"ok": True}


@router.delete("/news/{news_id}")
def delete_news(news_id: int):
    database.delete_news_window(news_id)
    return {"ok": True}
```

- [ ] **Step 7: Commit**

```bash
git add telegram_mt5_desktop/server/routes/
git commit -m "feat: add channels, signals, positions, settings, symbols, news API routes"
```

---

## Task 4: Tools, replay, history + stats routes

**Files:**
- Create: `telegram_mt5_desktop/server/routes/tools.py`
- Create: `telegram_mt5_desktop/server/routes/replay.py`
- Create: `telegram_mt5_desktop/server/routes/history.py`

- [ ] **Step 1: `routes/tools.py`**

```python
# server/routes/tools.py
from fastapi import APIRouter
from server.deps import reports, vps

router = APIRouter()


@router.post("/tools/export")
def export_csv():
    signals_path, trades_path = reports.export_csv()
    return {"signals_path": str(signals_path), "trades_path": str(trades_path)}


@router.post("/tools/vps-script")
def vps_script():
    path = vps.create_startup_script()
    return {"path": str(path)}
```

- [ ] **Step 2: `routes/replay.py`**

```python
# server/routes/replay.py
from fastapi import APIRouter
from pydantic import BaseModel
from server.deps import telegram, executor, mt5

router = APIRouter()


class ReplayRequest(BaseModel):
    channel: str
    limit: int = 25


@router.post("/replay")
def run_replay(body: ReplayRequest):
    messages = telegram.fetch_recent_messages(body.channel, body.limit)
    results = []
    for msg in messages:
        try:
            signal = executor.parser.parse(msg["text"], body.channel, msg["id"])
            executor._apply_symbol_mapping(signal)
            tick = mt5.symbol_tick(signal.symbol) if mt5.connected else None
            if tick:
                live_price = float(tick["ask"] if signal.direction == "BUY" else tick["bid"])
                validation = executor.risk.validate(
                    signal, live_price,
                    order_count=len(signal.tp_levels or [signal.tp]),
                    tick=tick,
                )
                decision = "Would execute" if validation.ok else "Would wait/reject"
                detail = f"{live_price:.5f} | {validation.reason}"
            else:
                decision = "Parsed"
                detail = "No MT5 tick available"
            results.append({
                "channel": body.channel,
                "message_id": msg["id"],
                "decision": decision,
                "signal": signal.summary(),
                "detail": detail,
            })
        except Exception as exc:
            results.append({
                "channel": body.channel,
                "message_id": msg["id"],
                "decision": "Rejected",
                "signal": "",
                "detail": str(exc),
            })
    return results
```

- [ ] **Step 3: `routes/history.py`**

```python
# server/routes/history.py
from datetime import date, timedelta
from fastapi import APIRouter
from server.deps import mt5, database

router = APIRouter()


@router.post("/history/sync")
def sync_history():
    if not mt5.connected:
        return {"ok": False, "message": "MT5 not connected"}
    profits: dict[int, float] = {}
    for deal in mt5.history_deals(days=35):
        order = deal.get("order")
        if order is None:
            continue
        profit = float(deal.get("profit", 0.0) or 0.0)
        profit += float(deal.get("swap", 0.0) or 0.0)
        profit += float(deal.get("commission", 0.0) or 0.0)
        profits[int(order)] = profits.get(int(order), 0.0) + profit
    for ticket, profit in profits.items():
        database.update_trade_profit(ticket, profit)
    return {"ok": True, "synced": len(profits)}


@router.get("/stats")
def get_stats():
    today = date.today()
    return {
        "today": database.stats_since(today),
        "week": database.stats_since(today - timedelta(days=6)),
        "month": database.stats_since(today - timedelta(days=29)),
        "channel_performance": [dict(r) for r in database.channel_performance(today - timedelta(days=29))],
    }
```

- [ ] **Step 4: Start the server and verify all routes load**

```bash
cd telegram_mt5_desktop
.venv\Scripts\uvicorn server.main:app --port 8765 --reload
```

Open browser at `http://localhost:8765/docs` — you should see all routes listed in Swagger UI.

- [ ] **Step 5: Commit**

```bash
git add telegram_mt5_desktop/server/routes/tools.py telegram_mt5_desktop/server/routes/replay.py telegram_mt5_desktop/server/routes/history.py
git commit -m "feat: add tools, replay, history/stats API routes"
```

---

## Task 5: Tauri + React project scaffold

**Files:**
- Create: `ui/` directory with Tauri + Bun/React scaffold

- [ ] **Step 1: Scaffold the Tauri + React project**

```bash
cd "C:\Users\Ghost\Documents\telgram copier"
bunx create-tauri-app ui --template react-ts --manager bun --yes
cd ui
bun install
```

- [ ] **Step 2: Add dependencies**

```bash
bun add axios @tanstack/react-query react-router-dom recharts lucide-react
bun add -d tailwindcss @tailwindcss/vite autoprefixer
bunx shadcn@latest init
```

When shadcn asks:
- Style: **Default**
- Base color: **Slate**
- CSS variables: **yes**

- [ ] **Step 3: Add shadcn components used throughout**

```bash
bunx shadcn@latest add button badge card table input label select checkbox switch tabs separator scroll-area dialog toast
```

- [ ] **Step 4: Configure Tailwind — replace `src/index.css`**

```css
@import "tailwindcss";

@layer base {
  :root {
    --background: 222 84% 4%;
    --foreground: 210 40% 90%;
    --card: 217 33% 8%;
    --card-foreground: 210 40% 90%;
    --border: 217 33% 14%;
    --input: 217 33% 11%;
    --primary: 213 94% 54%;
    --primary-foreground: 0 0% 100%;
    --muted: 217 33% 14%;
    --muted-foreground: 215 20% 50%;
    --accent: 217 33% 14%;
    --accent-foreground: 210 40% 90%;
    --destructive: 0 72% 51%;
    --destructive-foreground: 0 0% 100%;
    --success: 142 72% 42%;
    --warning: 38 92% 50%;
    --radius: 0.5rem;
  }
}

@layer base {
  * { @apply border-border; }
  body { @apply bg-background text-foreground font-sans antialiased; }
}
```

- [ ] **Step 5: Verify Tauri dev build starts**

```bash
cd ui
bun run tauri dev
```

Expected: Tauri window opens with default React template page.

- [ ] **Step 6: Commit**

```bash
git add ui/
git commit -m "feat: scaffold Tauri + React project with shadcn/ui and Tailwind"
```

---

## Task 6: API client + TanStack Query setup

**Files:**
- Create: `ui/src/api/client.ts`
- Create: `ui/src/api/queries.ts`
- Create: `ui/src/api/ws.ts`
- Modify: `ui/src/main.tsx`

- [ ] **Step 1: Create `api/client.ts`**

```ts
// ui/src/api/client.ts
import axios from "axios";

export const api = axios.create({
  baseURL: "http://localhost:8765/api",
  timeout: 10_000,
});
```

- [ ] **Step 2: Create `api/ws.ts`**

```ts
// ui/src/api/ws.ts
type Handler = (data: Record<string, unknown>) => void;
const handlers: Handler[] = [];
let socket: WebSocket | null = null;

export function connectWS() {
  if (socket) return;
  socket = new WebSocket("ws://localhost:8765/ws");
  socket.onmessage = (e) => {
    try {
      const data = JSON.parse(e.data);
      handlers.forEach((h) => h(data));
    } catch {}
  };
  socket.onclose = () => {
    socket = null;
    setTimeout(connectWS, 3000); // auto-reconnect
  };
}

export function onWSMessage(handler: Handler) {
  handlers.push(handler);
  return () => {
    const idx = handlers.indexOf(handler);
    if (idx >= 0) handlers.splice(idx, 1);
  };
}
```

- [ ] **Step 3: Create `api/queries.ts`**

```ts
// ui/src/api/queries.ts
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "./client";

// ── Status ────────────────────────────────────────────────────────────
export const useStatus = () =>
  useQuery({ queryKey: ["status"], queryFn: () => api.get("/status").then(r => r.data), refetchInterval: 5000 });

// ── Stats ────────────────────────────────────────────────────────────
export const useStats = () =>
  useQuery({ queryKey: ["stats"], queryFn: () => api.get("/stats").then(r => r.data), refetchInterval: 10000 });

// ── Copier control ───────────────────────────────────────────────────
export const useStartCopier = () => {
  const qc = useQueryClient();
  return useMutation({ mutationFn: () => api.post("/copier/start").then(r => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["status"] }) });
};
export const useStopCopier = () => {
  const qc = useQueryClient();
  return useMutation({ mutationFn: () => api.post("/copier/stop").then(r => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["status"] }) });
};
export const useConnectMT5 = () => {
  const qc = useQueryClient();
  return useMutation({ mutationFn: () => api.post("/mt5/connect").then(r => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["status"] }) });
};

// ── Channels ─────────────────────────────────────────────────────────
export const useChannels = () =>
  useQuery({ queryKey: ["channels"], queryFn: () => api.get("/channels").then(r => r.data) });
export const useAddChannel = () => {
  const qc = useQueryClient();
  return useMutation({ mutationFn: (identifier: string) => api.post("/channels", { identifier }).then(r => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["channels"] }) });
};
export const useRemoveChannel = () => {
  const qc = useQueryClient();
  return useMutation({ mutationFn: (id: number) => api.delete(`/channels/${id}`).then(r => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["channels"] }) });
};
export const useSetChannelEnabled = () => {
  const qc = useQueryClient();
  return useMutation({ mutationFn: ({ id, enabled }: { id: number; enabled: boolean }) =>
      api.patch(`/channels/${id}/enabled`, null, { params: { enabled } }).then(r => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["channels"] }) });
};
export const useSaveChannelProfiles = () => {
  const qc = useQueryClient();
  return useMutation({ mutationFn: (profiles: unknown[]) => api.put("/channels/profiles", profiles).then(r => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["channels"] }) });
};

// ── Signals ──────────────────────────────────────────────────────────
export const useSignals = () =>
  useQuery({ queryKey: ["signals"], queryFn: () => api.get("/signals").then(r => r.data), refetchInterval: 5000 });
export const usePending = () =>
  useQuery({ queryKey: ["pending"], queryFn: () => api.get("/signals/pending").then(r => r.data), refetchInterval: 3000 });
export const useCancelPending = () => {
  const qc = useQueryClient();
  return useMutation({ mutationFn: (id: number) => api.delete(`/signals/pending/${id}`).then(r => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["pending"] }) });
};

// ── Positions ────────────────────────────────────────────────────────
export const usePositions = () =>
  useQuery({ queryKey: ["positions"], queryFn: () => api.get("/positions").then(r => r.data), refetchInterval: 5000 });
export const useClosePosition = () => {
  const qc = useQueryClient();
  return useMutation({ mutationFn: (ticket: number) => api.post(`/positions/${ticket}/close`).then(r => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["positions"] }) });
};
export const useCloseAll = () => {
  const qc = useQueryClient();
  return useMutation({ mutationFn: () => api.post("/positions/close-all").then(r => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["positions"] }) });
};
export const useBreakeven = () => {
  const qc = useQueryClient();
  return useMutation({ mutationFn: (ticket: number) => api.post(`/positions/${ticket}/breakeven`).then(r => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["positions"] }) });
};

// ── Settings ─────────────────────────────────────────────────────────
export const useSettings = () =>
  useQuery({ queryKey: ["settings"], queryFn: () => api.get("/settings").then(r => r.data) });
export const useSaveSettings = () => {
  const qc = useQueryClient();
  return useMutation({ mutationFn: (body: Record<string, unknown>) => api.put("/settings", body).then(r => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["settings"] }) });
};

// ── Symbols ──────────────────────────────────────────────────────────
export const useSymbols = () =>
  useQuery({ queryKey: ["symbols"], queryFn: () => api.get("/symbols").then(r => r.data) });
export const useAddSymbol = () => {
  const qc = useQueryClient();
  return useMutation({ mutationFn: (body: { telegram_symbol: string; mt5_symbol: string }) =>
      api.post("/symbols", body).then(r => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["symbols"] }) });
};
export const useDeleteSymbol = () => {
  const qc = useQueryClient();
  return useMutation({ mutationFn: (sym: string) => api.delete(`/symbols/${sym}`).then(r => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["symbols"] }) });
};

// ── News ─────────────────────────────────────────────────────────────
export const useNews = () =>
  useQuery({ queryKey: ["news"], queryFn: () => api.get("/news").then(r => r.data) });
export const useAddNews = () => {
  const qc = useQueryClient();
  return useMutation({ mutationFn: (body: { title: string; starts_at: string; ends_at: string }) =>
      api.post("/news", body).then(r => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["news"] }) });
};
export const useDeleteNews = () => {
  const qc = useQueryClient();
  return useMutation({ mutationFn: (id: number) => api.delete(`/news/${id}`).then(r => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["news"] }) });
};

// ── Replay ───────────────────────────────────────────────────────────
export const useReplay = () =>
  useMutation({ mutationFn: (body: { channel: string; limit: number }) =>
      api.post("/replay", body).then(r => r.data) });

// ── History / Tools ──────────────────────────────────────────────────
export const useSyncHistory = () =>
  useMutation({ mutationFn: () => api.post("/history/sync").then(r => r.data) });
export const useExportCSV = () =>
  useMutation({ mutationFn: () => api.post("/tools/export").then(r => r.data) });
export const useVPSScript = () =>
  useMutation({ mutationFn: () => api.post("/tools/vps-script").then(r => r.data) });
```

- [ ] **Step 4: Wrap `main.tsx` with QueryClient + Router**

```tsx
// ui/src/main.tsx
import React from "react";
import ReactDOM from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { HashRouter } from "react-router-dom";
import App from "./App";
import "./index.css";
import { connectWS } from "./api/ws";

const qc = new QueryClient();
connectWS();

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <QueryClientProvider client={qc}>
      <HashRouter>
        <App />
      </HashRouter>
    </QueryClientProvider>
  </React.StrictMode>
);
```

- [ ] **Step 5: Commit**

```bash
git add ui/src/api/ ui/src/main.tsx
git commit -m "feat: add API client, TanStack Query hooks, WebSocket connector"
```

---

## Task 7: App shell — Sidebar + Header + Router

**Files:**
- Create: `ui/src/components/layout/Sidebar.tsx`
- Create: `ui/src/components/layout/Header.tsx`
- Create: `ui/src/App.tsx`

- [ ] **Step 1: Create `components/layout/Sidebar.tsx`**

```tsx
// ui/src/components/layout/Sidebar.tsx
import { NavLink } from "react-router-dom";
import { cn } from "@/lib/utils";
import {
  LayoutDashboard, Radio, ShieldCheck, FileText,
  Clock, TrendingUp, FlaskConical, RotateCcw,
  ArrowLeftRight, Newspaper, Wrench,
} from "lucide-react";

const NAV = [
  { to: "/", label: "Dashboard",       icon: LayoutDashboard },
  { to: "/channels",   label: "Channels",      icon: Radio },
  { to: "/risk",       label: "Risk Settings", icon: ShieldCheck },
  { to: "/signals",    label: "Signal Log",    icon: FileText },
  { to: "/pending",    label: "Pending",        icon: Clock },
  { to: "/positions",  label: "Positions",     icon: TrendingUp },
  { to: "/trial",      label: "Trial Summary", icon: FlaskConical },
  { to: "/replay",     label: "Replay",        icon: RotateCcw },
  { to: "/symbols",    label: "Symbols",       icon: ArrowLeftRight },
  { to: "/news",       label: "News",          icon: Newspaper },
  { to: "/tools",      label: "Tools",         icon: Wrench },
];

export function Sidebar() {
  return (
    <aside className="w-56 shrink-0 flex flex-col bg-card border-r border-border h-screen sticky top-0">
      <div className="px-4 py-5 border-b border-border">
        <span className="text-sm font-bold text-foreground tracking-tight">TG → MT5</span>
        <p className="text-[10px] text-muted-foreground mt-0.5">Signal Copier</p>
      </div>
      <nav className="flex-1 py-3 px-2 space-y-0.5 overflow-y-auto">
        {NAV.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            end={to === "/"}
            className={({ isActive }) =>
              cn(
                "flex items-center gap-3 px-3 py-2 rounded-md text-sm font-medium transition-colors",
                isActive
                  ? "bg-accent text-foreground border-l-2 border-primary pl-[10px]"
                  : "text-muted-foreground hover:bg-accent hover:text-foreground"
              )
            }
          >
            <Icon size={15} strokeWidth={1.75} />
            {label}
          </NavLink>
        ))}
      </nav>
    </aside>
  );
}
```

- [ ] **Step 2: Create `components/layout/Header.tsx`**

```tsx
// ui/src/components/layout/Header.tsx
import { Badge } from "@/components/ui/badge";
import { useStatus } from "@/api/queries";

export function Header() {
  const { data: status } = useStatus();

  return (
    <header className="h-12 border-b border-border bg-card flex items-center px-6 gap-4 shrink-0">
      <span className="text-xs text-muted-foreground font-medium">MT5</span>
      <Badge variant={status?.mt5_connected ? "default" : "destructive"} className="text-[10px] h-5">
        {status?.mt5_connected ? "Connected" : "Disconnected"}
      </Badge>

      <span className="text-border">|</span>

      <span className="text-xs text-muted-foreground font-medium">Telegram</span>
      <Badge variant={status?.telegram_running ? "default" : "destructive"} className="text-[10px] h-5">
        {status?.telegram_running ? "Running" : "Stopped"}
      </Badge>

      <span className="text-border">|</span>

      <span className="text-xs text-muted-foreground font-medium">Copier</span>
      <Badge
        variant={status?.copier_running ? "default" : "secondary"}
        className="text-[10px] h-5"
      >
        {status?.copier_running ? "Active" : "Idle"}
      </Badge>

      <div className="ml-auto text-xs text-muted-foreground">
        {status?.account?.login ? `Account ${status.account.login}` : "—"}
      </div>
    </header>
  );
}
```

- [ ] **Step 3: Create `App.tsx`**

```tsx
// ui/src/App.tsx
import { Routes, Route } from "react-router-dom";
import { Sidebar } from "@/components/layout/Sidebar";
import { Header } from "@/components/layout/Header";
import Dashboard from "@/pages/Dashboard";
import Channels from "@/pages/Channels";
import RiskSettings from "@/pages/RiskSettings";
import SignalLog from "@/pages/SignalLog";
import PendingSignals from "@/pages/PendingSignals";
import Positions from "@/pages/Positions";
import TrialSummary from "@/pages/TrialSummary";
import Replay from "@/pages/Replay";
import Symbols from "@/pages/Symbols";
import News from "@/pages/News";
import Tools from "@/pages/Tools";

export default function App() {
  return (
    <div className="flex h-screen overflow-hidden bg-background">
      <Sidebar />
      <div className="flex flex-col flex-1 overflow-hidden">
        <Header />
        <main className="flex-1 overflow-y-auto p-6">
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/channels" element={<Channels />} />
            <Route path="/risk" element={<RiskSettings />} />
            <Route path="/signals" element={<SignalLog />} />
            <Route path="/pending" element={<PendingSignals />} />
            <Route path="/positions" element={<Positions />} />
            <Route path="/trial" element={<TrialSummary />} />
            <Route path="/replay" element={<Replay />} />
            <Route path="/symbols" element={<Symbols />} />
            <Route path="/news" element={<News />} />
            <Route path="/tools" element={<Tools />} />
          </Routes>
        </main>
      </div>
    </div>
  );
}
```

- [ ] **Step 4: Verify the shell renders**

```bash
cd ui && bun run tauri dev
```

Expected: Sidebar with 11 nav items, header status bar, empty main area.

- [ ] **Step 5: Commit**

```bash
git add ui/src/components/ ui/src/App.tsx
git commit -m "feat: add app shell with sidebar, header, router"
```

---

## Task 8: Dashboard page

**Files:**
- Create: `ui/src/pages/Dashboard.tsx`

- [ ] **Step 1: Create `pages/Dashboard.tsx`**

```tsx
// ui/src/pages/Dashboard.tsx
import { useStatus, useStats, useStartCopier, useStopCopier, useConnectMT5 } from "@/api/queries";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Separator } from "@/components/ui/separator";
import { AreaChart, Area, XAxis, YAxis, Tooltip, ResponsiveContainer } from "recharts";
import { Play, Square, RefreshCw, Plug } from "lucide-react";
import { useQueryClient } from "@tanstack/react-query";

function pnlColor(v: number) {
  if (v > 0) return "text-green-400";
  if (v < 0) return "text-red-400";
  return "text-muted-foreground";
}

function KpiCard({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <Card className="bg-card border-border">
      <CardContent className="pt-5 pb-4 px-5">
        <p className="text-[10px] font-semibold tracking-widest text-muted-foreground uppercase mb-2">{label}</p>
        <p className="text-3xl font-bold text-foreground leading-none">{value}</p>
        {sub && <p className="text-xs text-muted-foreground mt-1">{sub}</p>}
      </CardContent>
    </Card>
  );
}

export default function Dashboard() {
  const { data: status, refetch: refetchStatus } = useStatus();
  const { data: stats, refetch: refetchStats } = useStats();
  const startCopier = useStartCopier();
  const stopCopier = useStopCopier();
  const connectMT5 = useConnectMT5();
  const qc = useQueryClient();

  const account = status?.account;
  const today = stats?.today;
  const week = stats?.week;
  const month = stats?.month;

  function refetchAll() {
    qc.invalidateQueries();
  }

  const pnlChartData = today
    ? [
        { name: "Today", pnl: today.pnl },
        { name: "7d", pnl: week?.pnl ?? 0 },
        { name: "30d", pnl: month?.pnl ?? 0 },
      ]
    : [];

  return (
    <div className="space-y-6">
      {/* Toolbar */}
      <div className="flex items-center gap-2 flex-wrap">
        <Button variant="outline" size="sm" onClick={() => connectMT5.mutate()} disabled={connectMT5.isPending}>
          <Plug size={14} className="mr-1.5" /> Test MT5
        </Button>
        <Button variant="outline" size="sm" onClick={() => refetchAll()}>
          <RefreshCw size={14} className="mr-1.5" /> Refresh
        </Button>
        <div className="flex-1" />
        <Button
          variant="outline"
          size="sm"
          onClick={() => stopCopier.mutate()}
          disabled={!status?.copier_running || stopCopier.isPending}
          className="border-destructive text-destructive hover:bg-destructive hover:text-white"
        >
          <Square size={14} className="mr-1.5" /> Stop
        </Button>
        <Button
          size="sm"
          onClick={() => startCopier.mutate()}
          disabled={status?.copier_running || startCopier.isPending}
        >
          <Play size={14} className="mr-1.5" /> Start Copier
        </Button>
      </div>

      {/* KPI row */}
      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
        <KpiCard
          label="Balance"
          value={account ? `${parseFloat(account.balance).toLocaleString("en-US", { minimumFractionDigits: 2 })}` : "—"}
        />
        <KpiCard
          label="Equity"
          value={account ? `${parseFloat(account.equity).toLocaleString("en-US", { minimumFractionDigits: 2 })}` : "—"}
        />
        <KpiCard
          label="Today P/L"
          value={today ? (today.pnl >= 0 ? "+" : "") + today.pnl.toFixed(2) : "—"}
          sub={today ? `${today.executed} executed` : undefined}
        />
        <KpiCard
          label="7-Day P/L"
          value={week ? (week.pnl >= 0 ? "+" : "") + week.pnl.toFixed(2) : "—"}
          sub={week ? `${week.win_rate.toFixed(1)}% win rate` : undefined}
        />
        <KpiCard
          label="30-Day P/L"
          value={month ? (month.pnl >= 0 ? "+" : "") + month.pnl.toFixed(2) : "—"}
        />
        <KpiCard
          label="Win Rate (30D)"
          value={month ? `${month.win_rate.toFixed(1)}%` : "—"}
          sub={month ? `${month.wins}W / ${month.losses}L` : undefined}
        />
      </div>

      {/* Charts + account detail row */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {/* P/L chart */}
        <Card className="lg:col-span-2 bg-card border-border">
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-semibold text-foreground">P/L Overview</CardTitle>
          </CardHeader>
          <CardContent>
            <ResponsiveContainer width="100%" height={180}>
              <AreaChart data={pnlChartData}>
                <defs>
                  <linearGradient id="pnlGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#2F81F7" stopOpacity={0.3} />
                    <stop offset="95%" stopColor="#2F81F7" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <XAxis dataKey="name" tick={{ fontSize: 11, fill: "#8B949E" }} axisLine={false} tickLine={false} />
                <YAxis tick={{ fontSize: 11, fill: "#8B949E" }} axisLine={false} tickLine={false} width={50} />
                <Tooltip
                  contentStyle={{ background: "#161B22", border: "1px solid #30363D", borderRadius: 6, fontSize: 12 }}
                  labelStyle={{ color: "#CDD9E5" }}
                />
                <Area type="monotone" dataKey="pnl" stroke="#2F81F7" strokeWidth={2} fill="url(#pnlGrad)" />
              </AreaChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        {/* Account detail */}
        <Card className="bg-card border-border">
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-semibold text-foreground">Account</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            {[
              ["Login", account?.login ?? "—"],
              ["Open trades", status?.open_positions ?? 0],
              ["Executed today", status?.todays_trades ?? 0],
              ["Today executed", today?.executed ?? 0],
              ["Today failed", today?.failed ?? 0],
              ["Today waiting", today?.waiting ?? 0],
            ].map(([label, val]) => (
              <div key={label as string} className="flex justify-between items-center">
                <span className="text-muted-foreground">{label}</span>
                <span className="font-medium text-foreground">{val}</span>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
```

- [ ] **Step 2: Verify Dashboard renders in Tauri dev**

```bash
cd ui && bun run tauri dev
```

Navigate to Dashboard route — KPI cards and chart should appear.

- [ ] **Step 3: Commit**

```bash
git add ui/src/pages/Dashboard.tsx
git commit -m "feat: add Dashboard page with KPI cards and P/L chart"
```

---

## Task 9: Channels + Risk Settings pages

**Files:**
- Create: `ui/src/pages/Channels.tsx`
- Create: `ui/src/pages/RiskSettings.tsx`

- [ ] **Step 1: Create `pages/Channels.tsx`**

```tsx
// ui/src/pages/Channels.tsx
import { useState } from "react";
import { useChannels, useAddChannel, useRemoveChannel, useSetChannelEnabled, useSaveChannelProfiles } from "@/api/queries";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Switch } from "@/components/ui/switch";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Trash2, Plus, Save } from "lucide-react";

type Channel = {
  id: number; identifier: string; enabled: number;
  lot_override: number | null; max_trades_per_signal: number;
  pending_expiry_minutes: number; tp_mode: string; lot_mode: string; execution_mode: string;
};

export default function Channels() {
  const { data: channels = [] } = useChannels();
  const addChannel = useAddChannel();
  const removeChannel = useRemoveChannel();
  const setEnabled = useSetChannelEnabled();
  const saveProfiles = useSaveChannelProfiles();
  const [identifier, setIdentifier] = useState("");
  const [edits, setEdits] = useState<Record<number, Partial<Channel>>>({});

  function patch(id: number, field: string, value: unknown) {
    setEdits(prev => ({ ...prev, [id]: { ...prev[id], [field]: value } }));
  }

  function handleSave() {
    const profiles = channels.map((ch: Channel) => ({
      id: ch.id,
      lot_override: edits[ch.id]?.lot_override ?? ch.lot_override,
      max_trades_per_signal: edits[ch.id]?.max_trades_per_signal ?? ch.max_trades_per_signal,
      pending_expiry_minutes: edits[ch.id]?.pending_expiry_minutes ?? ch.pending_expiry_minutes,
      tp_mode: edits[ch.id]?.tp_mode ?? ch.tp_mode,
      lot_mode: edits[ch.id]?.lot_mode ?? ch.lot_mode,
      execution_mode: edits[ch.id]?.execution_mode ?? ch.execution_mode,
    }));
    saveProfiles.mutate(profiles);
  }

  return (
    <div className="space-y-5">
      <Card className="bg-card border-border">
        <CardHeader className="pb-3">
          <CardTitle className="text-sm">Add Channel</CardTitle>
        </CardHeader>
        <CardContent className="flex gap-2">
          <Input
            className="max-w-xs"
            placeholder="@username or channel title"
            value={identifier}
            onChange={e => setIdentifier(e.target.value)}
          />
          <Button size="sm" onClick={() => { addChannel.mutate(identifier); setIdentifier(""); }} disabled={!identifier}>
            <Plus size={14} className="mr-1.5" /> Add
          </Button>
        </CardContent>
      </Card>

      <Card className="bg-card border-border">
        <CardHeader className="flex flex-row items-center justify-between pb-3">
          <CardTitle className="text-sm">Channel Profiles</CardTitle>
          <Button size="sm" onClick={handleSave} disabled={saveProfiles.isPending}>
            <Save size={13} className="mr-1.5" /> Save Profiles
          </Button>
        </CardHeader>
        <CardContent className="p-0">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border bg-muted/40 text-muted-foreground text-xs uppercase tracking-wide">
                  {["On","Channel","Lot","Max TP","Expiry min","TP mode","Lot mode","Execution",""].map(h => (
                    <th key={h} className="px-4 py-2.5 text-left font-semibold whitespace-nowrap">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {channels.map((ch: Channel) => {
                  const e = edits[ch.id] ?? {};
                  return (
                    <tr key={ch.id} className="border-b border-border hover:bg-muted/20 transition-colors">
                      <td className="px-4 py-2">
                        <Switch checked={!!ch.enabled} onCheckedChange={v => setEnabled.mutate({ id: ch.id, enabled: v })} />
                      </td>
                      <td className="px-4 py-2 font-medium text-foreground">{ch.identifier}</td>
                      <td className="px-4 py-2">
                        <Input className="w-20 h-7 text-xs" type="number" step="0.01"
                          defaultValue={ch.lot_override ?? ""}
                          onChange={e2 => patch(ch.id, "lot_override", e2.target.value ? parseFloat(e2.target.value) : null)} />
                      </td>
                      <td className="px-4 py-2">
                        <Input className="w-16 h-7 text-xs" type="number"
                          defaultValue={ch.max_trades_per_signal}
                          onChange={e2 => patch(ch.id, "max_trades_per_signal", parseInt(e2.target.value))} />
                      </td>
                      <td className="px-4 py-2">
                        <Input className="w-20 h-7 text-xs" type="number"
                          defaultValue={ch.pending_expiry_minutes}
                          onChange={e2 => patch(ch.id, "pending_expiry_minutes", parseInt(e2.target.value))} />
                      </td>
                      <td className="px-4 py-2">
                        <Select defaultValue={ch.tp_mode} onValueChange={v => patch(ch.id, "tp_mode", v)}>
                          <SelectTrigger className="h-7 text-xs w-24"><SelectValue /></SelectTrigger>
                          <SelectContent>
                            <SelectItem value="all">All</SelectItem>
                            <SelectItem value="tp1">TP1 only</SelectItem>
                          </SelectContent>
                        </Select>
                      </td>
                      <td className="px-4 py-2">
                        <Select defaultValue={ch.lot_mode} onValueChange={v => patch(ch.id, "lot_mode", v)}>
                          <SelectTrigger className="h-7 text-xs w-28"><SelectValue /></SelectTrigger>
                          <SelectContent>
                            <SelectItem value="same_per_tp">Same per TP</SelectItem>
                            <SelectItem value="split_total">Split total</SelectItem>
                          </SelectContent>
                        </Select>
                      </td>
                      <td className="px-4 py-2">
                        <Select defaultValue={ch.execution_mode} onValueChange={v => patch(ch.id, "execution_mode", v)}>
                          <SelectTrigger className="h-7 text-xs w-32"><SelectValue /></SelectTrigger>
                          <SelectContent>
                            <SelectItem value="multi_order">Multi order</SelectItem>
                            <SelectItem value="partial_close">Partial close</SelectItem>
                          </SelectContent>
                        </Select>
                      </td>
                      <td className="px-4 py-2">
                        <Button variant="ghost" size="sm" className="text-destructive hover:text-destructive h-7 w-7 p-0"
                          onClick={() => removeChannel.mutate(ch.id)}>
                          <Trash2 size={13} />
                        </Button>
                      </td>
                    </tr>
                  );
                })}
                {channels.length === 0 && (
                  <tr><td colSpan={9} className="px-4 py-8 text-center text-muted-foreground text-sm">No channels added yet</td></tr>
                )}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
```

- [ ] **Step 2: Create `pages/RiskSettings.tsx`**

```tsx
// ui/src/pages/RiskSettings.tsx
import { useSettings, useSaveSettings } from "@/api/queries";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Save } from "lucide-react";
import { useState, useEffect } from "react";

export default function RiskSettings() {
  const { data: settings } = useSettings();
  const save = useSaveSettings();
  const [form, setForm] = useState<Record<string, unknown>>({});

  useEffect(() => { if (settings) setForm(settings); }, [settings]);

  function field(key: string) {
    return {
      value: String(form[key] ?? ""),
      onChange: (e: React.ChangeEvent<HTMLInputElement>) =>
        setForm(prev => ({ ...prev, [key]: e.target.value })),
    };
  }

  function toggle(key: string) {
    return {
      checked: Boolean(form[key]),
      onCheckedChange: (v: boolean) => setForm(prev => ({ ...prev, [key]: v })),
    };
  }

  function Section({ title, children }: { title: string; children: React.ReactNode }) {
    return (
      <Card className="bg-card border-border">
        <CardHeader className="pb-3"><CardTitle className="text-sm">{title}</CardTitle></CardHeader>
        <CardContent className="grid grid-cols-1 md:grid-cols-2 gap-4">{children}</CardContent>
      </Card>
    );
  }

  function Field({ label, k, type = "text" }: { label: string; k: string; type?: string }) {
    return (
      <div className="space-y-1.5">
        <Label className="text-xs text-muted-foreground">{label}</Label>
        <Input type={type} className="h-8 text-sm" {...field(k)} />
      </div>
    );
  }

  function Toggle({ label, k, desc }: { label: string; k: string; desc?: string }) {
    return (
      <div className="flex items-center justify-between">
        <div>
          <p className="text-sm font-medium text-foreground">{label}</p>
          {desc && <p className="text-xs text-muted-foreground">{desc}</p>}
        </div>
        <Switch {...toggle(k)} />
      </div>
    );
  }

  return (
    <div className="space-y-5 max-w-3xl">
      <div className="flex items-center justify-between">
        <h1 className="text-lg font-semibold text-foreground">Risk Settings</h1>
        <Button size="sm" onClick={() => save.mutate(form)} disabled={save.isPending}>
          <Save size={13} className="mr-1.5" /> Save
        </Button>
      </div>

      <Section title="Position Sizing">
        <Field label="Default lot" k="default_lot" type="number" />
        <Field label="Max lot" k="max_lot" type="number" />
        <Field label="Max open trades" k="max_open_trades" type="number" />
        <Field label="Daily loss limit" k="daily_loss_limit" type="number" />
        <Field label="Pending expiry (min)" k="pending_expiry_minutes" type="number" />
        <Field label="Max spread" k="max_spread" type="number" />
      </Section>

      <Section title="Execution Controls">
        <Toggle label="Kill switch" k="kill_switch" desc="Reject all new signals immediately" />
        <Toggle label="Demo mode only" k="demo_mode" desc="Reject if not a demo account" />
        <Toggle label="One signal per symbol" k="execute_one_signal_per_symbol" />
        <Toggle label="Partial close mode" k="partial_close_enabled" />
        <Toggle label="Trial statistics mode" k="trial_mode" />
        <Toggle label="Connection watchdog" k="watchdog_enabled" />
      </Section>

      <Section title="SL/TP Validation">
        <Field label="Min SL distance" k="min_sl_distance" type="number" />
        <Field label="Min TP distance" k="min_tp_distance" type="number" />
        <Field label="Slippage guard" k="slippage_guard" type="number" />
      </Section>

      <Section title="Breakeven & Trailing">
        <Toggle label="Breakeven enabled" k="breakeven_enabled" />
        <Field label="Breakeven trigger (points)" k="breakeven_trigger_points" type="number" />
        <Toggle label="Trailing stop enabled" k="trailing_enabled" />
        <Field label="Trailing start (points)" k="trailing_start_points" type="number" />
        <Field label="Trailing distance (points)" k="trailing_distance_points" type="number" />
      </Section>

      <Section title="Session & News Filter">
        <Toggle label="Session filter" k="session_filter_enabled" />
        <div className="flex gap-2">
          <Field label="Session start" k="session_start" />
          <Field label="Session end" k="session_end" />
        </div>
        <Toggle label="News filter" k="news_filter_enabled" />
        <Field label="Pause before news (min)" k="news_pause_minutes_before" type="number" />
        <Field label="Pause after news (min)" k="news_pause_minutes_after" type="number" />
      </Section>

      <Section title="Notifications">
        <Toggle label="Desktop notifications" k="notifications_enabled" />
        <Toggle label="Telegram alerts" k="telegram_alerts_enabled" />
        <Field label="Telegram bot token" k="telegram_bot_token" />
        <Field label="Telegram chat ID" k="telegram_alert_chat_id" />
      </Section>
    </div>
  );
}
```

- [ ] **Step 3: Commit**

```bash
git add ui/src/pages/Channels.tsx ui/src/pages/RiskSettings.tsx
git commit -m "feat: add Channels and Risk Settings pages"
```

---

## Task 10: Signal Log, Pending Signals, Positions pages

**Files:**
- Create: `ui/src/pages/SignalLog.tsx`
- Create: `ui/src/pages/PendingSignals.tsx`
- Create: `ui/src/pages/Positions.tsx`

- [ ] **Step 1: Create `pages/SignalLog.tsx`**

```tsx
// ui/src/pages/SignalLog.tsx
import { useSignals } from "@/api/queries";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";

const STATUS_VARIANT: Record<string, "default"|"secondary"|"destructive"|"outline"> = {
  success: "default",
  partial_success: "default",
  pending_entry: "secondary",
  failed: "destructive",
  cancelled: "outline",
};

export default function SignalLog() {
  const { data: signals = [] } = useSignals();

  return (
    <div className="space-y-4">
      <h1 className="text-lg font-semibold text-foreground">Signal Log</h1>
      <Card className="bg-card border-border">
        <CardContent className="p-0">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border bg-muted/40 text-muted-foreground text-xs uppercase tracking-wide">
                  {["Time","Channel","Status","Signal","Validation","Error"].map(h => (
                    <th key={h} className="px-4 py-2.5 text-left font-semibold whitespace-nowrap">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {signals.map((row: Record<string, unknown>) => (
                  <tr key={row.id as number} className="border-b border-border hover:bg-muted/20 transition-colors">
                    <td className="px-4 py-2.5 text-muted-foreground whitespace-nowrap text-xs">
                      {String(row.created_at).slice(5, 19)}
                    </td>
                    <td className="px-4 py-2.5 font-medium text-foreground">{row.telegram_channel as string ?? "—"}</td>
                    <td className="px-4 py-2.5">
                      <Badge variant={STATUS_VARIANT[row.status as string] ?? "outline"} className="text-[10px]">
                        {row.status as string}
                      </Badge>
                    </td>
                    <td className="px-4 py-2.5 text-muted-foreground max-w-xs truncate">{row.parsed_signal as string ?? "—"}</td>
                    <td className="px-4 py-2.5 text-muted-foreground max-w-xs truncate">{row.validation_result as string ?? "—"}</td>
                    <td className="px-4 py-2.5 text-red-400 max-w-xs truncate">{row.error_reason as string ?? ""}</td>
                  </tr>
                ))}
                {signals.length === 0 && (
                  <tr><td colSpan={6} className="px-4 py-10 text-center text-muted-foreground">No signals yet</td></tr>
                )}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
```

- [ ] **Step 2: Create `pages/PendingSignals.tsx`**

```tsx
// ui/src/pages/PendingSignals.tsx
import { useState } from "react";
import { usePending, useCancelPending } from "@/api/queries";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { X } from "lucide-react";

export default function PendingSignals() {
  const { data: pending = [] } = usePending();
  const cancel = useCancelPending();
  const [selected, setSelected] = useState<number | null>(null);

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-lg font-semibold text-foreground">Pending Signals</h1>
        <Button variant="outline" size="sm"
          className="border-destructive text-destructive hover:bg-destructive hover:text-white"
          disabled={selected === null || cancel.isPending}
          onClick={() => selected !== null && cancel.mutate(selected)}>
          <X size={13} className="mr-1.5" /> Cancel Selected
        </Button>
      </div>
      <Card className="bg-card border-border">
        <CardContent className="p-0">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border bg-muted/40 text-muted-foreground text-xs uppercase tracking-wide">
                {["Time","Channel","Signal","Reason","Expires"].map(h => (
                  <th key={h} className="px-4 py-2.5 text-left font-semibold">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {pending.map((row: Record<string, unknown>) => (
                <tr key={row.id as number}
                  className={`border-b border-border cursor-pointer transition-colors ${selected === row.id ? "bg-primary/10" : "hover:bg-muted/20"}`}
                  onClick={() => setSelected(row.id as number)}>
                  <td className="px-4 py-2.5 text-muted-foreground text-xs whitespace-nowrap">{String(row.created_at).slice(5, 19)}</td>
                  <td className="px-4 py-2.5 font-medium text-foreground">{row.telegram_channel as string ?? "—"}</td>
                  <td className="px-4 py-2.5 text-muted-foreground max-w-xs truncate">{row.parsed_signal as string ?? "—"}</td>
                  <td className="px-4 py-2.5 text-muted-foreground max-w-xs truncate">{row.validation_result as string ?? "—"}</td>
                  <td className="px-4 py-2.5 text-yellow-400 text-xs">{row.error_reason as string ?? "—"}</td>
                </tr>
              ))}
              {pending.length === 0 && (
                <tr><td colSpan={5} className="px-4 py-10 text-center text-muted-foreground">No pending signals</td></tr>
              )}
            </tbody>
          </table>
        </CardContent>
      </Card>
    </div>
  );
}
```

- [ ] **Step 3: Create `pages/Positions.tsx`**

```tsx
// ui/src/pages/Positions.tsx
import { useState } from "react";
import { usePositions, useClosePosition, useCloseAll, useBreakeven } from "@/api/queries";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { X, ChevronsDown } from "lucide-react";

export default function Positions() {
  const { data: positions = [] } = usePositions();
  const closeOne = useClosePosition();
  const closeAll = useCloseAll();
  const breakeven = useBreakeven();
  const [selected, setSelected] = useState<number | null>(null);

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2 flex-wrap">
        <h1 className="text-lg font-semibold text-foreground flex-1">Open Positions</h1>
        <Button variant="outline" size="sm"
          disabled={selected === null || breakeven.isPending}
          onClick={() => selected !== null && breakeven.mutate(selected)}>
          <ChevronsDown size={13} className="mr-1.5" /> Breakeven
        </Button>
        <Button variant="outline" size="sm"
          className="border-destructive text-destructive hover:bg-destructive hover:text-white"
          disabled={selected === null || closeOne.isPending}
          onClick={() => selected !== null && closeOne.mutate(selected)}>
          <X size={13} className="mr-1.5" /> Close Selected
        </Button>
        <Button variant="destructive" size="sm"
          disabled={positions.length === 0 || closeAll.isPending}
          onClick={() => closeAll.mutate()}>
          Close All ({positions.length})
        </Button>
      </div>
      <Card className="bg-card border-border">
        <CardContent className="p-0">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border bg-muted/40 text-muted-foreground text-xs uppercase tracking-wide">
                {["Ticket","Symbol","Type","Lot","Open","Current","SL","TP","P/L"].map(h => (
                  <th key={h} className="px-4 py-2.5 text-left font-semibold">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {positions.map((pos: Record<string, unknown>) => {
                const profit = parseFloat(String(pos.profit ?? 0));
                const isLong = parseInt(String(pos.type)) === 0;
                return (
                  <tr key={pos.ticket as number}
                    className={`border-b border-border cursor-pointer transition-colors ${selected === pos.ticket ? "bg-primary/10" : "hover:bg-muted/20"}`}
                    onClick={() => setSelected(pos.ticket as number)}>
                    <td className="px-4 py-2.5 font-mono text-xs text-muted-foreground">{pos.ticket as number}</td>
                    <td className="px-4 py-2.5 font-semibold text-foreground">{pos.symbol as string}</td>
                    <td className="px-4 py-2.5">
                      <Badge variant={isLong ? "default" : "destructive"} className="text-[10px]">
                        {isLong ? "BUY" : "SELL"}
                      </Badge>
                    </td>
                    <td className="px-4 py-2.5 text-muted-foreground">{parseFloat(String(pos.volume)).toFixed(2)}</td>
                    <td className="px-4 py-2.5 text-muted-foreground">{parseFloat(String(pos.price_open)).toFixed(5)}</td>
                    <td className="px-4 py-2.5 text-foreground font-medium">{parseFloat(String(pos.price_current)).toFixed(5)}</td>
                    <td className="px-4 py-2.5 text-red-400">{parseFloat(String(pos.sl)).toFixed(5)}</td>
                    <td className="px-4 py-2.5 text-green-400">{parseFloat(String(pos.tp)).toFixed(5)}</td>
                    <td className={`px-4 py-2.5 font-bold ${profit > 0 ? "text-green-400" : profit < 0 ? "text-red-400" : "text-muted-foreground"}`}>
                      {profit >= 0 ? "+" : ""}{profit.toFixed(2)}
                    </td>
                  </tr>
                );
              })}
              {positions.length === 0 && (
                <tr><td colSpan={9} className="px-4 py-10 text-center text-muted-foreground">No open positions</td></tr>
              )}
            </tbody>
          </table>
        </CardContent>
      </Card>
    </div>
  );
}
```

- [ ] **Step 4: Commit**

```bash
git add ui/src/pages/SignalLog.tsx ui/src/pages/PendingSignals.tsx ui/src/pages/Positions.tsx
git commit -m "feat: add Signal Log, Pending Signals, Positions pages"
```

---

## Task 11: Trial Summary, Replay, Symbols, News, Tools pages

**Files:**
- Create: `ui/src/pages/TrialSummary.tsx`
- Create: `ui/src/pages/Replay.tsx`
- Create: `ui/src/pages/Symbols.tsx`
- Create: `ui/src/pages/News.tsx`
- Create: `ui/src/pages/Tools.tsx`

- [ ] **Step 1: `pages/TrialSummary.tsx`**

```tsx
// ui/src/pages/TrialSummary.tsx
import { useStats, useSyncHistory } from "@/api/queries";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { RefreshCw } from "lucide-react";
import { useQueryClient } from "@tanstack/react-query";

export default function TrialSummary() {
  const { data: stats } = useStats();
  const sync = useSyncHistory();
  const qc = useQueryClient();

  function handleSync() {
    sync.mutate(undefined, { onSuccess: () => qc.invalidateQueries({ queryKey: ["stats"] }) });
  }

  function StatCard({ label, v }: { label: string; v: string | number }) {
    return (
      <div className="flex justify-between items-center py-2 border-b border-border last:border-0">
        <span className="text-sm text-muted-foreground">{label}</span>
        <span className="text-sm font-semibold text-foreground">{v}</span>
      </div>
    );
  }

  function PeriodCard({ title, data }: { title: string; data: Record<string, unknown> | undefined }) {
    if (!data) return null;
    const pnl = data.pnl as number;
    return (
      <Card className="bg-card border-border">
        <CardHeader className="pb-2"><CardTitle className="text-sm">{title}</CardTitle></CardHeader>
        <CardContent className="space-y-0">
          <StatCard label="Executed" v={data.executed as number} />
          <StatCard label="Waiting" v={data.waiting as number} />
          <StatCard label="Failed" v={data.failed as number} />
          <StatCard label="Cancelled" v={data.cancelled as number} />
          <StatCard label="Wins" v={data.wins as number} />
          <StatCard label="Losses" v={data.losses as number} />
          <StatCard label="Win rate" v={`${(data.win_rate as number).toFixed(1)}%`} />
          <div className="flex justify-between items-center pt-3">
            <span className="text-sm font-medium text-foreground">P/L</span>
            <span className={`text-lg font-bold ${pnl > 0 ? "text-green-400" : pnl < 0 ? "text-red-400" : "text-muted-foreground"}`}>
              {pnl >= 0 ? "+" : ""}{pnl.toFixed(2)}
            </span>
          </div>
        </CardContent>
      </Card>
    );
  }

  const channels = (stats?.channel_performance ?? []) as Record<string, unknown>[];

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between">
        <h1 className="text-lg font-semibold text-foreground">Trial Summary</h1>
        <Button size="sm" variant="outline" onClick={handleSync} disabled={sync.isPending}>
          <RefreshCw size={13} className="mr-1.5" /> Sync MT5 History
        </Button>
      </div>
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <PeriodCard title="Today" data={stats?.today} />
        <PeriodCard title="7 Days" data={stats?.week} />
        <PeriodCard title="30 Days" data={stats?.month} />
      </div>
      {channels.length > 0 && (
        <Card className="bg-card border-border">
          <CardHeader className="pb-2"><CardTitle className="text-sm">Channel Performance (30d)</CardTitle></CardHeader>
          <CardContent className="p-0">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border bg-muted/40 text-muted-foreground text-xs uppercase tracking-wide">
                  {["Channel","Signals","Executed","Waiting","Failed","P/L"].map(h => (
                    <th key={h} className="px-4 py-2.5 text-left font-semibold">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {channels.map((ch) => {
                  const pnl = parseFloat(String(ch.pnl ?? 0));
                  return (
                    <tr key={ch.channel as string} className="border-b border-border hover:bg-muted/20">
                      <td className="px-4 py-2.5 font-medium text-foreground">{ch.channel as string}</td>
                      <td className="px-4 py-2.5 text-muted-foreground">{ch.signals as number}</td>
                      <td className="px-4 py-2.5 text-green-400">{ch.executed as number}</td>
                      <td className="px-4 py-2.5 text-yellow-400">{ch.waiting as number}</td>
                      <td className="px-4 py-2.5 text-red-400">{ch.failed as number}</td>
                      <td className={`px-4 py-2.5 font-bold ${pnl > 0 ? "text-green-400" : pnl < 0 ? "text-red-400" : "text-muted-foreground"}`}>
                        {pnl >= 0 ? "+" : ""}{pnl.toFixed(2)}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
```

- [ ] **Step 2: `pages/Replay.tsx`**

```tsx
// ui/src/pages/Replay.tsx
import { useState } from "react";
import { useReplay } from "@/api/queries";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Play } from "lucide-react";
import { Badge } from "@/components/ui/badge";

export default function Replay() {
  const [channel, setChannel] = useState("");
  const [limit, setLimit] = useState(25);
  const replay = useReplay();

  return (
    <div className="space-y-5">
      <h1 className="text-lg font-semibold text-foreground">Signal Replay</h1>
      <Card className="bg-card border-border">
        <CardContent className="pt-5 flex flex-wrap gap-4 items-end">
          <div className="space-y-1.5">
            <Label className="text-xs text-muted-foreground">Channel</Label>
            <Input className="w-60 h-8" placeholder="@channel" value={channel} onChange={e => setChannel(e.target.value)} />
          </div>
          <div className="space-y-1.5">
            <Label className="text-xs text-muted-foreground">Message limit</Label>
            <Input className="w-20 h-8" type="number" value={limit} onChange={e => setLimit(parseInt(e.target.value))} />
          </div>
          <Button size="sm" disabled={!channel || replay.isPending}
            onClick={() => replay.mutate({ channel, limit })}>
            <Play size={13} className="mr-1.5" /> Run Replay
          </Button>
        </CardContent>
      </Card>

      {replay.data && (
        <Card className="bg-card border-border">
          <CardContent className="p-0">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border bg-muted/40 text-muted-foreground text-xs uppercase tracking-wide">
                  {["Msg ID","Decision","Signal","Detail"].map(h => (
                    <th key={h} className="px-4 py-2.5 text-left font-semibold">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {(replay.data as Record<string, unknown>[]).map((row) => (
                  <tr key={row.message_id as number} className="border-b border-border hover:bg-muted/20">
                    <td className="px-4 py-2.5 font-mono text-xs text-muted-foreground">{row.message_id as number}</td>
                    <td className="px-4 py-2.5">
                      <Badge variant={String(row.decision).includes("execute") ? "default" : "destructive"} className="text-[10px]">
                        {row.decision as string}
                      </Badge>
                    </td>
                    <td className="px-4 py-2.5 text-muted-foreground max-w-xs truncate">{row.signal as string || "—"}</td>
                    <td className="px-4 py-2.5 text-muted-foreground max-w-sm truncate">{row.detail as string}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
```

- [ ] **Step 3: `pages/Symbols.tsx`**

```tsx
// ui/src/pages/Symbols.tsx
import { useState } from "react";
import { useSymbols, useAddSymbol, useDeleteSymbol } from "@/api/queries";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Plus, Trash2 } from "lucide-react";

export default function Symbols() {
  const { data: symbols = [] } = useSymbols();
  const add = useAddSymbol();
  const del = useDeleteSymbol();
  const [tg, setTg] = useState("");
  const [mt, setMt] = useState("");

  return (
    <div className="space-y-5">
      <h1 className="text-lg font-semibold text-foreground">Symbol Mappings</h1>
      <Card className="bg-card border-border">
        <CardContent className="pt-5 flex flex-wrap gap-3 items-end">
          <div className="space-y-1.5">
            <Label className="text-xs text-muted-foreground">Telegram symbol</Label>
            <Input className="w-36 h-8" placeholder="GOLD" value={tg} onChange={e => setTg(e.target.value)} />
          </div>
          <div className="space-y-1.5">
            <Label className="text-xs text-muted-foreground">MT5 symbol</Label>
            <Input className="w-36 h-8" placeholder="XAUUSD" value={mt} onChange={e => setMt(e.target.value)} />
          </div>
          <Button size="sm" disabled={!tg || !mt || add.isPending}
            onClick={() => { add.mutate({ telegram_symbol: tg, mt5_symbol: mt }); setTg(""); setMt(""); }}>
            <Plus size={13} className="mr-1.5" /> Add
          </Button>
        </CardContent>
      </Card>
      <Card className="bg-card border-border">
        <CardContent className="p-0">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border bg-muted/40 text-muted-foreground text-xs uppercase tracking-wide">
                <th className="px-4 py-2.5 text-left font-semibold">Telegram</th>
                <th className="px-4 py-2.5 text-left font-semibold">MT5</th>
                <th className="px-4 py-2.5" />
              </tr>
            </thead>
            <tbody>
              {(symbols as Record<string, string>[]).map(row => (
                <tr key={row.telegram_symbol} className="border-b border-border hover:bg-muted/20">
                  <td className="px-4 py-2.5 font-medium text-foreground">{row.telegram_symbol}</td>
                  <td className="px-4 py-2.5 text-muted-foreground">{row.mt5_symbol}</td>
                  <td className="px-4 py-2.5 text-right">
                    <Button variant="ghost" size="sm" className="text-destructive hover:text-destructive h-7 w-7 p-0"
                      onClick={() => del.mutate(row.telegram_symbol)}>
                      <Trash2 size={13} />
                    </Button>
                  </td>
                </tr>
              ))}
              {symbols.length === 0 && (
                <tr><td colSpan={3} className="px-4 py-8 text-center text-muted-foreground">No mappings</td></tr>
              )}
            </tbody>
          </table>
        </CardContent>
      </Card>
    </div>
  );
}
```

- [ ] **Step 4: `pages/News.tsx`**

```tsx
// ui/src/pages/News.tsx
import { useState } from "react";
import { useNews, useAddNews, useDeleteNews } from "@/api/queries";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Plus, Trash2 } from "lucide-react";

export default function News() {
  const { data: windows = [] } = useNews();
  const add = useAddNews();
  const del = useDeleteNews();
  const [title, setTitle] = useState("");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");

  return (
    <div className="space-y-5">
      <h1 className="text-lg font-semibold text-foreground">News Windows</h1>
      <Card className="bg-card border-border">
        <CardContent className="pt-5 flex flex-wrap gap-3 items-end">
          <div className="space-y-1.5">
            <Label className="text-xs text-muted-foreground">Title</Label>
            <Input className="w-44 h-8" placeholder="NFP" value={title} onChange={e => setTitle(e.target.value)} />
          </div>
          <div className="space-y-1.5">
            <Label className="text-xs text-muted-foreground">Starts at</Label>
            <Input className="w-40 h-8" placeholder="2025-01-01 13:30" value={start} onChange={e => setStart(e.target.value)} />
          </div>
          <div className="space-y-1.5">
            <Label className="text-xs text-muted-foreground">Ends at</Label>
            <Input className="w-40 h-8" placeholder="2025-01-01 14:00" value={end} onChange={e => setEnd(e.target.value)} />
          </div>
          <Button size="sm" disabled={!title || !start || !end || add.isPending}
            onClick={() => { add.mutate({ title, starts_at: start, ends_at: end }); setTitle(""); setStart(""); setEnd(""); }}>
            <Plus size={13} className="mr-1.5" /> Add
          </Button>
        </CardContent>
      </Card>
      <Card className="bg-card border-border">
        <CardContent className="p-0">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border bg-muted/40 text-muted-foreground text-xs uppercase tracking-wide">
                <th className="px-4 py-2.5 text-left font-semibold">Title</th>
                <th className="px-4 py-2.5 text-left font-semibold">Starts</th>
                <th className="px-4 py-2.5 text-left font-semibold">Ends</th>
                <th className="px-4 py-2.5" />
              </tr>
            </thead>
            <tbody>
              {(windows as Record<string, unknown>[]).map(row => (
                <tr key={row.id as number} className="border-b border-border hover:bg-muted/20">
                  <td className="px-4 py-2.5 font-medium text-foreground">{row.title as string}</td>
                  <td className="px-4 py-2.5 text-muted-foreground">{row.starts_at as string}</td>
                  <td className="px-4 py-2.5 text-muted-foreground">{row.ends_at as string}</td>
                  <td className="px-4 py-2.5 text-right">
                    <Button variant="ghost" size="sm" className="text-destructive hover:text-destructive h-7 w-7 p-0"
                      onClick={() => del.mutate(row.id as number)}>
                      <Trash2 size={13} />
                    </Button>
                  </td>
                </tr>
              ))}
              {windows.length === 0 && (
                <tr><td colSpan={4} className="px-4 py-8 text-center text-muted-foreground">No news windows</td></tr>
              )}
            </tbody>
          </table>
        </CardContent>
      </Card>
    </div>
  );
}
```

- [ ] **Step 5: `pages/Tools.tsx`**

```tsx
// ui/src/pages/Tools.tsx
import { useState } from "react";
import { useExportCSV, useVPSScript } from "@/api/queries";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Download, Server } from "lucide-react";

export default function Tools() {
  const exportCSV = useExportCSV();
  const vpsScript = useVPSScript();
  const [result, setResult] = useState("");

  return (
    <div className="space-y-5 max-w-xl">
      <h1 className="text-lg font-semibold text-foreground">Tools</h1>
      <Card className="bg-card border-border">
        <CardHeader className="pb-2"><CardTitle className="text-sm">Export Data</CardTitle></CardHeader>
        <CardContent className="space-y-3">
          <p className="text-sm text-muted-foreground">Export all signals and trade history to CSV files in the exports folder.</p>
          <Button size="sm" variant="outline" disabled={exportCSV.isPending}
            onClick={() => exportCSV.mutate(undefined, {
              onSuccess: (d: Record<string, string>) => setResult(`Signals: ${d.signals_path}\nTrades: ${d.trades_path}`)
            })}>
            <Download size={13} className="mr-1.5" /> Export CSV
          </Button>
        </CardContent>
      </Card>
      <Card className="bg-card border-border">
        <CardHeader className="pb-2"><CardTitle className="text-sm">VPS Startup Script</CardTitle></CardHeader>
        <CardContent className="space-y-3">
          <p className="text-sm text-muted-foreground">Generate a Windows startup script so the copier launches automatically on VPS reboot.</p>
          <Button size="sm" variant="outline" disabled={vpsScript.isPending}
            onClick={() => vpsScript.mutate(undefined, {
              onSuccess: (d: Record<string, string>) => setResult(`Script created: ${d.path}`)
            })}>
            <Server size={13} className="mr-1.5" /> Create VPS Script
          </Button>
        </CardContent>
      </Card>
      {result && (
        <Card className="bg-card border-border">
          <CardContent className="pt-4">
            <pre className="text-xs text-muted-foreground whitespace-pre-wrap">{result}</pre>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
```

- [ ] **Step 6: Commit**

```bash
git add ui/src/pages/
git commit -m "feat: add all remaining pages (Trial, Replay, Symbols, News, Tools)"
```

---

## Task 12: Tauri sidecar — auto-launch Python server

**Files:**
- Modify: `ui/src-tauri/tauri.conf.json`
- Modify: `ui/src-tauri/src/main.rs`

- [ ] **Step 1: Update `tauri.conf.json` to allow sidecar + window settings**

Open `ui/src-tauri/tauri.conf.json` and update the `app` section:

```json
{
  "productName": "TG MT5 Copier",
  "version": "1.0.0",
  "identifier": "com.tg-mt5-copier",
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
    "security": { "csp": null }
  },
  "bundle": {
    "active": true,
    "targets": "all",
    "resources": {
      "../telegram_mt5_desktop": "telegram_mt5_desktop"
    }
  }
}
```

- [ ] **Step 2: Update `main.rs` to spawn the Python server**

```rust
// ui/src-tauri/src/main.rs
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::process::{Command, Child};
use std::sync::Mutex;
use tauri::Manager;

struct PythonServer(Mutex<Option<Child>>);

fn spawn_server() -> Option<Child> {
    let server_dir = if cfg!(debug_assertions) {
        // dev: relative to workspace root
        std::path::PathBuf::from("../telegram_mt5_desktop")
    } else {
        // production: bundled inside Tauri resource dir
        tauri::utils::platform::resource_dir(
            tauri::utils::config::PackageInfo {
                name: "tg-mt5-copier".into(),
                version: "1.0.0".parse().unwrap(),
                authors: "",
                description: "",
                crate_name: "tg-mt5-copier",
            },
            &tauri::Env::default(),
        )
        .unwrap()
        .join("telegram_mt5_desktop")
    };

    let python = if cfg!(windows) { "python" } else { "python3" };

    Command::new(python)
        .args(["-m", "uvicorn", "server.main:app", "--port", "8765", "--host", "127.0.0.1"])
        .current_dir(&server_dir)
        .spawn()
        .ok()
}

fn main() {
    tauri::Builder::default()
        .manage(PythonServer(Mutex::new(None)))
        .setup(|app| {
            let child = spawn_server();
            *app.state::<PythonServer>().0.lock().unwrap() = child;
            // Give the server a moment to start before the window loads
            std::thread::sleep(std::time::Duration::from_millis(1500));
            Ok(())
        })
        .on_window_event(|window, event| {
            if let tauri::WindowEvent::CloseRequested { .. } = event {
                if let Some(child) = window.state::<PythonServer>().0.lock().unwrap().as_mut() {
                    let _ = child.kill();
                }
            }
        })
        .run(tauri::generate_context!())
        .expect("error while running Tauri application");
}
```

- [ ] **Step 3: Test full end-to-end in dev mode**

In terminal 1 (start Python server manually for dev):
```bash
cd telegram_mt5_desktop
.venv\Scripts\uvicorn server.main:app --port 8765 --reload
```

In terminal 2 (start Tauri dev):
```bash
cd ui
bun run tauri dev
```

Navigate all 11 pages. Verify:
- Dashboard shows status and KPI cards
- Channels page loads and shows table
- Risk settings page loads all fields
- No console errors in browser DevTools

- [ ] **Step 4: Commit**

```bash
git add ui/src-tauri/
git commit -m "feat: configure Tauri to spawn Python FastAPI server as sidecar"
```

---

## Task 13: Final wire-up and background timer loop

The React app already has `refetchInterval` on every query. The remaining wire-up is making the WebSocket push event invalidate queries so the UI reacts instantly to new signals.

**Files:**
- Modify: `ui/src/main.tsx`

- [ ] **Step 1: Connect WS events to query invalidation in `main.tsx`**

```tsx
// ui/src/main.tsx
import React from "react";
import ReactDOM from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { HashRouter } from "react-router-dom";
import App from "./App";
import "./index.css";
import { connectWS, onWSMessage } from "./api/ws";

const qc = new QueryClient();
connectWS();

// When the Python backend emits a signal event, refresh relevant queries immediately
onWSMessage((data) => {
  if (data.type === "signal") {
    qc.invalidateQueries({ queryKey: ["signals"] });
    qc.invalidateQueries({ queryKey: ["pending"] });
    qc.invalidateQueries({ queryKey: ["positions"] });
    qc.invalidateQueries({ queryKey: ["stats"] });
    qc.invalidateQueries({ queryKey: ["status"] });
  }
});

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <QueryClientProvider client={qc}>
      <HashRouter>
        <App />
      </HashRouter>
    </QueryClientProvider>
  </React.StrictMode>
);
```

- [ ] **Step 2: Final build test**

```bash
cd ui
bun run tauri build
```

Expected: installer appears in `ui/src-tauri/target/release/bundle/`.

- [ ] **Step 3: Final commit**

```bash
git add ui/src/main.tsx
git commit -m "feat: wire WebSocket events to TanStack Query invalidation for real-time updates"
```

---

## Self-review checklist

- [x] All 11 pages covered: Dashboard, Channels, Risk, Signal Log, Pending, Positions, Trial Summary, Replay, Symbols, News, Tools
- [x] All API routes correspond 1:1 with existing Python service methods — no logic rewritten
- [x] WebSocket pushes from Python on every new signal → invalidates React queries
- [x] Tauri sidecar starts/stops the Python server automatically
- [x] All type names consistent across queries.ts and page files
- [x] No PySide6 import or UI code touched — clean separation
- [x] Pending entry polling (3s) is handled via `refetchInterval: 3000` on `usePending`
- [x] Position management polling (5s) via `refetchInterval: 5000` on `usePositions`
- [x] Watchdog (reconnect MT5/Telegram) stays in Python — no frontend replacement needed
