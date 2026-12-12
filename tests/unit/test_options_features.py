"""Tests for point-in-time options features and label construction."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pandas as pd
import pytest

from quantum.data.models import Provenance
from quantum.research.options.features import (
    extract_options_chain_features,
    make_options_volatility_labels,
)
from quantum.research.options.models import OptionContract, OptionObservation

T0 = datetime(2026, 1, 1, 9, 15, tzinfo=UTC)


def make_quote(strike=100, option_type="CALL", iv=0.20, volume=100, oi=500):
    prov = Provenance(source="synthetic", license="test", retrieved_at=T0, synthetic=True)
    c = OptionContract(
        contract_id=f"TEST:{option_type}_{strike}",
        underlying="TEST:SPOT",
        option_type=option_type,
        strike=Decimal(str(strike)),
        expiry=T0 + timedelta(days=30),
        exercise_style="EUROPEAN",
        settlement="CASH",
        multiplier=Decimal("1"),
        lot_size=1,
        tick_size=Decimal("0.05"),
        currency="INR",
    )
    return OptionObservation(
        contract=c,
        spot=Decimal("100"),
        bid=Decimal("4.90"),
        ask=Decimal("5.10"),
        implied_volatility=iv,
        volume=volume,
        open_interest=oi,
        exchange_timestamp=T0,
        receive_timestamp=T0,
        provenance=prov,
    )


def test_extract_options_chain_features_computes_skew_and_imbalance():
    """Extract causal summary metrics across an options chain."""
    quotes = [
        make_quote(strike=90, option_type="PUT", iv=0.24, volume=200, oi=1000),
        make_quote(strike=100, option_type="CALL", iv=0.20, volume=500, oi=2000),
        make_quote(strike=100, option_type="PUT", iv=0.20, volume=300, oi=1500),
        make_quote(strike=110, option_type="CALL", iv=0.18, volume=100, oi=500),
    ]

    features = extract_options_chain_features(quotes, as_of=T0, spot=100.0)

    assert features["atm_iv"] == pytest.approx(0.20)
    assert features["put_call_volume_ratio"] == pytest.approx((200 + 300) / (500 + 100))
    assert features["put_call_oi_ratio"] == pytest.approx((1000 + 1500) / (2000 + 500))
    assert features["otm_put_atm_skew"] == pytest.approx(0.24 - 0.20)
    assert features["causal_as_of"] == T0.isoformat()


def test_make_options_volatility_labels_computes_forward_realized_vol():
    """Forward realized volatility is computed strictly over the forward window."""
    dates = pd.date_range("2026-01-01", periods=10, freq="D", tz="UTC")
    # Series of daily prices
    prices = pd.Series(
        [100.0, 102.0, 101.0, 103.0, 105.0, 104.0, 106.0, 108.0, 107.0, 109.0], index=dates
    )

    labels = make_options_volatility_labels(prices, forward_horizon=3, periods_per_year=252)

    # First row has a 3-day forward realized vol
    assert "forward_realized_vol" in labels.columns
    assert pd.notna(labels["forward_realized_vol"].iloc[0])
    # The last 3 rows cannot look forward 3 days and must be NaN
    assert pd.isna(labels["forward_realized_vol"].iloc[-3:]).all()
    assert labels.attrs.get("target_label") is True
