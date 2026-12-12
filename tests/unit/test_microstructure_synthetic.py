from quantum.research.microstructure.book import LimitOrderBook
from quantum.research.microstructure.models import (
    BookUpdate,
    Level2Snapshot,
    TradeEvent,
)


def test_synthetic_lob_generator_stream_and_replay():
    from quantum.research.microstructure.synthetic import generate_synthetic_lob_stream

    events = generate_synthetic_lob_stream(
        instrument="NSE:SYNTH_EQ",
        n_events=100,
        seed=42,
        initial_mid=500.0,
        tick_size=0.05,
    )

    assert len(events) >= 100
    # First event must be Level2Snapshot
    first = events[0]
    assert isinstance(first, Level2Snapshot)
    assert first.source == "synthetic"
    assert first.instrument == "NSE:SYNTH_EQ"

    # Replay through LimitOrderBook
    book = LimitOrderBook(instrument="NSE:SYNTH_EQ")
    book.apply_snapshot(first)
    assert book.is_valid

    update_count = 0
    trade_count = 0
    for evt in events[1:]:
        if isinstance(evt, BookUpdate):
            book.apply_update(evt)
            assert book.is_valid
            assert not book.is_crossed
            assert not book.is_locked
            update_count += 1
        elif isinstance(evt, TradeEvent):
            book.apply_trade(evt)
            assert evt.size > 0
            assert evt.price > 0
            trade_count += 1

    assert update_count > 50
    assert trade_count > 5
    assert book.mid_price() is not None
    assert book.spread() > 0
