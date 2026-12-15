"""Pure order checks shared by execution and tests. No MetaTrader5 import."""

from __future__ import annotations

import math

APP_MAGIC = 20260529

# Requote, price changed, off quotes. One fresh-price retry is enough.
RETRY_RETCODES = {10004, 10020, 10021}

RETCODE_NAMES = {
    10004: "REQUOTE",
    10006: "REJECT",
    10008: "PLACED",
    10009: "DONE",
    10010: "DONE_PARTIAL",
    10013: "INVALID_REQUEST",
    10014: "INVALID_VOLUME",
    10015: "INVALID_PRICE",
    10016: "INVALID_STOPS",
    10017: "TRADE_DISABLED",
    10018: "MARKET_CLOSED",
    10019: "NO_MONEY",
    10020: "PRICE_CHANGED",
    10021: "PRICE_OFF",
    10025: "NO_CHANGES",
    10027: "CLIENT_DISABLES_AT",
    10029: "FROZEN",
    10030: "INVALID_FILL",
    10031: "CONNECTION",
}


def is_app_magic(magic: object) -> bool:
    try:
        return int(magic or 0) == APP_MAGIC
    except (TypeError, ValueError):
        return False


def describe_retcode(code: object) -> str:
    if code is None:
        return "none"
    try:
        number = int(code)
    except (TypeError, ValueError):
        return str(code)
    name = RETCODE_NAMES.get(number, "")
    return f"{number} {name}".strip()


def step_decimals(step: float) -> int:
    if step <= 0:
        return 2
    text = f"{step:.8f}".rstrip("0").rstrip(".")
    if "." not in text:
        return 0
    return len(text.split(".")[1])


def snap_down(lot: float, step: float) -> float:
    """Largest volume on `step` that does not exceed `lot`."""
    if step <= 0:
        return float(lot)
    decimals = step_decimals(step)
    steps = math.floor((float(lot) + step * 1e-8) / step)
    if steps < 0:
        steps = 0
    return round(steps * step, decimals)


def snap_up(lot: float, step: float) -> float:
    if step <= 0:
        return float(lot)
    decimals = step_decimals(step)
    steps = math.ceil((float(lot) - step * 1e-8) / step)
    if steps < 0:
        steps = 0
    return round(steps * step, decimals)


def normalize_volume(
    lot: float,
    volume_min: float,
    volume_max: float,
    volume_step: float,
    *,
    allow_raise_to_min: bool,
) -> tuple[float | None, str]:
    """Snap a lot to the broker step and clamp it to min/max.

    When `allow_raise_to_min` is false, a size below the minimum is rejected
    instead of being raised. Risk-percent sizing uses that so the order cannot
    risk more than the requested percent.
    """
    try:
        lot = float(lot)
    except (TypeError, ValueError):
        return None, "lot is not a number"
    if lot <= 0:
        return None, f"lot {lot:g} is not positive"

    step = float(volume_step or 0)
    vmin = float(volume_min or 0)
    vmax = float(volume_max or 0)
    if step <= 0:
        step = vmin if vmin > 0 else 0.01
    if vmin <= 0:
        vmin = step

    snapped = snap_down(lot, step)
    if snapped + 1e-12 < vmin:
        if not allow_raise_to_min:
            return None, (
                f"lot {lot:g} snaps below volume_min {vmin:g} "
                f"(step {step:g}); not raised"
            )
        snapped = snap_up(vmin, step)

    if vmax > 0 and snapped > vmax + 1e-12:
        snapped = snap_down(vmax, step)

    if snapped <= 0 or snapped + 1e-12 < vmin:
        return None, (
            f"lot {lot:g} does not fit broker volume "
            f"(min {vmin:g}, max {vmax:g}, step {step:g})"
        )
    if vmax > 0 and snapped > vmax + 1e-12:
        return None, (
            f"lot {lot:g} does not fit broker volume "
            f"(min {vmin:g}, max {vmax:g}, step {step:g})"
        )
    return snapped, ""


def money_risk(entry: float, sl: float, lot: float, tick_value: float, tick_size: float) -> float | None:
    """Account-currency loss if `lot` is stopped out from `entry` to `sl`."""
    try:
        entry_f = float(entry)
        sl_f = float(sl)
        lot_f = float(lot)
        value = float(tick_value)
        size = float(tick_size)
    except (TypeError, ValueError):
        return None
    if entry_f <= 0 or sl_f <= 0 or lot_f <= 0 or value <= 0 or size <= 0:
        return None
    return abs(entry_f - sl_f) * lot_f * (value / size)


def min_stop_distance(point: float, stops_level: object, freeze_level: object) -> float:
    try:
        point_f = float(point or 0)
    except (TypeError, ValueError):
        point_f = 0.0
    if point_f <= 0:
        return 0.0
    try:
        stops = int(stops_level or 0)
    except (TypeError, ValueError):
        stops = 0
    try:
        freeze = int(freeze_level or 0)
    except (TypeError, ValueError):
        freeze = 0
    return max(stops, freeze, 0) * point_f


def freeze_distance(point: float, freeze_level: object) -> float:
    try:
        point_f = float(point or 0)
        freeze = int(freeze_level or 0)
    except (TypeError, ValueError):
        return 0.0
    if point_f <= 0 or freeze <= 0:
        return 0.0
    return freeze * point_f


def position_stops_frozen(
    price: float,
    sl: float,
    tp: float,
    freeze_dist: float,
) -> bool:
    """True when the live price is inside the broker freeze band of a stop."""
    if freeze_dist <= 0 or price <= 0:
        return False
    if sl > 0 and abs(price - sl) <= freeze_dist + 1e-12:
        return True
    if tp > 0 and abs(price - tp) <= freeze_dist + 1e-12:
        return True
    return False


def adjust_sltp(
    *,
    is_buy: bool,
    price: float,
    sl: float,
    tp: float,
    min_distance: float,
    digits: int,
    point: float,
) -> tuple[float, float, list[str]]:
    """Push SL/TP out to the broker minimum distance. Prices already valid stay put.

    A zero stop means "no stop" and is left alone. Rounding that would land back
    inside the minimum is stepped one point further out.
    """
    digits = max(0, int(digits or 0))
    try:
        point_f = float(point or 0)
    except (TypeError, ValueError):
        point_f = 0.0
    if point_f <= 0:
        point_f = 10 ** (-digits) if digits else 0.00001
    min_distance = max(0.0, float(min_distance or 0))
    price = float(price or 0)

    def push(value: float, *, below: bool) -> float:
        if value <= 0 or price <= 0:
            return value
        # A stop on the wrong side of price is left alone so validation can
        # reject it. Pushing it through the market would invent a new stop.
        if below and value > price:
            return value
        if (not below) and value < price:
            return value
        value = round(value, digits)
        limit = (price - min_distance) if below else (price + min_distance)
        for _ in range(100000):
            if below:
                if value <= limit + point_f * 0.01:
                    break
                value = round(value - point_f, digits)
            else:
                if value >= limit - point_f * 0.01:
                    break
                value = round(value + point_f, digits)
            if value <= 0:
                break
        return value

    if is_buy:
        new_sl = push(float(sl or 0), below=True)
        new_tp = push(float(tp or 0), below=False)
    else:
        new_sl = push(float(sl or 0), below=False)
        new_tp = push(float(tp or 0), below=True)

    rendered: list[str] = []
    # Recompute notes from the actual values so SL/TP labels are correct.
    if sl and abs(new_sl - float(sl)) > point_f * 0.5:
        rendered.append(
            f"SL {float(sl):.{digits}f} adjusted to {new_sl:.{digits}f} for stop/freeze level"
        )
    if tp and abs(new_tp - float(tp)) > point_f * 0.5:
        rendered.append(
            f"TP {float(tp):.{digits}f} adjusted to {new_tp:.{digits}f} for stop/freeze level"
        )
    return new_sl, new_tp, rendered


def prices_close(left: float, right: float) -> bool:
    return abs(float(left) - float(right)) <= max(1e-8, abs(float(left)) * 1e-8)
