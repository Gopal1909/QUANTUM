from datetime import UTC, datetime

import pandas as pd
import pytest


def test_provenance_is_immutable_and_rejects_naive_retrieval_time():
    from quantum.data import DataBatch, Provenance

    provenance = Provenance(
        source="fixture",
        license="CC0-1.0",
        retrieved_at=datetime(2024, 1, 1, tzinfo=UTC),
        synthetic=True,
        notes="Not exchange data",
    )
    batch = DataBatch(frame=pd.DataFrame(), provenance=provenance)
    assert batch.provenance.source == "fixture"
    assert batch.provenance.price_basis == "raw"
    with pytest.raises((ValueError, AttributeError)):
        provenance.source = "changed"
    with pytest.raises(ValueError, match="timezone|aware"):
        Provenance(
            source="fixture", license="CC0", retrieved_at=datetime(2024, 1, 1), synthetic=True
        )
    with pytest.raises(ValueError):
        Provenance(source="", license="CC0", retrieved_at=datetime.now(UTC), synthetic=True)


def test_synthetic_is_deterministic_canonical_and_explicitly_demonstration_only():
    from quantum.data import generate_synthetic

    first = generate_synthetic(periods=8, seed=42)
    second = generate_synthetic(periods=8, seed=42)
    pd.testing.assert_frame_equal(first.frame, second.frame)
    assert first.provenance == second.provenance
    assert len(first.frame) == 16
    assert set(first.frame.instrument) == {"NSE:SYNTH_A", "NSE:SYNTH_B"}
    assert str(first.frame.timestamp.dt.tz) == "Asia/Kolkata"
    assert (first.frame.timestamp.dt.dayofweek < 5).all()
    assert (first.frame.timestamp.dt.hour == 15).all()
    assert (first.frame.timestamp.dt.minute == 30).all()
    assert (first.frame.available_at >= first.frame.timestamp).all()
    assert (first.frame.high >= first.frame[["open", "close"]].max(axis=1)).all()
    assert (first.frame.low <= first.frame[["open", "close"]].min(axis=1)).all()
    assert first.provenance.synthetic
    assert "NOT verified NSE" in first.provenance.notes
    assert "DEMONSTRATION" in first.provenance.calendar
    assert not generate_synthetic(periods=8, seed=43).frame.equals(first.frame)
    with pytest.raises(ValueError):
        generate_synthetic(periods=0)
    with pytest.raises(ValueError):
        generate_synthetic(symbols=("RELIANCE",))
    with pytest.raises(ValueError):
        generate_synthetic(symbols=("NSE:SYNTH_A", "NSE:SYNTH_A"))


@pytest.mark.parametrize(
    "interval,minutes,bars_per_day", [("1min", 1, 375), ("5min", 5, 75), ("15min", 15, 25)]
)
def test_synthetic_intraday_uses_completed_demo_session_bars(interval, minutes, bars_per_day):
    from quantum.data import generate_synthetic, validate_bars

    batch = generate_synthetic(
        symbols=("NSE:SYNTH_A",), periods=bars_per_day + 1, start="2024-01-05", interval=interval
    )
    frame = batch.frame
    assert frame.timestamp.iloc[0] == pd.Timestamp(
        "2024-01-05 09:15", tz="Asia/Kolkata"
    ) + pd.Timedelta(minutes=minutes)
    assert frame.timestamp.iloc[bars_per_day - 1] == pd.Timestamp(
        "2024-01-05 15:30", tz="Asia/Kolkata"
    )
    assert frame.timestamp.iloc[-1].dayofweek == 0
    assert frame.timestamp.iloc[-1].hour == 9
    assert frame.timestamp.iloc[-1].minute == 15 + minutes
    assert (
        frame.timestamp.iloc[:bars_per_day].diff().dropna() == pd.Timedelta(minutes=minutes)
    ).all()
    assert validate_bars(batch).valid
    pd.testing.assert_frame_equal(
        batch.frame,
        generate_synthetic(
            symbols=("NSE:SYNTH_A",),
            periods=bars_per_day + 1,
            start="2024-01-05",
            interval=interval,
        ).frame,
    )
    with pytest.raises(ValueError, match="interval"):
        generate_synthetic(interval="37min")


def test_synthetic_rejects_missing_start_date():
    from quantum.data import generate_synthetic

    with pytest.raises(ValueError, match="start"):
        generate_synthetic(start="NaT")


@pytest.mark.parametrize("seed", [None, True, -1, 1.5, "42"])
def test_synthetic_requires_an_explicit_nonnegative_integer_seed(seed):
    from quantum.data import generate_synthetic

    with pytest.raises(ValueError, match="seed"):
        generate_synthetic(seed=seed)


def test_instrument_metadata_is_immutable_and_uses_qualified_identifiers():
    from quantum.data import InstrumentMetadata

    metadata = InstrumentMetadata(
        instrument="NSE:SYNTH_A", name="Synthetic A", tick_size=0.05, lot_size=1
    )
    assert metadata.currency == "INR"
    assert metadata.timezone == "Asia/Kolkata"
    with pytest.raises(ValueError):
        metadata.tick_size = 1
    for values in (
        {"instrument": "SYNTH_A"},
        {"tick_size": 0},
        {"tick_size": float("inf")},
        {"lot_size": 1.5},
        {"lot_size": True},
        {"timezone": "Imaginary/Place"},
    ):
        arguments = dict(instrument="NSE:SYNTH_A", name="Synthetic A", tick_size=0.05, lot_size=1)
        arguments.update(values)
        with pytest.raises(ValueError):
            InstrumentMetadata(**arguments)


def test_trade_record_enforces_knowledge_time_and_positive_price():
    from quantum.data import TradeRecord

    timestamp = datetime(2024, 1, 1, 10, tzinfo=UTC)
    values = dict(
        instrument="NSE:SYNTH_A",
        timestamp=timestamp,
        available_at=timestamp,
        price=100.0,
        quantity=10,
        trade_id="demo-1",
    )
    trade = TradeRecord(**values)
    assert str(trade.timestamp.tzinfo) == "Asia/Kolkata"
    assert trade.quantity == 10
    with pytest.raises(ValueError):
        trade.price = 99
    for invalid in (
        {"timestamp": datetime(2024, 1, 1)},
        {"available_at": timestamp.replace(hour=9)},
        {"price": 0},
        {"price": float("nan")},
        {"quantity": -1},
        {"quantity": 1.5},
        {"quantity": True},
        {"instrument": "SYNTH_A"},
    ):
        with pytest.raises(ValueError):
            TradeRecord(**(values | invalid))


def test_quote_record_rejects_crossed_or_invalid_top_of_book():
    from quantum.data import QuoteRecord

    timestamp = datetime(2024, 1, 1, 10, tzinfo=UTC)
    values = dict(
        instrument="NSE:SYNTH_A",
        timestamp=timestamp,
        available_at=timestamp,
        bid_price=100.0,
        ask_price=100.05,
        bid_size=10,
        ask_size=20,
    )
    quote = QuoteRecord(**values)
    assert quote.ask_price > quote.bid_price
    assert str(quote.available_at.tzinfo) == "Asia/Kolkata"
    for invalid in (
        {"ask_price": 99},
        {"bid_price": 0},
        {"ask_price": float("inf")},
        {"bid_size": -1},
        {"ask_size": 1.5},
        {"timestamp": datetime(2024, 1, 1)},
    ):
        with pytest.raises(ValueError):
            QuoteRecord(**(values | invalid))


def test_order_book_record_preserves_validated_ordered_immutable_depth():
    from quantum.data import BookLevel, BookRecord

    timestamp = datetime(2024, 1, 1, 10, tzinfo=UTC)
    values = dict(
        instrument="NSE:SYNTH_A",
        timestamp=timestamp,
        available_at=timestamp,
        bids=[{"price": 100, "size": 10}, {"price": 99.9, "size": 20}],
        asks=[{"price": 100.05, "size": 5}, {"price": 100.1, "size": 10}],
    )
    book = BookRecord(**values)
    assert isinstance(book.bids, tuple)
    assert isinstance(book.bids[0], BookLevel)
    assert str(book.timestamp.tzinfo) == "Asia/Kolkata"
    with pytest.raises(ValueError):
        book.bids[0].size = 1
    for invalid in (
        {"bids": []},
        {"asks": []},
        {"bids": [{"price": 99, "size": 1}, {"price": 100, "size": 1}]},
        {"asks": [{"price": 101, "size": 1}, {"price": 100, "size": 1}]},
        {"bids": [{"price": 100, "size": 1}, {"price": 100, "size": 1}]},
        {"bids": [{"price": 101, "size": 1}]},
        {"asks": [{"price": 0, "size": 1}]},
        {"asks": [{"price": 101, "size": -1}]},
    ):
        with pytest.raises(ValueError):
            BookRecord(**(values | invalid))


def test_provenance_requires_action_lineage_for_adjusted_price_basis():
    from quantum.data import Provenance, SplitAction

    timestamp = datetime(2024, 1, 3, tzinfo=UTC)
    values = dict(source="fixture", license="CC0-1.0", retrieved_at=timestamp, synthetic=True)
    with pytest.raises(ValueError, match="action|lineage"):
        Provenance(**values, price_basis="split_adjusted")
    action = SplitAction(
        instrument="NSE:SYNTH_A", effective_at=timestamp, known_at=timestamp, ratio=2
    )
    with pytest.raises(ValueError, match="raw|action"):
        Provenance(**values, actions=(action,))
    provenance = Provenance(**values, actions=(action,), price_basis="split_adjusted")
    assert len(provenance.actions) == 1
    for invalid in ({"instrument": "SYNTH_A"}, {"ratio": True}, {"ratio": "2"}):
        arguments = dict(
            instrument="NSE:SYNTH_A", effective_at=timestamp, known_at=timestamp, ratio=2
        )
        with pytest.raises(ValueError):
            SplitAction(**(arguments | invalid))


def test_all_public_market_data_apis_are_explicit_exports():
    import quantum.data as data

    expected = {
        "DataBatch",
        "Provenance",
        "generate_synthetic",
        "validate_bars",
        "CSVProvider",
        "ParquetProvider",
        "DatasetStore",
        "apply_split",
        "MarketDataProvider",
        "QualityReport",
        "InstrumentMetadata",
        "QuoteRecord",
        "BookRecord",
        "BookLevel",
        "TradeRecord",
        "SplitAction",
    }
    assert expected <= set(data.__all__)
    assert all(getattr(data, name) is not None for name in expected)


def test_provenance_preserves_source_license_notes_exactly_and_rejects_blank_labels():
    from quantum.data import Provenance

    values = dict(
        source="  local fixture  ",
        license="  CC0-1.0  ",
        notes="  verbatim notes  ",
        retrieved_at=datetime(2024, 1, 1, tzinfo=UTC),
        synthetic=True,
    )
    provenance = Provenance(**values)
    assert provenance.source == values["source"]
    assert provenance.license == values["license"]
    assert provenance.notes == values["notes"]
    for field in ("source", "license"):
        with pytest.raises(ValueError):
            Provenance(**(values | {field: "   "}))


def test_provenance_rejects_nonboolean_synthetic_labels():
    from quantum.data import Provenance

    for value in ("false", "yes", 0, 1):
        with pytest.raises(ValueError):
            Provenance(
                source="fixture",
                license="CC0",
                retrieved_at=datetime(2024, 1, 1, tzinfo=UTC),
                synthetic=value,
            )


def test_record_prices_reject_booleans_instead_of_treating_true_as_one():
    from quantum.data import BookLevel, InstrumentMetadata, QuoteRecord, TradeRecord

    timestamp = datetime(2024, 1, 1, tzinfo=UTC)
    common = dict(instrument="NSE:SYNTH_A", timestamp=timestamp, available_at=timestamp)
    with pytest.raises(ValueError):
        TradeRecord(**common, price=True, quantity=1, trade_id="demo")
    with pytest.raises(ValueError):
        QuoteRecord(**common, bid_price=True, ask_price=2, bid_size=1, ask_size=1)
    with pytest.raises(ValueError):
        BookLevel(price=True, size=1)
    with pytest.raises(ValueError):
        InstrumentMetadata(instrument="NSE:SYNTH_A", name="Demo", tick_size=True, lot_size=1)
