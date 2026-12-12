"""Synthetic receive-clock hedge tracer; never live execution evidence."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal as D

import pytest

from quantum.research.options.greeks import analytic_greeks
from quantum.research.options.hedging import SyntheticHedgeObservation, run_delta_hedge
from quantum.research.options.models import OptionContract

T = datetime(2026, 1, 1, tzinfo=UTC)


def contract(**changes):
    return OptionContract(
        **dict(
            dict(
                contract_id="NSE:PUT",
                underlying="NSE:SPOT",
                option_type="PUT",
                strike=D(100),
                expiry=T + timedelta(days=365),
                exercise_style="EUROPEAN",
                settlement="CASH",
                multiplier=D(10),
                lot_size=1,
                tick_size=D("0.01"),
                currency="INR",
            ),
            **changes,
        )
    )


def obs(seconds=0, spot="100", lag=0):
    return SyntheticHedgeObservation(
        event_ts=T + timedelta(seconds=seconds),
        received_ts=T + timedelta(seconds=seconds + lag),
        spot=D(spot),
        annual_volatility=0.2,
        source="fixture",
        synthetic=True,
    )


def run(observations, **changes):
    return run_delta_hedge(
        contract(),
        observations,
        **dict(
            dict(
                initial_cash=D(10000),
                option_quantity=1,
                initial_premium=D(8),
                rate=0.0,
                dividend=0.0,
                execution_delay_seconds=0,
                fee_bps=D(10),
                underlying_limit=100,
            ),
            **changes,
        ),
    )


def test_one_observation_marks_fixed_option_and_leaves_pending_not_liquidated():
    report = run([obs(lag=60)])
    assert report.cash == D(9920)
    assert report.option_quantity == 1
    assert report.underlying_quantity == 0
    assert not report.fills
    assert report.pending_target == 5
    assert report.decisions[0].decision_ts == T + timedelta(seconds=60)
    assert report.decisions[0].reference_event_ts == T
    assert report.initial_premium_evidence == "SYNTHETIC_INPUT"
    assert report.option_mark_evidence == "BSM_THEORETICAL"
    assert report.nav - report.initial_cash == report.gross_pnl - report.total_fees


def test_delayed_fills_use_later_received_event_and_original_decision_delta():
    observations = [obs(0, lag=5), obs(6, "101"), obs(10, "99"), obs(20, "100")]
    report = run(observations, execution_delay_seconds=5)
    first = report.decisions[0]
    expected = analytic_greeks(100, 100, 1, 0, 0.2, "PUT")["delta"]
    assert first.option_delta == D(str(expected))
    fill = report.fills[0]
    assert fill.decision_ts == T + timedelta(seconds=5)
    assert fill.event_ts == T + timedelta(seconds=10)
    assert fill.fill_ts == T + timedelta(seconds=10)
    assert fill.quantity == 5
    assert fill.price == D(99)
    assert fill.fee == D("0.495")
    assert fill.cash == D("9424.505")
    assert report.underlying_quantity >= 0
    assert abs(report.nav - report.initial_cash - report.gross_pnl + report.total_fees) < D("1e-20")


def test_zero_delay_still_never_fills_same_event():
    report = run([obs(), obs(1)])
    assert len(report.fills) == 1
    assert report.fills[0].event_ts == T + timedelta(seconds=1)


@pytest.mark.parametrize(
    "changes,match",
    [
        ({"initial_cash": D(1)}, "premium funding"),
        ({"option_quantity": 0}, "option_quantity"),
        ({"option_quantity": True}, "option_quantity"),
        ({"initial_cash": 10000}, "Decimal"),
        ({"initial_premium": D("NaN")}, "Decimal"),
        ({"fee_bps": D(-1)}, "Decimal"),
        ({"execution_delay_seconds": -1}, "delay"),
        ({"execution_delay_seconds": True}, "delay"),
        ({"execution_delay_seconds": 0.0000001}, "microsecond"),
        ({"underlying_limit": True}, "underlying_limit"),
        ({"dividend": 0.01}, "dividend"),
    ],
)
def test_invalid_run_configuration_refused(changes, match):
    with pytest.raises(ValueError, match=match):
        run([obs()], **changes)


@pytest.mark.parametrize(
    "changes,match",
    [
        ({"option_type": "CALL"}, "short"),
        ({"exercise_style": "AMERICAN"}, "EUROPEAN"),
        ({"settlement": "PHYSICAL"}, "CASH"),
        ({"lot_size": 2}, "lot"),
    ],
)
def test_contract_scope_explicitly_refused(changes, match):
    with pytest.raises(ValueError, match=match):
        run_delta_hedge(
            contract(**changes),
            [obs()],
            initial_cash=D(10000),
            option_quantity=1,
            initial_premium=D(8),
            rate=0.0,
            dividend=0.0,
            execution_delay_seconds=0,
            fee_bps=D(0),
            underlying_limit=100,
        )


@pytest.mark.parametrize(
    "changes",
    [
        {"annual_volatility": 0},
        {"annual_volatility": float("inf")},
        {"annual_volatility": True},
        {"synthetic": False},
        {"source": " "},
        {"event_ts": T.replace(tzinfo=None)},
        {"spot": D(0)},
        {"received_ts": T - timedelta(seconds=1)},
    ],
)
def test_observation_validation_and_revalidation(changes):
    from dataclasses import replace

    with pytest.raises(ValueError):
        replace(obs(), **changes)


@pytest.mark.parametrize(
    "observations",
    [
        [],
        [obs(1), obs()],
        [obs(), obs()],
        [obs(lag=10), obs(1)],
        [obs(365 * 86400)],
        [obs(lag=365 * 86400)],
    ],
)
def test_invalid_order_or_expiry_rejected(observations):
    with pytest.raises(ValueError):
        run(observations)


def test_limits_reject_target_without_clipping_into_fake_neutrality():
    report = run([obs(), obs(1)], underlying_limit=4)
    assert not report.fills
    assert report.rejections[0].reason == "UNDERLYING_LIMIT"
    assert report.rejections[0].target == 5


def test_fill_rechecks_funding_including_fees_at_changed_price():
    report = run([obs(), obs(1, "101")], initial_cash=D(580))
    assert not report.fills
    assert report.cash == D(500)
    assert report.rejections[0].reason == "FUNDING_AT_FILL"


def test_loss_halt_cancels_pending_before_fill_using_only_received_marks():
    report = run([obs(), obs(1, "130", lag=60)], max_loss=D(20))
    assert report.halted
    assert not report.fills
    assert report.pending_target is None
    assert report.halt_ts == T + timedelta(seconds=61)
    assert len(report.decisions) == 1


def test_hidden_future_perturbation_cannot_change_earlier_decisions_or_halt():
    prefix = [obs(), obs(1)]
    calm = run(prefix + [obs(2, "100", lag=100)], max_loss=D(20))
    from dataclasses import replace

    crash = run(prefix + [replace(obs(2, "100", lag=100), annual_volatility=0.001)], max_loss=D(20))
    assert calm.decisions[:2] == crash.decisions[:2]
    assert calm.fills[0] == crash.fills[0]
    assert crash.halt_ts == T + timedelta(seconds=102)
    assert calm.halt_ts is None


def test_price_perturbation_triggers_loss_only_after_receipt_with_pending_cancel():
    calm = run([obs(), obs(1, "100", lag=100)], max_loss=D(20))
    shock = run([obs(), obs(1, "130", lag=100)], max_loss=D(20))
    assert calm.decisions[0] == shock.decisions[0]
    assert not calm.halted
    assert shock.halt_ts == T + timedelta(seconds=101)
    assert not shock.fills


def test_latency_requires_exchange_event_after_submission_not_just_late_receipt():
    report = run([obs(lag=10), obs(1, lag=20)], execution_delay_seconds=0)
    assert not report.fills
    assert report.pending_target == 5


def test_missing_latency_endpoint_keeps_pending_not_fabricated_fill():
    report = run([obs(), obs(1)], execution_delay_seconds=2)
    assert not report.fills
    assert report.pending_target == 5


def test_frozen_observation_and_report_and_tampered_input_revalidation():
    from dataclasses import FrozenInstanceError

    observation = obs()
    with pytest.raises(FrozenInstanceError):
        observation.spot = D(50)
    with pytest.raises(FrozenInstanceError):
        run([observation]).cash = D(1)
    object.__setattr__(observation, "synthetic", False)
    with pytest.raises(ValueError, match="synthetic"):
        run([observation])


def test_nonzero_rate_is_pricing_only_cash_has_no_interest():
    report = run([obs(), obs(86400)], rate=0.05, execution_delay_seconds=86401)
    assert report.cash == D(9920)
    assert not report.fills


def test_buy_sell_reconciliation_and_received_exposure_trace():
    report = run([obs(), obs(1), obs(2, "120"), obs(3, "121")])
    assert report.fills[-1].quantity < 0
    assert report.realized_gross > 0
    assert report.snapshots[-1].underlying_quantity == report.underlying_quantity
    assert report.snapshots[-1].net_delta == (
        report.snapshots[-1].option_delta * 10 + report.underlying_quantity
    )
    assert abs(report.nav - report.initial_cash - report.gross_pnl + report.total_fees) < D("1e-20")
