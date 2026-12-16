from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from app.services.news_calendar import currencies_for_symbol, high_impact_events
from app.services.order_safety import money_risk


@dataclass
class ValidationResult:
    ok: bool
    reason: str
    lot: float
    code: str = ""


class RiskManager:
    def __init__(self, settings_service, mt5_service, database):
        self.settings = settings_service
        self.mt5 = mt5_service
        self.database = database

    def validate(
        self,
        signal,
        live_price: float,
        order_count: int = 1,
        lot: float | None = None,
        tick: dict | None = None,
        lots: list[float] | None = None,
    ) -> ValidationResult:
        risk = self.settings.all_risk_settings()
        lot = risk["default_lot"] if lot is None else lot
        tp_levels = signal.tp_levels or [signal.tp]
        # Only the protected heads-up order has no broker target yet.
        if getattr(signal, "instant_scalp", False) and signal.is_scalp and tp_levels == [0]:
            tp_levels = []

        if risk["kill_switch"]:
            return ValidationResult(False, "Kill switch is enabled", lot)
        if risk["session_filter_enabled"] and not self._inside_session(
            risk["session_start"], risk["session_end"]
        ):
            return ValidationResult(False, "Outside allowed trading session", lot)
        if risk["news_filter_enabled"]:
            news_reason = self._news_blackout_reason(
                risk["news_pause_minutes_before"],
                risk["news_pause_minutes_after"],
                signal.symbol,
            )
            if news_reason:
                return ValidationResult(False, news_reason, lot)
        if tick and risk["max_spread"] > 0:
            spread = abs(float(tick.get("ask", 0.0)) - float(tick.get("bid", 0.0)))
            if spread > risk["max_spread"]:
                return ValidationResult(
                    False,
                    f"Spread {spread:g} exceeds max spread {risk['max_spread']:g}",
                    lot,
                )
        if lot <= 0:
            return ValidationResult(False, "Default lot must be greater than zero", lot)
        if lot > risk["max_lot"]:
            return ValidationResult(False, "Default lot exceeds max lot setting", lot)
        if risk["execute_one_signal_per_symbol"]:
            for position in self.mt5.open_positions():
                if position.get("symbol") == signal.symbol:
                    return ValidationResult(
                        False,
                        f"One-signal-per-symbol is enabled and {signal.symbol} already has an open position",
                        lot,
                    )
        if risk["max_open_trades"] >= 0:
            open_count = self.mt5.open_positions_count()
            projected_count = open_count + order_count
            if projected_count > risk["max_open_trades"]:
                return ValidationResult(
                    False,
                    f"Max open trades would be exceeded ({open_count} open + {order_count} new > {risk['max_open_trades']})",
                    lot,
                )
        if risk["daily_loss_limit"] > 0:
            pnl = self._today_pnl()
            if pnl <= -abs(risk["daily_loss_limit"]):
                reason = "Daily loss limit reached"
                self._alert_once_today(
                    "alert_daily_loss",
                    f"Daily loss limit reached ({pnl:.2f}). No new trades until tomorrow.",
                )
                return ValidationResult(False, reason, lot)
        # Drawdown auto-pause: stop taking new signals for the rest of the day
        # once today's realised loss exceeds N% of the account balance.
        if risk.get("drawdown_pause_percent", 0.0) > 0:
            info = self.mt5.account_info()
            balance = float(info.get("balance", 0.0) or 0.0) if info else 0.0
            if balance > 0:
                pnl = self._today_pnl()
                limit = balance * risk["drawdown_pause_percent"] / 100.0
                if pnl <= -limit:
                    reason = (
                        f"Drawdown pause: today's loss {pnl:.2f} exceeds "
                        f"{risk['drawdown_pause_percent']:g}% of balance ({balance:.2f}). "
                        "No new trades until tomorrow."
                    )
                    self._alert_once_today("alert_drawdown", reason)
                    return ValidationResult(False, reason, lot)
        sized_lots = list(lots) if lots else [lot]
        exposure_reason = self._symbol_exposure_block(signal, sized_lots, risk)
        if exposure_reason:
            return ValidationResult(False, exposure_reason, lot)
        daily_risk_reason = self._daily_risk_block(signal, live_price, sized_lots, risk)
        if daily_risk_reason:
            return ValidationResult(False, daily_risk_reason, lot)
        if risk["demo_mode"] and not self.mt5.is_demo_account():
            return ValidationResult(
                False,
                "Demo mode is enabled, but the connected MT5 account does not look like a demo account",
                lot,
            )
        if signal.sl <= 0 or any(tp <= 0 for tp in tp_levels):
            return ValidationResult(False, "SL and TP must be positive numbers", lot)
        chased = False
        if signal.entry_low is not None and signal.entry_high is not None:
            if not signal.entry_low <= live_price <= signal.entry_high:
                # How far past the entry zone has price moved?
                if live_price < signal.entry_low:
                    outside = signal.entry_low - live_price
                else:
                    outside = live_price - signal.entry_high
                chase = risk.get("entry_chase_max", 0.0)
                if chase <= 0 or outside > chase:
                    # Too far (or chasing disabled) — wait for price to return.
                    return ValidationResult(
                        False,
                        f"Live price {live_price:g} is outside message entry range {signal.entry_low:g}-{signal.entry_high:g}",
                        lot,
                        "entry_range",
                    )
                # Within chase tolerance — take a market entry now. The SL/TP
                # checks below are the safety net: if price has already passed
                # the SL or a TP, the trade is rejected (never chase a doomed entry).
                chased = True

        if signal.direction == "BUY":
            if signal.sl >= live_price:
                return ValidationResult(False, "BUY SL must be below live ask price", lot)
            if risk["min_sl_distance"] > 0 and live_price - signal.sl < risk["min_sl_distance"]:
                return ValidationResult(False, "BUY SL distance is too small", lot)
            invalid_tps = [tp for tp in tp_levels if tp <= live_price]
            if invalid_tps:
                return ValidationResult(
                    False,
                    f"BUY TP must be above live ask price; invalid TP levels: {self._format_levels(invalid_tps)}",
                    lot,
                )
            if risk["min_tp_distance"] > 0:
                close_tps = [tp for tp in tp_levels if tp - live_price < risk["min_tp_distance"]]
                if close_tps:
                    return ValidationResult(False, "BUY TP distance is too small", lot)
        elif signal.direction == "SELL":
            if signal.sl <= live_price:
                return ValidationResult(False, "SELL SL must be above live bid price", lot)
            if risk["min_sl_distance"] > 0 and signal.sl - live_price < risk["min_sl_distance"]:
                return ValidationResult(False, "SELL SL distance is too small", lot)
            invalid_tps = [tp for tp in tp_levels if tp >= live_price]
            if invalid_tps:
                return ValidationResult(
                    False,
                    f"SELL TP must be below live bid price; invalid TP levels: {self._format_levels(invalid_tps)}",
                    lot,
                )
            if risk["min_tp_distance"] > 0:
                close_tps = [tp for tp in tp_levels if live_price - tp < risk["min_tp_distance"]]
                if close_tps:
                    return ValidationResult(False, "SELL TP distance is too small", lot)
        else:
            return ValidationResult(False, "Direction must be BUY or SELL", lot)

        if signal.entry_low is not None and signal.entry_high is not None:
            if chased:
                return ValidationResult(
                    True,
                    f"Validation passed; chased market entry at {live_price:g} "
                    f"(outside range {signal.entry_low:g}-{signal.entry_high:g}, within tolerance)",
                    lot,
                )
            return ValidationResult(
                True,
                f"Validation passed; live price is inside entry range {signal.entry_low:g}-{signal.entry_high:g}",
                lot,
            )
        return ValidationResult(True, "Validation passed", lot)

    @staticmethod
    def _format_levels(levels: list[float]) -> str:
        return ", ".join(f"{level:g}" for level in levels)

    @staticmethod
    def _inside_session(start_text: str, end_text: str) -> bool:
        try:
            start = time.fromisoformat(start_text)
            end = time.fromisoformat(end_text)
        except ValueError:
            return True
        now = datetime.now().time()
        if start <= end:
            return start <= now <= end
        return now >= start or now <= end

    def _today_pnl(self) -> float:
        """Live copier P/L: today's magic-filtered deals plus open floating profit.

        The local database is only a fallback when MetaTrader cannot be read.
        Mixing it with min() made a lagged or unmatched history row block or
        release the gate for the wrong reason.
        """
        try:
            live = self.mt5.live_app_pnl()
        except Exception:
            live = None
        if live is None:
            return self.database.todays_local_pnl()
        return live

    def _symbol_exposure_block(self, signal, lots: list[float], risk: dict) -> str | None:
        cap = float(risk.get("max_symbol_lots") or 0.0)
        if cap <= 0:
            return None
        open_lots = 0.0
        for position in self.mt5.app_positions():
            if position.get("symbol") == signal.symbol:
                open_lots += float(position.get("volume") or 0.0)
        adding = sum(float(item) for item in lots)
        if open_lots + adding > cap + 1e-9:
            return (
                f"Max lots for {signal.symbol} would be exceeded: "
                f"{open_lots:g} open + {adding:g} new > {cap:g}"
            )
        return None

    def _daily_risk_block(self, signal, live_price: float, lots: list[float], risk: dict) -> str | None:
        cap = float(risk.get("max_daily_risk") or 0.0)
        if cap <= 0:
            return None
        cache: dict[str, tuple[float, float] | None] = {}

        def priced(symbol: str, entry: float, sl: float, lot: float) -> float | None:
            if symbol not in cache:
                info = self.mt5.symbol_info(symbol)
                if not info:
                    cache[symbol] = None
                else:
                    cache[symbol] = (
                        float(info.get("trade_tick_value") or 0.0),
                        float(info.get("trade_tick_size") or 0.0),
                    )
            spec = cache[symbol]
            if spec is None:
                return None
            return money_risk(entry, sl, lot, spec[0], spec[1])

        new_risk = 0.0
        for lot in lots:
            part = priced(signal.symbol, live_price, float(signal.sl or 0.0), float(lot))
            if part is None:
                return (
                    "Max daily risk is on, but this signal's stop risk could not be "
                    f"priced for {signal.symbol}"
                )
            new_risk += part
        used = 0.0
        for trade in self.database.trades_opened_on(date.today()):
            part = priced(
                trade["symbol"],
                float(trade["entry"] or 0.0),
                float(trade["sl"] or 0.0),
                float(trade["lot"] or 0.0),
            )
            if part is None:
                return (
                    "Max daily risk is on, but an earlier trade on "
                    f"{trade['symbol']} could not be priced"
                )
            used += part
        if used + new_risk > cap + 1e-6:
            return (
                f"Max daily risk would be exceeded: {used:.2f} already risked today + "
                f"{new_risk:.2f} for this signal > {cap:.2f}"
            )
        return None

    def _alert_once_today(self, key: str, message: str) -> None:
        today = date.today().isoformat()
        if self.database.get_setting(key) == today:
            return
        self.database.set_setting(key, today)
        from app.services.alerts import emit
        if key == "alert_drawdown":
            emit("alert_drawdown", f"🚨 Drawdown limit\n{message}", dedupe_key=key)
        else:
            emit("alert_daily_loss", f"🚨 Daily loss limit\n{message}", dedupe_key=key)

    def _news_blackout_reason(
        self, before_minutes: int, after_minutes: int, symbol: str = ""
    ) -> str | None:
        now = datetime.now()
        for row in self.database.list_news_windows(enabled_only=True):
            try:
                starts_at = datetime.fromisoformat(row["starts_at"])
                ends_at = datetime.fromisoformat(row["ends_at"])
            except ValueError:
                continue
            starts_at = starts_at.replace(tzinfo=None)
            ends_at = ends_at.replace(tzinfo=None)
            window_start = starts_at - timedelta(minutes=before_minutes)
            window_end = ends_at + timedelta(minutes=after_minutes)
            if window_start <= now <= window_end:
                return f"News filter active: {row['title']}"
        try:
            for title, moment in high_impact_events(currencies_for_symbol(symbol)):
                window_start = moment - timedelta(minutes=before_minutes)
                window_end = moment + timedelta(minutes=after_minutes)
                if window_start <= now <= window_end:
                    return f"News filter active: {title}"
        except Exception:
            return None
        return None
