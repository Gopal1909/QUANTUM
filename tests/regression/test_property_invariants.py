"""Offline seeded property checks over supported accounting and causal split invariants."""

from decimal import Decimal

from hypothesis import given, settings
from hypothesis import strategies as st

from quantum.portfolio.accounting import Account
from quantum.research.features import chronological_folds


@settings(max_examples=75, derandomize=True, deadline=None)
@given(
    buy_cents=st.integers(1, 1_000_000),
    sell_cents=st.integers(1, 1_000_000),
    quantity=st.integers(1, 10000),
    fee_cents=st.integers(0, 10000),
)
def test_round_trip_ledger_identity_over_random_positive_prices(
    buy_cents, sell_cents, quantity, fee_cents
):
    buy = Decimal(buy_cents) / 100
    sell = Decimal(sell_cents) / 100
    fee = Decimal(fee_cents) / 100
    initial = buy * quantity + fee * 2 + 1000
    account = Account(initial)
    account.apply_fill("buy", "NSE:SYNTH_A", "BUY", quantity, buy, fees=fee)
    assert (
        account.nav({"NSE:SYNTH_A": sell}) - initial
        == account.realized_pnl + account.unrealized_pnl({"NSE:SYNTH_A": sell}) - account.total_fees
    )
    account.apply_fill("sell", "NSE:SYNTH_A", "SELL", quantity, sell, fees=fee)
    assert account.quantities() == {}
    assert account.cash - initial == (sell - buy) * quantity - fee * 2
    assert account.realized_pnl == (sell - buy) * quantity
    assert account.apply_fill("sell", "NSE:SYNTH_A", "SELL", quantity, sell, fees=fee) is False


@settings(max_examples=75, derandomize=True, deadline=None)
@given(
    train=st.integers(2, 50),
    test=st.integers(1, 15),
    gap=st.integers(0, 10),
    folds=st.integers(1, 8),
)
def test_chronological_fold_property_never_exposes_test_to_its_training_prefix(
    train, test, gap, folds
):
    size = train + gap + test * folds
    splits = chronological_folds(size, train, test, gap=gap)
    assert len(splits) == folds
    prior_end = -1
    for fit, holdout in splits:
        assert fit[0] == 0
        assert fit[-1] + gap + 1 == holdout[0]
        assert len(holdout) == test
        assert holdout[0] > prior_end
        prior_end = holdout[-1]
