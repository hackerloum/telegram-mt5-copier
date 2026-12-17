"""One durable, independently managed scalp per channel. Caller serializes events."""
import math
import re
import time

from app.models.signal import Signal
from app.models.trade_result import TradeResult
from app.services.order_safety import is_app_magic, min_stop_distance, normalize_volume, snap_up
from app.services.scalp import SCALP_ORDER_COMMENT, is_management_message, parse_heads_up
from app.services.scalp_policy import Plan, policy


def account_key(info):
    return f"{info['server']}/{info['login']}"


def positive(*values):
    return all(v is not None and math.isfinite(v) and v > 0 for v in values)


class SmartScalping:
    def __init__(self, db, mt5, risk, parser, notify, clock=time.time):
        self.db, self.mt5, self.risk = db, mt5, risk
        self.parser, self.notify, self.clock = parser, notify, clock
        self.active = {p.channel: p for p in map(Plan.model_validate_json, db.smart_states())}

    def report(self, plan, reason, ok=True):
        text = f"Smart scalp · {plan.channel} · {plan.symbol} {plan.direction} · {reason}"
        if plan.last_reason != reason:
            plan.last_reason = reason
            self.db.store_smart(plan)
            self.db.note_signal(plan.signal_id, reason)
            if plan.config.reports and policy(self.db).reports:
                self.notify("emit", "alert_order_filled" if ok else "alert_order_failed", text)
        return TradeResult(ok, text)

    def handle(self, raw, channel, mid):
        cfg = policy(self.db)
        if not channel or mid is None:
            if cfg.enabled and parse_heads_up(raw):
                return TradeResult(False, "Smart scalp needs a channel and message ID")
            return None
        plan = self.active.get(channel)
        if not cfg.enabled and not plan:
            return None
        heads = parse_heads_up(raw)
        if heads:
            # Edits and reconnects can replay the same Telegram ID. Do not
            # turn an earlier rejection into an "active trade" notification.
            if self.db.is_duplicate_signal(channel, mid) or (plan and mid <= plan.message_id):
                return TradeResult(False, "Duplicate or stale scalp heads-up")
            if plan and plan.pending_send:
                return self.report(plan, "Unconfirmed order, verify fills in MT5", False)
            if plan and plan.tickets:
                return self.report(plan, "Another heads-up ignored while managing this scalp", False)
            if plan:
                # The zero-fill record only guards against late levels.
                plan.finished = True
                self.db.store_smart(plan)
                self.active.pop(channel)
                if not cfg.enabled:
                    return None
            side, symbol = heads
            if not symbol:
                return TradeResult(False, "Smart scalp needs an explicit symbol")
            return self.start(cfg, raw, channel, mid, side, symbol)
        if not plan:
            return None
        if mid < plan.message_id:
            return TradeResult(False, "Ignoring stale message during active scalp")
        management = is_management_message(raw)
        if management or re.search(
            r"\b(?:cancel|void|invalidated|close (?:all|now|our trade|the trade|positions?))\b", raw, re.I
        ):
            plan.frozen = True
            if management or plan.config.close_instruction == "protect":
                plan.be = True
            self.db.store_smart(plan)
            self.poll(plan, False)
            return self.report(plan, "Channel instruction received, additions stopped")
        if not self.parser.SL_RE.search(raw):
            if re.search(r"\b(?:BUY|SELL|SHORT|LONG)\b", raw, re.I):
                return self.report(plan, "Waiting for complete SL and targets", False)
            return None
        text = raw
        bare = re.match(r"^\s*(?:ENTRY|ZONE|SL)\b", raw, re.I) and not re.search(
            r"\b(?:BUY|SELL|SHORT|LONG)\b", raw, re.I)
        if bare:
            text = f"{plan.direction} {plan.symbol} {raw}"
        try:
            sig = self.parser.parse(text, channel, mid)
        except ValueError:
            return self.report(plan, "Incomplete levels, retaining protection", False)
        symbol = plan.symbol if bare else self.db.mapped_symbol(sig.symbol) or sig.symbol
        if symbol != plan.symbol or sig.direction != plan.direction:
            return None
        if not plan.tickets and not plan.pending_send:
            self.db.log_signal(channel, mid, raw, sig.summary(), None, "Scalp entry was blocked",
                               None, None, None, "ignored")
            return self.report(plan, "Entry was blocked, no replacement orders", False)
        if plan.levels or plan.finished or (mid != plan.message_id and self.db.is_duplicate_signal(channel, mid)):
            return TradeResult(False, "Repeated scalp levels ignored")
        if (not positive(sig.sl, *sig.tp_levels) or plan.sign * (sig.tp - sig.sl) <= 0
                or (sig.entry_low is not None and (not positive(sig.entry_low, sig.entry_high)
                    or plan.sign * (sig.tp - (sig.entry_high if plan.sign > 0 else sig.entry_low)) <= 0))):
            return self.report(plan, "Invalid levels, retaining protection", False)
        plan.levels = sig.tp_levels
        plan.low, plan.high = sig.entry_low, sig.entry_high
        plan.last_levels_id = mid
        plan.sl = self.tighter(plan, plan.sl, sig.sl)
        # A late levels edit must not grant a fresh entry window.
        if self.clock() - plan.started >= plan.config.wait_minutes * 60:
            plan.frozen = True
        self.db.store_smart(plan)
        self.db.log_signal(channel, mid, raw, sig.summary(), None, "Smart scalp levels",
                           None, None, None, "ignored")
        self.report(plan, f"Received {len(plan.levels)} targets, TP1 {sig.tp:g} protects all legs")
        return self.poll(plan, cfg.enabled) or TradeResult(True, "Levels saved")

    @staticmethod
    def tighter(plan, a, b):
        return max(a, b) if plan.sign > 0 else min(a, b)

    def start(self, cfg, raw, channel, mid, side, symbol):
        mapped = self.db.mapped_symbol(symbol) or symbol
        sid = self.db.log_signal(channel, mid, raw, f"Smart {side} {mapped}", None,
                                 "Checking smart scalp", None, None, None, "pending")

        def reject(reason):
            # Consume the later matching levels even if the account or quote
            # was unavailable. They must not start an ordinary second trade.
            blocked = Plan(channel=channel, symbol=mapped, direction=side, account="",
                           signal_id=sid, message_id=mid, started=self.clock(), config=cfg,
                           budget=0, sl=0, distance=0, frozen=True, last_reason=reason)
            self.active[channel] = blocked
            self.db.store_smart(blocked)
            self.db.update_signal_result(sid, None, reason, None, None, reason, "failed")
            if cfg.reports:
                self.notify("risk_skipped", channel, raw, reason)
            return TradeResult(False, reason)

        if not self.mt5.connected and not self.mt5.initialize():
            return reject("MT5 unavailable")
        account = self.mt5.account_info()
        if not account or account.get("margin_mode") != 2 or not account.get("login") or not account.get("server"):
            return reject("Smart Scalping requires an MT5 hedging account")
        tick, spec = self.mt5.symbol_tick(mapped), self.mt5.symbol_info(mapped)
        if not tick or not spec or not positive(tick.get("ask"), tick.get("bid"), account["balance"]):
            return reject("Missing quote, account or symbol data")
        price = tick["ask" if side == "BUY" else "bid"]
        atr = self.mt5.atr(mapped)
        distance = atr * cfg.atr_multiple if positive(atr) else price * 0.0025
        distance = max(distance, 5 if symbol.startswith("XAU") else 0,
                       self.minimum(spec) + tick["ask"] - tick["bid"])
        sl = round(price + (-distance if side == "BUY" else distance), spec["digits"])
        pct = self.percent(cfg)
        plan = Plan(channel=channel, symbol=mapped, direction=side, account=account_key(account),
                    signal_id=sid, message_id=mid, started=self.clock(), config=cfg,
                    budget=account["balance"] * pct / 100, sl=sl, distance=distance,
                    adaptive_minimum=True)
        self.active[channel] = plan
        self.db.store_smart(plan)
        reason = ""
        for _ in range(cfg.initial):
            reason = self.enter(plan, initial=True)
            if reason:
                plan.frozen = True
                break
        count = len(plan.tickets)
        # Keep a short tombstone even on rejection so a follow-up cannot
        # fall through to ordinary copying and bypass this decision.
        if not count:
            plan.frozen = True
        detail = f"Opened {count}/{cfg.initial} initial legs, SL {sl:g}"
        if reason:
            detail += f" · {reason}"
        self.db.update_signal_result(sid, price, detail, None, None, reason or None,
                                     "success" if count else "failed")
        return self.report(plan, detail, bool(count))

    def percent(self, cfg):
        global_pct = self.risk.settings.get_float("risk_percent")
        return min(cfg.risk_pct, global_pct) if global_pct > 0 else cfg.risk_pct

    @staticmethod
    def minimum(spec):
        return min_stop_distance(spec["point"], spec.get("trade_stops_level"),
                                 spec.get("trade_freeze_level"))

    def losses(self, plan):
        deals = self.mt5.smart_deals()
        if deals is None:
            return plan.config.max_losses
        count = 0
        for d in reversed(deals):
            if not is_app_magic(d.get("magic")) or d.get("entry") not in (1, 3):
                continue
            if sum(d.get(k, 0) for k in ("profit", "swap", "commission", "fee")) >= 0:
                break
            count += 1
        return count

    def owned(self, plan, rows):
        return [p for p in rows if p["ticket"] in plan.tickets and is_app_magic(p["magic"])
                and p["symbol"] == plan.symbol and p["type"] == (0 if plan.sign > 0 else 1)]

    def enter(self, plan, initial=False):
        """Size one leg against both the planned share and remaining stop risk."""
        cfg = policy(self.db)
        account = self.mt5.account_info()
        if (not cfg.enabled or not account or account_key(account) != plan.account
                or account.get("margin_mode") != 2):
            return "Disabled or account changed"
        profile = self.db.get_channel_profile(plan.channel)
        if not profile or not profile["enabled"] or profile["disable_sl"] or profile["reverse_signal"]:
            return "Channel unavailable, reversed or missing SL protection"
        rows = self.mt5.smart_positions()
        if rows is None:
            return "Position snapshot unavailable"
        owned = self.owned(plan, rows)
        if len(owned) != len(plan.tickets) or plan.pending_send:
            return "Fill missing or unconfirmed"
        settings = self.risk.settings.all_risk_settings()
        if settings["demo_mode"] and account.get("trade_mode") != 0:
            return "Demo mode requires a confirmed demo account"
        if settings["max_open_trades"] >= 0 and len(rows) >= settings["max_open_trades"]:
            return "Max open trades reached"
        if len(plan.tickets) >= min(cfg.maximum, plan.config.maximum):
            return "Scalp cap reached"
        if self.losses(plan) >= min(cfg.max_losses, plan.config.max_losses):
            return "Consecutive loss limit reached"
        spec = self.mt5.symbol_info(plan.symbol)
        tick = self.mt5.symbol_tick(plan.symbol)
        if not spec or not tick or not positive(tick.get("bid"), tick.get("ask"), plan.sl):
            return "Invalid quote or stop"
        price, live = (tick["ask"], tick["bid"]) if plan.sign > 0 else (tick["bid"], tick["ask"])
        spread = tick["ask"] - tick["bid"]
        if spread < 0 or spread > plan.distance * min(cfg.spread_pct, plan.config.spread_pct) / 100:
            return "Spread outside smart limit"
        if plan.sign * (live - plan.sl) <= self.minimum(spec):
            return "Stop crossed or inside broker minimum"
        if initial and owned and any(plan.sign * (price - p["price_open"]) < 0 for p in owned):
            return "Price moved against the initial fill"
        if not initial:
            frames = self.mt5.smart_frames(plan.symbol) if plan.config.momentum else {}
            block = plan.add_block(live, price, owned, frames)
            if block:
                return block
        tp = plan.target(len(plan.tickets))
        if tp and (profile["disable_tp"] or plan.sign * (tp - price) <= self.minimum(spec)):
            return "Exit disabled or no longer reachable"
        tick_value = spec.get("trade_tick_value_loss") or spec.get("trade_tick_value")
        if not positive(tick_value, spec.get("trade_tick_size"), spec.get("volume_min"),
                        spec.get("volume_step"), account.get("balance")):
            return "Cannot price stop risk"
        factor = tick_value / spec["trade_tick_size"]
        budget = min(plan.budget, account["balance"] * self.percent(cfg) / 100)
        if any(not positive(p["sl"], p["volume"], p["price_open"]) for p in owned):
            return "Missing position protection"
        used = sum(max(0, plan.sign * (p["price_open"] - p["sl"])) * factor * p["volume"]
                   for p in owned)
        remaining = max(0.0, budget - used)
        risk_per_lot = abs(price - plan.sl) * factor
        if not positive(risk_per_lot, budget, spec.get("volume_max")):
            return "Cannot price stop risk"
        minimum = snap_up(spec["volume_min"], spec["volume_step"])
        limit = min(settings["max_lot"], profile["lot_override"] or settings["default_lot"],
                    spec["volume_max"])
        if plan.adaptive_minimum:
            # Smart entries have their own default, independent of larger
            # regular copier lots. A lower cap always wins.
            limit = min(limit, plan.config.lot_per_position, cfg.lot_per_position)
        if limit < minimum:
            return f"Lot cap {limit:g} is below broker minimum {minimum:g}"
        # Reserve equal shares normally. If a share is smaller than the
        # minimum, fund exactly one minimum from unused slots, never more.
        share = budget / plan.config.maximum
        minimum_cost = minimum * risk_per_lot
        if plan.adaptive_minimum:
            share = max(share, minimum_cost)
        allocation = min(share, remaining)
        if minimum_cost > allocation + 1e-9:
            currency = account.get("currency") or "account units"
            return (f"Risk budget too small: {minimum:g} lot needs {minimum_cost:.4g} {currency} "
                    f"at this SL, available {allocation:.4g} of {budget:.4g} "
                    f"({100 * budget / account['balance']:.4g}% of balance)")
        volume, error = normalize_volume(
            min(limit, allocation / risk_per_lot),
            spec["volume_min"], spec["volume_max"], spec["volume_step"], allow_raise_to_min=False)
        if not volume or volume > limit or volume * risk_per_lot > allocation + 1e-9:
            return f"Cannot size within stop budget: {error or 'volume exceeds limit'}"
        sig = Signal("Smart scalp", plan.direction, plan.symbol, plan.sl, tp,
                     source_channel=plan.channel, is_scalp=True, instant_scalp=True)
        check = self.risk.validate(sig, price, lot=volume, tick=tick, lots=[volume])
        if not check.ok:
            return check.reason
        # Check again after potentially slow news and history requests.
        fresh = self.mt5.symbol_tick(plan.symbol)
        if not fresh or (tick["bid"], tick["ask"]) != (fresh["bid"], fresh["ask"]):
            return "Quote changed during checks"
        if "time" in fresh and abs(self.clock() - fresh["time"]) > 30:
            return "Stale market quote"
        if self.risk.settings.get_bool("kill_switch") or not policy(self.db).enabled:
            return "Entries disabled"
        if not initial and self.clock() - plan.started >= min(cfg.wait_minutes, plan.config.wait_minutes) * 60:
            return "Entry window closed"
        if initial and self.clock() - plan.started > 30:
            return "Initial signal stale"
        plan.pending_send = True
        self.db.store_smart(plan)
        result = self.mt5.order_send_market(plan.symbol, plan.direction, volume, plan.sl,
                                            tp, price, comment=SCALP_ORDER_COMMENT, strict_price=True)
        ticket = result.get("order")
        code = result.get("retcode")
        if not ticket or code not in (self.mt5.SUCCESS_RETCODE, 10010):
            plan.pending_send = code in (None, 10008, 10012, 10009, 10010)
            plan.frozen = True
            self.db.store_smart(plan)
            return f"Order blocked, verify fills in MT5: {result.get('comment')}"
        if int(ticket) in plan.tickets:
            plan.frozen = True
            self.db.store_smart(plan)
            return "Unexpected duplicate ticket, verify positions in MT5"
        plan.tickets.append(int(ticket))
        plan.pending_send = False
        plan.last_add = self.clock()
        self.db.store_smart(plan)
        self.db.log_trade(plan.signal_id, plan.symbol, plan.direction, result.get("volume") or volume,
                          result.get("price") or price, plan.sl, tp, code, ticket, "success")
        return "Partial fill, no further entries" if code == 10010 else ""

    def poll(self, plan, allow_add):
        """Maintain exits even when additions or the Telegram listener are off."""
        cfg = policy(self.db)
        if not plan.tickets and not plan.pending_send:
            if self.clock() - plan.started >= 900:
                plan.finished = True
                self.active.pop(plan.channel, None)
                self.db.store_smart(plan)
            return None
        info = self.mt5.account_info()
        if not info or account_key(info) != plan.account:
            return self.report(plan, "Account mismatch, check positions in MT5", False)
        rows = self.mt5.smart_positions()
        if rows is None:
            return self.report(plan, "MT5 position snapshot unavailable", False)
        legs = self.owned(plan, rows)
        age = self.clock() - plan.started
        if plan.pending_send or len(legs) < len(plan.tickets):
            plan.frozen = True
        if not legs:
            if plan.pending_send:
                return self.report(plan, "Unconfirmed order, check MT5 before resuming", False)
            if age > 900 or plan.levels:
                plan.finished = True
                self.active.pop(plan.channel, None)
            self.db.store_smart(plan)
            return self.report(plan, "No open legs, no replacement orders")
        expired = age >= 60 * min(cfg.wait_minutes, plan.config.wait_minutes)
        if (expired or not cfg.enabled or not cfg.additions
                or self.risk.settings.get_bool("kill_switch")):
            plan.frozen = True
        tick = self.mt5.symbol_tick(plan.symbol)
        if not tick or not positive(tick.get("bid"), tick.get("ask")):
            return self.report(plan, "No valid quote", False)
        live = tick["bid" if plan.sign > 0 else "ask"]
        if plan.levels and plan.sign * (live - plan.levels[0]) >= 0:
            plan.be = True
            plan.frozen = True
        if plan.sign * (live - plan.sl) <= 0:
            plan.frozen = True
            self.db.store_smart(plan)
            return self.report(plan, "SL crossed, additions stopped, verify broker protection", False)
        self.db.store_smart(plan)
        changed = 0
        failed = False
        atr = self.mt5.atr(plan.symbol) if plan.be and plan.config.trailing and cfg.trailing else None
        profile = self.db.get_channel_profile(plan.channel)
        for p in legs:
            ticket = p["ticket"]
            entry = p["price_open"]
            sl = self.tighter(plan, p["sl"] or plan.sl, plan.sl)
            if plan.be and plan.sign * (live - entry) > 0:
                sl = self.tighter(plan, sl, entry)
                if positive(atr) and plan.sign * (p["sl"] - entry) >= 0 and p["sl"]:
                    sl = self.tighter(plan, sl, live - plan.sign * atr * plan.config.atr_multiple)
            tp = p["tp"]
            target = plan.target(plan.tickets.index(ticket))
            if target and plan.sign * (target - live) > 0 and not (profile and profile["disable_tp"]):
                tp = target
            if sl == p["sl"] and tp == p["tp"]:
                continue
            result = self.mt5.modify_position_sltp(ticket, sl, tp, tighten_only=True)
            if result.get("retcode") not in (self.mt5.SUCCESS_RETCODE, 10025):
                failed = True
                continue
            applied = result.get("applied_sl", sl)
            self.db.update_trade_stops(ticket, applied, result.get("applied_tp", tp))
            if plan.be and plan.sign * (applied - entry) < 0:
                failed = True
            changed += 1
        if failed:
            return self.report(plan, "SL/TP update incomplete, retrying before any additions", False)
        if plan.be:
            pending = any(plan.sign * (live - p["price_open"]) <= 0 for p in legs)
            if pending:
                return self.report(plan, "Breakeven requested, waiting for profitable prices", False)
            return self.report(plan, f"Breakeven protection active on {len(legs)} legs, additions stopped")
        if plan.frozen or not plan.config.additions:
            return self.report(plan, "Entry window closed, managing existing stops and exits")
        if not plan.levels:
            return None
        cap = min(len(set(plan.levels)), cfg.maximum, plan.config.maximum)
        if len(plan.tickets) >= cap:
            return self.report(plan, f"Managing {len(legs)} legs, target count or cap reached")
        if not allow_add or self.clock() - plan.last_add < 5:
            if changed:
                return self.report(plan, f"Updated {changed} legs, monitoring for confirmation")
            return None
        reason = self.enter(plan)
        if reason:
            if reason.startswith(("Partial fill", "Consecutive loss", "Daily loss", "Kill switch")):
                plan.frozen = True
                self.db.store_smart(plan)
            return self.report(plan, reason, False)
        return self.report(plan, f"Added one protected leg, {len(plan.tickets)}/{cap} open")
