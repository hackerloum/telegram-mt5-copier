# Telegram to MetaTrader 5 Desktop Copier

A clean Windows desktop MVP for copying Telegram trading signals to MetaTrader 5.

The app uses:

- Python
- PySide6 desktop UI
- Telethon for Telegram channel monitoring
- MetaTrader5 Python package for MT5 trading
- SQLite for signal logs, trade logs, settings, channels, and duplicate protection
- python-dotenv for `.env` configuration

## Current MVP behavior

- Starts as a Windows desktop app, not a web app.
- Shows a dashboard with MT5 status, Telegram status, account login, balance, equity, open trades, and today's executed trades.
- Lets you test MT5 connection.
- Lets you test Telegram connection.
- Lets you add, remove, enable, and disable monitored Telegram channels.
- Lets you set per-channel lot override, TP mode, lot mode, max trades per signal, and pending expiry.
- Lets you edit default lot, max lot, max open trades, daily loss limit, kill switch, and demo mode.
- Shows pending entry signals in a dedicated page and lets you cancel them.
- Shows trial statistics for today, 7 days, 30 days, and channel performance.
- Can sync MT5 deal history into local P/L stats.
- Can close positions, close all positions, and move SL to breakeven from the Open Positions page.
- Runs a watchdog that reconnects MT5/Telegram when enabled.
- Replay page can fetch recent Telegram messages and simulate parse/risk outcomes without placing trades.
- Edited Telegram messages are reprocessed for pending signals.
- Spread, session, news, slippage, and SL/TP distance filters are available in Risk Settings.
- Symbol mappings can be managed in the Symbols page, for broker suffixes like `XAUUSDm`.
- Telegram alert bot notifications can be enabled from Risk Settings. See [Phone alerts](#phone-alerts).
- CSV report export and VPS startup script creation are available in Tools.
- Breakeven and trailing-stop automation can manage open positions while the app is running.
- Listens for new Telegram messages after you start the copier.
- Parses supported BUY/SELL XAUUSD/GOLD signals.
- Normalizes `GOLD` and `XAU/USD` to `XAUUSD`.
- Rejects duplicate Telegram messages by channel and Telegram message ID.
- Requires SL and TP.
- Uses live MT5 ask for BUY entries and live MT5 bid for SELL entries.
- If the Telegram message includes an entry range, validates that live ask/bid is inside that range.
- Validates SL/TP against the live entry price.
- Sends market orders through `mt5.order_send`.
- Treats MT5 `retcode=10009` as trade success.
- Logs raw Telegram message, parsed signal, live price, validation result, retcode, ticket, and error reason.

## Project structure

```text
telegram_mt5_desktop/
  main.py
  requirements.txt
  .env.example
  README.md

  app/
    ui/
      main_window.py
      dashboard_page.py
      channels_page.py
      risk_settings_page.py
      logs_page.py
      positions_page.py

    services/
      telegram_service.py
      mt5_service.py
      signal_parser.py
      risk_manager.py
      trade_executor.py
      database.py
      settings_service.py

    models/
      signal.py
      trade_result.py
      channel.py

    utils/
      logger.py
      symbol_normalizer.py
```

Runtime data is stored in:

```text
telegram_mt5_desktop/data/copier.sqlite3
telegram_mt5_desktop/data/logs/app.log
```

## Supported signal formats

```text
BUY GOLD
SL 4520
TP 4545
```

```text
SELL GOLD
SL 4545
TP 4520
```

```text
BUY XAUUSD SL 4520 TP 4545
```

```text
SELL XAUUSD SL 4545 TP 4520
```

```text
XAUUSD BUY

ENTRY 4536-34
SL 4519
TP 4541
TP 4546
TP 4551
TP 4581
```

```text
XAUUSD SELL

ENTRY 4523-25
SL 4540
TP 4518
TP 4513
TP 4508
TP 4488
```

```text
Buy Gold @4516.5-4506.5

Sl :4502.5

Tp1:4520.5
Tp2:4525
```

```text
Sell Gold @4492.2-4502.2

Sl :4506.2

Tp1:4488.2
Tp2:4483
```

When a signal has multiple TP lines, the app sends one market position per TP level. Each position uses the same symbol, direction, lot, entry-zone check, and SL, but gets its own TP.

Example with default lot `0.01`:

```text
TP1 4530
TP2 4535
TP3 4540
TP4 4545
```

The app sends four positions of `0.01` lot each. Make sure **Max open trades** is high enough for all positions in the signal.

When a signal has an entry range, the app considers that range as a permission zone. It still sends a market order using live MT5 ask or bid, but it waits if the live price is outside the message entry range.

If price is outside the entry range, the signal becomes `pending_entry`. The app checks it every few seconds and executes when live price enters the range, unless the pending expiry time passes first.

Channel profile options:

- **Lot override**: channel-specific lot. Blank uses global default lot.
- **Max trades**: maximum TP orders to send for one signal. `0` means no channel cap.
- **Pending min**: pending entry expiry in minutes.
- **TP mode**: `all` sends one position per TP; `tp1` sends only TP1.
- **Lot mode**: `same_per_tp` sends the lot on every TP order; `split_total` splits the lot across TP orders.
- **Execution**: `multi_order` opens one position per TP; `partial_close` opens one combined position at final TP and closes pieces as TP levels are reached while the app is running.

## One-month demo trial workflow

1. Keep **Demo mode only** enabled.
2. Set **Max open trades** high enough for multi-TP signals.
3. Add broker symbol suffixes in **Symbols** if needed.
4. Use **Replay** to test recent messages from each channel before allowing live execution.
5. Use **Risk Settings** to enable spread/session/news filters.
6. Watch **Pending Signals** for entry-zone signals.
7. Review **Trial Summary** every day.
8. Use **Tools > Export CSV Reports** weekly.

## Filters and automation

- **Spread filter** rejects trades when ask/bid spread is too high.
- **Trading session filter** allows trading only inside your configured local time window.
- **News filter** blocks trades during configured news windows.
- **Slippage guard** rejects if price moves too far between validation and order send.
- **Signal sanity** checks SL/TP distances and ignores common update messages like closed/running/TP hit.
- **Breakeven automation** moves SL to entry after configured profit distance.
- **Trailing stop** trails SL after configured profit distance.
- **Telegram alerts** send app events to your own alert bot if bot token/chat ID are configured.
- **VPS startup script** creates a Windows Startup `.bat` that launches the app after login.

## Trading rules

For market orders, the app does not send the manual Telegram entry as the order price. It uses the Telegram entry range to decide whether the live MT5 price is acceptable.

BUY:

- Entry is live MT5 ask price.
- SL must be below ask.
- TP must be above ask.

SELL:

- Entry is live MT5 bid price.
- SL must be above bid.
- TP must be below bid.

## Install dependencies

Use Windows PowerShell from the folder that contains `telegram_mt5_desktop`.

```powershell
cd "C:\Users\Ghost\Documents\telgram copier\telegram_mt5_desktop"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

If PowerShell blocks activation, run this once:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

## Create Telegram API credentials

1. Go to [my.telegram.org](https://my.telegram.org).
2. Sign in with the Telegram account that can access the channels you want to monitor.
3. Open **API development tools**.
4. Create an app.
5. Copy the `api_id` and `api_hash`.

Create your local `.env`:

```powershell
Copy-Item .env.example .env
notepad .env
```

Fill in:

```text
TELEGRAM_API_ID=123456
TELEGRAM_API_HASH=your_api_hash_here
TELEGRAM_SESSION_NAME=telegram_mt5_copier
```

The MVP does not include a custom Telegram login screen. On the first Telegram connection, Telethon may ask for your phone number, login code, and two-factor password in the terminal where you launched the app. After that, it saves a local `.session` file and future launches should connect normally.

## Prepare MetaTrader 5 demo

1. Install MetaTrader 5 for Windows.
2. Open MT5 and log in to a demo account.
3. Make sure algo trading is enabled in MT5.
4. Make sure `XAUUSD` is visible in Market Watch.
5. Confirm your broker's symbol is exactly `XAUUSD`. If your broker uses a suffix like `XAUUSDm`, update `app/utils/symbol_normalizer.py`.

Optional: if Python cannot find the MT5 terminal automatically, set `MT5_PATH` in `.env`:

```text
MT5_PATH=C:\Program Files\MetaTrader 5\terminal64.exe
```

## Run the app

```powershell
cd "C:\Users\Ghost\Documents\telgram copier\telegram_mt5_desktop"
.\.venv\Scripts\Activate.ps1
python main.py
```

Recommended first-run sequence:

1. Open MT5 and log in to your demo account.
2. Start the desktop app.
3. Click **Test MT5**.
4. Click **Test Telegram**.
5. Add a channel in **Channels**.
6. Confirm **Demo mode only** is enabled in **Risk Settings**.
7. Click **Start Copier** on the dashboard.
8. Send a supported signal in the monitored Telegram channel.
9. Check **Signal Log** for parse, validation, MT5 retcode, ticket, or error reason.

## Test with MT5 demo account

Use very small risk first:

- Default lot: `0.01`
- Max lot: `0.01`
- Max open trades: `1`
- Daily loss limit: a small value you are comfortable with
- Demo mode only: enabled

Example BUY test when live XAUUSD ask is below 4545 and above 4520:

```text
BUY GOLD
SL 4520
TP 4545
```

Example SELL test when live XAUUSD bid is below 4545 and above 4520:

```text
SELL GOLD
SL 4545
TP 4520
```

If MT5 returns `retcode=10009`, the Signal Log shows the trade as successful.

## Phone alerts

Phone alerts are stored in the SQLite settings database (Risk Settings), not in `.env`.
An in-app update keeps that database. The first launch of a version that adds a
setting writes the missing keys with safe defaults: every alert kind on, heartbeat
URL empty, and the master Telegram switch left as you last saved it.

1. Create a bot with [@BotFather](https://t.me/BotFather) (`/newbot`) and copy the token. Do not commit it.
2. Send `/start` to that bot. Your private chat id is the numeric id from [@userinfobot](https://t.me/userinfobot).
3. In **Risk Settings**, turn on **Telegram alerts**, paste the token and chat id, leave the per-alert switches on, click **Save**, then **Send test alert**.
4. From that same chat only: `status` or `report` (also `/status` and `/report`) for a full snapshot, plus `/positions`, `/pause`, `/resume`, `/help`. Any other chat is ignored.

Alerts are queued on a background thread, retried with backoff, grouped when they burst, and identical problem alerts are sent at most once every 10 minutes. Send failures are logged.

### Healthchecks.io (VPS or process death)

The app pings `heartbeat_url` every 60 seconds from the watchdog only while MT5 is connected and the Telegram listener is running.

1. Create a free check at [healthchecks.io](https://healthchecks.io). Period **1 minute**, grace **5 minutes**.
2. Add the **Telegram** integration and point it at your bot.
3. Paste the ping URL into **Healthchecks ping URL** and save.

Pausing the copier or an MT5 logout stops the ping, so Healthchecks will message you. That is separate from the process script below.

`scripts/alert-if-copier-down.ps1` (next to this folder after an update) reads the token and chat id from the database and messages you if port 8765 is closed. It does not print the token. Register it every 2 minutes:

```powershell
$script = "C:\path\to\telegram-mt5-copier\scripts\alert-if-copier-down.ps1"
$action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$script`""
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).Date -RepetitionInterval (New-TimeSpan -Minutes 2) -RepetitionDuration (New-TimeSpan -Days 9999)
Register-ScheduledTask -TaskName "TG-MT5 Copier process watch" -Action $action -Trigger $trigger -User $env:USERNAME
```

On a demo account, confirm a filled signal, a waiting entry that later fills or expires, a TP or SL close with P/L, a break-even or trailing move, a rejected order (retcode plus meaning), a kill-switch message, and `/status` matching the copier's open positions.

## Safety settings

- **Default lot**: order volume used by the copier.
- **Max lot**: hard cap for default lot.
- **Max open trades**: rejects new trades once this many MT5 positions are open.
- **Daily loss limit**: uses local logged trade P/L in this MVP.
- **Kill switch**: rejects every new signal while enabled.
- **Demo mode only**: rejects trades if the connected MT5 account does not look like a demo account.

## Package later as a Windows exe

Install PyInstaller:

```powershell
pip install pyinstaller
```

Build:

```powershell
pyinstaller --noconfirm --windowed --name TelegramMT5Copier main.py
```

The executable will be created under:

```text
dist/TelegramMT5Copier/TelegramMT5Copier.exe
```

For a packaged build, keep a `.env` file next to the executable or adjust the app to load configuration from a user data folder. You may also need to copy the Telethon `.session` file next to the executable if you authenticated before packaging.

## Notes for production hardening

This is intentionally a working MVP. Before using real funds, add broker-specific symbol mapping, filling-mode detection, stronger Telegram auth UX, MT5 history-based daily loss calculation, and more complete signal grammar coverage.
