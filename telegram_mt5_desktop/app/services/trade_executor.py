from dataclasses import dataclass, field
from datetime import datetime, timedelta
import json
import logging
import math
import re
import threading

from app.services.smart_scalping import SmartScalping
from app.models.signal import Signal
from app.models.trade_result import TradeResult
from app.services.order_safety import (
    APP_MAGIC,
    adjust_sltp,
    is_app_magic,
    min_stop_distance,
    normalize_volume,
    prices_close,
)
from app.services.signal_parser import SignalParser
from app.services.scalp import (
    PENDING_TTL as SCALP_PENDING_TTL,
    SCALP_ORDER_COMMENT,
    ScalpMemory,
    entry_decision as scalp_entry_decision,
    is_management_message,
    is_scalp_levels_hint,
    parse_heads_up,
    skip_reason as scalp_skip_reason,
    tp1_touched,
)

logger = logging.getLogger("telegram_mt5_copier.executor")


def _notify(name: str, *args, **kwargs) -> None:
    """Fire a phone alert without letting a notification failure affect the trade."""
    try:
        from app.services import alerts as phone_alerts
        getattr(phone_alerts, name)(*args, **kwargs)
    except Exception:
        logger.exception("Alert %s failed", name)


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
        self._partial_close_plans: dict[int, dict] = database.load_partial_plans()
        self._scalps = ScalpMemory()
        self._lock = threading.Lock()
        self._message_lock = threading.RLock()
        self.smart = SmartScalping(database, self.mt5, self.risk, parser, _notify)
        self._scalps_loaded = False
        self._reload_open_scalps()

    def _remember_partial(self, ticket: int, plan: dict) -> None:
        with self._lock:
            self._partial_close_plans[ticket] = plan
        self.database.save_partial_plan(ticket, plan)

    def _forget_partial(self, ticket: int) -> None:
        with self._lock:
            self._partial_close_plans.pop(ticket, None)
        self.database.delete_partial_plan(ticket)

    def handle_message(self, raw_text: str, channel: str | None, message_id: int | None):
        with self._message_lock:
            if not self._scalps_loaded:
                self._reload_open_scalps()
            return self._dispatch_message(raw_text, channel, message_id)

    def _dispatch_message(self, raw_text, channel, message_id):
        decision = self.smart.handle(raw_text, channel, message_id)
        if decision is not None:
            return decision
        # Scalp management follow-ups (TP1 / close & breakeven) must run before
        # the chatter filter, which would otherwise drop messages containing
        # "closed" / "hit tp".
        managed = self._handle_scalp_management(raw_text, channel, message_id)
        if managed is not None:
            return managed

        attached = self._attach_scalp_levels(raw_text, channel, message_id)
        if attached is not None:
            return attached
        heads = self._handle_scalp_heads_up(raw_text, channel, message_id)
        if heads is not None:
            return heads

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

        # Edits reuse the original message id. Handle them before the keyword
        # filter, which would drop an edit that also says "hit tp" or "closed".
        if self.database.is_duplicate_signal(channel, message_id):
            revived = self._revive_pending_entry(raw_text, channel, message_id)
            if revived:
                return revived
            edited = self._apply_signal_edit(raw_text, channel, message_id)
            if edited:
                return edited
            return TradeResult(False, "Duplicate Telegram message ignored")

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
            _notify("risk_skipped", channel, raw_text, "Duplicate signal text seen recently")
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
                        _notify(
                            "parse_failed",
                            channel,
                            raw_text,
                            f"AI classified as non-signal (score {ai_score}/10): {ai_reason}",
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
                        _notify(
                            "risk_skipped",
                            channel,
                            raw_text,
                            f"AI score {ai_score}/10 below threshold {min_score}: {ai_reason}",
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
            _notify("parse_failed", channel, raw_text, str(exc))
            return TradeResult(False, str(exc), raw_result=f"signal_id={signal_id}")

        self._apply_symbol_mapping(signal)
        repair_note = self._repair_sl_typo(signal)
        self._mark_scalp_signal(signal, raw_text, channel)

        signal_id = self.database.log_signal(
            channel,
            message_id,
            raw_text,
            signal.summary() + (f" [{repair_note}]" if repair_note else ""),
            None,
            repair_note or ("Scalp pending validation" if signal.is_scalp else "Pending validation"),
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

    def _apply_signal_edit(
        self, raw_text: str, channel: str | None, message_id: int | None
    ) -> TradeResult | None:
        """Apply an edited message's SL/TP to this copier's still-open trades.

        Returns None when the message is not an edit of an executed signal, so
        the caller can keep treating it as a duplicate.
        """
        existing = self.database.get_signal_by_message(channel, message_id)
        if not existing or existing["status"] not in {"success", "partial_success"}:
            return None
        try:
            signal = self.parser.parse(raw_text, channel, message_id)
        except ValueError as exc:
            logger.info(
                "Edited message %s/%s is not a signal (%s); open trades left unchanged",
                channel,
                message_id,
                exc,
            )
            return None
        self._apply_symbol_mapping(signal)
        trades = list(self.database.trades_for_signal(int(existing["id"])))
        if not any(row["status"] == "success" and row["order_ticket"] for row in trades):
            return None
        if str(existing["parsed_signal"]).startswith("Smart ") or any(row["scalp_levels"] is not None for row in trades):
            return TradeResult(False, "Duplicate instant scalp ignored")
        positions = {
            int(position["ticket"]): position for position in self.mt5.app_positions()
        }
        new_tps = list(signal.tp_levels or [signal.tp])
        changes: list[str] = []
        direction_mismatch = False
        # Index matches the order the TPs were sent, including failed slots,
        # so TP2 stays TP2 when TP1 never opened.
        for index, trade in enumerate(trades):
            if trade["status"] != "success" or not trade["order_ticket"]:
                continue
            position = positions.get(int(trade["order_ticket"]))
            if not position:
                continue
            is_buy = int(position.get("type") or 0) == 0
            if (signal.direction == "BUY") != is_buy:
                direction_mismatch = True
                continue
            new_tp = float(new_tps[index]) if index < len(new_tps) else float(position.get("tp") or 0)
            new_sl = float(signal.sl)
            old_sl = float(position.get("sl") or 0)
            old_tp = float(position.get("tp") or 0)
            if prices_close(new_sl, old_sl) and prices_close(new_tp, old_tp):
                continue
            result = self.mt5.modify_position_sltp(int(trade["order_ticket"]), new_sl, new_tp)
            retcode = result.get("retcode")
            applied_sl = float(result.get("applied_sl", new_sl) or new_sl)
            applied_tp = float(result.get("applied_tp", new_tp) or new_tp)
            ok = retcode == self.mt5.SUCCESS_RETCODE or retcode == 10025
            if ok:
                self.database.update_trade_stops(int(trade["order_ticket"]), applied_sl, applied_tp)
            note = result.get("stops_note")
            detail = (
                f"ticket {trade['order_ticket']} SL {old_sl:g}->{applied_sl:g} "
                f"TP {old_tp:g}->{applied_tp:g} retcode={retcode}"
            )
            if note:
                detail = f"{detail} ({note})"
            if not ok:
                detail = f"{detail} {result.get('comment') or ''}".strip()
            changes.append(detail)
            logger.info("Edited signal %s: %s", existing["id"], detail)
        if not changes:
            if direction_mismatch:
                message = (
                    f"Edited signal {existing['id']} direction does not match the open "
                    "position; SL/TP left unchanged"
                )
                self.database.note_signal(int(existing["id"]), message)
                self.database.log_error("signal_edit", message)
                logger.info(message)
                return TradeResult(False, message)
            return None
        summary = "Edited signal SL/TP: " + "; ".join(changes)
        self.database.note_signal(int(existing["id"]), summary)
        any_ok = any("retcode=10009" in item or "retcode=10025" in item for item in changes)
        if not any_ok:
            self.database.log_error("signal_edit", summary)
        return TradeResult(any_ok, summary)

    def freeze_smart(self):
        with self._message_lock:
            for plan in self.smart.active.values():
                plan.frozen = True
                self.database.store_smart(plan)

    def poll_smart(self, allow_add):
        with self._message_lock:
            for plan in list(self.smart.active.values()):
                try:
                    self.smart.poll(plan, allow_add())
                except Exception as exc:
                    self.database.log_error("smart_scalp", str(exc))
                    logger.exception("Smart scalp management failed")
            return {ticket for p in self.smart.active.values() for ticket in p.tickets}

    def process_pending_entries(self) -> list[TradeResult]:
        with self._message_lock:
            return self._process_pending_entries()

    def _process_pending_entries(self) -> list[TradeResult]:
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
                _notify("pending_expired", pending.signal, reason)
                results.append(TradeResult(False, reason))
                continue

            result = self._validate_and_execute(
                pending.signal_id,
                pending.signal,
                allow_pending=False,
                from_pending=True,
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
            validation = str(row["validation_result"] or "")
            if "[scalp]" in validation or "Scalp waiting" in validation:
                signal.is_scalp = True
            elif self._scalps.peek_setup(signal.source_channel) or is_scalp_levels_hint(
                row["raw_text"] or ""
            ):
                signal.is_scalp = True
            profile = self.database.get_channel_profile(signal.source_channel)
            created_at = datetime.fromisoformat(row["created_at"].replace(" ", "T"))
            if signal.is_scalp:
                expires_at = created_at + SCALP_PENDING_TTL
            else:
                expires_at = created_at + timedelta(minutes=self._pending_expiry_minutes(profile))
            if datetime.now() >= expires_at:
                self.database.cancel_pending_signal(int(row["id"]), "Pending entry expired while app was offline")
                _notify("pending_expired", signal, "Pending entry expired while the app was offline")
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

    def _validate_and_execute(self, signal_id: int, signal, allow_pending: bool = True, from_pending: bool = False):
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

        tp_levels = [0.0] if signal.instant_scalp else self._tp_levels_for_signal(signal, profile)
        lot_plan = self._lot_plan(profile, len(tp_levels))
        risk_settings = self.risk.settings.all_risk_settings()

        if not self.mt5.connected and not self.mt5.initialize():
            reason = f"MT5 connection failed: {self.mt5.last_error}"
            self.database.update_signal_result(
                signal_id, None, "MT5 connection failed", None, None, reason, "failed"
            )
            self.database.log_error("mt5_connect", reason)
            _notify("order_rejected", signal, None, reason)
            return TradeResult(False, reason)

        tick = self.mt5.symbol_tick(signal.symbol)
        if not tick:
            reason = f"No live MT5 tick found for {signal.symbol}"
            self.database.update_signal_result(
                signal_id, None, reason, None, None, reason, "failed"
            )
            self.database.log_error("symbol_tick", reason)
            _notify("order_rejected", signal, None, reason)
            return TradeResult(False, reason)

        live_price = float(tick["ask"] if signal.direction == "BUY" else tick["bid"])

        # Scalp: decide enter / short-wait / skip before normal entry-range chase.
        if signal.is_scalp and signal.entry_low is not None and signal.entry_high is not None:
            tp1 = float((tp_levels[0] if tp_levels else signal.tp) or 0)
            decision = scalp_entry_decision(
                signal.direction,
                live_price,
                float(signal.entry_low),
                float(signal.entry_high),
                tp1,
            )
            if decision == "skip":
                reason = scalp_skip_reason(
                    signal.direction,
                    live_price,
                    float(signal.entry_low),
                    float(signal.entry_high),
                    tp1,
                )
                self.database.update_signal_result(
                    signal_id, live_price, reason, None, None, reason, "failed"
                )
                _notify(
                    "risk_skipped",
                    signal.source_channel,
                    signal.raw_text,
                    reason,
                    symbol=signal.symbol,
                    direction=signal.direction,
                )
                _notify("scalp_skipped", signal, live_price, reason)
                return TradeResult(False, reason, price=live_price)
            if decision == "wait":
                reason = (
                    f"Scalp waiting for entry zone {signal.entry_low:g}-{signal.entry_high:g}; "
                    f"live {live_price:g}"
                )
                self.database.update_signal_result(
                    signal_id,
                    live_price,
                    reason,
                    None,
                    None,
                    None,
                    "pending_entry",
                )
                if allow_pending:
                    key = (signal.source_channel, signal.telegram_message_id)
                    expires_at = datetime.now() + SCALP_PENDING_TTL
                    with self._lock:
                        self._pending_entry_signals[key] = PendingSignal(
                            signal_id,
                            signal,
                            expires_at=expires_at,
                        )
                    _notify(
                        "pending_waiting",
                        signal,
                        live_price,
                        expires_at,
                        reason,
                        lot_plan,
                    )
                    _notify("scalp_waiting", signal, live_price, expires_at)
                    return TradeResult(
                        False,
                        f"Scalp waiting for entry until {expires_at:%H:%M}: {reason}",
                        price=live_price,
                    )
                return TradeResult(False, "Still waiting for entry range", price=live_price)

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
                    _notify(
                        "risk_skipped",
                        signal.source_channel,
                        signal.raw_text,
                        reason,
                        symbol=signal.symbol,
                        direction=signal.direction,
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

        # Widen stops that are inside the broker stop/freeze level BEFORE
        # sizing, so a risk-% lot is based on the stop that will actually be sent.
        tp_levels, stop_note = self._widen_stops_to_broker_rules(signal, live_price, tp_levels)

        # Risk-% position sizing: when risk_percent > 0 the lot is computed so
        # the WHOLE signal (all orders together) risks exactly that % of the
        # account balance if the SL is hit. Overrides fixed lots; falls back to
        # the fixed plan when balance/symbol data is unavailable.
        risk_plan, risk_skip = self._risk_percent_lot_plan(
            signal, live_price, len(tp_levels), risk_settings
        )
        if signal.instant_scalp and risk_settings.get("risk_percent", 0) > 0 and not risk_plan:
            risk_skip = risk_skip or "Scalp skipped: cannot calculate risk-sized lot"
        if risk_skip:
            self.database.update_signal_result(
                signal_id, live_price, risk_skip, None, None, risk_skip, "failed"
            )
            self.database.log_error("risk_sizing", risk_skip)
            logger.info("Risk sizing skipped signal %s: %s", signal_id, risk_skip)
            _notify(
                "risk_skipped",
                signal.source_channel,
                signal.raw_text,
                risk_skip,
                symbol=signal.symbol,
                direction=signal.direction,
            )
            return TradeResult(False, risk_skip, price=live_price)
        risk_sized = risk_plan is not None
        if risk_plan:
            lot_plan = risk_plan

        snapped_lots, snap_skip = self._snap_lot_plan(
            signal.symbol, lot_plan, allow_raise_to_min=not risk_sized
        )
        if snap_skip:
            self.database.update_signal_result(
                signal_id, live_price, snap_skip, None, None, snap_skip, "failed"
            )
            self.database.log_error("volume", snap_skip)
            logger.info("Volume snap skipped signal %s: %s", signal_id, snap_skip)
            _notify(
                "risk_skipped",
                signal.source_channel,
                signal.raw_text,
                snap_skip,
                symbol=signal.symbol,
                direction=signal.direction,
            )
            return TradeResult(False, snap_skip, price=live_price)
        if snapped_lots is not None:
            lot_plan = snapped_lots

        validation = self.risk.validate(
            signal,
            live_price,
            order_count=len(tp_levels),
            lot=max(lot_plan) if lot_plan else None,
            tick=tick,
            lots=lot_plan,
        )
        if validation.ok and stop_note:
            validation.reason = f"{validation.reason}; {stop_note}"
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
                    _notify(
                        "pending_waiting",
                        signal,
                        live_price,
                        expires_at,
                        validation.reason,
                        lot_plan,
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
            _notify(
                "risk_skipped",
                signal.source_channel,
                signal.raw_text,
                validation.reason,
                symbol=signal.symbol,
                direction=signal.direction,
            )
            return TradeResult(False, validation.reason, price=live_price)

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
                _notify(
                    "risk_skipped",
                    signal.source_channel,
                    signal.raw_text,
                    reason,
                    symbol=signal.symbol,
                    direction=signal.direction,
                )
                return TradeResult(False, reason, price=guard_price)
            live_price = guard_price

        # TP buffer: place each TP slightly BEFORE the signal's level so the
        # order fills even when price approaches but doesn't print the exact
        # level (broker feeds differ; round levels often miss by an inch).
        # BUY fills below the level, SELL fills above it. Guarded so a buffered
        # TP can never cross the live price.
        tp_buffer = float(risk_settings.get("tp_buffer", 0.0) or 0.0)
        if tp_buffer > 0 and not signal.is_scalp:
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

        partial_levels = original_tp_levels
        if signal.is_scalp:
            # MT5 closes a leg automatically at its broker TP. Reserve the
            # first target for BE even on standalone multi-leg scalps.
            buy = signal.direction == "BUY"
            partial_levels = sorted({
                level for level in original_tp_levels
                if (level > signal.tp if buy else level < signal.tp)
            }, reverse=not buy)
            exit_tp = partial_levels[-1] if partial_levels else 0.0
            tp_levels = [level if level in partial_levels else exit_tp for level in tp_levels]

        # Broker stop adjustments can populate tp_levels with a zero
        # placeholder. Keep "awaiting levels" independent of that detail.
        scalp_levels = None
        if signal.is_scalp:
            scalp_levels = json.dumps([] if signal.instant_scalp else signal.tp_levels)
        order_comment = SCALP_ORDER_COMMENT if signal.is_scalp else None
        order_results = []
        for tp, lot in zip(tp_levels, lot_plan):
            result = self.mt5.order_send_market(
                signal.symbol,
                signal.direction,
                lot,
                signal.sl,
                tp,
                live_price,
                comment=order_comment,
            )
            retcode = result.get("retcode")
            ticket = result.get("order") or result.get("deal")
            success = retcode == self.mt5.SUCCESS_RETCODE
            order_results.append(
                {
                    "tp": tp,
                    "lot": lot,
                    "retcode": retcode,
                    "ticket": ticket,
                    "success": success,
                    "comment": result.get("comment"),
                    "raw": result,
                }
            )
            if execution_mode == "partial_close" and success and ticket and len(partial_levels) > 1:
                self._remember_partial(int(ticket), {
                    "direction": signal.direction,
                    "levels": partial_levels,
                    "closed": set(),
                    "initial_lot": lot,
                })
            self.database.log_trade(
                signal_id,
                signal.symbol,
                signal.direction,
                lot,
                live_price,
                signal.sl,
                tp,
                retcode,
                ticket,
                "success" if success else "failed",
                scalp_levels=scalp_levels,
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
        scalp_prefix = "Scalp " if signal.is_scalp else ""
        if all_success:
            message = f"{scalp_prefix}Trade success; sent {success_count}/{len(order_results)} TP orders"
            status = "success"
            error_reason = None
        elif any_success:
            message = f"{scalp_prefix}Partial trade success; sent {success_count}/{len(order_results)} TP orders"
            status = "partial_success"
            error_reason = "; ".join(
                f"TP {result['tp']:g} failed retcode={result['retcode']}: {result['comment']}"
                for result in failed_results
            )
        else:
            message = f"{scalp_prefix}MT5 order failed for all {len(order_results)} TP orders"
            status = "failed"
            error_reason = "; ".join(
                f"TP {result['tp']:g} failed retcode={result['retcode']}: {result['comment']}"
                for result in failed_results
            )

        validation_note = validation.reason
        if signal.is_scalp and "[scalp]" not in (validation_note or ""):
            validation_note = f"{validation_note}; [scalp]"
        self.database.update_signal_result(
            signal_id,
            live_price,
            f"{validation_note}; sent {success_count}/{len(order_results)} TP orders",
            retcodes_text,
            tickets_text,
            error_reason,
            status,
        )
        if not all_success:
            self.database.log_error("order_send", error_reason or message)

        if any_success and signal.is_scalp:
            tickets = [
                int(result["ticket"])
                for result in order_results
                if result["success"] and result["ticket"]
            ]
            tp1 = float(signal.tp or 0)
            self._scalps.track_open(
                signal_id,
                channel=signal.source_channel,
                symbol=signal.symbol,
                direction=signal.direction,
                tp1=tp1,
                tickets=tickets,
            )
            _notify("scalp_entered", signal, live_price, order_results)

        _notify("orders_placed", signal, live_price, order_results, from_pending)

        return TradeResult(
            any_success,
            message,
            retcode=order_results[-1]["retcode"] if order_results else None,
            ticket=order_results[-1]["ticket"] if order_results else None,
            price=live_price,
            raw_result=str([result["raw"] for result in order_results]),
        )

    def _waiting_scalps(self, channel):
        rows = self.database.waiting_scalps(channel)
        if not rows:
            return []
        # Keep matching while the actual position is open. After a stop-out,
        # consume late levels during the original 15-minute setup window.
        open_tickets = {p["ticket"] for p in self.mt5.app_positions()}
        return [r for r in rows if r["recent"] or r["order_ticket"] in open_tickets]

    def _instant_entry(self, raw_text, channel, message_id, direction, symbol):
        signal = Signal(raw_text, direction, symbol, 0, 0, source_channel=channel,
                        telegram_message_id=message_id, is_scalp=True, instant_scalp=True)
        self._apply_symbol_mapping(signal)
        profile = self.database.get_channel_profile(channel)
        if profile and (profile["disable_sl"] or profile["reverse_signal"]):
            return TradeResult(False, "Instant scalp requires SL enabled and normal direction")
        if not self.mt5.connected and not self.mt5.initialize():
            return TradeResult(False, "Scalp skipped: MT5 unavailable")
        if any(row["symbol"] == signal.symbol and row["direction"] == direction
               for row in self._waiting_scalps(channel)):
            return TradeResult(False, "Scalp already awaiting levels")
        tick = self.mt5.symbol_tick(signal.symbol)
        info = self.mt5.symbol_info(signal.symbol)
        if not tick or not info:
            return TradeResult(False, "Scalp skipped: missing quote or symbol data")
        price = float(tick["ask" if direction == "BUY" else "bid"])
        if not math.isfinite(price) or price <= 0:
            return TradeResult(False, "Scalp skipped: invalid quote")
        try:
            atr = self.mt5.atr(signal.symbol)
        except Exception:
            logger.warning("Scalp ATR unavailable; using price fallback", exc_info=True)
            atr = None
        distance = 1.5 * atr if atr and atr > 0 and math.isfinite(atr) else price * 0.0025
        if symbol.startswith("XAU"):
            distance = max(distance, 5.0)
        signal.sl = round(price + (-distance if direction == "BUY" else distance), info["digits"])
        if signal.sl <= 0 or signal.sl == price:
            return TradeResult(False, "Scalp skipped: no valid protective stop")
        signal_id = self.database.log_signal(
            channel, message_id, raw_text, signal.summary(), price,
            "Instant scalp pending validation", None, None, None, "pending",
        )
        return self._validate_and_execute(signal_id, signal, allow_pending=False)

    def _attach_scalp_levels(self, raw_text, channel, message_id):
        if not channel or not SignalParser.SL_RE.search(raw_text):
            return None
        rows = self._waiting_scalps(channel)
        if not rows:
            return None
        text = raw_text
        # A levels-only continuation can inherit exactly one unambiguous setup.
        bare = re.match(r"^\s*(?:ENTRY|ZONE|SL)\b", text, re.I)
        if bare and len(rows) == 1 and not re.search(r"\b(?:BUY|SELL|SHORT|LONG)\b", text, re.I):
            text = f"{rows[0]['direction']} {rows[0]['symbol']} {text}"
        try:
            signal = self.parser.parse(text, channel, message_id)
        except ValueError:
            return TradeResult(False, "Unclear scalp levels; protective stop retained")
        if text != raw_text:
            signal.symbol = rows[0]["symbol"]
        else:
            self._apply_symbol_mapping(signal)
        row = next((r for r in rows if r["symbol"] == signal.symbol
                    and r["direction"] == signal.direction), None)
        if row is None:
            return None
        if message_id != row["telegram_message_id"] and self.database.is_duplicate_signal(channel, message_id):
            return TradeResult(False, "Duplicate levels ignored")
        if message_id is not None and row["telegram_message_id"] is not None:
            if message_id < row["telegram_message_id"]:
                return TradeResult(False, "Ignoring levels older than the scalp")
        ticket = row["order_ticket"]
        position = next((p for p in self.mt5.app_positions() if p["ticket"] == ticket
                         and p["symbol"] == signal.symbol and is_app_magic(p["magic"])
                         and p["type"] == (0 if signal.direction == "BUY" else 1)), None)
        if not position:
            return TradeResult(False, "Scalp position unavailable; no replacement order")
        buy = signal.direction == "BUY"
        entry = float(position["price_open"])
        tick = self.mt5.symbol_tick(signal.symbol)
        if not tick or not signal.sl or not all(math.isfinite(v) for v in [signal.sl, *signal.tp_levels]):
            return TradeResult(False, "Invalid scalp quote or levels")
        live = float(tick["bid" if buy else "ask"])
        if not math.isfinite(live) or live <= 0:
            return TradeResult(False, "Invalid scalp quote")
        if (signal.sl >= live if buy else signal.sl <= live):
            return TradeResult(False, "Scalp SL already crossed; protective stop retained")
        tp1 = signal.tp
        touched = tp1_touched(signal.direction, live, tp1)
        # Never increase the risk used for sizing, or undo a trailing stop.
        tighter = max if buy else min
        sl = tighter(signal.sl, float(position["sl"] or signal.sl))
        if touched and (live > entry if buy else live < entry):
            sl = tighter(sl, entry)
        # One ticket has one broker TP. TP1 is exclusively a BE trigger.
        later = sorted({v for v in signal.tp_levels
                        if (v > max(entry, live, tp1) if buy else v < min(entry, live, tp1))},
                       reverse=not buy)
        tp = later[-1] if later else 0
        profile = self.database.get_channel_profile(channel)
        if profile and profile["disable_tp"]:
            tp = 0
        result = self.mt5.modify_position_sltp(ticket, sl, tp, tighten_only=True)
        if result.get("retcode") not in (self.mt5.SUCCESS_RETCODE, 10025):
            reason = f"Scalp modification failed: {result.get('comment')}"
            _notify("order_rejected", signal, live, reason)
            return TradeResult(False, reason)
        sl = result.get("applied_sl", sl)
        tp = result.get("applied_tp", tp)
        self.database.record_scalp_levels(row["id"], signal.tp_levels, sl, tp)
        if tp and len(later) > 1 and (self.risk.settings.get_bool("partial_close_enabled", False)
                                      or (profile and profile["execution_mode"] == "partial_close")):
            self._remember_partial(ticket, {
                "direction": signal.direction, "levels": later,
                "closed": set(), "initial_lot": position["volume"],
            })
        self._scalps.track_open(row["signal_id"], channel=channel, symbol=signal.symbol,
                                direction=signal.direction, tp1=tp1, tickets=[ticket])
        detail = f"Scalp #{ticket} updated: SL {sl:g}, TP1 breakeven {tp1:g}, exit TP {tp:g}"
        self.database.note_signal(row["signal_id"], detail)
        _notify("emit", "alert_order_filled", detail)
        self.database.log_signal(channel, message_id, raw_text, signal.summary(), live,
                                 detail, result["retcode"], ticket, None, "ignored")
        return TradeResult(True, detail, ticket=ticket)

    def _handle_scalp_heads_up(
        self, raw_text: str, channel: str | None, message_id: int | None
    ) -> TradeResult | None:
        parsed = parse_heads_up(raw_text)
        if parsed is None:
            return None
        direction, symbol = parsed
        if self.database.is_duplicate_signal(channel, message_id):
            return TradeResult(False, "Duplicate scalp heads-up ignored")
        if direction and symbol and channel:
            return self._instant_entry(raw_text, channel, message_id, direction, symbol)
        setup = self._scalps.remember_setup(
            channel, direction=direction, symbol=symbol, raw_text=raw_text
        )
        detail = (
            f"Scalp setup remembered for {channel or 'channel'}: "
            f"{direction or '?'} {symbol or '?'}; waiting for levels "
            f"(expires {setup.expires_at:%H:%M})"
        )
        self.database.log_signal(
            channel,
            message_id,
            raw_text,
            f"SCALP_SETUP {direction or ''} {symbol or ''}".strip(),
            None,
            detail,
            None,
            None,
            None,
            "ignored",
        )
        _notify(
            "scalp_setup",
            channel,
            direction,
            symbol,
            setup.expires_at,
            raw_text,
        )
        logger.info(detail)
        return TradeResult(False, detail)

    def _handle_scalp_management(
        self, raw_text: str, channel: str | None, message_id: int | None
    ) -> TradeResult | None:
        if not is_management_message(raw_text):
            return None
        moved = self.move_scalp_breakeven_for_channel(
            channel, reason="channel TP1/close/breakeven message"
        )
        if moved <= 0:
            # No open scalp for this channel — ignore as chatter.
            return None
        detail = (
            f"Scalp breakeven: moved SL to entry on {moved} position(s) "
            f"after channel follow-up"
        )
        self.database.log_signal(
            channel,
            message_id,
            raw_text,
            "SCALP_BE",
            None,
            detail,
            None,
            None,
            None,
            "ignored",
        )
        return TradeResult(True, detail)

    def _mark_scalp_signal(self, signal, raw_text: str, channel: str | None) -> None:
        setup = self._scalps.consume_setup(channel)
        hinted = is_scalp_levels_hint(raw_text)
        if setup is None and not hinted:
            return
        signal.is_scalp = True
        if setup and setup.direction and not signal.direction:
            signal.direction = setup.direction
        if setup and setup.symbol and signal.symbol in {"", "UNKNOWN"}:
            signal.symbol = setup.symbol

    def _reload_open_scalps(self) -> None:
        """Rebuild scalp tracking after restart from recent successful scalp signals."""
        if not self.mt5.connected:
            return
        try:
            open_tickets = {
                int(position.get("ticket") or 0)
                for position in self.mt5.app_positions()
                if is_app_magic(position.get("magic"))
            }
            rows = self.database.signals_for_tickets(open_tickets)
        except Exception:
            logger.exception("Could not restore scalp tracking")
            return
        self._scalps_loaded = True
        for row in rows:
            validation = str(row["validation_result"] or "")
            parsed = str(row["parsed_signal"] or "")
            if "[scalp]" not in validation and "[scalp]" not in parsed:
                continue
            if row["status"] not in {"success", "partial_success"}:
                continue
            signal_id = int(row["id"])
            trades = list(self.database.trades_for_signal(signal_id))
            tickets = [
                int(trade["order_ticket"])
                for trade in trades
                if trade["status"] == "success"
                and trade["order_ticket"]
                and int(trade["order_ticket"]) in open_tickets
            ]
            if not tickets:
                continue
            direction = str(trades[0]["direction"] if trades else "BUY")
            symbol = str(trades[0]["symbol"] if trades else row["parsed_signal"] or "")
            tps = sorted(
                {
                    float(trade["tp"])
                    for trade in trades
                    if trade["tp"] is not None
                },
                reverse=(direction.upper() == "SELL"),
            )
            if trades[0]["scalp_levels"] is not None:
                tps = json.loads(trades[0]["scalp_levels"])
            tp1 = tps[0] if tps else 0.0
            self._scalps.track_open(
                signal_id,
                channel=row["telegram_channel"],
                symbol=symbol,
                direction=direction,
                tp1=tp1,
                tickets=tickets,
            )

    def move_scalp_breakeven_for_channel(
        self, channel: str | None, *, reason: str
    ) -> int:
        """Move SL to entry on all open positions from this channel's scalps. Never closes."""
        moved = 0
        for item in self._scalps.open_for_channel(channel):
            moved += self._breakeven_scalp_trade(item, reason=reason)
        return moved

    def process_scalp_tp1_breakeven(self) -> list[TradeResult]:
        """When live price touches TP1, BE all legs of that scalp (keep them open)."""
        with self._message_lock:
            return self._check_scalp_targets()

    def _check_scalp_targets(self) -> list[TradeResult]:
        if not self._scalps_loaded:
            self._reload_open_scalps()
        results: list[TradeResult] = []
        for item in self._scalps.open_trades():
            if item.be_done or not item.tickets or item.tp1 <= 0:
                continue
            tick = self.mt5.symbol_tick(item.symbol)
            if not tick:
                continue
            live = float(tick["ask"] if item.direction.upper() == "SELL" else tick["bid"])
            if not tp1_touched(item.direction, live, item.tp1):
                continue
            count = self._breakeven_scalp_trade(
                item, reason=f"TP1 {item.tp1:g} touched at {live:g}"
            )
            if count:
                results.append(
                    TradeResult(
                        True,
                        f"Scalp BE on {count} position(s) after TP1 touch ({item.symbol})",
                    )
                )
        return results

    def _breakeven_scalp_trade(self, item, *, reason: str) -> int:
        from app.services.order_safety import prices_close as _prices_close

        positions = {
            int(position["ticket"]): position for position in self.mt5.app_positions()
        }
        moved = 0
        retry = False
        for ticket in list(item.tickets):
            position = positions.get(int(ticket))
            if not position:
                self._scalps.drop_ticket(ticket)
                continue
            if (not is_app_magic(position.get("magic")) or position["symbol"] != item.symbol
                    or position["type"] != (0 if item.direction == "BUY" else 1)):
                continue
            entry = float(position.get("price_open") or 0.0)
            sl = float(position.get("sl") or 0.0)
            tp = float(position.get("tp") or 0.0)
            is_buy = int(position.get("type") or 0) == 0
            already = (is_buy and sl >= entry and entry > 0) or (
                (not is_buy) and sl and entry > 0 and sl <= entry
            )
            if already or (entry > 0 and _prices_close(sl, entry)):
                continue
            result = self.mt5.modify_position_sltp(int(ticket), entry, tp, tighten_only=True)
            retcode = result.get("retcode")
            ok = retcode == self.mt5.SUCCESS_RETCODE or retcode == 10025
            if not ok or not _prices_close(float(result.get("applied_sl", entry)), entry):
                retry = True
                continue
            moved += 1
            applied = float(result.get("applied_sl", entry) or entry)
            self.database.update_trade_stops(int(ticket), applied, tp)
            _notify("breakeven_moved", position, applied)
            logger.info("Scalp BE ticket %s -> SL %s (%s)", ticket, applied, reason)
        if moved:
            if not retry:
                self._scalps.mark_be_done(item.signal_id)
            _notify(
                "scalp_breakeven",
                item.channel,
                item.symbol,
                item.direction,
                moved,
                reason,
            )
        return moved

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
        # Regex mode: require an explicit direction keyword (incl. LONG/SHORT).
        if not any(word in text for word in ("buy", "sell", "long", "short")):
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
    ) -> tuple[list[float] | None, str | None]:
        """Per-order lots so the whole signal risks risk_percent% at the SL.

        Returns (None, None) when percent sizing is off or the data needed to
        size is missing — the caller keeps the fixed-lot plan.
        Returns (None, reason) when the broker minimum would risk more than
        requested. That signal is skipped; it is not raised to volume_min.
        """
        try:
            pct = float(risk_settings.get("risk_percent", 0.0) or 0.0)
            if pct <= 0 or order_count <= 0:
                return None, None
            sl = float(signal.sl or 0.0)
            if sl <= 0 or live_price <= 0:
                return None, None
            sl_distance = abs(live_price - sl)
            if sl_distance <= 0:
                return None, None

            info = self.mt5.account_info()
            balance = float(info.get("balance", 0.0) or 0.0) if info else 0.0
            if balance <= 0:
                return None, None

            sym = self.mt5.symbol_info(signal.symbol)
            if not sym:
                return None, None
            tick_value = float(sym.get("trade_tick_value", 0.0) or 0.0)
            tick_size = float(sym.get("trade_tick_size", 0.0) or 0.0)
            if tick_value <= 0 or tick_size <= 0:
                return None, None
            value_per_unit = tick_value / tick_size

            volume_step = float(sym.get("volume_step", 0.01) or 0.01)
            volume_min = float(sym.get("volume_min", 0.01) or 0.01)
            volume_max = float(sym.get("volume_max", 0.0) or 0.0)
            max_lot = float(risk_settings.get("max_lot", 0.10) or 0.10)
            cap = min(volume_max, max_lot) if volume_max > 0 else max_lot

            risk_amount = balance * pct / 100.0
            per_order_risk = risk_amount / order_count
            raw_lot = per_order_risk / (sl_distance * value_per_unit)
            lot, reason = normalize_volume(
                raw_lot,
                volume_min,
                cap,
                volume_step,
                allow_raise_to_min=False,
            )
            if lot is None:
                minimum, min_reason = normalize_volume(
                    volume_min,
                    volume_min,
                    cap,
                    volume_step,
                    allow_raise_to_min=True,
                )
                if minimum is None:
                    return None, (
                        f"Skipped signal: minimum lot {volume_min:g} does not fit "
                        f"volume limits (max {cap:g}, step {volume_step:g}). {min_reason}"
                    )
                min_cost = minimum * sl_distance * value_per_unit
                return None, (
                    f"Skipped signal: minimum lot {minimum:g} would risk {min_cost:.2f} "
                    f"per order, above the {pct:g}% budget of {per_order_risk:.2f}"
                )
            actual = lot * sl_distance * value_per_unit
            if actual > per_order_risk + max(0.01, per_order_risk * 1e-6):
                return None, (
                    f"Skipped signal: snapped lot {lot:g} would risk {actual:.2f}, "
                    f"above the {pct:g}% budget of {per_order_risk:.2f}"
                )
            return [lot for _ in range(order_count)], None
        except Exception as exc:
            self.database.log_error("risk_sizing", str(exc))
            return None, None

    def _widen_stops_to_broker_rules(
        self, signal, live_price: float, tp_levels: list[float]
    ) -> tuple[list[float], str | None]:
        info = self.mt5.symbol_info(signal.symbol)
        if not info or live_price <= 0:
            return tp_levels, None
        distance = min_stop_distance(
            float(info.get("point") or 0),
            info.get("trade_stops_level"),
            info.get("trade_freeze_level"),
        )
        if distance <= 0:
            return tp_levels, None
        is_buy = signal.direction == "BUY"
        digits = int(info.get("digits") or 0)
        point = float(info.get("point") or 0)
        new_sl, _unused, sl_notes = adjust_sltp(
            is_buy=is_buy,
            price=live_price,
            sl=float(signal.sl or 0),
            tp=0,
            min_distance=distance,
            digits=digits,
            point=point,
        )
        new_levels: list[float] = []
        tp_notes: list[str] = []
        for level in tp_levels:
            _sl, new_tp, notes = adjust_sltp(
                is_buy=is_buy,
                price=live_price,
                sl=0,
                tp=float(level),
                min_distance=distance,
                digits=digits,
                point=point,
            )
            new_levels.append(new_tp if new_tp else float(level))
            tp_notes.extend(notes)
        notes = sl_notes + tp_notes
        if not notes:
            return tp_levels, None
        signal.sl = new_sl
        signal.tp_levels = list(new_levels)
        if new_levels:
            signal.tp = new_levels[0]
        summary = "; ".join(notes)
        logger.info("Broker stop level widened %s: %s", signal.symbol, summary)
        return new_levels, summary

    def _snap_lot_plan(
        self,
        symbol: str,
        lots: list[float],
        *,
        allow_raise_to_min: bool,
    ) -> tuple[list[float] | None, str | None]:
        """Snap every lot onto the symbol's volume step. None info keeps the plan."""
        info = self.mt5.symbol_info(symbol)
        if not info:
            return list(lots), None
        vmin = float(info.get("volume_min") or 0)
        vmax = float(info.get("volume_max") or 0)
        step = float(info.get("volume_step") or 0)
        snapped: list[float] = []
        notes: list[str] = []
        for lot in lots:
            normalized, reason = normalize_volume(
                lot, vmin, vmax, step, allow_raise_to_min=allow_raise_to_min
            )
            if normalized is None:
                return None, reason or f"Lot {lot:g} cannot be snapped for {symbol}"
            if abs(normalized - float(lot)) > 1e-9:
                notes.append(f"{float(lot):g}->{normalized:g}")
            snapped.append(normalized)
        if notes:
            logger.info("Snapped lots for %s: %s", symbol, ", ".join(notes))
        return snapped, None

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
                self._forget_partial(ticket)
                continue
            if not is_app_magic(position.get("magic")):
                logger.info(
                    "Partial close skipped ticket %s magic %s (copier magic is %s)",
                    ticket,
                    position.get("magic"),
                    APP_MAGIC,
                )
                continue
            current = float(position.get("price_current", 0.0))
            volume = float(position.get("volume", 0.0))
            remaining_levels = [
                level for index, level in enumerate(plan["levels"]) if index not in plan["closed"]
            ]
            if not remaining_levels:
                self._forget_partial(ticket)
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
                    _notify("partial_close", position, ticket, close_volume, level, plan["direction"])
                    results.append(
                        TradeResult(True, f"Partial close ticket {ticket} at TP {level:g}")
                    )
                else:
                    _notify("partial_close_failed", position, ticket, result)
                    results.append(
                        TradeResult(False, f"Partial close failed ticket {ticket}: {result.get('comment')}")
                    )
                break
            if len(plan["closed"]) >= len(plan["levels"]):
                self._forget_partial(ticket)
            else:
                self._remember_partial(ticket, plan)
        return results
