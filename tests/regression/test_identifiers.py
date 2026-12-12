"""Probe real NSE-style ampersand identifiers without altering them."""


def test_ampersand_equity_identifier_survives_data_and_order_boundaries():
    from quantum.data import InstrumentMetadata
    from quantum.execution.models import Order
    from quantum.strategies.base import MarketBar

    instrument = "NSE:M&M"
    metadata = InstrumentMetadata(
        instrument=instrument, name="Identifier test only", tick_size=0.05, lot_size=1
    )
    assert metadata.instrument == instrument
    bar = MarketBar(
        instrument=instrument,
        timestamp="2024-01-01T15:30:00+05:30",
        available_at="2024-01-01T15:30:00+05:30",
        open=100,
        high=100,
        low=100,
        close=100,
        volume=1,
    )
    assert bar.instrument == instrument
    order = Order(
        order_id="literal-id",
        strategy="test",
        instrument=instrument,
        side="BUY",
        quantity=1,
        submitted_at=bar.timestamp,
    )
    assert order.instrument == instrument
