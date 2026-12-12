from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

KOLKATA = ZoneInfo("Asia/Kolkata")


def make_time(second: int = 0, microsecond: int = 0) -> datetime:
    return datetime(2024, 1, 1, 9, 15, second, microsecond, tzinfo=KOLKATA)


def test_microstructure_data_models():
    from quantum.research.microstructure.models import (
        AggressorSide,
        Level1Quote,
        Level2Snapshot,
        PriceLevel,
        TradeEvent,
    )

    t0 = make_time(0)
    l1 = Level1Quote(
        instrument="NSE:RELIANCE",
        exchange_timestamp=t0,
        receive_timestamp=t0,
        bid_price=2500.0,
        bid_size=100.0,
        ask_price=2500.5,
        ask_size=200.0,
        sequence_number=1,
    )
    assert l1.mid_price == 2500.25
    assert l1.spread == 0.5
    assert l1.spread_bps == pytest.approx(0.5 / 2500.25 * 10000.0)

    # Snapshot validation
    snap = Level2Snapshot(
        instrument="NSE:RELIANCE",
        exchange_timestamp=t0,
        receive_timestamp=t0,
        bids=[PriceLevel(price=2500.0, size=100.0), PriceLevel(price=2499.5, size=200.0)],
        asks=[PriceLevel(price=2500.5, size=150.0), PriceLevel(price=2501.0, size=300.0)],
        sequence_number=10,
    )
    assert len(snap.bids) == 2
    assert len(snap.asks) == 2
    assert snap.bids[0].price == 2500.0

    # Trade event
    trade = TradeEvent(
        instrument="NSE:RELIANCE",
        exchange_timestamp=t0,
        receive_timestamp=t0,
        price=2500.5,
        size=50.0,
        aggressor_side=AggressorSide.BUY,
    )
    assert trade.aggressor_side == AggressorSide.BUY


def test_limit_order_book_reconstruction_and_invariants():
    from quantum.research.microstructure.book import LimitOrderBook
    from quantum.research.microstructure.models import (
        BookAction,
        BookUpdate,
        Level2Snapshot,
        PriceLevel,
        Side,
    )

    book = LimitOrderBook(instrument="NSE:TCS")
    assert not book.is_valid

    t0 = make_time(0)
    snap = Level2Snapshot(
        instrument="NSE:TCS",
        exchange_timestamp=t0,
        receive_timestamp=t0,
        bids=[
            PriceLevel(price=3500.0, size=100.0),
            PriceLevel(price=3499.0, size=200.0),
        ],
        asks=[
            PriceLevel(price=3501.0, size=150.0),
            PriceLevel(price=3502.0, size=250.0),
        ],
        sequence_number=100,
    )
    book.apply_snapshot(snap)
    assert book.is_valid
    assert not book.is_crossed
    assert not book.is_locked
    assert book.best_bid.price == 3500.0
    assert book.best_ask.price == 3501.0
    assert book.mid_price() == 3500.5
    assert book.spread() == 1.0

    # Incremental update: Add liquidity on ask at 3500.5 (improves best ask)
    upd1 = BookUpdate(
        instrument="NSE:TCS",
        exchange_timestamp=make_time(1),
        receive_timestamp=make_time(1),
        sequence_number=101,
        action=BookAction.MODIFY,
        side=Side.ASK,
        price=3500.5,
        size=80.0,
    )
    book.apply_update(upd1)
    assert book.best_ask.price == 3500.5
    assert book.best_ask.size == 80.0
    assert book.spread() == 0.5

    # Incremental update: Delete top ask
    upd2 = BookUpdate(
        instrument="NSE:TCS",
        exchange_timestamp=make_time(2),
        receive_timestamp=make_time(2),
        sequence_number=102,
        action=BookAction.DELETE,
        side=Side.ASK,
        price=3500.5,
        size=0.0,
    )
    book.apply_update(upd2)
    assert book.best_ask.price == 3501.0

    # Duplicate sequence number should be ignored without corrupting book
    book.apply_update(upd2)
    assert book.last_sequence_number == 102
    assert book.duplicate_event_count == 1


def test_order_book_sequence_gap_and_resync():
    from quantum.research.microstructure.book import LimitOrderBook
    from quantum.research.microstructure.models import (
        BookAction,
        BookUpdate,
        Level2Snapshot,
        PriceLevel,
        Side,
    )

    book = LimitOrderBook(instrument="NSE:INFY")
    t0 = make_time(0)
    snap = Level2Snapshot(
        instrument="NSE:INFY",
        exchange_timestamp=t0,
        receive_timestamp=t0,
        bids=[PriceLevel(price=1500.0, size=50.0)],
        asks=[PriceLevel(price=1501.0, size=50.0)],
        sequence_number=50,
    )
    book.apply_snapshot(snap)
    assert book.is_valid

    # Sequence gap: jump from 50 to 55
    upd_gap = BookUpdate(
        instrument="NSE:INFY",
        exchange_timestamp=make_time(1),
        receive_timestamp=make_time(1),
        sequence_number=55,
        action=BookAction.MODIFY,
        side=Side.BID,
        price=1500.0,
        size=100.0,
    )
    book.apply_update(upd_gap)
    assert not book.is_valid
    assert book.sequence_gap_detected

    # Further updates should be rejected while book is invalid
    upd_next = BookUpdate(
        instrument="NSE:INFY",
        exchange_timestamp=make_time(2),
        receive_timestamp=make_time(2),
        sequence_number=56,
        action=BookAction.MODIFY,
        side=Side.BID,
        price=1500.0,
        size=120.0,
    )
    book.apply_update(upd_next)
    assert not book.is_valid

    # Resynchronization snapshot recovers book validity
    resync_snap = Level2Snapshot(
        instrument="NSE:INFY",
        exchange_timestamp=make_time(3),
        receive_timestamp=make_time(3),
        bids=[PriceLevel(price=1500.0, size=150.0)],
        asks=[PriceLevel(price=1501.0, size=50.0)],
        sequence_number=60,
    )
    book.apply_snapshot(resync_snap)
    assert book.is_valid
    assert not book.sequence_gap_detected
    assert book.best_bid.size == 150.0


def test_crossed_and_locked_book_detection():
    from quantum.research.microstructure.book import LimitOrderBook
    from quantum.research.microstructure.models import (
        BookAction,
        BookUpdate,
        Level2Snapshot,
        PriceLevel,
        Side,
    )

    book = LimitOrderBook(instrument="NSE:HDFCBANK")
    t0 = make_time(0)
    snap = Level2Snapshot(
        instrument="NSE:HDFCBANK",
        exchange_timestamp=t0,
        receive_timestamp=t0,
        bids=[PriceLevel(price=1600.0, size=50.0)],
        asks=[PriceLevel(price=1602.0, size=50.0)],
        sequence_number=1,
    )
    book.apply_snapshot(snap)

    # Cross book: bid price higher than ask
    upd_cross = BookUpdate(
        instrument="NSE:HDFCBANK",
        exchange_timestamp=make_time(1),
        receive_timestamp=make_time(1),
        sequence_number=2,
        action=BookAction.MODIFY,
        side=Side.BID,
        price=1603.0,
        size=20.0,
    )
    book.apply_update(upd_cross)
    assert book.is_crossed
    assert not book.is_locked

    # Lock book: bid price equal to ask
    upd_del = BookUpdate(
        instrument="NSE:HDFCBANK",
        exchange_timestamp=make_time(2),
        receive_timestamp=make_time(2),
        sequence_number=3,
        action=BookAction.DELETE,
        side=Side.BID,
        price=1603.0,
        size=0.0,
    )
    book.apply_update(upd_del)
    upd_lock = BookUpdate(
        instrument="NSE:HDFCBANK",
        exchange_timestamp=make_time(3),
        receive_timestamp=make_time(3),
        sequence_number=4,
        action=BookAction.MODIFY,
        side=Side.BID,
        price=1602.0,
        size=30.0,
    )
    book.apply_update(upd_lock)
    assert book.is_locked
    assert not book.is_crossed
