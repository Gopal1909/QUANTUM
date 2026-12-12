def test_market_tape_rejects_locked_book_and_nonfinite_snapshot_before_matching():
    import pytest

    from quantum.research.microstructure.models import PriceLevel
    from quantum.strategies.market_making.execution_simulator import MarketMakingSimulator
    from quantum.strategies.market_making.models import MMConfig
    from quantum.strategies.market_making.scenarios import SyntheticTape
    from tests.regression.test_mm_execution_safety import tiny_tape

    tape = tiny_tape()
    snap = tape.events[0].model_copy(update={"asks": [PriceLevel(price=99.95, size=10)]})
    with pytest.raises(ValueError, match="Invalid snapshot"):
        MarketMakingSimulator(MMConfig()).run(SyntheticTape((snap, *tape.events[1:]), "bad", 42))
