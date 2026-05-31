# Improvements Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Close all functional gaps between the old PySide6 app and the new Tauri+React app, and add polish (toasts, search, charts, code splitting).

**Architecture:** Six independent tasks — one Python background loop task, one new API endpoint + chart task, one toast/error-feedback task, one Signal Log search task, one pending-expiry task, and one code-splitting task. All Python changes are in `telegram_mt5_desktop/`, all React changes are in `ui/src/`.

**Tech Stack:** Python/FastAPI asyncio background tasks, React/TypeScript, TanStack Query, sonner (already installed), recharts, React.lazy/Suspense.

---

## File map

```
telegram_mt5_desktop/
  server/main.py                    MODIFY — add asyncio background task loops to lifespan
  app/services/database.py          MODIFY — add daily_pnl(days) query method
  server/routes/history.py          MODIFY — add GET /stats/daily endpoint

ui/src/
  api/queries.ts                    MODIFY — add useDailyPnl hook; add onError toasts to all mutations
  App.tsx                           MODIFY — add <Toaster />, convert page imports to React.lazy + Suspense
  main.tsx                          MODIFY — show toast on incoming WS signal events
  pages/Dashboard.tsx               MODIFY — replace 3-point chart with 30-day daily bar chart
  pages/SignalLog.tsx               MODIFY — add search input + status filter dropdown
  pages/PendingSignals.tsx          MODIFY — add live expiry countdown column
```

---

## Task 1: Background automation loop (Python)

The old PySide6 app had three QTimers that ran critical logic continuously. The new FastAPI server has none of them. This task adds them as asyncio background tasks in the server lifespan.

**Files:**
- Modify: `telegram_mt5_desktop/server/main.py`

The three loops to add:

| Loop | Interval | Logic |
|---|---|---|
| `pending_loop` | 3 s | `executor.process_pending_entries()` → broadcast each result |
| `automation_loop` | 5 s | `executor.process_partial_closes(mt5)` + breakeven/trailing stop for every open position |
| `watchdog_loop` | 30 s | Reconnect MT5 if not connected; restart Telegram if `_copier_should_run` but not running; sync MT5 history |

- [ ] **Step 1: Read the existing manage_open_positions logic from the old app**

Read `telegram_mt5_desktop/app/ui/main_window.py` lines 518–545. This is the exact breakeven/trailing logic to replicate.

- [ ] **Step 2: Replace `telegram_mt5_desktop/server/main.py` with the version below**

```python
# server/main.py
import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from server.ws_manager import ws_manager
from server.routes import copier, channels, positions, signals, settings, symbols, news, tools, replay, history
from server.deps import telegram, mt5, executor, database, settings as svc


async def _pending_loop():
    """Re-validate pending-entry signals every 3 s and execute when price enters zone."""
    while True:
        await asyncio.sleep(3)
        try:
            if not telegram.running:
                continue
            results = await asyncio.get_event_loop().run_in_executor(
                None, executor.process_pending_entries
            )
            for result in results:
                await ws_manager.broadcast({"type": "signal", "text": result.message})
        except Exception as exc:
            database.log_error("pending_loop", str(exc))


async def _automation_loop():
    """Apply breakeven, trailing stop, and partial closes every 5 s."""
    while True:
        await asyncio.sleep(5)
        try:
            if not mt5.connected:
                continue
            # Partial closes
            partial_results = await asyncio.get_event_loop().run_in_executor(
                None, lambda: executor.process_partial_closes(mt5)
            )
            for result in partial_results:
                await ws_manager.broadcast({"type": "signal", "text": result.message})

            # Breakeven + trailing stop
            risk = svc.all_risk_settings()
            open_positions = await asyncio.get_event_loop().run_in_executor(
                None, mt5.open_positions
            )
            for position in open_positions:
                ticket = int(position.get("ticket", 0))
                open_price = float(position.get("price_open", 0.0))
                current = float(position.get("price_current", 0.0))
                sl = float(position.get("sl", 0.0))
                tp = float(position.get("tp", 0.0))
                is_buy = int(position.get("type", 0)) == 0
                profit_distance = current - open_price if is_buy else open_price - current

                if risk["breakeven_enabled"] and profit_distance >= risk["breakeven_trigger_points"]:
                    should_move = (is_buy and sl < open_price) or (
                        (not is_buy) and (sl == 0 or sl > open_price)
                    )
                    if should_move:
                        await asyncio.get_event_loop().run_in_executor(
                            None, lambda t=ticket, op=open_price, tp_=tp: mt5.modify_position_sltp(t, op, tp_)
                        )

                if risk["trailing_enabled"] and profit_distance >= risk["trailing_start_points"]:
                    dist = risk["trailing_distance_points"]
                    new_sl = current - dist if is_buy else current + dist
                    should_trail = (is_buy and new_sl > sl) or (
                        (not is_buy) and (sl == 0 or new_sl < sl)
                    )
                    if should_trail:
                        await asyncio.get_event_loop().run_in_executor(
                            None, lambda t=ticket, ns=new_sl, tp_=tp: mt5.modify_position_sltp(t, ns, tp_)
                        )
        except Exception as exc:
            database.log_error("automation_loop", str(exc))


async def _watchdog_loop():
    """Reconnect MT5/Telegram if they drop; sync MT5 history every 30 s."""
    while True:
        await asyncio.sleep(30)
        try:
            risk = svc.all_risk_settings()
            if not risk["watchdog_enabled"]:
                continue

            # Reconnect MT5
            if mt5.connected and mt5.account_info() is None:
                mt5.connected = False
            if not mt5.connected:
                await asyncio.get_event_loop().run_in_executor(None, mt5.initialize)

            # Restart Telegram if it should be running
            from server.routes.copier import _copier_should_run, _message_callback
            if _copier_should_run and not telegram.running:
                ok, message = await asyncio.get_event_loop().run_in_executor(
                    None, lambda: telegram.start(_message_callback)
                )
                await ws_manager.broadcast({"type": "signal", "text": f"Watchdog: {message}"})

            # Sync MT5 history
            if mt5.connected:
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
        except Exception as exc:
            database.log_error("watchdog_loop", str(exc))


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Start background loops
    pending_task = asyncio.create_task(_pending_loop())
    automation_task = asyncio.create_task(_automation_loop())
    watchdog_task = asyncio.create_task(_watchdog_loop())
    yield
    # Shutdown
    pending_task.cancel()
    automation_task.cancel()
    watchdog_task.cancel()
    telegram.stop()
    mt5.shutdown()


app = FastAPI(title="TG MT5 Copier API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["tauri://localhost", "http://localhost", "http://localhost:1420", "http://127.0.0.1:1420"],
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
            await ws.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(ws)
```

- [ ] **Step 3: Verify the server starts without errors**

```powershell
cd "C:\Users\Ghost\Documents\telgram copier\telegram_mt5_desktop"
.venv\Scripts\uvicorn server.main:app --port 8765 --reload
```

Expected: Server starts, no import errors. You should see uvicorn startup output with no tracebacks.

- [ ] **Step 4: Commit**

```powershell
cd "C:\Users\Ghost\Documents\telgram copier"
git add telegram_mt5_desktop/server/main.py
git commit -m "feat: add background automation loops (pending, breakeven/trailing, watchdog)"
```

---

## Task 2: Daily P/L chart — new endpoint + dashboard upgrade

Currently the Dashboard chart has only 3 aggregate data points (today/7d/30d). This task adds a real 30-day daily P/L bar chart by adding a database method, a new API endpoint, and updating the Dashboard.

**Files:**
- Modify: `telegram_mt5_desktop/app/services/database.py`
- Modify: `telegram_mt5_desktop/server/routes/history.py`
- Modify: `ui/src/api/queries.ts`
- Modify: `ui/src/pages/Dashboard.tsx`

- [ ] **Step 1: Add `daily_pnl` method to Database**

Open `telegram_mt5_desktop/app/services/database.py`. Add this method at the end of the `Database` class (before the last line of the file):

```python
def daily_pnl(self, days: int = 30) -> list[dict]:
    """Return daily P/L totals for the last `days` days, oldest first."""
    from datetime import date, timedelta
    start = (date.today() - timedelta(days=days - 1)).isoformat()
    with self._lock:
        rows = self._conn.execute(
            """
            SELECT DATE(created_at) AS day,
                   COALESCE(SUM(profit), 0) AS pnl,
                   COUNT(*) AS trades
            FROM trades
            WHERE DATE(created_at) >= ?
            GROUP BY DATE(created_at)
            ORDER BY DATE(created_at) ASC
            """,
            (start,),
        ).fetchall()
    return [{"day": row["day"], "pnl": float(row["pnl"]), "trades": int(row["trades"])} for row in rows]
```

- [ ] **Step 2: Add `GET /stats/daily` to history route**

Open `telegram_mt5_desktop/server/routes/history.py`. Add this route:

```python
@router.get("/stats/daily")
def get_daily_stats(days: int = 30):
    return database.daily_pnl(days)
```

- [ ] **Step 3: Add `useDailyPnl` hook to queries.ts**

Open `ui/src/api/queries.ts`. Add after the existing `useStats` hook:

```ts
export const useDailyPnl = (days = 30) =>
  useQuery({
    queryKey: ["daily-pnl", days],
    queryFn: () => api.get(`/stats/daily?days=${days}`).then(r => r.data),
    refetchInterval: 30000,
  });
```

- [ ] **Step 4: Replace the Dashboard chart section**

Open `ui/src/pages/Dashboard.tsx`. Make the following changes:

**Add import** at the top:
```tsx
import { useDailyPnl } from "@/api/queries";
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, Cell } from "recharts";
```

Remove the old `AreaChart, Area` import (replace with `BarChart, Bar, Cell`).

**Add hook** inside `Dashboard()` function after existing hooks:
```tsx
const { data: dailyPnl = [] } = useDailyPnl(30);
```

**Remove** the old `pnlChartData` array (the 3-point one).

**Replace the chart Card** (the `lg:col-span-2` card) with:
```tsx
<Card className="lg:col-span-2 bg-card border-border">
  <CardHeader className="pb-2">
    <CardTitle className="text-sm font-semibold text-foreground">
      Daily P/L — Last 30 Days
    </CardTitle>
  </CardHeader>
  <CardContent>
    <ResponsiveContainer width="100%" height={180}>
      <BarChart data={dailyPnl as { day: string; pnl: number }[]} barSize={10}>
        <XAxis
          dataKey="day"
          tick={{ fontSize: 10, fill: "#8B949E" }}
          axisLine={false}
          tickLine={false}
          tickFormatter={(v: string) => v.slice(5)} // show MM-DD only
        />
        <YAxis
          tick={{ fontSize: 10, fill: "#8B949E" }}
          axisLine={false}
          tickLine={false}
          width={46}
        />
        <Tooltip
          contentStyle={{
            background: "#161B22",
            border: "1px solid #30363D",
            borderRadius: 6,
            fontSize: 12,
          }}
          labelStyle={{ color: "#CDD9E5" }}
          formatter={(value: number) => [(value >= 0 ? "+" : "") + value.toFixed(2), "P/L"]}
        />
        <Bar dataKey="pnl" radius={[3, 3, 0, 0]}>
          {(dailyPnl as { day: string; pnl: number }[]).map((entry, index) => (
            <Cell
              key={`cell-${index}`}
              fill={entry.pnl >= 0 ? "#2EA043" : "#F85149"}
            />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  </CardContent>
</Card>
```

- [ ] **Step 5: Build and verify**

```powershell
cd "C:\Users\Ghost\Documents\telgram copier\ui"
bun run build
```

Expected: exits 0.

- [ ] **Step 6: Commit**

```powershell
cd "C:\Users\Ghost\Documents\telgram copier"
git add telegram_mt5_desktop/app/services/database.py telegram_mt5_desktop/server/routes/history.py ui/src/api/queries.ts ui/src/pages/Dashboard.tsx
git commit -m "feat: add daily P/L chart with 30-day bar history"
```

---

## Task 3: Toast notifications + mutation error feedback

`sonner` is already installed. Add a `<Toaster />` to the app, show toasts on WS signal events, and show error toasts when any mutation fails.

**Files:**
- Modify: `ui/src/App.tsx`
- Modify: `ui/src/main.tsx`
- Modify: `ui/src/api/queries.ts`

- [ ] **Step 1: Add Toaster to App.tsx**

Open `ui/src/App.tsx`. Add the import:
```tsx
import { Toaster } from "@/components/ui/sonner";
```

Add `<Toaster position="bottom-right" theme="dark" richColors />` just before the closing `</div>` of the root element, so the full return becomes:

```tsx
export default function App() {
  return (
    <div className="flex h-screen overflow-hidden bg-background">
      <Sidebar />
      <div className="flex flex-col flex-1 overflow-hidden">
        <Header />
        <main className="flex-1 overflow-y-auto p-6">
          <Routes>
            {/* ... all routes unchanged ... */}
          </Routes>
        </main>
      </div>
      <Toaster position="bottom-right" theme="dark" richColors />
    </div>
  );
}
```

- [ ] **Step 2: Show toast on incoming WS signal events in main.tsx**

Open `ui/src/main.tsx`. Add the import:
```tsx
import { toast } from "sonner";
```

Update the `onWSMessage` callback to also show a toast:
```tsx
onWSMessage((data) => {
  if (data.type === "signal") {
    const text = String(data.text ?? "");
    // Show toast — green for success/executed, yellow for pending, red for failed
    if (text.toLowerCase().includes("success") || text.toLowerCase().includes("trade")) {
      toast.success(text, { duration: 6000 });
    } else if (text.toLowerCase().includes("waiting") || text.toLowerCase().includes("pending")) {
      toast.info(text, { duration: 5000 });
    } else if (text.toLowerCase().includes("failed") || text.toLowerCase().includes("error") || text.toLowerCase().includes("rejected")) {
      toast.error(text, { duration: 8000 });
    } else {
      toast(text, { duration: 5000 });
    }
    // Invalidate queries as before
    qc.invalidateQueries({ queryKey: ["signals"] });
    qc.invalidateQueries({ queryKey: ["pending"] });
    qc.invalidateQueries({ queryKey: ["positions"] });
    qc.invalidateQueries({ queryKey: ["stats"] });
    qc.invalidateQueries({ queryKey: ["status"] });
  }
});
```

- [ ] **Step 3: Add global onError toasts to all mutations in queries.ts**

Open `ui/src/api/queries.ts`. Add this import at the top:
```ts
import { toast } from "sonner";
```

For each `useMutation` call that does not already have `onError`, add:
```ts
onError: (err: unknown) => {
  const msg = err instanceof Error ? err.message : "Request failed";
  toast.error(msg);
},
```

The mutations that need this are: `useStartCopier`, `useStopCopier`, `useConnectMT5`, `useAddChannel`, `useRemoveChannel`, `useSetChannelEnabled`, `useSaveChannelProfiles`, `useCancelPending`, `useClosePosition`, `useCloseAll`, `useBreakeven`, `useSaveSettings`, `useAddSymbol`, `useDeleteSymbol`, `useAddNews`, `useDeleteNews`, `useReplay`, `useSyncHistory`, `useExportCSV`, `useVPSScript`.

Also add `onSuccess` toast to key action mutations:
- `useStartCopier`: `onSuccess: (d) => toast.success(d?.message ?? "Copier started")`
- `useStopCopier`: `onSuccess: () => toast.info("Copier stopped")`
- `useConnectMT5`: `onSuccess: (d) => d?.ok ? toast.success("MT5 connected") : toast.error(d?.error ?? "MT5 connection failed")`
- `useSaveSettings`: `onSuccess: () => toast.success("Settings saved")`
- `useSaveChannelProfiles`: `onSuccess: () => toast.success("Channel profiles saved")`
- `useExportCSV`: `onSuccess: (d) => toast.success("Exported to " + d?.signals_path)`
- `useVPSScript`: `onSuccess: (d) => toast.success("Script created: " + d?.path)`
- `useSyncHistory`: `onSuccess: (d) => toast.success("Synced " + d?.synced + " trades")`

- [ ] **Step 4: Build and verify**

```powershell
cd "C:\Users\Ghost\Documents\telgram copier\ui"
bun run build
```

Expected: exits 0.

- [ ] **Step 5: Commit**

```powershell
cd "C:\Users\Ghost\Documents\telgram copier"
git add ui/src/App.tsx ui/src/main.tsx ui/src/api/queries.ts
git commit -m "feat: add toast notifications for WS events, mutation success/error"
```

---

## Task 4: Signal Log search + status filter

Add a search input and status filter to the Signal Log page.

**Files:**
- Modify: `ui/src/pages/SignalLog.tsx`

- [ ] **Step 1: Replace `ui/src/pages/SignalLog.tsx` with the version below**

```tsx
import { useState, useMemo } from "react";
import { useSignals } from "@/api/queries";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Search } from "lucide-react";

type SignalRow = {
  id: number;
  created_at: string;
  telegram_channel: string | null;
  status: string;
  parsed_signal: string | null;
  validation_result: string | null;
  error_reason: string | null;
};

const STATUS_VARIANT: Record<string, "default" | "secondary" | "destructive" | "outline"> = {
  success: "default",
  partial_success: "default",
  pending_entry: "secondary",
  failed: "destructive",
  cancelled: "outline",
  info: "secondary",
};

const ALL_STATUSES = ["all", "success", "partial_success", "pending_entry", "failed", "cancelled"];

export default function SignalLog() {
  const { data: signals = [] } = useSignals();
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");

  const filtered = useMemo(() => {
    const q = search.toLowerCase().trim();
    return (signals as SignalRow[]).filter(row => {
      if (statusFilter !== "all" && row.status !== statusFilter) return false;
      if (!q) return true;
      return (
        (row.telegram_channel ?? "").toLowerCase().includes(q) ||
        (row.parsed_signal ?? "").toLowerCase().includes(q) ||
        (row.validation_result ?? "").toLowerCase().includes(q) ||
        (row.error_reason ?? "").toLowerCase().includes(q)
      );
    });
  }, [signals, search, statusFilter]);

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <h1 className="text-lg font-semibold text-foreground">Signal Log</h1>
        <div className="flex items-center gap-2">
          <div className="relative">
            <Search size={13} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-muted-foreground" />
            <Input
              className="pl-8 h-8 w-52 text-sm"
              placeholder="Search channel, signal…"
              value={search}
              onChange={e => setSearch(e.target.value)}
            />
          </div>
          <Select value={statusFilter} onValueChange={setStatusFilter}>
            <SelectTrigger className="h-8 w-36 text-sm">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {ALL_STATUSES.map(s => (
                <SelectItem key={s} value={s}>
                  {s === "all" ? "All statuses" : s.replace("_", " ")}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
      </div>

      <p className="text-xs text-muted-foreground">
        Showing {filtered.length} of {(signals as SignalRow[]).length} signals
      </p>

      <Card className="bg-card border-border">
        <CardContent className="p-0">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border bg-muted/40 text-muted-foreground text-xs uppercase tracking-wide">
                  {["Time", "Channel", "Status", "Signal", "Validation", "Error"].map(h => (
                    <th key={h} className="px-4 py-2.5 text-left font-semibold whitespace-nowrap">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {filtered.map(row => (
                  <tr key={row.id} className="border-b border-border hover:bg-muted/20 transition-colors">
                    <td className="px-4 py-2.5 text-muted-foreground whitespace-nowrap text-xs font-mono">
                      {row.created_at?.slice(5, 19) ?? "—"}
                    </td>
                    <td className="px-4 py-2.5 font-medium text-foreground">
                      {row.telegram_channel ?? "—"}
                    </td>
                    <td className="px-4 py-2.5">
                      <Badge variant={STATUS_VARIANT[row.status] ?? "outline"} className="text-[10px]">
                        {row.status}
                      </Badge>
                    </td>
                    <td className="px-4 py-2.5 text-muted-foreground max-w-xs truncate">
                      {row.parsed_signal ?? "—"}
                    </td>
                    <td className="px-4 py-2.5 text-muted-foreground max-w-xs truncate">
                      {row.validation_result ?? "—"}
                    </td>
                    <td className="px-4 py-2.5 text-destructive max-w-xs truncate text-xs">
                      {row.error_reason ?? ""}
                    </td>
                  </tr>
                ))}
                {filtered.length === 0 && (
                  <tr>
                    <td colSpan={6} className="px-4 py-10 text-center text-muted-foreground">
                      {search || statusFilter !== "all" ? "No signals match your filter" : "No signals yet"}
                    </td>
                  </tr>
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

- [ ] **Step 2: Build and verify**

```powershell
cd "C:\Users\Ghost\Documents\telgram copier\ui"
bun run build
```

Expected: exits 0.

- [ ] **Step 3: Commit**

```powershell
cd "C:\Users\Ghost\Documents\telgram copier"
git add ui/src/pages/SignalLog.tsx
git commit -m "feat: add search and status filter to Signal Log"
```

---

## Task 5: Pending signals expiry countdown

Show a live countdown to expiry for each pending signal. The expiry time = `created_at + pending_expiry_minutes` (from settings). The countdown ticks every second.

**Files:**
- Modify: `ui/src/pages/PendingSignals.tsx`

- [ ] **Step 1: Replace `ui/src/pages/PendingSignals.tsx` with the version below**

```tsx
import { useState, useEffect } from "react";
import { usePending, useCancelPending, useSettings } from "@/api/queries";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { X } from "lucide-react";

type PendingRow = {
  id: number;
  created_at: string;
  telegram_channel: string | null;
  parsed_signal: string | null;
  validation_result: string | null;
  error_reason: string | null;
};

function useNow(intervalMs = 1000) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), intervalMs);
    return () => clearInterval(id);
  }, [intervalMs]);
  return now;
}

function ExpiryCountdown({
  createdAt,
  expiryMinutes,
  now,
}: {
  createdAt: string;
  expiryMinutes: number;
  now: number;
}) {
  const created = new Date(createdAt.replace(" ", "T")).getTime();
  const expiresAt = created + expiryMinutes * 60 * 1000;
  const remaining = expiresAt - now;

  if (remaining <= 0) {
    return <span className="text-red-400 text-xs font-mono">Expired</span>;
  }

  const mins = Math.floor(remaining / 60000);
  const secs = Math.floor((remaining % 60000) / 1000);
  const color = remaining < 5 * 60 * 1000 ? "text-red-400" : remaining < 15 * 60 * 1000 ? "text-yellow-400" : "text-green-400";
  return (
    <span className={`${color} text-xs font-mono`}>
      {mins}:{secs.toString().padStart(2, "0")}
    </span>
  );
}

export default function PendingSignals() {
  const { data: pending = [] } = usePending();
  const { data: settings } = useSettings();
  const cancel = useCancelPending();
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const now = useNow(1000);

  const expiryMinutes = Number(settings?.pending_expiry_minutes ?? 240);

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-lg font-semibold text-foreground">Pending Signals</h1>
        <Button
          variant="outline"
          size="sm"
          className="border-destructive text-destructive hover:bg-destructive hover:text-destructive-foreground"
          disabled={selected.size === 0 || cancel.isPending}
          onClick={async () => {
            for (const id of selected) {
              await cancel.mutateAsync(id);
            }
            setSelected(new Set());
          }}
        >
          <X size={13} className="mr-1.5" /> Cancel Selected
        </Button>
      </div>

      <Card className="bg-card border-border">
        <CardContent className="p-0">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border bg-muted/40 text-muted-foreground text-xs uppercase tracking-wide">
                {["Time", "Channel", "Signal", "Waiting reason", "Expires in"].map(h => (
                  <th key={h} className="px-4 py-2.5 text-left font-semibold">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {(pending as PendingRow[]).map(row => (
                <tr
                  key={row.id}
                  className={`border-b border-border cursor-pointer transition-colors ${
                    selected.has(row.id) ? "bg-primary/10" : "hover:bg-muted/20"
                  }`}
                  onClick={() =>
                    setSelected(prev => {
                      const next = new Set(prev);
                      if (next.has(row.id)) next.delete(row.id);
                      else next.add(row.id);
                      return next;
                    })
                  }
                >
                  <td className="px-4 py-2.5 text-muted-foreground text-xs whitespace-nowrap font-mono">
                    {row.created_at?.slice(5, 19) ?? "—"}
                  </td>
                  <td className="px-4 py-2.5 font-medium text-foreground">
                    {row.telegram_channel ?? "—"}
                  </td>
                  <td className="px-4 py-2.5 text-muted-foreground max-w-xs truncate">
                    {row.parsed_signal ?? "—"}
                  </td>
                  <td className="px-4 py-2.5 text-muted-foreground max-w-xs truncate">
                    {row.validation_result ?? "—"}
                  </td>
                  <td className="px-4 py-2.5">
                    {row.created_at ? (
                      <ExpiryCountdown
                        createdAt={row.created_at}
                        expiryMinutes={expiryMinutes}
                        now={now}
                      />
                    ) : (
                      "—"
                    )}
                  </td>
                </tr>
              ))}
              {(pending as PendingRow[]).length === 0 && (
                <tr>
                  <td colSpan={5} className="px-4 py-10 text-center text-muted-foreground">
                    No pending signals
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </CardContent>
      </Card>
    </div>
  );
}
```

- [ ] **Step 2: Build and verify**

```powershell
cd "C:\Users\Ghost\Documents\telgram copier\ui"
bun run build
```

Expected: exits 0.

- [ ] **Step 3: Commit**

```powershell
cd "C:\Users\Ghost\Documents\telgram copier"
git add ui/src/pages/PendingSignals.tsx
git commit -m "feat: add live expiry countdown to pending signals"
```

---

## Task 6: Code splitting with React.lazy

Split the 800 KB JS bundle by route so each page only loads when navigated to.

**Files:**
- Modify: `ui/src/App.tsx`

- [ ] **Step 1: Replace the imports and routes in `ui/src/App.tsx`**

```tsx
import { lazy, Suspense } from "react";
import { Routes, Route } from "react-router-dom";
import { Sidebar } from "@/components/layout/Sidebar";
import { Header } from "@/components/layout/Header";
import { Toaster } from "@/components/ui/sonner";

const Dashboard    = lazy(() => import("@/pages/Dashboard"));
const Channels     = lazy(() => import("@/pages/Channels"));
const RiskSettings = lazy(() => import("@/pages/RiskSettings"));
const SignalLog    = lazy(() => import("@/pages/SignalLog"));
const PendingSignals = lazy(() => import("@/pages/PendingSignals"));
const Positions    = lazy(() => import("@/pages/Positions"));
const TrialSummary = lazy(() => import("@/pages/TrialSummary"));
const Replay       = lazy(() => import("@/pages/Replay"));
const Symbols      = lazy(() => import("@/pages/Symbols"));
const News         = lazy(() => import("@/pages/News"));
const Tools        = lazy(() => import("@/pages/Tools"));

function PageLoader() {
  return (
    <div className="flex items-center justify-center h-full text-muted-foreground text-sm">
      Loading…
    </div>
  );
}

export default function App() {
  return (
    <div className="flex h-screen overflow-hidden bg-background">
      <Sidebar />
      <div className="flex flex-col flex-1 overflow-hidden">
        <Header />
        <main className="flex-1 overflow-y-auto p-6">
          <Suspense fallback={<PageLoader />}>
            <Routes>
              <Route path="/"          element={<Dashboard />} />
              <Route path="/channels"  element={<Channels />} />
              <Route path="/risk"      element={<RiskSettings />} />
              <Route path="/signals"   element={<SignalLog />} />
              <Route path="/pending"   element={<PendingSignals />} />
              <Route path="/positions" element={<Positions />} />
              <Route path="/trial"     element={<TrialSummary />} />
              <Route path="/replay"    element={<Replay />} />
              <Route path="/symbols"   element={<Symbols />} />
              <Route path="/news"      element={<News />} />
              <Route path="/tools"     element={<Tools />} />
            </Routes>
          </Suspense>
        </main>
      </div>
      <Toaster position="bottom-right" theme="dark" richColors />
    </div>
  );
}
```

Note: This also moves the `<Toaster />` here from Task 3 — do Task 3 first, or apply both Toaster + lazy in this single step.

- [ ] **Step 2: Build and verify bundle is split**

```powershell
cd "C:\Users\Ghost\Documents\telgram copier\ui"
bun run build 2>&1
```

Expected: Multiple smaller chunk files appear in `dist/assets/` instead of one large `index-*.js`. The chunk size warning should be gone or greatly reduced. Exit code 0.

- [ ] **Step 3: Commit**

```powershell
cd "C:\Users\Ghost\Documents\telgram copier"
git add ui/src/App.tsx
git commit -m "feat: code-split all pages with React.lazy for faster initial load"
```

---

## Self-review

**Spec coverage:**
- ✅ Background automation loop (pending, breakeven/trailing, watchdog) — Task 1
- ✅ Toast notifications on WS events — Task 3
- ✅ Toast on mutation success/error — Task 3
- ✅ Signal Log search + status filter — Task 4
- ✅ Pending signals expiry countdown — Task 5
- ✅ Real 30-day daily P/L chart — Task 2
- ✅ Code splitting — Task 6

**Placeholder scan:** None found — every step has complete code.

**Type consistency:**
- `useDailyPnl` defined in Task 2 Step 3, used in Task 2 Step 4 — consistent.
- `ExpiryCountdown` props: `createdAt: string`, `expiryMinutes: number`, `now: number` — consistent across Task 5.
- `useSettings` already exists in queries.ts — referenced in Task 5.

**Task ordering note:** Task 3 (Toaster in App.tsx) and Task 6 (lazy in App.tsx) both modify `App.tsx`. If Task 6 is done after Task 3, the implementer must keep `<Toaster />` in the final `App.tsx`. The Task 6 code block already includes it. If done in order (3 then 6), just replace the whole file with the Task 6 version which includes Toaster.
