"""Offline regressions for the risk/controller review; no broker interface."""

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from quantum.backtesting.engine import BacktestEngine, SimulationConfig
from quantum.data import DataBatch, generate_synthetic
from quantum.execution.costs import CostSchedule
from quantum.execution.models import Order, OrderType, Side
from quantum.risk.engine import Reservation, RiskGate, RiskLimits
from quantum.strategies.base import Strategy

SYMBOL = "NSE:SYNTH_A"
OTHER = "NSE:SYNTH_B"
NOW = datetime(2025, 1, 1, tzinfo=UTC)


def flat_batch(periods=2, symbols=(SYMBOL,), volume=1000):
    data = generate_synthetic(symbols=symbols, periods=periods)
    frame = data.frame.copy()
    for column in ("open", "high", "low", "close"):
        frame[column] = 100.0
    frame["volume"] = volume
    return DataBatch(frame, data.provenance)


def make_engine(costs=None, **limits):
    return BacktestEngine(
        SimulationConfig(
            initial_cash=10000,
            participation_rate=1,
            half_spread_bps=0,
            slippage_bps=0,
            impact_bps=0,
        ),
        costs or CostSchedule.synthetic_example(),
        RiskLimits(
            **{
                "max_position_weight": 1,
                "max_gross_exposure": 1,
                "max_net_exposure": 1,
                **limits,
            }
        ),
    )


class BuyOnce(Strategy):
    def __init__(self, quantity=50):
        super().__init__("controller_review")
        self.quantity = quantity

    def generate_signals(self, context):
        return []

    def generate_orders(self, signals, context):
        if self._sequence:
            return []
        self._sequence += 1
        return [
            Order(
                order_id="review-buy",
                strategy=self.name,
                instrument=SYMBOL,
                side=Side.BUY,
                quantity=self.quantity,
                submitted_at=context.as_of,
            )
        ]


def gate_check(*, limits=None, order=None, **overrides):
    order = order or Order(
        order_id="candidate",
        strategy="controller_review",
        instrument=SYMBOL,
        side=Side.BUY,
        quantity=50,
        submitted_at=NOW,
    )
    state = {
        "price": 100,
        "fees": 0,
        "now": NOW,
        "last_market_at": NOW,
        "reference_price": 100,
        "cash": 10000,
        "equity": 10000,
        "positions": {},
        "marks": {SYMBOL: 100, OTHER: 100},
        **overrides,
    }
    return RiskGate(limits or RiskLimits()).check(order, **state)


@pytest.mark.parametrize(
    "limit,reason",
    [
        ("max_position_weight", "POSITION_EXPOSURE"),
        ("max_gross_exposure", "GROSS_EXPOSURE"),
        ("max_net_exposure", "NET_EXPOSURE"),
    ],
)
def test_post_fee_exposure_accepts_below_boundary_but_rejects_old_nav_boundary(limit, reason):
    valid = make_engine(**{limit: 0.5}).run(flat_batch(), BuyOnce(49))
    assert len(valid["fills"]) == 1
    assert valid["fills"][0]["quantity"] == 49  # no silent resizing
    assert valid["equity_curve"][-1]["gross_exposure"] / valid["final_equity"] <= 0.5

    refused = make_engine(**{limit: 0.5}).run(flat_batch(), BuyOnce(50))
    assert refused["fills"] == []
    assert refused["orders"][0]["quantity"] == 50
    assert refused["orders"][0]["status"] == "REJECTED"
    assert refused["events"][-1]["reason"] == reason


def test_projected_nav_accounts_for_execution_friction_and_requires_positive_equity():
    limits = RiskLimits(max_position_weight=0.51, max_gross_exposure=1, max_net_exposure=1)
    assert gate_check(limits=limits, price=102) == "POSITION_EXPOSURE"
    assert gate_check(limits=limits, cash=30000, fees=10000) == "INVALID_STATE"


def test_projected_nav_reserves_pending_fees_and_adverse_execution_friction():
    pending = Reservation(
        order=Order(
            order_id="pending",
            strategy="controller_review",
            instrument=OTHER,
            side=Side.BUY,
            quantity=1,
            submitted_at=NOW,
        ),
        remaining=1,
        price=102,
        fees=1,
    )
    limits = RiskLimits(max_position_weight=0.5001, max_gross_exposure=1, max_net_exposure=1)
    assert gate_check(limits=limits, pending=(pending,)) == "POSITION_EXPOSURE"


def test_projected_nav_rechecks_existing_concentration_after_candidate_fees():
    order = Order(
        order_id="other-buy",
        strategy="controller_review",
        instrument=OTHER,
        side=Side.BUY,
        quantity=1,
        submitted_at=NOW,
    )
    limits = RiskLimits(max_position_weight=0.5, max_gross_exposure=1, max_net_exposure=1)
    assert (
        gate_check(limits=limits, order=order, cash=5000, positions={SYMBOL: 50}, fees=1)
        == "POSITION_EXPOSURE"
    )


def sell_only_costs():
    return CostSchedule(
        version="sell-funding-test",
        effective_from=date(2000, 1, 1),
        effective_to=date(2099, 12, 31),
        source="SYNTHETIC_TEST_ONLY",
        synthetic=True,
        stt_sell_bps=Decimal("100"),
    )


class RoundTrip(BuyOnce):
    def __init__(self, sale_quantity):
        super().__init__(100)
        self.sale_quantity = sale_quantity

    def generate_orders(self, signals, context):
        if not self._sequence:
            return super().generate_orders(signals, context)
        if self._sequence == 1 and context.positions.get(SYMBOL) == 100:
            self._sequence += 1
            return [
                Order(
                    order_id="review-sell",
                    strategy=self.name,
                    instrument=SYMBOL,
                    side=Side.SELL,
                    quantity=self.sale_quantity,
                    submitted_at=context.as_of,
                )
            ]
        return []


@pytest.mark.parametrize(
    "quantity,volumes,expected_cash,expected_positions,sale_fills",
    [
        (100, 1000, 9900, {}, [100]),
        (40, 1000, 3960, {SYMBOL: 60}, [40]),
        (100, [1000, 1000, 50, 50], 9900, {}, [50, 50]),
    ],
)
def test_fully_invested_sale_funds_own_fees_including_partial_execution(
    quantity, volumes, expected_cash, expected_positions, sale_fills
):
    result = make_engine(costs=sell_only_costs()).run(
        flat_batch(periods=4, volume=volumes), RoundTrip(quantity)
    )
    assert [fill["quantity"] for fill in result["fills"] if fill["side"] == "SELL"] == sale_fills
    assert result["cash"] == expected_cash
    assert result["positions"] == expected_positions
    assert result["orders"][-1]["status"] == "FILLED"


def test_sale_funding_never_uses_other_unfilled_proceeds_or_ignores_fees():
    sale = Order(
        order_id="sale",
        strategy="controller_review",
        instrument=SYMBOL,
        side=Side.SELL,
        quantity=1,
        submitted_at=NOW,
    )
    assert gate_check(order=sale, cash=0, positions={SYMBOL: 100}, fees=100) is None
    assert gate_check(order=sale, cash=0, positions={SYMBOL: 100}, fees=101) == "CASH"
    pending = (Reservation(sale, 1, 100, 1),)
    assert gate_check(cash=0, positions={SYMBOL: 100}, pending=pending) == "CASH"


class ThreePending(BuyOnce):
    symbols = (SYMBOL, OTHER, "NSE:SYNTH_C")

    def __init__(self, replay, mode="end", fail_shutdown=False):
        super().__init__(1)
        self.replay = replay
        self.mode = mode
        self.fail_shutdown = fail_shutdown
        self.market_count = 0
        self.cancelled = []
        self.active_at_cancel = []
        self.original_error = ValueError("original research failure")
        self.cancel_error = RuntimeError("cancel callback failure")
        self.shutdown_called = False

    def generate_orders(self, signals, context):
        if self._sequence:
            return []
        self._sequence += 1
        return [
            Order(
                order_id=f"pending-{index}",
                strategy=self.name,
                instrument=symbol,
                side=Side.BUY,
                quantity=1,
                submitted_at=context.as_of,
                order_type=OrderType.LIMIT,
                limit_price=96,
            )
            for index, symbol in enumerate(self.symbols)
        ]

    def on_market_data(self, bar):
        super().on_market_data(bar)
        self.market_count += 1
        if self.market_count == 4:
            if self.mode == "market":
                raise self.original_error
            if self.mode == "strategy_kill":
                self.replay.kill_strategy(self.name)
            elif self.mode == "kill":
                self.replay.kill()
            elif self.mode == "disconnect":
                self.replay.disconnect()

    def on_order_update(self, event):
        super().on_order_update(event)
        if event["status"] == "CANCELLED":
            self.cancelled.append(event["order_id"])
            self.active_at_cancel.append(len(self.replay._active()))
            raise self.cancel_error

    def shutdown(self):
        super().shutdown()
        self.shutdown_called = True
        if self.fail_shutdown:
            raise RuntimeError("shutdown failure")


@pytest.mark.parametrize(
    "mode,fail_shutdown",
    [
        ("end", False),
        ("market", False),
        ("market", True),
        ("kill", False),
        ("strategy_kill", False),
        ("disconnect", False),
    ],
)
def test_cancellation_terminalizes_all_tickets_before_callbacks_and_preserves_original(
    mode, fail_shutdown
):
    replay = make_engine()
    strategy = ThreePending(replay, mode, fail_shutdown)
    with pytest.raises((ValueError, RuntimeError)) as raised:
        replay.run(flat_batch(symbols=strategy.symbols), strategy)
    assert raised.value is (strategy.original_error if mode == "market" else strategy.cancel_error)
    assert len(strategy.cancelled) == 3
    assert strategy.active_at_cancel == [0, 0, 0]
    assert not replay._active()
    assert all(ticket.status.value == "CANCELLED" for ticket in replay._tickets.values())
    assert len([event for event in replay._events if event["status"] == "CANCELLED"]) == 3
    assert strategy.shutdown_called and not strategy._active


class Duplicate(BuyOnce):
    def __init__(self, fail=False):
        super().__init__(10)
        self.fail = fail
        self.error = ValueError("duplicate notification failure")

    def generate_orders(self, signals, context):
        return super().generate_orders(signals, context) * 2

    def on_order_update(self, event):
        super().on_order_update(event)
        if self.fail and event["reason"] == "DUPLICATE_ORDER":
            raise self.error


@pytest.mark.parametrize("fail", [False, True])
def test_duplicate_rejection_reaches_callback_without_replacing_original_ticket(fail):
    replay = make_engine()
    strategy = Duplicate(fail)
    if fail:
        with pytest.raises(ValueError) as raised:
            replay.run(flat_batch(), strategy)
        assert raised.value is strategy.error
        assert not replay._active() and not strategy._active
    else:
        result = replay.run(flat_batch(), strategy)
        assert len(result["orders"]) == 1
        assert result["orders"][0]["status"] == "FILLED"
        assert len(result["fills"]) == 1
    recorded = [event for event in replay._events if event["reason"] == "DUPLICATE_ORDER"]
    delivered = [event for event in strategy.events if event.get("reason") == "DUPLICATE_ORDER"]
    assert len(recorded) == len(delivered) == 1
    assert {key: value for key, value in delivered[0].items() if key != "kind"} == recorded[0]


def loss_costs():
    return sell_only_costs().model_copy(update={"brokerage_bps": Decimal("1000")})


@pytest.mark.parametrize("periods", [2, 4])
def test_post_fill_halt_notifies_on_same_event_once_even_on_final_bar(periods):
    strategy = BuyOnce(50)
    result = make_engine(costs=loss_costs(), max_daily_loss=0.03).run(
        flat_batch(periods=periods), strategy
    )
    assert result["fills"][0]["fees"] == 500
    risks = [event for event in strategy.events if event["kind"] == "risk"]
    assert risks == [
        {"kind": "risk", "timestamp": result["fills"][0]["timestamp"], "reason": "RISK_CIRCUIT"}
    ]
    assert not strategy._active


class RiskWithPending(ThreePending):
    def __init__(self, replay, failure):
        super().__init__(replay)
        self.failure = failure
        self.risk_error = ValueError("risk notification failure")
        self.fill_error = ValueError("fill notification failure")
        self.order_error = ValueError("filled order notification failure")
        self.active_at_risk = []

    def generate_orders(self, signals, context):
        orders = super().generate_orders(signals, context)
        if not orders:
            return []
        return [
            *orders,
            Order(
                order_id="loss-buy",
                strategy=self.name,
                instrument="NSE:SYNTH_D",
                side=Side.BUY,
                quantity=50,
                submitted_at=context.as_of,
            ),
        ]

    def on_fill(self, event):
        super().on_fill(event)
        if self.failure == "fill":
            raise self.fill_error

    def on_order_update(self, event):
        if self.failure == "order" and event["status"] == "FILLED":
            raise self.order_error
        if self.failure == "risk":
            Strategy.on_order_update(self, event)
        else:
            super().on_order_update(event)

    def on_risk_event(self, event):
        self.active_at_risk.append(len(self.replay._active()))
        super().on_risk_event(event)
        if self.failure in {"risk", "both"}:
            raise self.risk_error


@pytest.mark.parametrize("failure", ["cancel", "risk", "both", "fill", "order"])
def test_post_fill_risk_delivery_survives_callbacks_and_preserves_first_failure(failure):
    replay = make_engine(costs=loss_costs(), max_daily_loss=0.03)
    strategy = RiskWithPending(replay, failure)
    symbols = (*strategy.symbols, "NSE:SYNTH_D")
    with pytest.raises((ValueError, RuntimeError)) as raised:
        replay.run(flat_batch(symbols=symbols), strategy)
    expected = {
        "fill": strategy.fill_error,
        "order": strategy.order_error,
        "risk": strategy.risk_error,
    }.get(failure, strategy.cancel_error)
    assert raised.value is expected
    assert strategy.active_at_risk == [0]
    assert len([event for event in strategy.events if event["kind"] == "risk"]) == 1
    assert not replay._active()
    assert replay._tickets["loss-buy"].status.value == "FILLED"
    assert strategy.shutdown_called and not strategy._active


def test_result_timestamps_initial_account_baseline_deterministically():
    data = flat_batch()
    result = make_engine().run(data, BuyOnce(1))
    assert result["initial_timestamp"] == data.frame.timestamp.min().isoformat()
    assert result["initial_timestamp"] == result["equity_curve"][0]["timestamp"]
    assert result == make_engine().run(data, BuyOnce(1))
