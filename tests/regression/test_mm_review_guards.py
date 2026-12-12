from datetime import timedelta
from decimal import Decimal

from quantum.strategies.market_making.models import MMConfig
from quantum.strategies.market_making.scenarios import SyntheticTape
from tests.regression.test_mm_execution_safety import tiny_tape


def test_off_tick_depth_is_refused_before_inventory_initialization():
    import pytest

    from quantum.research.microstructure.models import PriceLevel
    from quantum.strategies.market_making.execution_simulator import MarketMakingSimulator

    tape = tiny_tape()
    snap = tape.events[0].model_copy(update={"bids": [PriceLevel(price=99.951, size=20)]})
    with pytest.raises(ValueError, match="tick"):
        MarketMakingSimulator(MMConfig()).run(SyntheticTape((snap, *tape.events[1:]), "tick", 42))


def test_non_market_hedge_fill_updates_final_curve():
    from quantum.strategies.market_making.execution_simulator import MarketMakingSimulator

    tape = tiny_tape()
    # Last market event delivers no quote decision; delayed hedge executes afterwards
    # but before an UNKNOWN end marker. Curve must include the execution instant.
    config = MMConfig(
        target_inventory=0,
        hedge_threshold=1,
        hedge_ms=25,
        refresh_ms=1000,
        initial_inventory=20,
        hedge_fraction=0.1,
    )
    result = MarketMakingSimulator(config).run(tape)
    hedges = [f for f in result["fills"] if f["kind"] == "HEDGE"]
    assert hedges
    assert all(
        any(
            pt["timestamp"] == f["timestamp"] and pt["inventory"] == f["inventory_after"]
            for pt in result["curve"]
        )
        for f in hedges
    )
    assert Decimal(result["curve"][-1]["equity"]) == Decimal(config.initial_cash) + Decimal(
        result["pnl"]["net_pnl"]
    )


def test_markouts_do_not_use_arbitrarily_late_quotes():
    from quantum.strategies.market_making.execution_simulator import MarketMakingSimulator

    tape = tiny_tape()
    snap = tape.events[0]
    late = snap.model_copy(
        update={
            "exchange_timestamp": snap.exchange_timestamp + timedelta(seconds=30),
            "receive_timestamp": snap.exchange_timestamp + timedelta(seconds=30),
            "sequence_number": 5,
        }
    )
    result = MarketMakingSimulator(
        MMConfig(
            initial_inventory=0,
            target_inventory=0,
            hedging=False,
            submission_ms=1,
            processing_ms=0,
            quote_size=10,
            refresh_ms=1000,
        )
    ).run(
        SyntheticTape(
            (*tape.events[:3], late.model_copy(update={"sequence_number": 4})), "sparse", 42
        )
    )
    assert result["markouts"]
    h = result["markouts"][0]["horizons"]["0.1s"]
    assert h.get("status") == "HORIZON_OBSERVATION_TOO_LATE"
    assert "passive_markout" not in h
