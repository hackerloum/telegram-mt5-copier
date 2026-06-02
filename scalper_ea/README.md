# MomentumScalper — MT5 Expert Advisor

A momentum / range-breakout scalper that runs **natively inside MetaTrader 5**.
When price breaks a recent high/low **with momentum**, it enters in the direction
of the move, takes quick pips, and trails the stop to ride the move.

> ⚠️ **Test in the Strategy Tester on a DEMO account first.** No EA is a
> guaranteed money-maker. This is a tool to test an idea, not a promise.

## How it works

- **Breakout level:** highest high / lowest low of the last `InpLookbackBars` bars
- **Momentum filter:** price must have moved at least `InpMinMomentumPips` over the
  last `InpMomentumBars` bars — so it only fires on a *real* move, not drift
- **Entry:** Ask breaks above the range with up-momentum → BUY (mirror for SELL)
- **Exit:** fixed SL/TP in pips, plus a trailing stop that locks profit as price runs
- **Guards:** max spread, max positions, one entry per bar, optional trading hours,
  optional daily loss limit

## Install (one time)

1. In MetaTrader 5: **File → Open Data Folder**
2. Go into `MQL5\Experts\`
3. Copy `MomentumScalper.mq5` into that folder
4. In MT5: open **MetaEditor** (F4) → find `MomentumScalper.mq5` → click **Compile** (F7)
   - It should compile with 0 errors → creates `MomentumScalper.ex5`

## Backtest it FIRST (this is the important part)

1. In MT5: **View → Strategy Tester** (Ctrl+R)
2. Expert: `MomentumScalper`
3. Symbol: `XAUUSD` (or your broker's gold symbol)
4. Period: `M1` or `M5`
5. Modelling: **Every tick based on real ticks** (most accurate)
6. Date range: last few months
7. Click **Start**

Read the report: **Profit factor > 1.2**, a smooth equity curve, and a drawdown
you can stomach. Tune the inputs and re-test. If it can't beat breakeven on real
ticks, **do not run it live.**

## Run live (demo first!)

1. Open a chart for your symbol + timeframe (e.g. XAUUSD M5)
2. Drag `MomentumScalper` from the Navigator onto the chart
3. In the dialog → **Common** tab → tick **Allow Algo Trading**
4. Make sure the **Algo Trading** button in the MT5 toolbar is green
5. A smiley face in the top-right of the chart = EA is running

## Key inputs (all distances are in **pips**)

| Input | Meaning |
|---|---|
| `InpLookbackBars` | How many bars define the breakout range |
| `InpMinMomentumPips` | Minimum move required to confirm a real breakout |
| `InpLot` | Fixed lot per trade |
| `InpStopLossPips` / `InpTakeProfitPips` | Stop / target |
| `InpTrailStartPips` / `InpTrailDistPips` | When/how tight to trail |
| `InpMaxSpreadPips` | Skip entries when spread is too wide |
| `InpDailyLossLimit` | Halt for the day after this loss (0 = off) |

> **Pip note:** the EA auto-detects pip size (10 points on 3/5-digit symbols,
> else 1 point). Check it matches your broker's gold quoting; adjust pip-based
> inputs if your gold uses unusual digits.

## Why an EA (vs the Python bot)

An EA runs on **every tick inside MT5** — faster and more reliable for true pip
scalping than an external Python loop, and it keeps running without a separate
process. The trade-off: you tune and test it inside MetaTrader.
