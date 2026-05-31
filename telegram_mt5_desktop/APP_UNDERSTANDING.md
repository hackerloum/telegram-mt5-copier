# Telegram MT5 Copier - App Understanding

This document explains how I understand the app because I built the current MVP structure and feature set.

## Purpose

This is a Windows desktop application that copies trading signals from Telegram channels into MetaTrader 5.

It is built for a demo-first testing workflow:

1. Listen to Telegram channels.
2. Parse gold/XAUUSD trading signals.
3. Validate entry range, SL, TP, risk, spread, session, news filters, and account safety.
4. Wait for entry if price is not inside the signal entry zone.
5. Execute trades in MT5 when validation passes.
6. Log every decision clearly.
7. Track results during a one-month demo test.

It is not a web app, not SaaS, and has no login/payment system.

## Full Tech Stack

### Language

Python is the main language for everything:

- desktop UI
- Telegram connection
- MT5 execution
- signal parsing
- risk validation
- SQLite storage
- reporting
- VPS helper tools

### Desktop UI

The app uses **PySide6** for the Windows desktop interface.

PySide6 is used for:

- main window
- enterprise-style sidebar navigation
- dashboard
- channel profile table
- risk settings forms
- signal log table
- pending signals table
- open positions table
- trial summary page
- replay page
- symbol mapping page
- news window page
- tools page
- timers for dashboard refresh, pending-entry checks, watchdog, and open-position automation

The app uses a custom Qt stylesheet in:

```text
app/ui/style.py
```

That stylesheet controls:

- dark enterprise theme
- sidebar navigation
- cards/panels
- tables
- buttons
- status badges
- form inputs
- scrollbars
- status bar

### Telegram

The app uses **Telethon**.

Telethon is used for:

- connecting to Telegram with API ID/API hash
- creating and reusing a local session file
- resolving channel usernames
- listening for new messages
- listening for edited messages
- polling recent channel messages as a backup
- fetching recent messages for Replay mode

Telegram credentials are stored in:

```text
.env
```

The local Telethon session is stored as:

```text
telegram_mt5_copier.session
```

### MetaTrader 5

The app uses the official **MetaTrader5 Python package**.

It is used for:

- connecting to MT5
- reading account info
- reading live symbol ticks
- reading symbol info
- reading open positions
- sending market orders
- closing positions
- closing all positions
- partial close by volume
- moving SL to breakeven
- modifying SL/TP
- reading MT5 history deals for P/L sync

The app assumes MT5 is installed and open on Windows.

### Database

The app uses **SQLite**.

SQLite stores:

- settings
- monitored channels
- channel profiles
- raw Telegram signals
- parsed signals
- validation status
- MT5 retcodes
- order tickets
- trade logs
- error logs
- symbol mappings
- news blackout windows

Database file:

```text
data/copier.sqlite3
```

### Environment Settings

The app uses **python-dotenv**.

`.env` stores:

- Telegram API credentials
- MT5 terminal path if needed
- default lot settings
- global risk defaults
- filters
- alert bot settings
- watchdog/trial mode switches

Template file:

```text
.env.example
```

### Logging

The app uses Python logging plus SQLite logs.

File log:

```text
data/logs/app.log
```

SQLite logs:

- `signals`
- `trades`
- `errors`

### Reports

Reports are exported with Python's built-in CSV module.

Output files:

```text
data/reports/signals_report.csv
data/reports/trades_report.csv
```

### VPS Helper

The app includes a small Windows VPS helper.

It creates a `.bat` startup script inside the Windows Startup folder so the app can launch after Windows login.

### Network Calls

The app uses Python standard library `urllib` for Telegram alert bot messages.

This is separate from Telethon:

- Telethon listens to trading channels.
- Telegram Bot API sends alerts to your own chat if enabled.

## Implemented Feature Inventory

### Telegram Monitoring Features

- Connect to Telegram using API ID/API hash.
- Save Telegram session locally.
- Test Telegram connection from UI.
- Add/remove monitored channels.
- Enable/disable each channel.
- Resolve channel usernames to Telegram peer IDs.
- Listen for new Telegram messages.
- Listen for edited Telegram messages.
- Poll recent channel messages every few seconds as a backup.
- Fetch recent messages for Replay mode.
- Duplicate Telegram message protection.
- Duplicate recent raw signal text protection.

### Signal Parsing Features

- Parse BUY/SELL direction.
- Parse symbol-first signals like `XAUUSD BUY`.
- Parse direction-first signals like `BUY GOLD`.
- Parse `ENTRY 4520-21`.
- Parse compact gold ranges like `4515-13`.
- Parse `@4516.5-4506.5`.
- Parse `SL`.
- Parse `TP`, `TP1`, `TP2`, `TP3`, `TP4`.
- Preserve all TP levels.
- Use TP1/TP list depending on channel settings.
- Reject messages without BUY/SELL.
- Reject update-style messages such as closed/running/TP hit.

### Symbol Features

- Normalize `GOLD` to `XAUUSD`.
- Normalize `XAU/USD` to `XAUUSD`.
- UI-managed symbol mapping.
- Broker suffix support, for example:

```text
XAUUSD -> XAUUSDm
```

### Entry Features

- BUY entry uses live MT5 ask.
- SELL entry uses live MT5 bid.
- Telegram entry range is treated as a permission zone.
- If price is inside entry range, trade can execute.
- If price is outside entry range, signal becomes pending.
- Pending signals are rechecked automatically.
- Pending signals can be cancelled manually.
- Pending signals are restored from SQLite when copier starts.
- Pending signals expire after configured minutes.

### Risk Features

- Demo mode only.
- Default lot.
- Max lot.
- Max open trades.
- Daily loss limit.
- Emergency kill switch.
- Require SL.
- Require TP.
- One signal per symbol option.
- Max spread filter.
- Trading session filter.
- News blackout filter.
- Slippage guard before order send.
- Minimum SL distance.
- Minimum TP distance.
- Channel-specific max trades per signal.

### Execution Features

- MT5 market order execution.
- Treat `retcode=10009` as success.
- Multi-TP execution as separate positions.
- Same SL for all TP positions.
- Same lot per TP mode.
- Split total lot across TP mode.
- TP1-only mode.
- Partial-close mode.
- Channel-specific execution mode.
- Per-channel lot override.
- Full retcode/ticket logging.
- Partial success logging if only some TP orders succeed.

### Position Management Features

- Show open MT5 positions.
- Close selected position.
- Close all positions.
- Move selected position SL to breakeven.
- Automatic breakeven.
- Automatic trailing stop.
- Partial close by volume in partial-close mode.
- Sync MT5 history deals into local P/L stats.

### Signal Log Features

- Raw Telegram message.
- Parsed signal.
- Live price used.
- Validation result.
- MT5 retcodes.
- Order tickets.
- Error reason.
- Decision label:
  - Executed
  - Waiting for entry
  - Not executed
  - Partial
  - Checking
- Color-coded log rows.
- Summary counts.
- Full row tooltip with raw/parsed/details.

### Trial Analytics Features

- Today stats.
- 7-day stats.
- 30-day stats.
- P/L.
- Trade count.
- Win rate.
- Executed signal count.
- Waiting signal count.
- Failed signal count.
- Channel performance ranking.
- CSV export.

### Replay / Backtest-Style Features

Replay mode fetches recent Telegram messages and simulates:

- parsed or rejected
- would execute
- would wait
- would reject
- live MT5 price/reason if MT5 is connected

Replay mode does not place trades.

### News Filter Features

- Manual news blackout windows.
- News title.
- Start time.
- End time.
- Pause minutes before.
- Pause minutes after.
- Enable/disable news filter globally.

### Alert Features

- Optional Telegram alert bot.
- Sends app status events to your own chat.
- Uses bot token and chat ID from settings.

### VPS Features

- Watchdog reconnects MT5 if disconnected.
- Watchdog restarts Telegram listener if it stops.
- Creates Windows Startup `.bat`.
- Designed to run on a Windows VPS with MT5 open.

### UI/UX Features

- Enterprise-style dark UI.
- Left sidebar navigation.
- Header with product description.
- Dashboard command bar.
- Metric/status panels.
- Color-coded status badges.
- Styled tables.
- Styled inputs.
- Styled primary/danger buttons.
- Sortable tables on several pages.
- Dedicated pages for operational tasks.

## Main Trading Flow

```text
Telegram channel message
-> Telethon listener / polling backup
-> Signal parser
-> Symbol mapping / normalization
-> Risk manager
-> Pending-entry manager if price is outside entry range
-> MT5 executor
-> SQLite logs
-> Desktop UI update
```

## Supported Signal Styles

The app supports the current channel formats we discussed:

```text
XAUUSD BUY

ENTRY 4520-21
SL 4498

TP1 4530
TP2 4535
TP3 4540
TP4 4545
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

Also supported:

```text
BUY GOLD SL 4520 TP 4545
SELL GOLD SL 4545 TP 4520
```

## Entry Range Logic

The app considers the Telegram entry range.

Examples:

- `ENTRY 4520-21` becomes `4520-4521`
- `ENTRY 4515-13` becomes `4513-4515`
- `@4516.5-4506.5` becomes `4506.5-4516.5`

For market execution:

- BUY uses live MT5 ask.
- SELL uses live MT5 bid.
- If live price is outside the message entry range, the signal becomes `pending_entry`.
- Pending signals are checked every few seconds.
- When price enters the range, the app executes automatically.
- Pending signals can expire or be cancelled manually.

## Multi-TP Execution

Default behavior is one MT5 position per TP.

Example signal:

```text
TP1 4530
TP2 4535
TP3 4540
TP4 4545
```

Default execution:

```text
Order 1 -> TP 4530
Order 2 -> TP 4535
Order 3 -> TP 4540
Order 4 -> TP 4545
```

All orders use the same SL.

Lot behavior depends on channel profile:

- `same_per_tp`: each TP order uses the configured lot.
- `split_total`: total lot is split across TP orders.

There is also optional `partial_close` mode:

- opens one combined position at the final TP
- closes pieces as TP levels are reached while the app is running

For the demo test, I recommend using the default `multi_order` mode first because it is easier to audit in MT5.

## Safety Rules

Core safety features:

- Demo mode is enabled by default.
- Default lot starts at `0.01`.
- Max lot limit.
- Max open trades limit.
- Daily loss limit.
- Emergency kill switch.
- SL and TP are required.
- Duplicate Telegram message protection.
- Duplicate recent signal text protection.
- Signal confidence filters for messages like closed/running/TP hit.
- Spread filter.
- Trading session filter.
- News blackout filter.
- Slippage guard before order send.
- Min SL/TP distance checks.

Important: for multi-TP signals, Max open trades must allow all positions.

Example:

```text
Current open trades: 5
New signal TPs: 4
Required Max open trades: at least 9
```

## Main UI Pages

### Dashboard

Shows:

- MT5 connection status
- Telegram connection status
- Copier running/stopped status
- MT5 account login
- balance
- equity
- open trades
- executed trades today
- today / 7-day / 30-day P/L
- 30-day win rate

Also has:

- Test MT5
- Test Telegram
- Start Copier
- Stop Copier
- Refresh

### Channels

Manages monitored channels.

Each channel has a profile:

- enabled / disabled
- lot override
- max trades per signal
- pending expiry minutes
- TP mode: `all` or `tp1`
- lot mode: `same_per_tp` or `split_total`
- execution mode: `multi_order` or `partial_close`

### Risk Settings

Global safety and automation settings:

- default lot
- max lot
- max open trades
- daily loss limit
- default pending expiry
- kill switch
- demo mode only
- one signal per symbol
- notifications
- watchdog
- trial mode
- max spread
- trading session times
- news filter settings
- slippage guard
- min SL/TP distance
- breakeven automation
- trailing stop automation
- partial-close global mode
- Telegram alert bot settings

### Signal Log

Shows exactly what happened to each Telegram message:

- Executed
- Waiting for entry
- Not executed
- Partial
- Checking

It also shows:

- channel
- raw Telegram text
- parsed signal
- live price used
- validation details
- MT5 retcodes
- order tickets

### Pending Signals

Shows signals waiting for entry range.

You can cancel selected pending signals.

### Open Positions

Shows current MT5 positions:

- symbol
- direction
- lot
- entry
- SL
- TP
- profit
- ticket

Actions:

- close selected
- close all
- move SL to breakeven

### Trial Summary

Shows demo-test statistics:

- today stats
- last 7 days
- last 30 days
- channel performance
- P/L
- win rate
- executed/waiting/failed signal counts

It can sync MT5 history into local trade P/L stats.

### Replay

Fetches recent messages from a Telegram channel and simulates:

- whether the parser understands the signal
- whether risk validation would pass
- whether it would wait/reject

Replay does not place trades.

### Symbols

Maps Telegram symbols to broker-specific MT5 symbols.

Example:

```text
XAUUSD -> XAUUSDm
GOLD -> XAUUSDm
```

### News

Manual news blackout windows.

If news filter is enabled, the app blocks signals during configured windows.

### Tools

Tools currently include:

- CSV export reports
- VPS startup script creation

## Important Services

### `telegram_service.py`

Handles:

- Telethon connection
- live new-message listener
- edited-message listener
- polling backup
- recent message fetch for replay
- channel resolution

The polling backup was added because some channel events were not reliably received through live event filters alone.

### `signal_parser.py`

Parses:

- direction
- symbol
- entry range
- SL
- all TP levels

It normalizes common gold symbols.

### `risk_manager.py`

Validates:

- kill switch
- demo mode
- max lot
- max open trades
- daily loss
- spread
- session
- news windows
- entry range
- SL/TP direction
- SL/TP distance
- one-signal-per-symbol

### `trade_executor.py`

Coordinates:

- duplicate checks
- signal confidence checks
- pending entries
- multi-TP execution
- partial-close plans
- slippage guard
- trade logging

### `mt5_service.py`

Wraps MetaTrader5 package calls:

- initialize
- account info
- symbol tick
- open positions
- order send
- close position
- close all
- move SL to breakeven
- modify SL/TP
- history deals

### `database.py`

SQLite storage for:

- settings
- channels
- signals
- trades
- errors
- symbol mappings
- news windows

## Runtime Files

```text
telegram_mt5_desktop/data/copier.sqlite3
telegram_mt5_desktop/data/logs/app.log
telegram_mt5_desktop/data/reports/signals_report.csv
telegram_mt5_desktop/data/reports/trades_report.csv
```

Private local files:

```text
.env
telegram_mt5_copier.session
```

These should not be committed or shared.

## How To Run

```powershell
cd "C:\Users\Ghost\Documents\telgram copier\telegram_mt5_desktop"
.\.venv\Scripts\Activate.ps1
python main.py
```

Before starting copier:

1. Open MT5.
2. Log in to demo account.
3. Confirm XAUUSD or mapped broker symbol is visible.
4. Click **Test MT5**.
5. Click **Test Telegram**.
6. Confirm channels are enabled.
7. Confirm Max open trades is high enough.
8. Click **Start Copier**.

## Recommended Demo Settings

For the first month:

```text
Default lot: 0.01
Max lot: 0.01 or 0.05
Max open trades: high enough for multi-TP signals
Demo mode only: enabled
Kill switch: disabled only when testing
Partial-close mode: disabled first
TP mode: all
Lot mode: same_per_tp
```

Suggested filters:

```text
Max spread: set after observing your broker spread
Session filter: optional
News filter: recommended for high-impact USD news
Slippage guard: enabled
One signal per symbol: optional
```

## What I Would Improve Next

The app is now a strong MVP, but for serious live use I would still improve:

- broker-specific filling mode detection
- persistent partial-close plans after restart
- better MT5 order/deal reconciliation
- automatic economic calendar integration
- richer chart/reporting views
- stronger Windows service mode for VPS
- encrypted storage for Telegram bot tokens/API credentials
- installer/package with PyInstaller

## My Mental Model

This app is a trading operations console.

The most important idea is not just “copy signals fast.” The app should make every decision visible:

- Did the app receive the message?
- Did it parse it correctly?
- Was price inside entry?
- Did risk allow it?
- Did MT5 accept it?
- Which TP orders succeeded?
- Why was anything rejected?

That is why the logs, pending page, trial summary, and reports matter as much as the actual order execution.
