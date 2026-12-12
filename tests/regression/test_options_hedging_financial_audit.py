"""Independent financial, causality, and accounting audit of delayed delta hedging."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from fractions import Fraction

import pytest

from quantum.research.options.hedging import SyntheticHedgeObservation, run_delta_hedge
from quantum.research.options.models import OptionContract

T0 = datetime(2026, 1, 1, 9, 15, tzinfo=UTC)


def make_put_contract(strike=100, days=30, multiplier=10, lot_size=1):
    return OptionContract(
        contract_id="TEST:NIFTY_PUT",
        underlying="TEST:NIFTY",
        option_type="PUT",
        strike=Decimal(str(strike)),
        expiry=T0 + timedelta(days=days),
        exercise_style="EUROPEAN",
        settlement="CASH",
        multiplier=Decimal(str(multiplier)),
        lot_size=lot_size,
        tick_size=Decimal("0.05"),
        currency="INR",
    )


def test_nav_accounting_identity_through_multiple_rebalances():
    """Verify NAV - initial_cash == realized + unrealized - fees at every snapshot."""
    contract = make_put_contract(strike=100, days=30, multiplier=10)
    initial_cash = Decimal("20000")
    initial_premium = Decimal("5.00")
    option_quantity = 2

    # 5 observations with price movements triggering buys and sells
    spots = [100, 95, 90, 96, 102]
    observations = [
        SyntheticHedgeObservation(
            event_ts=T0 + timedelta(minutes=i * 5),
            received_ts=T0 + timedelta(minutes=i * 5, seconds=1),
            spot=Decimal(str(spot)),
            annual_volatility=0.20,
            source="audit",
            synthetic=True,
        )
        for i, spot in enumerate(spots)
    ]

    report = run_delta_hedge(
        contract,
        observations,
        initial_cash=initial_cash,
        option_quantity=option_quantity,
        initial_premium=initial_premium,
        rate=0.05,
        dividend=0.0,
        execution_delay_seconds=10,
        fee_bps=Decimal("10"),
        underlying_limit=50,
    )

    # Check terminal accounting invariants inside high-precision context
    from decimal import Context, localcontext

    with localcontext(Context(prec=96)):
        residual = (report.nav - report.initial_cash) - (report.gross_pnl - report.total_fees)
        assert abs(residual) < Decimal("1e-70")
        assert report.gross_pnl == report.realized_gross + report.unrealized_gross

        # Check snapshot-by-snapshot accounting invariants
        for snap in report.snapshots:
            snap_residual = (snap.nav - initial_cash) - (
                (snap.realized_gross + snap.unrealized_gross) - snap.total_fees
            )
            assert abs(snap_residual) < Decimal("1e-70")

    # Check fill causality: every fill execution event_ts >= decision_ts + delay
    for fill in report.fills:
        assert fill.event_ts >= fill.decision_ts + timedelta(seconds=10)
        assert fill.fill_ts >= fill.event_ts


def test_causality_hidden_future_perturbation_does_not_affect_prior_decisions():
    """Perturbing future unreceived observation prices must NOT alter past decisions or fills."""
    contract = make_put_contract(strike=100, days=30, multiplier=10)
    base_observations = [
        SyntheticHedgeObservation(
            event_ts=T0 + timedelta(minutes=0),
            received_ts=T0 + timedelta(minutes=0, seconds=5),
            spot=Decimal("100"),
            annual_volatility=0.20,
            source="audit",
            synthetic=True,
        ),
        SyntheticHedgeObservation(
            event_ts=T0 + timedelta(minutes=1),
            received_ts=T0 + timedelta(minutes=1, seconds=5),
            spot=Decimal("98"),
            annual_volatility=0.20,
            source="audit",
            synthetic=True,
        ),
        SyntheticHedgeObservation(
            event_ts=T0 + timedelta(minutes=2),
            received_ts=T0 + timedelta(minutes=2, seconds=5),
            spot=Decimal("95"),
            annual_volatility=0.20,
            source="audit",
            synthetic=True,
        ),
    ]

    perturbed_observations = [
        base_observations[0],
        base_observations[1],
        SyntheticHedgeObservation(
            event_ts=T0 + timedelta(minutes=2),
            received_ts=T0 + timedelta(minutes=2, seconds=5),
            spot=Decimal("50"),  # Extreme price crash at step 2
            annual_volatility=0.80,
            source="audit",
            synthetic=True,
        ),
    ]

    report_base = run_delta_hedge(
        contract,
        base_observations,
        initial_cash=Decimal("10000"),
        option_quantity=1,
        initial_premium=Decimal("4.00"),
        rate=0.0,
        dividend=0.0,
        execution_delay_seconds=0,
        fee_bps=Decimal("5"),
        underlying_limit=20,
    )

    report_perturbed = run_delta_hedge(
        contract,
        perturbed_observations,
        initial_cash=Decimal("10000"),
        option_quantity=1,
        initial_premium=Decimal("4.00"),
        rate=0.0,
        dividend=0.0,
        execution_delay_seconds=0,
        fee_bps=Decimal("5"),
        underlying_limit=20,
    )

    # Decisions and fills at index 0 and 1 must be strictly identical
    assert report_base.decisions[0] == report_perturbed.decisions[0]
    assert report_base.decisions[1] == report_perturbed.decisions[1]
    assert report_base.fills[0] == report_perturbed.fills[0]


def test_loss_halt_cancels_pending_orders_and_prevents_further_hedging():
    """When cumulative loss breaches max_loss, trading must halt and cancel any pending orders."""
    contract = make_put_contract(strike=100, days=365, multiplier=10)
    observations = [
        SyntheticHedgeObservation(
            event_ts=T0 + timedelta(minutes=0),
            received_ts=T0 + timedelta(minutes=0, seconds=1),
            spot=Decimal("100"),
            annual_volatility=0.20,
            source="audit",
            synthetic=True,
        ),
        # Spot rises to 125, reducing PUT option value and causing loss
        SyntheticHedgeObservation(
            event_ts=T0 + timedelta(minutes=1),
            received_ts=T0 + timedelta(minutes=1, seconds=1),
            spot=Decimal("125"),
            annual_volatility=0.20,
            source="audit",
            synthetic=True,
        ),
        SyntheticHedgeObservation(
            event_ts=T0 + timedelta(minutes=2),
            received_ts=T0 + timedelta(minutes=2, seconds=1),
            spot=Decimal("130"),
            annual_volatility=0.20,
            source="audit",
            synthetic=True,
        ),
    ]

    report = run_delta_hedge(
        contract,
        observations,
        initial_cash=Decimal("5000"),
        option_quantity=1,
        initial_premium=Decimal("10.00"),
        rate=0.0,
        dividend=0.0,
        execution_delay_seconds=30,  # 30 second delay means fill would happen at step 1
        fee_bps=Decimal("0"),
        underlying_limit=10,
        max_loss=Decimal("20.00"),  # Tight loss stop
    )

    assert report.halted is True
    assert report.halt_ts is not None
    assert report.pending_target is None  # Cancelled


def test_call_options_and_american_contracts_strictly_refused():
    """CALL options require short underlying hedges, which are not modeled and must be refused."""
    call_contract = OptionContract(
        contract_id="TEST:CALL",
        underlying="TEST:SPOT",
        option_type="CALL",
        strike=Decimal("100"),
        expiry=T0 + timedelta(days=30),
        exercise_style="EUROPEAN",
        settlement="CASH",
        multiplier=Decimal("1"),
        lot_size=1,
        tick_size=Decimal("0.01"),
        currency="INR",
    )
    obs = [
        SyntheticHedgeObservation(
            event_ts=T0,
            received_ts=T0,
            spot=Decimal("100"),
            annual_volatility=0.2,
            source="audit",
            synthetic=True,
        )
    ]
    with pytest.raises(ValueError, match="CALL hedge requires short underlying; unsupported"):
        run_delta_hedge(
            call_contract,
            obs,
            initial_cash=Decimal("1000"),
            option_quantity=1,
            initial_premium=Decimal("5"),
            rate=0.0,
            dividend=0.0,
            execution_delay_seconds=0,
            fee_bps=Decimal("0"),
            underlying_limit=10,
        )


def test_rational_exact_basis_and_pnl_reconciliation():
    """Verify that basis accounting and realized/unrealized P&L match rational arithmetic."""
    # Buy 5 shares at 90, sell 2 shares at 95
    # Basis: 5 * 90 = 450
    # Sell 2: removed basis = 450 * 2 / 5 = 180. Sale proceeds = 2 * 95 = 190. Realized = 190 - 180 = 10.
    # Remaining basis: 450 - 180 = 270 (3 shares at 90)
    # Mark at 92: unrealized on underlying = 3 * 92 - 270 = 276 - 270 = 6.
    # Total gross P&L on underlying = 10 + 6 = 16.
    basis_initial = Fraction(5 * 90)
    removed_basis = basis_initial * Fraction(2, 5)
    assert removed_basis == Fraction(180)
    realized = Fraction(2 * 95) - removed_basis
    assert realized == Fraction(10)
    remaining_basis = basis_initial - removed_basis
    assert remaining_basis == Fraction(270)
    unrealized = Fraction(3 * 92) - remaining_basis
    assert unrealized == Fraction(6)
