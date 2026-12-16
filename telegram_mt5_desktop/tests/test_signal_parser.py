"""Signal text formats used by VIP channels."""

from app.services.signal_parser import SignalParser


SAMPLE_GOLD_SHORT_ZONE = """Gold Short Zone:3681.6-3691.7
Stop: 3697
Target 1: 3677.5
Target 2: 3672
Ease in — layer your entries with proper risk management."""


def test_gold_short_zone_stop_and_targets():
    signal = SignalParser().parse(SAMPLE_GOLD_SHORT_ZONE, "Ben, Gold Trader")
    assert signal.direction == "SELL"
    assert signal.symbol == "XAUUSD"
    assert signal.sl == 3697.0
    assert signal.tp_levels == [3677.5, 3672.0]
    assert signal.entry_low == 3681.6
    assert signal.entry_high == 3691.7


def test_long_alias_and_stop_loss_label():
    text = "EURUSD LONG ENTRY 1.0850-1.0860 Stop Loss: 1.0800 Target 1: 1.0900 Target 2: 1.0950"
    signal = SignalParser().parse(text)
    assert signal.direction == "BUY"
    assert signal.symbol == "EURUSD"
    assert signal.sl == 1.08
    assert signal.tp_levels == [1.09, 1.095]
    assert signal.entry_low == 1.085
    assert signal.entry_high == 1.086


def test_classic_buy_sell_still_works():
    signal = SignalParser().parse("BUY GOLD SL 2640 TP1 2660 TP2 2670 ENTRY 2648-2652")
    assert signal.direction == "BUY"
    assert signal.symbol == "XAUUSD"
    assert signal.sl == 2640.0
    assert signal.tp_levels == [2660.0, 2670.0]
    assert signal.entry_low == 2648.0
    assert signal.entry_high == 2652.0


def test_short_zone_without_symbol_first_rescues_gold():
    text = "Short Zone: 3681.6-3691.7 Stop: 3697 Target: 3677.5\nGOLD"
    signal = SignalParser().parse(text)
    assert signal.direction == "SELL"
    assert signal.symbol == "XAUUSD"


def test_missing_direction_still_rejected():
    try:
        SignalParser().parse("Gold Zone:3681.6-3691.7 Stop: 3697 Target 1: 3677.5")
        assert False, "expected ValueError"
    except ValueError as exc:
        assert "BUY/SELL" in str(exc) or "LONG/SHORT" in str(exc)
