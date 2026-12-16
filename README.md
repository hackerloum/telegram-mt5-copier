<div align="center">

# TG → MT5 Copier

**Copy Telegram trading signals to MetaTrader 5 — automatically.**

An enterprise-grade Windows desktop app with AI signal scoring, per-channel risk rules,
and pro-level risk management. Runs 100% on your own machine.

[Download](https://github.com/hackerloum/telegram-mt5-copier/releases) ·
[Landing page](./landing/index.html) ·
[Report a bug](https://github.com/hackerloum/telegram-mt5-copier/issues)

</div>

---

## ✨ Features

- **🤖 AI Signal Scoring** — Claude AI parses messy signals and rates each 1–10 on quality; auto-skips anything below your threshold.
- **⚡ Instant Execution** — Telegram signal → live MT5 market order in under a second, with multi-TP splitting and entry-range pending orders.
- **🛡️ Risk Management** — Daily loss limits, max open trades, lot caps, spread/slippage guards, news pause, and a kill switch.
- **🎛️ Per-Channel Rules** — Override lot size, reverse signals, disable SL/TP, and set execution mode per channel.
- **📈 Break-even & Trailing** — Auto break-even, trailing stops, and partial closes at each take-profit.
- **🔌 Proxy Support** — Built-in SOCKS5 / MTProto proxy to keep Telegram connected on restricted networks.
- **🔔 Live Dashboard** — Real-time P/L chart, positions, signal log, and native Windows notifications.
- **🔒 Private by Design** — Your keys, sessions, and trades never leave your PC.

## 🏗️ Architecture

| Layer | Stack |
|-------|-------|
| Desktop shell | **Tauri 2** (Rust) — window, system tray, watchdog, auto-updater |
| Frontend | **React + TypeScript**, TanStack Query, Tailwind CSS, shadcn/ui |
| Backend | **FastAPI** (Python) — REST + WebSocket on `localhost:8765` |
| Integrations | **Telethon** (Telegram) · **MetaTrader5** Python API · **Anthropic** (AI scoring) |
| Storage | **SQLite**, local `.env` |

The Tauri shell launches the Python backend from a local virtual environment and
serves the React UI to it.

## 🚀 Getting started (development)

**Prerequisites:** Windows, Python 3.13, [Bun](https://bun.sh), the Rust toolchain, and MetaTrader 5.

```powershell
# 1. Backend — create venv and install deps
cd telegram_mt5_desktop
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt

# 2. Frontend deps
cd ..\ui
bun install

# 3. Run in dev (launches backend + UI)
bun run tauri dev
```

## 📦 Building the installer

```powershell
# One command: frontend build + Tauri NSIS installer
.\scripts\build.ps1
```

The installer is produced at:

```
ui\src-tauri\target\release\bundle\nsis\TG-MT5 Copier_0.1.0_x64-setup.exe
```

## ⚙️ Configuration

On first launch a setup wizard collects your **Telegram API ID/hash** (from
[my.telegram.org](https://my.telegram.org)) and optional MT5 terminal path.
Config is stored locally in `.env`. AI scoring (optional) needs an Anthropic API key,
set under **AI** in the app.

## 🌐 Landing page

The marketing site is a Vite + TypeScript app at the repo root (`index.html`,
`src/main.ts`, `styles.css`) deployed to Vercel.

```bash
npm install
npm run dev      # local preview
npm run build    # production build → dist/
```

## Phone alerts

The copier can text your own Telegram bot so you do not have to open the VPS.
Alerts are sent on a background queue (they never block a trade), retried with
backoff, grouped when several fire at once, and repeated problem messages are
kept to one every 10 minutes. Failures are written to the app log.

Set this up on the VPS after the app is installed:

1. In Telegram, open [@BotFather](https://t.me/BotFather), send `/newbot`, and copy the bot token.
2. Open the new bot and send `/start`. Then open [@userinfobot](https://t.me/userinfobot) and copy your numeric id. That id is the chat id for a private chat with your bot. Use a group id only if you added the bot to a group.
3. In the copier, open **Risk Settings**. Turn on **Telegram alerts**. Paste the bot token and chat id. Leave the individual alert switches on (they default to on). Click **Save**, then **Send test alert**. The phone should show “Test alert”.
4. Commands, accepted only from that chat id: `status` or `report` (also `/status` and `/report`) for a full snapshot, plus `/positions`, `/pause`, `/resume`, `/help`.

### If the VPS or the app dies

The in-app heartbeat only runs while the process is alive and both MT5 and the Telegram listener are healthy. A dead VPS cannot send its own alert, so use a free [Healthchecks.io](https://healthchecks.io) check:

1. Create a check. Set the period to **1 minute** and the grace time to **5 minutes** (a short MT5 login or a paused copier stops the ping).
2. Add an integration: **Telegram**, and point it at the same bot. Healthchecks will message you when pings stop.
3. Copy the ping URL into **Healthchecks ping URL** in Risk Settings and click **Save**.

The URL is stored in the app database, not in git. Pausing the copier or logging MT5 out stops the ping, so Healthchecks will notify you. That is the “trading stack is down” signal. The optional script below is the “process is gone” signal and still works while the copier is paused.

`scripts/alert-if-copier-down.ps1` reads the saved bot token and chat id from the database and messages you if nothing is listening on port 8765. It does not print the token. Register it once in Task Scheduler, every 2 minutes:

```powershell
$script = "C:\path\to\telegram-mt5-copier\scripts\alert-if-copier-down.ps1"
$action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$script`""
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).Date -RepetitionInterval (New-TimeSpan -Minutes 2) -RepetitionDuration (New-TimeSpan -Days 9999)
Register-ScheduledTask -TaskName "TG-MT5 Copier process watch" -Action $action -Trigger $trigger -User $env:USERNAME
```

### What to try on a demo account

- Send a normal signal and confirm one **Filled** message that lists each TP, lot, and ticket.
- Send a signal whose entry is away from the live price and confirm **Waiting**, then **Pending filled** or **Pending expired**.
- Close a copier position at TP or SL and confirm the P/L message. Move a stop (break-even or trailing) and confirm that message too.
- Turn the kill switch on and confirm the phone says so, then that a new signal is skipped with the reason.
- Stop MetaTrader and confirm the disconnect message, then start it again and confirm the reconnect message.
- `/status` and `/positions` should match the open copier trades. `/pause` should stop copying; `/resume` should start it. A command from any other chat is ignored.

An in-app update keeps your `.env`, Telegram session, and database. New alert switches are added to that database with safe defaults the first time version 0.5.0 starts (each kind on, heartbeat URL empty, master switch unchanged). After you press **Update**, open Risk Settings, save the bot token and chat id if they are not already there, paste the Healthchecks URL, save, and send a test alert.

## ⚠️ Disclaimer

Trading involves substantial risk of loss. This software is provided **“as is”**,
without warranty of any kind. You are solely responsible for your trades. Use at your own risk.

## 📄 License

Released under the MIT License. See [`LICENSE`](./LICENSE).
