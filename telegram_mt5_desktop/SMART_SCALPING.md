# Smart Scalping 0.5.9

Smart Scalping is off by default. With it off, new scalping heads-ups still use the standard one-position copier. **Stop Copier** stops automatic entries. Turning off adaptive entries leaves protection running for existing Smart Scalping tickets.

## Before using a demo account

1. Use an MT5 **hedging demo account**. In Risk Settings, keep demo mode enabled. Stop the copier before changing settings and check that no old scalp is waiting for levels.
2. Open Smart Scalping and select **Check demo**. This reads the connected account, its gold quote, trading permissions, broker volume step and current position capacity. It sends no orders. Resolve warnings in the terminal or Risk Settings.
3. Use a dedicated test channel. Check the XAUUSD symbol mapping. Reversed channels and disabled stop losses block smart orders. Telegram reports use the existing order alert settings.
4. Use the offline replay first. Then save Smart Scalping settings and start the copier on the demo account. Inspect actual orders in MT5, including the SL on each initial fill. Stop the copier and review the decision log if tickets do not match.
5. Verify that replayed Telegram messages, cancellation, a disabled channel, a full account, a price outside the zone and an expired setup cannot increase exposure. Check BE on every surviving ticket. Check both BUY and SELL. Demo execution and real historical results still need verification on the intended terminal.

## Entry and exit rules

- A fresh, recognized directional scalp heads-up with a symbol requests two market positions by default. Telegram heads-ups older than 30 seconds are ignored. Only one Smart Scalping setup is managed per channel. Standard signals without a matching heads-up continue through the regular copier.
- Each order carries a broker SL. Default distance is 1.5 × M15 ATR(14), falling back to 0.25% of price, with a minimum of five price units on gold and broker stop constraints. There is no provisional TP. Missing levels leave the protective SL in place.
- Matching levels can tighten the SL. The first valid set supplies targets. Repeated levels do not start another batch. A bare ENTRY/SL continuation inherits the active channel setup. A target already passed does not trigger a retroactive fill.
- The maximum total count is four by default. The initial count is set separately. After levels, the ceiling for adding is the smaller of the configured maximum and the number of distinct targets. Fewer targets never force a position to close. Global and channel restrictions can reduce actual fills. A global cap of three allows at most three total open positions across the account.
- Smart Scalping defaults to 0.01 lot per position, even when the regular copier uses a larger lot. Lower channel and global limits still apply. New setups normally split the scalp budget into equal shares. If one share cannot fund the smallest legal lot, the engine can use unused shares for exactly the broker minimum, opening fewer positions. It checks remaining risk after each fill. Existing setups keep their original sizing rules. At the defaults that is 1% of balance divided by four. A smaller positive global risk percentage takes precedence. Lot sizing also respects channel or default lot, max lot and the broker volume step. A minimum lot above budget blocks entry. Stop risk is estimated. Slippage, gaps and fees can increase realized losses.
- The engine checks for an addition on levels and roughly every five seconds. Every existing leg must be profitable at the exit quote. The new entry must be inside the zone and sufficiently far from the stop and TP1. The spread limit defaults to 10% of initial stop distance. With confirmation on, closed M1 and M5 candles must agree with EMA(5) versus EMA(13), the latest move and 14-bar RSI (BUY 50–85, SELL 15–50). Missing history blocks additions.
- Default entry window is five minutes from the heads-up. Cancellation, a missing leg, TP1, the kill switch or an uncertain order stops additions. Three consecutive losing copier exit deals today block further entries by default. Verify uncertain fills directly in MT5. Never resend a message to resolve an ambiguous fill.
- TP1 is a breakeven trigger. The engine requests each open ticket's own entry price as its SL without loosening a better SL. Broker rejections are retried on subsequent checks. Price monitoring is sampled and can miss a brief touch. Optional ATR trailing starts after breakeven. The terminal and copier must stay online for automated modifications.
- The separate Smart split replaces the channel Max TP and TP split for this workflow. The default `1,2,1` assigns one leg to TP2, two to TP3 and one to TP4 if all four fill. `2,2` assigns two to TP2 and two to TP3. Targets after TP1 are sorted in favorable price order. Extra legs use the last available exit. With only TP1, no profit exit is installed. Management messages stop additions and can request protection, without forcing liquidation.

## Offline replay and validation

Paste chronological XAUUSD CSV rows without a header. Each row contains integer seconds, bid, ask and an optional Telegram message. Quote messages containing commas. Include at least 15 complete M5 bars for momentum. The simulator processes one observation per row and does not interpolate between quotes. It uses a separate in-memory ledger, a $10,000 demo balance, 100 oz per lot, a 0.01 lot step, the global default lot and the global position cap. Other live account settings, latency, swaps, commission and slippage are not simulated. The final equity includes floating P/L.

### Synthetic verification runs

| Scenario | Observed result |
| --- | --- |
| 207 quotes with warm-up, four targets, cap four | Two initial fills and two additions. All four moved to BE at TP1. Later exits followed 1, 2, 1. |
| Same quotes, cap three | Three fills total. No fourth order. |
| Adverse gap through the protective stop before levels | Both initial positions exited at the next quote. No replacement orders. |
| Short sample without momentum history | Two initial positions only. |
| Browser test on an isolated Linux backend | Settings survived reload, replay ran and the demo check correctly reported a disconnected terminal. |

These scenarios exercise the rules on constructed quotes. They do not establish profitability. No live Telegram channel, Windows MT5 account or broker history was available for this validation.
