"""Regression for bounded ingestion before synthetic hedge simulation."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from quantum.research.options.hedging import SyntheticHedgeObservation, run_delta_hedge
from quantum.research.options.models import OptionContract


def test_observation_limit_stops_consuming_before_unbounded_tail():
    start = datetime(2026, 1, 1, tzinfo=UTC)
    contract = OptionContract(
        contract_id="TEST:PUT",
        underlying="TEST:SPOT",
        option_type="PUT",
        strike=Decimal("100"),
        expiry=start + timedelta(days=365),
        exercise_style="EUROPEAN",
        settlement="CASH",
        multiplier=Decimal("1"),
        lot_size=1,
        tick_size=Decimal("0.01"),
        currency="INR",
    )
    observation = SyntheticHedgeObservation(
        event_ts=start,
        received_ts=start,
        spot=Decimal("100"),
        annual_volatility=0.2,
        source="synthetic-regression",
        synthetic=True,
    )

    def oversized_stream():
        for _ in range(100001):
            yield observation
        raise AssertionError("input consumed beyond the observation-limit sentinel")

    with pytest.raises(ValueError, match="observations"):
        run_delta_hedge(
            contract,
            oversized_stream(),
            initial_cash=Decimal("1000"),
            option_quantity=1,
            initial_premium=Decimal("8"),
            rate=0.0,
            dividend=0.0,
            execution_delay_seconds=0,
            fee_bps=Decimal("0"),
            underlying_limit=100,
        )
