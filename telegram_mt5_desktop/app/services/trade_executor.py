from dataclasses import dataclass, field
from datetime import datetime, timedelta
import threading

from app.models.trade_result import TradeResult


@dataclass
class PendingSignal:
    signal_id: int
    signal: object
    created_at: datetime = field(default_factory=datetime.now)
    expires_at: datetime | None = None


class TradeExecutor:
    PENDING_ENTRY_TTL = timedelta(hours=4)
    IGNORE_TEXT_MARKERS = (
        "running",
        "closed",
        "cancel",
        "hit sl",
        "hit tp",
        "take profit hit",
    )
    # Phrases that mean "cancel the pending order". Only acted on when the
    # channel actually has a pending (unfilled) entry — so brags/chatter that
    # happen to contain these words don't drop anything.
    CANCEL_MARKERS = (
        "cancel",
        "void",
        "no trade",
        "no setup",
        "delete the",
        "scrap",
        "ignore the trade",
        "trade is off",
        "trade off",
    )

    def __init__(self, parser, risk_manager, mt5_service, database):
        self.parser = parser
        self.risk = risk_manager
        self.mt5 = mt5_service
        self.database = database
        self._pending_entry_signals: dict[tuple[str | None, int | None], PendingSignal] = {}
        self._partial_close_plans: dict[int, dict] = {}
        self._lock = threading.Lock()

    def handle_message(self, raw_text: str, channel: str | None, message_id: int | None):
        # Cancel instruction: if this channel has a pending (unfilled) entry and
        # the message looks like a cancel, drop it. Only acts when something is
        # actually pending, so chatter containing "cancel" never affects trades.
        if self._is_cancel_message(raw_text):
            cancelled = self._cancel_pending_for_channel(channel)
            if cancelled > 0:
                self.database.log_signal(
                    channel, message_id, raw_text, None, None,
                    "Cancel instruction", None, None,
                    f"Cancelled {cancelled} pending order(s) on channel instruction",
                    "cancelled",
                )
                return TradeResult(
                    False, f"Cancelled {cancelled} pending order(s) for {channel}"
                )
            # Nothing pending — fall through to normal handling (likely chatter)

        ai_enabled = self.risk.settings.get_bool("ai_enabled", False)
        # When AI is enabled, let the AI judge validity instead of the dumb
        # BUY/SELL keyword pre-filter (so messy signals like "Gold long 2340"
        # still reach the AI).
        confidence_reason = self._confidence_reject_reason(raw_text, ai_enabled)
        if confidence_reason:
            signal_id = self.database.log_signal(
                channel,
                message_id,
                raw_text,
                None,
                None,
                "Signal confidence rejected",
                None,
                None,
                confidence_reason,
                "failed",
            )
            return TradeResult(False, confidence_reason, raw_result=f"signal_id={signal_id}")

        if self.database.is_duplicate_signal(channel, message_id):
            revived = self._revive_pending_entry(raw_text, channel, message_id)
            if revived:
                return revived
            return TradeResult(False, "Duplicate Telegram message ignored")

        if self.database.is_duplicate_text_recent(raw_text):
            signal_id = self.database.log_signal(
                channel,
                message_id,
                raw_text,
                None,
                None,
                "Duplicate signal text rejected",
                None,
                None,
                "Duplicate signal text seen recently",
                "failed",
            )
            return TradeResult(False, "Duplicate signal text seen recently", raw_result=f"signal_id={signal_id}")

        # ── AI analysis (when enabled) ────────────────────────────────
        ai_score: int | None = None
        ai_reason: str | None = None
        ai_result: dict | None = None

        if self.risk.settings.get_bool("ai_enabled", False):
            api_key = self.risk.settings.get("claude_api_key", "")
            min_score = self.risk.settings.get_int("ai_min_score", 6)
            # Per-channel override: a trusted VIP can run a lower bar than
            # spammy public channels (channels.ai_min_score, NULL = use global).
            gate_profile = self.database.get_channel_profile(channel)
            if gate_profile is not None:
                try:
                    override = gate_profile["ai_min_score"]
                except (IndexError, KeyError):
                    override = None
                if override is not None and int(override) > 0:
                    min_score = int(override)
            if api_key:
                try:
                    from app.services.ai_service import AIService
                    ai_svc = AIService(api_key)
                    ai_result = ai_svc.analyze_signal(raw_text)
                    ai_score = int(ai_result.get("score", 0))
                    ai_reason = ai_result.get("score_reason", "")

                    if not ai_result.get("is_valid", True):
                        signal_id = self.database.log_signal(
                            channel, message_id, raw_text, None, None,
                            "AI: not a trading signal", None, None,
                            f"AI classified as non-signal (score {ai_score}/10): {ai_reason}",
                            "failed", ai_score=ai_score, ai_reason=ai_reason,
                        )
                        return TradeResult(False, f"AI: not a trading signal (score {ai_score}/10)")

                    if ai_score < min_score:
                        signal_id = self.database.log_signal(
                            channel, message_id, raw_text, None, None,
                            f"AI score {ai_score}/10 below threshold {min_score}",
                            None, None,
                            f"{ai_reason}",
                            "failed", ai_score=ai_score, ai_reason=ai_reason,
                        )
                        return TradeResult(
                            False,
                            f"AI score {ai_score}/10 below threshold {min_score}: {ai_reason}",
                        )
                except Exception as exc:
                    # API error — fall back to regex parser silently
                    import logging
                    logging.getLogger(__name__).warning(
                        "AI analysis failed, falling back to regex: %s", exc
                    )
                    ai_result = None
                    ai_score = None
                    ai_reason = None

        # ── Parse signal (AI result or regex fallback) ────────────────
        try:
            if ai_result and ai_result.get("is_valid") and ai_result.get("direction") and ai_result.get("symbol"):
                signal = self._signal_from_ai(raw_text, channel, message_id, ai_result)
            else:
                signal = self.parser.parse(raw_text, channel, message_id)
        except ValueError as exc:
            signal_id = self.database.log_signal(
                channel, message_id, raw_text, None, None,
                "Parse failed", None, None, str(exc), "failed",
                ai_score=ai_score, ai_reason=ai_reason,
            )
            return TradeResult(False, str(exc), raw_result=f"signal_id={signal_id}")

        self._apply_symbol_mapping(signal)
        repair_note = self._repair_sl_typo(signal)

        signal_id = self.database.log_signal(
            channel,
            message_id,
            raw_text,
            signal.summary() + (f" [{repair_note}]" if repair_note else ""),
            None,
            repair_note or "Pending validation",
            None,
            None,
            None,
            "pending",
            ai_score=ai_score,
            ai_reason=ai_reason,
        )

        return self._validate_and_execute(signal_id, signal)

    def _revive_pending_entry(
        self, raw_text: str, channel: str | None, message_id: int | None
    ) -> TradeResult | None:
        existing = self.database.get_signal_by_message(channel, message_id)
        if not existing:
            return None
        reason = f"{existing['validation_result'] or ''} {existing['error_reason'] or ''}"
        if existing["status"] not in {"failed", "pending_entry"}:
            return None
        if "outside message entry range" not in reason:
            return None

        try:
            signal = self.parser.parse(raw_text, channel, message_id)
        except ValueError:
            return None
        self._apply_symbol_mapping(signal)
        self.database.update_signal_raw_parse(int(existing["id"]), raw_text, signal.summary())
        return self._validate_and_execute(int(existing["id"]), signal)

    def process_pending_entries(self) -> list[TradeResult]:
        results = []
        with self._lock:
            pending_items = list(self._pending_entry_signals.items())

        for key, pending in pending_items:
            row = self.database.get_signal(pending.signal_id)
            if not row or row["status"] != "pending_entry":
                with self._lock:
                    self._pending_entry_signals.pop(key, None)
                continue

            expired = (
                pending.expires_at is not None and datetime.now() >= pending.expires_at
            ) or datetime.now() - pending.created_at > self.PENDING_ENTRY_TTL
            if expired:
                reason = "Pending entry expired after 4 hours"
                if pending.expires_at is not None:
                    reason = f"Pending entry expired at {pending.expires_at:%Y-%m-%d %H:%M:%S}"
                self.database.update_signal_result(
                    pending.signal_id,
                    None,
                    reason,
                    None,
                    None,
                    reason,
                    "failed",
                )
                with self._lock:
                    self._pending_entry_signals.pop(key, None)
                results.append(TradeResult(False, reason))
                continue

            result = self._validate_and_execute(
                pending.signal_id,
                pending.signal,
                allow_pending=False,
            )
            if result.success or result.message != "Still waiting for entry range":
                with self._lock:
                    self._pending_entry_signals.pop(key, None)
                results.append(result)

        return results

    def load_pending_from_database(self) -> int:
        loaded = 0
        for row in self.database.pending_signals():
            try:
                signal = self.parser.parse(
                    row["raw_text"],
                    row["telegram_channel"],
                    row["telegram_message_id"],
                )
            except ValueError:
                continue
            profile = self.database.get_channel_profile(signal.source_channel)
            created_at = datetime.fromisoformat(row["created_at"].replace(" ", "T"))
            expires_at = created_at + timedelta(minutes=self._pending_expiry_minutes(profile))
            if datetime.now() >= expires_at:
                self.database.cancel_pending_signal(int(row["id"]), "Pending entry expired while app was offline")
                continue
            key = (signal.source_channel, signal.telegram_message_id)
            with self._lock:
                self._pending_entry_signals[key] = PendingSignal(
                    int(row["id"]),
                    signal,
                    created_at=created_at,
                    expires_at=expires_at,
                )
            loaded += 1
        return loaded

    def _validate_and_execute(self, signal_id: int, signal, allow_pending: bool = True):
        profile = self.database.get_channel_profile(signal.source_channel)

        # Apply per-channel overrides
        if profile and profile["reverse_signal"]:
            if signal.direction == "BUY":
                signal.direction = "SELL"
            elif signal.direction == "SELL":
                signal.direction = "BUY"
        if profile and profile["disable_sl"]:
            signal.sl = 0.0
        if profile and profile["disable_tp"]:
            signal.tp = 0.0
            signal.tp_levels = []

        tp_levels = self._tp_levels_for_signal(signal, profile)
        lot_plan = self._lot_plan(profile, len(tp_levels))
        risk_settings = self.risk.settings.all_risk_settings()

        if not self.mt5.connected and not self.mt5.initialize():
            reason = f"MT5 connection failed: {self.mt5.last_error}"
            self.database.update_signal_result(
                signal_id, None, "MT5 connection failed", None, None, reason, "failed"
            )
            self.database.log_error("mt5_connect", reason)
            return TradeResult(False, reason)

        tick = self.mt5.symbol_tick(signal.symbol)
        if not tick:
            reason = f"No live MT5 tick found for {signal.symbol}"
            self.database.update_signal_result(
                signal_id, None, reason, None, None, reason, "failed"
            )
            self.database.log_error("symbol_tick", reason)
            return TradeResult(False, reason)

        live_price = float(tick["ask"] if signal.direction == "BUY" else tick["bid"])

        # Price-sanity guard: reject stale signals whose prices belong to a
        # different era (old messages re-read by the poll, e.g. gold at 1704
        # when the market trades at 4200). Reference = entry mid if present,
        # otherwise the SL.
        sanity_pct = float(risk_settings.get("price_sanity_percent", 15.0) or 0.0)
        if sanity_pct > 0 and live_price > 0:
            if signal.entry_low is not None and signal.entry_high is not None:
                reference = (float(signal.entry_low) + float(signal.entry_high)) / 2.0
            else:
                reference = float(signal.sl or 0.0)
            if reference > 0:
                deviation = abs(reference - live_price) / live_price * 100.0
                if deviation > sanity_pct:
                    reason = (
                        f"Stale signal rejected: price {reference:g} is {deviation:.1f}% "
                        f"away from live {live_price:g} (limit {sanity_pct:g}%)"
                    )
                    self.database.update_signal_result(
                        signal_id, live_price, reason, None, None, reason, "failed"
                    )
                    return TradeResult(False, reason, price=live_price)

        # Late-signal handling: if the market has already passed SOME of the
        # TPs (fast move before we could execute), drop those and trade the
        # remaining valid targets instead of rejecting the whole signal.
        # Only the still-reachable TPs are kept; if none remain, validation
        # below rejects as before (never enter a fully doomed signal).
        prune_note = None
        if tp_levels:
            if signal.direction == "BUY":
                reachable = [tp for tp in tp_levels if tp > live_price]
            else:
                reachable = [tp for tp in tp_levels if tp < live_price]
            if reachable and len(reachable) < len(tp_levels):
                dropped = sorted(set(tp_levels) - set(reachable))
                prune_note = (
                    f"Skipped TP(s) already passed by price {live_price:g}: "
                    f"{', '.join(f'{tp:g}' for tp in dropped)}"
                )
                tp_levels = reachable
                lot_plan = self._lot_plan(profile, len(tp_levels))
                signal.tp_levels = sorted(set(reachable)) if signal.direction == "BUY" else sorted(set(reachable), reverse=True)
                signal.tp = signal.tp_levels[0]

        # Risk-% position sizing: when risk_percent > 0 the lot is computed so
        # the WHOLE signal (all orders together) risks exactly that % of the
        # account balance if the SL is hit. Overrides fixed lots; falls back to
        # the fixed plan when balance/symbol data is unavailable.
        risk_plan = self._risk_percent_lot_plan(
            signal, live_price, len(tp_levels), risk_settings
        )
        if risk_plan:
            lot_plan = risk_plan

        validation = self.risk.validate(
            signal,
            live_price,
            order_count=len(tp_levels),
            lot=max(lot_plan) if lot_plan else None,
            tick=tick,
        )
        if validation.ok and prune_note:
            validation.reason = f"{validation.reason}; {prune_note}"
        if not validation.ok:
            if validation.code == "entry_range":
                self.database.update_signal_result(
                    signal_id,
                    live_price,
                    validation.reason,
                    None,
                    None,
                    None,
                    "pending_entry",
                )
                if allow_pending:
                    key = (signal.source_channel, signal.telegram_message_id)
                    expires_at = datetime.now() + timedelta(
                        minutes=self._pending_expiry_minutes(profile)
                    )
                    with self._lock:
                        self._pending_entry_signals[key] = PendingSignal(
                            signal_id,
                            signal,
                            expires_at=expires_at,
                        )
                    return TradeResult(
                        False,
                        f"Waiting for entry range until {expires_at:%H:%M}: {validation.reason}",
                        price=live_price,
                    )
                return TradeResult(False, "Still waiting for entry range", price=live_price)

            self.database.update_signal_result(
                signal_id, live_price, validation.reason, None, None, validation.reason, "failed"
            )
            return TradeResult(False, validation.reason, price=live_price)

        # Export the validated signal for the SignalScalper EA (best-effort;
        # a write failure must never block trade execution).
        self._export_signal_csv(
            signal,
            live_price,
            tp_levels[0] if tp_levels else float(signal.tp or 0.0),
            lot_plan[0] if lot_plan else self.risk.settings.get_float("default_lot", 0.01),
        )

        guard_tick = self.mt5.symbol_tick(signal.symbol)
        if guard_tick:
            guard_price = float(guard_tick["ask"] if signal.direction == "BUY" else guard_tick["bid"])
            if risk_settings["slippage_guard"] > 0 and abs(guard_price - live_price) > risk_settings["slippage_guard"]:
                reason = (
                    f"Slippage guard rejected order: price moved from {live_price:g} "
                    f"to {guard_price:g}"
                )
                self.database.update_signal_result(
                    signal_id, guard_price, reason, None, None, reason, "failed"
                )
                return TradeResult(False, reason, price=guard_price)
            live_price = guard_price

        # TP buffer: place each TP slightly BEFORE the signal's level so the
        # order fills even when price approaches but doesn't print the exact
        # level (broker feeds differ; round levels often miss by an inch).
        # BUY fills below the level, SELL fills above it. Guarded so a buffered
        # TP can never cross the live price.
        tp_buffer = float(risk_settings.get("tp_buffer", 0.0) or 0.0)
        if tp_buffer > 0:
            if signal.direction == "BUY":
                tp_levels = [
                    (tp - tp_buffer) if (tp - tp_buffer) > live_price else tp
                    for tp in tp_levels
                ]
            else:
                tp_levels = [
                    (tp + tp_buffer) if (tp + tp_buffer) < live_price else tp
                    for tp in tp_levels
                ]

        original_tp_levels = list(tp_levels)
        execution_mode = profile["execution_mode"] if profile else "multi_order"
        if risk_settings["partial_close_enabled"]:
            execution_mode = "partial_close"
        if execution_mode == "partial_close":
            tp_levels = [tp_levels[-1]]
            lot_plan = [sum(lot_plan)]

        # Layered zone entries: a scalping range (e.g. SELL 4144.7-4154.7)
        # means "enter in layers across the zone", NOT "dump every order at the
        # first touch". Layers are per TP GROUP, not per order: with a "3,2"
        # distribution the plan is [TP1,TP1,TP1,TP2,TP2] — the whole TP1 batch
        # is ONE layer at the first-touched edge (so a shallow touch still
        # opens the full batch, the 3,2 rule respected), and the TP2 batch is
        # a deeper layer that fills only if price pushes further into the zone
        # at a better price. Layers already reached go at market; deeper ones
        # rest as LIMIT orders. First layer = low edge for SELL, high for BUY.
        layer_prices: list[float] | None = None
        if (
            risk_settings.get("layer_entries", True)
            and signal.entry_low is not None
            and signal.entry_high is not None
            and float(signal.entry_high) > float(signal.entry_low)
        ):
            groups: list[float] = []
            for tp in tp_levels:
                if not groups or groups[-1] != tp:
                    groups.append(tp)
            group_count = len(groups)
            if group_count > 1:
                low, high = float(signal.entry_low), float(signal.entry_high)
                step = (high - low) / (group_count - 1)
                ascending = [low + i * step for i in range(group_count)]
                group_layers = (
                    ascending if signal.direction == "SELL" else list(reversed(ascending))
                )
                layer_prices = []
                group_index = -1
                last_tp = None
                for tp in tp_levels:
                    if last_tp is None or tp != last_tp:
                        group_index += 1
                        last_tp = tp
                    layer_prices.append(group_layers[group_index])

        price_tick = guard_tick or tick
        ask = float(price_tick.get("ask", live_price) or live_price)
        bid = float(price_tick.get("bid", live_price) or live_price)

        order_results = []
        for index, (tp, lot) in enumerate(zip(tp_levels, lot_plan)):
            entry_used = live_price
            pending_price = None
            if layer_prices is not None:
                layer = layer_prices[index]
                # A limit must sit on the profitable side of the current
                # market; layers already passed just execute at market.
                if signal.direction == "SELL" and layer > ask:
                    pending_price = layer
                elif signal.direction == "BUY" and layer < bid:
                    pending_price = layer

            if pending_price is not None:
                entry_used = pending_price
                result = self.mt5.order_send_limit(
                    signal.symbol,
                    signal.direction,
                    lot,
                    signal.sl,
                    tp,
                    pending_price,
                )
            else:
                result = self.mt5.order_send_market(
                    signal.symbol,
                    signal.direction,
                    lot,
                    signal.sl,
                    tp,
                    live_price,
                )
            retcode = result.get("retcode")
            ticket = result.get("order") or result.get("deal")
            success = retcode == self.mt5.SUCCESS_RETCODE
            order_results.append(
                {
                    "tp": tp,
                    "retcode": retcode,
                    "ticket": ticket,
                    "success": success,
                    "comment": result.get("comment"),
                    "pending": pending_price is not None,
                    "entry": entry_used,
                    "raw": result,
                }
            )
            if execution_mode == "partial_close" and success and ticket and len(original_tp_levels) > 1:
                with self._lock:
                    self._partial_close_plans[int(ticket)] = {
                        "direction": signal.direction,
                        "levels": original_tp_levels,
                        "closed": set(),
                        "initial_lot": lot,
                    }
            self.database.log_trade(
                signal_id,
                signal.symbol,
                signal.direction,
                lot,
                entry_used,
                signal.sl,
                tp,
                retcode,
                ticket,
                "success" if success else "failed",
            )

        success_count = sum(1 for result in order_results if result["success"])
        failed_results = [result for result in order_results if not result["success"]]
        all_success = success_count == len(order_results)
        any_success = success_count > 0
        retcodes_text = ", ".join(
            f"TP {result['tp']:g}: {result['retcode']}" for result in order_results
        )
        tickets_text = ", ".join(
            f"TP {result['tp']:g}: {result['ticket']}" for result in order_results
            if result["ticket"]
        )
        if all_success:
            message = f"Trade success; sent {success_count}/{len(order_results)} TP orders"
            status = "success"
            error_reason = None
        elif any_success:
            message = f"Partial trade success; sent {success_count}/{len(order_results)} TP orders"
            status = "partial_success"
            error_reason = "; ".join(
                f"TP {result['tp']:g} failed retcode={result['retcode']}: {result['comment']}"
                for result in failed_results
            )
        else:
            message = f"MT5 order failed for all {len(order_results)} TP orders"
            status = "failed"
            error_reason = "; ".join(
                f"TP {result['tp']:g} failed retcode={result['retcode']}: {result['comment']}"
                for result in failed_results
            )

        layered_count = sum(1 for result in order_results if result.get("pending"))
        layered_note = ""
        if layered_count:
            layered_note = (
                f"; {layered_count} layered limit order(s) across "
                f"{signal.entry_low:g}-{signal.entry_high:g}"
            )
        self.database.update_signal_result(
            signal_id,
            live_price,
            f"{validation.reason}; sent {success_count}/{len(order_results)} TP orders{layered_note}",
            retcodes_text,
            tickets_text,
            error_reason,
            status,
        )
        if not all_success:
            self.database.log_error("order_send", error_reason or message)

        return TradeResult(
            any_success,
            message,
            retcode=order_results[-1]["retcode"] if order_results else None,
            ticket=order_results[-1]["ticket"] if order_results else None,
            price=live_price,
            raw_result=str([result["raw"] for result in order_results]),
        )

    def _signal_from_ai(self, raw_text: str, channel, message_id, ai: dict):
        """Build a Signal object from AI-parsed fields."""
        from app.utils.symbol_normalizer import normalize_symbol
        from app.models.signal import Signal

        direction = str(ai.get("direction", "")).upper()
        symbol = normalize_symbol(str(ai.get("symbol", "")))
        sl = float(ai["sl"]) if ai.get("sl") else None
        tp_levels_raw = ai.get("tp_levels") or []
        tp_levels = [float(t) for t in tp_levels_raw if t]
        tp = tp_levels[0] if tp_levels else None

        if not direction or direction not in ("BUY", "SELL"):
            raise ValueError("AI returned invalid direction")
        if not symbol:
            raise ValueError("AI returned empty symbol")
        if not sl:
            raise ValueError("Signal rejected: SL is required")
        if not tp_levels:
            raise ValueError("Signal rejected: TP is required")

        entry_low = float(ai["entry_low"]) if ai.get("entry_low") else None
        entry_high = float(ai["entry_high"]) if ai.get("entry_high") else None
        if not entry_low and ai.get("entry"):
            entry_low = entry_high = float(ai["entry"])

        return Signal(
            raw_text=raw_text,
            direction=direction,
            symbol=symbol,
            sl=sl,
            tp=tp,
            tp_levels=tp_levels,
            entry_low=entry_low,
            entry_high=entry_high,
            source_channel=channel,
            telegram_message_id=message_id,
        )

    SIGNAL_EXPORT_PATH = r"C:\MT5Signals\signal.csv"

    def _export_signal_csv(self, signal, entry: float, tp1: float, lot: float) -> None:
        """Write the active signal for the SignalScalper EA:
        direction,entry,sl,tp1,symbol,lot — one line, overwritten per signal.
        Best-effort: silently ignores any error so the main execution flow
        can never be broken by a disk problem."""
        try:
            import os
            os.makedirs(os.path.dirname(self.SIGNAL_EXPORT_PATH), exist_ok=True)
            line = (
                f"{signal.direction},{float(entry):.5f},{float(signal.sl or 0.0):.5f},"
                f"{float(tp1 or 0.0):.5f},{signal.symbol},{float(lot):.2f}\n"
            )
            with open(self.SIGNAL_EXPORT_PATH, "w", encoding="ascii") as handle:
                handle.write(line)
        except Exception:
            pass

    def _apply_symbol_mapping(self, signal) -> None:
        mapped = self.database.mapped_symbol(signal.symbol)
        if mapped:
            signal.symbol = mapped

    def _repair_sl_typo(self, signal) -> str | None:
        """
        Channels sometimes typo the SL (e.g. BUY entry 4083, SL '4166' meaning
        4066). If the SL is on the WRONG side for the direction (impossible as
        written), try single-digit corrections. Apply only when exactly ONE
        candidate lands on the valid side at a plausible distance — ambiguity
        means we leave it alone (validation will reject it).
        Returns a log note when repaired, else None.
        """
        if signal.entry_low is None or signal.entry_high is None or not signal.sl:
            return None

        is_buy = signal.direction == "BUY"
        wrong_side = (is_buy and signal.sl >= signal.entry_low) or (
            (not is_buy) and signal.sl <= signal.entry_high
        )
        if not wrong_side:
            return None

        entry_mid = (signal.entry_low + signal.entry_high) / 2.0
        # Plausible SL distance: up to 2% of price, or 2x the furthest TP
        # distance when TPs exist — generous but excludes absurd corrections.
        tp_dists = [abs(tp - entry_mid) for tp in (signal.tp_levels or []) if tp]
        max_dist = max(entry_mid * 0.02, (2 * max(tp_dists)) if tp_dists else 0)

        text = f"{signal.sl:g}"
        candidates: set[float] = set()
        for i, ch in enumerate(text):
            if not ch.isdigit():
                continue
            for digit in "0123456789":
                if digit == ch:
                    continue
                try:
                    value = float(text[:i] + digit + text[i + 1:])
                except ValueError:
                    continue
                if value <= 0:
                    continue
                valid_side = value < signal.entry_low if is_buy else value > signal.entry_high
                dist = (signal.entry_low - value) if is_buy else (value - signal.entry_high)
                if valid_side and 0 < dist <= max_dist:
                    candidates.add(value)

        if len(candidates) != 1:
            return None
        fixed = candidates.pop()
        original = signal.sl
        signal.sl = fixed
        return f"SL auto-corrected from {original:g} to {fixed:g} (typo repair)"

    def _is_cancel_message(self, raw_text: str) -> bool:
        text = raw_text.lower()
        return any(marker in text for marker in self.CANCEL_MARKERS)

    def _cancel_pending_for_channel(self, channel: str | None) -> int:
        """Cancel all PENDING (unfilled) entries for this channel. Returns count."""
        signal_ids: set[int] = set()

        # In-memory pending waiting for the entry zone
        with self._lock:
            keys = [key for key in self._pending_entry_signals if key[0] == channel]
            for key in keys:
                pending = self._pending_entry_signals.pop(key)
                signal_ids.add(int(pending.signal_id))

        # Plus any pending rows in the DB for this channel (e.g. after a restart)
        for row in self.database.pending_signals():
            if row["telegram_channel"] == channel and row["status"] == "pending_entry":
                signal_ids.add(int(row["id"]))

        for signal_id in signal_ids:
            self.database.cancel_pending_signal(
                signal_id, "Cancelled by channel instruction"
            )
        return len(signal_ids)

    def _confidence_reject_reason(self, raw_text: str, ai_enabled: bool = False) -> str | None:
        text = raw_text.lower().strip()
        # Always ignore trade-management chatter (not new entry signals)
        for marker in self.IGNORE_TEXT_MARKERS:
            if marker in text:
                return f"Ignored signal text containing '{marker}'"
        if ai_enabled:
            # Let the AI decide validity — only skip trivially short/empty noise
            if len(text) < 6:
                return "Message too short to be a signal"
            return None
        # Regex mode: require an explicit BUY/SELL keyword
        if not any(word in text for word in ("buy", "sell")):
            return "No BUY or SELL text found"
        return None

    def _tp_levels_for_signal(self, signal, profile) -> list[float]:
        levels = list(signal.tp_levels or [signal.tp])

        # Per-channel TP distribution, e.g. "3,2" = 3 orders on TP1, 2 on TP2.
        # When set, it takes precedence over tp_mode / max_trades_per_signal.
        distribution = self._parse_tp_distribution(profile)
        if distribution:
            expanded: list[float] = []
            for index, count in enumerate(distribution):
                if index < len(levels):
                    expanded.extend([levels[index]] * count)
            if expanded:
                return expanded

        tp_mode = profile["tp_mode"] if profile else "all"
        max_trades = int(profile["max_trades_per_signal"] or 0) if profile else 0
        if tp_mode == "tp1":
            levels = levels[:1]
        if max_trades > 0:
            levels = levels[:max_trades]
        return levels or [signal.tp]

    def _parse_tp_distribution(self, profile) -> list[int] | None:
        """Parse a channel's tp_distribution string like '3,2' into [3, 2]."""
        if not profile:
            return None
        try:
            raw = profile["tp_distribution"]
        except (KeyError, IndexError):
            return None
        raw = str(raw or "").replace(" ", "")
        if not raw:
            return None
        try:
            counts = [max(0, int(part)) for part in raw.split(",") if part]
        except ValueError:
            return None
        return counts if any(counts) else None

    def _risk_percent_lot_plan(
        self, signal, live_price: float, order_count: int, risk_settings: dict
    ) -> list[float] | None:
        """Compute per-order lots so the whole signal risks risk_percent% of
        the account balance at the SL. Returns None when disabled or when any
        required data (balance, SL, symbol tick value) is missing — caller
        keeps the fixed-lot plan."""
        try:
            pct = float(risk_settings.get("risk_percent", 0.0) or 0.0)
            if pct <= 0 or order_count <= 0:
                return None
            sl = float(signal.sl or 0.0)
            if sl <= 0 or live_price <= 0:
                return None
            sl_distance = abs(live_price - sl)
            if sl_distance <= 0:
                return None

            info = self.mt5.account_info()
            balance = float(info.get("balance", 0.0) or 0.0) if info else 0.0
            if balance <= 0:
                return None

            sym = self.mt5.symbol_info(signal.symbol)
            if not sym:
                return None
            tick_value = float(sym.get("trade_tick_value", 0.0) or 0.0)
            tick_size = float(sym.get("trade_tick_size", 0.0) or 0.0)
            if tick_value <= 0 or tick_size <= 0:
                return None
            # $ P/L per 1.0 lot per 1.0 unit of price movement
            value_per_unit = tick_value / tick_size

            volume_step = float(sym.get("volume_step", 0.01) or 0.01)
            volume_min = float(sym.get("volume_min", 0.01) or 0.01)
            max_lot = float(risk_settings.get("max_lot", 0.10) or 0.10)

            risk_amount = balance * pct / 100.0
            per_order_risk = risk_amount / order_count
            raw_lot = per_order_risk / (sl_distance * value_per_unit)
            # Snap DOWN to the volume step so we never risk more than asked.
            stepped = max(int(raw_lot / volume_step) * volume_step, volume_min)
            lot = round(min(stepped, max_lot), 2)
            if lot <= 0:
                return None
            return [lot for _ in range(order_count)]
        except Exception as exc:
            self.database.log_error("risk_sizing", str(exc))
            return None

    def _lot_plan(self, profile, order_count: int) -> list[float]:
        risk = self.risk.settings.all_risk_settings()
        base_lot = float(profile["lot_override"] or risk["default_lot"]) if profile else risk["default_lot"]
        lot_mode = profile["lot_mode"] if profile else "same_per_tp"

        if order_count <= 0:
            return []
        if lot_mode == "split_total":
            split_lot = max(round(base_lot / order_count, 2), 0.01)
            return [split_lot for _ in range(order_count)]
        return [base_lot for _ in range(order_count)]

    def _pending_expiry_minutes(self, profile) -> int:
        risk = self.risk.settings.all_risk_settings()
        if profile and int(profile["pending_expiry_minutes"] or 0) > 0:
            return int(profile["pending_expiry_minutes"])
        return int(risk["pending_expiry_minutes"])

    def process_partial_closes(self, mt5_service) -> list[TradeResult]:
        results = []
        with self._lock:
            plans = dict(self._partial_close_plans)
        if not plans:
            return results

        positions = {int(position["ticket"]): position for position in mt5_service.open_positions()}
        for ticket, plan in plans.items():
            position = positions.get(ticket)
            if not position:
                with self._lock:
                    self._partial_close_plans.pop(ticket, None)
                continue
            current = float(position.get("price_current", 0.0))
            volume = float(position.get("volume", 0.0))
            remaining_levels = [
                level for index, level in enumerate(plan["levels"]) if index not in plan["closed"]
            ]
            if not remaining_levels:
                with self._lock:
                    self._partial_close_plans.pop(ticket, None)
                continue

            for index, level in enumerate(plan["levels"]):
                if index in plan["closed"]:
                    continue
                reached = (
                    plan["direction"] == "BUY" and current >= level
                ) or (
                    plan["direction"] == "SELL" and current <= level
                )
                if not reached:
                    continue
                remaining_count = max(len(remaining_levels), 1)
                close_volume = round(volume / remaining_count, 2)
                if close_volume <= 0:
                    continue
                result = mt5_service.close_position_volume(ticket, close_volume)
                success = result.get("retcode") == mt5_service.SUCCESS_RETCODE
                if success:
                    plan["closed"].add(index)
                    results.append(
                        TradeResult(True, f"Partial close ticket {ticket} at TP {level:g}")
                    )
                else:
                    results.append(
                        TradeResult(False, f"Partial close failed ticket {ticket}: {result.get('comment')}")
                    )
                break
            with self._lock:
                if len(plan["closed"]) >= len(plan["levels"]):
                    self._partial_close_plans.pop(ticket, None)
                else:
                    self._partial_close_plans[ticket] = plan
        return results
