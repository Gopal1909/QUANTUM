"""Validated synthetic-only contracts for market making."""

from datetime import UTC, datetime
from decimal import Decimal

import pytest


def test_contracts_validate_modes_latency_and_inventory():
    from quantum.strategies.market_making.models import MMConfig, Scenario

    config = MMConfig()
    assert config.mode == "SYNTHETIC_SIMULATION"
    assert config.initial_inventory <= config.inventory_limit
    assert config.tick == Decimal("0.05")
    for kwargs in (
        {"mode": "LIVE"},
        {"tick": 0},
        {"initial_inventory": 101},
        {"submission_ms": -1},
        {"quote_size": True},
        {"maker_bps": -1},
        {"sigma": float("nan")},
        {"target_inventory": 101},
    ):
        with pytest.raises(ValueError):
            MMConfig(**kwargs)
    scenario = Scenario(name="balanced", seed=42, steps=10)
    assert scenario.synthetic is True
    with pytest.raises(ValueError):
        Scenario(synthetic=False)


def test_quote_and_fill_are_immutable_and_precise():
    from quantum.strategies.market_making.models import MakerFill, Quote

    t = datetime(2024, 1, 1, tzinfo=UTC)
    q = Quote(order_id="q1", side="BUY", price="100.05", quantity=2, created_at=t)
    assert q.price == Decimal("100.05")
    with pytest.raises(ValueError):
        q.quantity = 3
    fill = MakerFill(
        fill_id="f1",
        order_id="q1",
        side="BUY",
        price="100.05",
        quantity=1,
        timestamp=t,
        reference_mid="100.1",
        fair_before="100.1",
        inventory_before=0,
        inventory_after=1,
        quote_age_seconds=0.1,
    )
    assert fill.synthetic is True
    with pytest.raises(ValueError):
        Quote(order_id="bad", side="BUY", price=0, quantity=1, created_at=t)
