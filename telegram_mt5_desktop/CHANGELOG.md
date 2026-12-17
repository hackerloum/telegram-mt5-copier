# Copier updates

Newest version first. The in-app Update screen shows every section newer than the version you have installed.

## 0.5.9
- Smart Scalping now has its own Lots per position setting, defaulting to 0.01 for new setups. Lower limits and the total risk budget still apply.
- Smart Scalping can open fewer minimum-sized positions when a single share is too small but the remaining total stop budget covers the broker minimum. Lot caps and protective stops still apply.
- Rejected entries show estimated minimum stop risk and available budget. Replayed or older Telegram heads-ups no longer generate misleading active-trade alerts after zero fills.

## 0.5.8
- Fixed repeated Telegram “Copier started” and “Clean shutdown” alerts from duplicate backend launches. An immediate port conflict no longer starts the bot, resumes trading or sends lifecycle messages.
- The update helper now gives the desktop watchdog 15 seconds to restart the API before attempting a standalone launch.

## 0.5.7
- Smart Scalping is available from the sidebar. It starts off. Enable it only after testing on a hedging demo account.
- Enter up to two protected positions on a fresh directional heads-up by default. Add one at a time only on confirmed favorable setups within the shared risk budget, target count and position limits.
- Set a separate split from TP2 onward. TP1 moves all scalp stops to entry without selling or buying back any volume. Optional ATR trailing can tighten them further.
- Review recent decisions, run a read-only MT5 demo check and replay historical XAUUSD quotes offline. Telegram order alerts can report decisions.
- Ignore scalping heads-ups older than 30 seconds during Telegram catch-up.

## 0.5.6
- A directional scalping heads-up with a recognized symbol now opens one market position immediately, subject to the copier's risk checks. It uses one open-trade slot regardless of the later target count.
- The opening order includes a protective SL at 1.5 times the 14-period M15 ATR, falling back to 0.25% of price, with a $5 minimum distance for gold. This stop remains if levels never arrive.
- Matching channel levels update the existing position without re-entry or widening its SL. TP1 moves all scalp legs to breakeven without closing them. The farthest remaining target is the broker TP. Intermediate targets after TP1 can use partial-close mode.

## 0.5.5
- Scalping flow for channels/groups: heads-up (e.g. SCALPING SETUP) arms the next levels message; does not trade alone
- Scalp levels enter at market when price is inside the zone; wait only a few minutes if price has not reached the zone yet; skip (with alert) if price already ran past the zone toward TP1
- When TP1 is touched (by price or a channel “TOUCH TP1 / close & breakeven” follow-up), move SL to entry on all legs of that scalp — positions stay open for later targets
- Scalp orders keep the copier magic number and use comment `TG Copier scalp` so they stay filterable
- Auto-update: bust GitHub CDN cache on version checks; countdown still runs with the window in the tray; install/failure alerts; faster retry when MT5 is briefly busy; Tools → Check for update arms the countdown; failures show in the banner and phone alerts

## 0.5.4
- Reads Gold/ forex signals that use Short/Long, Zone entry ranges, Stop, and Target 1 / Target 2
- Example: `Gold Short Zone:3681.6-3691.7` with `Stop:` and `Target 1:` lines now place as XAUUSD SELL pending

## 0.5.3
- When an update is available, the Tools page lists what is in it before you install
- Automatic updates (on by default): checks in the background about every 30 minutes, shows a 5-minute countdown with Update now / Not now, then installs if nobody acts
- Not now postpones until the next background check (~30 minutes)
- Before swapping files: backs up the program, runs a pre-flight import, waits for any in-flight MT5 order to finish
- If the new version is not healthy on port 8765 within about 2 minutes, restores the backup and restarts the previous version
- After Update, the app restarts and the copier starts again on its own; open positions stay in MT5 and management resumes after restart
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
