from datetime import timedelta

import pytest

from quantum.research.microstructure.models import (
    AggressorSide,
    Level2Snapshot,
    PriceLevel,
    TradeEvent,
)
from quantum.strategies.market_making.models import MMConfig
from quantum.strategies.market_making.scenarios import SyntheticTape


def tiny_tape():
    from datetime import datetime
    from zoneinfo import ZoneInfo

    start = datetime(2024, 1, 2, 9, 15, tzinfo=ZoneInfo("Asia/Kolkata"))
    snap = Level2Snapshot(
        instrument="NSE:SYNTH_MM",
        exchange_timestamp=start,
        receive_timestamp=start,
        sequence_number=1,
        bids=[PriceLevel(price=99.95, size=2), PriceLevel(price=99.9, size=20)],
        asks=[PriceLevel(price=100.05, size=2), PriceLevel(price=100.1, size=20)],
    )
    trades = [
        TradeEvent(
            instrument=snap.instrument,
            exchange_timestamp=start + timedelta(milliseconds=ms),
            receive_timestamp=start + timedelta(milliseconds=ms),
            sequence_number=i + 2,
            price=99.95,
            size=size,
            aggressor_side=AggressorSide.SELL,
        )
        for i, (ms, size) in enumerate([(20, 3), (30, 3), (50, 1)])
    ]
    return SyntheticTape((snap, *trades), "fixture", 42)


def test_partial_fills_and_queue_depletion_are_volume_bounded():
    from quantum.strategies.market_making.execution_simulator import MarketMakingSimulator

    r = MarketMakingSimulator(
        MMConfig(
            initial_inventory=0,
            target_inventory=0,
            hedging=False,
            submission_ms=1,
            processing_ms=0,
            quote_size=10,
            refresh_ms=1000,
        )
    ).run(tiny_tape())
    buys = [f for f in r["fills"] if f["side"] == "BUY"]
    assert buys and buys[0]["quantity"] == 1
    assert sum(f["quantity"] for f in buys) <= 5
    assert any(e["status"] == "PARTIALLY_FILLED" for e in r["order_events"])


def test_duplicate_and_out_of_order_tape_refused_before_any_fills():
    from quantum.strategies.market_making.execution_simulator import MarketMakingSimulator

    tape = tiny_tape()
    for events in (
        (tape.events[0], tape.events[1], tape.events[1]),
        (tape.events[0], tape.events[2], tape.events[1]),
    ):
        s = MarketMakingSimulator(MMConfig())
        with pytest.raises(ValueError, match="sequence|Out-of-order"):
            s.run(SyntheticTape(events, "invalid", 42))
        assert s.account.quantities() == {}


def test_kill_switch_prevents_quotes_and_inventory_changes():
    from quantum.strategies.market_making.execution_simulator import MarketMakingSimulator

    s = MarketMakingSimulator(MMConfig(initial_inventory=0, target_inventory=0))
    s.kill("MANUAL_STOP")
    r = s.run(tiny_tape())
    assert not r["fills"] and not r["quotes"]
    assert r["risk"]["halted"] is True


def test_quote_touch_without_aggressive_trade_does_not_fill():
    from quantum.strategies.market_making.execution_simulator import MarketMakingSimulator

    tape = tiny_tape()
    snap = tape.events[0]
    other = snap.model_copy(
        update={
            "exchange_timestamp": snap.exchange_timestamp + timedelta(seconds=1),
            "receive_timestamp": snap.receive_timestamp + timedelta(seconds=1),
            "sequence_number": 2,
        }
    )
    r = MarketMakingSimulator(MMConfig()).run(SyntheticTape((snap, other), "touch", 42))
    assert not r["fills"]
