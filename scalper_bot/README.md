# XAUUSD Scalping Bot

A standalone, **technical** scalping bot for Gold (XAUUSD) on MetaTrader 5.
No Telegram, no AI calls — a fast, deterministic EMA-crossover strategy with a
trend filter, RSI guard, and ATR-based stops. Runs 24/7 alongside MT5.

> ⚠️ **Trading is risky. This bot is demo-first.** It refuses to trade a live
> account unless you explicitly set `DEMO_ONLY=false`. Prove it on demo first.

## Strategy

- **Trend filter:** price must be above (longs) / below (shorts) the trend EMA (default 50)
- **Entry trigger:** fast EMA (9) crosses the slow EMA (21) in the trend direction
- **Momentum guard:** RSI must not be overbought (longs) / oversold (shorts)
- **Stops:** SL and TP are sized from **ATR**, so they adapt to current volatility
- **One signal per crossover** — no re-entry spam

## Risk controls

Fixed lot, max open trades, max spread, daily loss limit, daily profit target,
max trades/day, optional session-hours filter, optional ATR break-even, and a
kill switch — all in `.env`.

## Setup

```powershell
# 1. Install deps (use a venv)
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt

# 2. Configure
copy .env.example .env
notepad .env        # set SYMBOL to your broker's gold symbol, tune params

# 3. Make sure MetaTrader 5 is open and logged in, then run
.venv\Scripts\python.exe bot.py
```

Stop with **Ctrl+C**. Logs are written to `logs/scalper.log`.

## Key settings (`.env`)

| Setting | Meaning |
|---|---|
| `SYMBOL` | Your broker's gold symbol (`XAUUSD`, `XAUUSD.m`, `GOLD`, …) |
| `DEMO_ONLY` | `true` = refuse live accounts (keep until proven) |
| `LOT` | Fixed lot per trade |
| `SL_ATR_MULT` / `TP_ATR_MULT` | Stop / target as a multiple of ATR |
| `MAX_SPREAD` | Skip entries when spread is wider than this |
| `DAILY_LOSS_LIMIT` | Halt for the day after this loss |
| `KILL_SWITCH` | `true` = monitor only, place no trades |

## Notes

- Find your exact gold symbol in MT5 (Market Watch). Set it as `SYMBOL`.
- The bot only acts on **closed** candles, and manages break-even every loop.
- It tags its trades with magic number `778899` so it only manages its own positions.
- Tune `EMA_*`, `RSI_*`, and `*_ATR_MULT` on demo before going live.
