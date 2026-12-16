# Copier updates

Newest version first. The in-app Update screen shows every section newer than the version you have installed.

## 0.5.3
- When an update is available, the Tools page lists what is in it before you install
- After Update, the app restarts and the copier starts again on its own
- Update check still keeps your login, settings, and trade history

## 0.5.2
- Fix: the app starts on Windows even when timezone data is missing
- Rome time in phone reports falls back to UTC if needed
- Adds the tzdata package so Rome time works after a full update

## 0.5.1
- Phone bot: send `status` or `report` (or `/status` / `/report`) for a full snapshot
- Report includes account, today P/L, open copier trades, pending entries, and recent signals
- `/help` mentions the new words

## 0.5.0
- Phone alerts for fills, pending orders, TP/SL, rejects, risk skips, and connection problems
- Bot commands: `/status`, `/positions`, `/pause`, `/resume`, `/help`
- Healthchecks heartbeat URL and optional process-watch script
- Send test alert button in Risk Settings

## 0.4.0
- Safer order sizing and stop placement for broker rules
- Only manage this app's magic trades
