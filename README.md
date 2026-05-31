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

## ⚠️ Disclaimer

Trading involves substantial risk of loss. This software is provided **“as is”**,
without warranty of any kind. You are solely responsible for your trades. Use at your own risk.

## 📄 License

Released under the MIT License. See [`LICENSE`](./LICENSE).
