import pandas as pd
import pytest

from quantum.data import DataBatch, generate_synthetic
from quantum.execution.models import Order
from quantum.strategies.base import Strategy


def batch(prices, volumes=None):
    data = generate_synthetic(symbols=("NSE:SYNTH_A",), periods=len(prices))
    frame = data.frame.copy()
    for name in ("open", "high", "low", "close"):
        frame[name] = [float(value) for value in prices]
    frame["volume"] = volumes or [1000] * len(prices)
    return DataBatch(frame, data.provenance)


class OneOrder(Strategy):
    def __init__(self, quantity=10, side="BUY", **kwargs):
        super().__init__("test_strategy")
        self.quantity, self.side, self.kwargs = quantity, side, kwargs

    def generate_signals(self, context):
        return []

    def generate_orders(self, signals, context):
        if self._sequence:
            return []
        self._sequence = 1
        return [
            Order(
                order_id="test-1",
                strategy=self.name,
                instrument="NSE:SYNTH_A",
                side=self.side,
                quantity=self.quantity,
                submitted_at=context.as_of,
                **self.kwargs,
            )
        ]


def engine(**kwargs):
    from quantum.backtesting.engine import BacktestEngine, SimulationConfig
    from quantum.execution.costs import CostSchedule
    from quantum.risk.engine import RiskLimits

    return BacktestEngine(
        SimulationConfig(
            initial_cash=10000,
            participation_rate=0.1,
            half_spread_bps=0,
            slippage_bps=0,
            impact_bps=0,
            **kwargs,
        ),
        CostSchedule.synthetic_example(),
        RiskLimits(max_position_weight=1, max_gross_exposure=1, max_net_exposure=1),
    )


def test_next_event_fills_and_partial_fills_share_bar_volume_budget():
    result = engine().run(batch([100, 101, 102, 103], [100, 20, 40, 100]), OneOrder(quantity=10))
    assert [fill["quantity"] for fill in result["fills"]] == [2, 4, 4]
    assert [fill["price"] for fill in result["fills"]] == [101, 102, 103]
    assert all(fill["timestamp"] > result["orders"][0]["submitted_at"] for fill in result["fills"])
    assert result["orders"][0]["status"] == "FILLED"
    assert result["positions"] == {"NSE:SYNTH_A": 10}
    assert result["result_class"] == "SYNTHETIC_SIMULATION"
    assert result["net_pnl"] == pytest.approx(result["gross_pnl"] - result["transaction_costs"])


@pytest.mark.parametrize("kind,trigger,expected", [("LIMIT", 99, 98), ("STOP", 103, 105)])
def test_limit_and_stop_use_next_completed_close_and_not_favourable_intrabar_extremes(
    kind, trigger, expected
):
    params = {"limit_price": trigger} if kind == "LIMIT" else {"stop_price": trigger}
    result = engine().run(batch([100, 101, 98, 105]), OneOrder(order_type=kind, **params))
    assert result["fills"][0]["price"] == expected


def test_engine_determinism_and_end_of_data_cancellation():
    first = engine().run(
        batch([100, 101, 102]), OneOrder(quantity=20, order_type="LIMIT", limit_price=96)
    )
    second = engine().run(
        batch([100, 101, 102]), OneOrder(quantity=20, order_type="LIMIT", limit_price=96)
    )
    assert first == second
    assert first["fills"] == []
    assert first["orders"][0]["status"] == "CANCELLED"
    assert any(item["reason"] == "END_OF_DATA" for item in first["events"])


def test_kill_disconnect_and_duplicate_ids_fail_without_real_order_path():
    from quantum.backtesting.engine import BacktestEngine, SimulationConfig
    from quantum.execution.costs import CostSchedule
    from quantum.risk.engine import RiskLimits

    replay = BacktestEngine(
        SimulationConfig(initial_cash=10000), CostSchedule.synthetic_example(), RiskLimits()
    )
    replay.kill("HUMAN_STOP")
    result = replay.run(batch([100, 101, 102]), OneOrder())
    assert not result["fills"]
    assert any(event.get("reason") == "HUMAN_STOP" for event in result["events"])
    replay = engine()
    replay.disconnect()
    assert not replay.run(batch([100, 101]), OneOrder())["fills"]


def test_live_mode_delayed_data_and_wrong_instrument_are_unavailable():
    from quantum.backtesting.engine import SimulationConfig

    with pytest.raises(ValueError):
        SimulationConfig(mode="LIVE")
    data = batch([100, 101, 102])
    frame = data.frame.copy()
    frame.loc[0, "available_at"] += pd.Timedelta(minutes=5)
    with pytest.raises(ValueError, match="Delayed|knowledge"):
        engine().run(DataBatch(frame, data.provenance), OneOrder())


def test_price_gap_rejects_pending_order_before_additional_execution():
    class Oversized(OneOrder):
        pass

    result = engine().run(batch([100, 100, 50, 50], [100, 20, 20, 100]), Oversized(quantity=60))
    assert len(result["fills"]) == 1  # remaining order rejected at 50% gap
    assert (
        result["orders"][0]["status"] == "CANCELLED" or result["orders"][0]["status"] == "REJECTED"
    )


def test_strategy_shutdown_runs_even_if_callback_raises():
    class Broken(OneOrder):
        def on_market_data(self, bar):
            super().on_market_data(bar)
            raise ValueError("research failure")

    strategy = Broken()
    with pytest.raises(ValueError, match="research failure"):
        engine().run(batch([100, 101]), strategy)
    assert not strategy._active


def test_incomplete_cross_symbol_sessions_cannot_use_unpriced_stale_holdings():
    data = generate_synthetic(periods=8)
    missing = data.frame.drop(index=data.frame.index[-1]).reset_index(drop=True)
    with pytest.raises(ValueError, match="synchron|session|schedule"):
        engine().run(DataBatch(missing, data.provenance), OneOrder())


def test_duplicate_order_id_is_rejected_after_a_real_acknowledgement():
    class Duplicate(OneOrder):
        def generate_orders(self, signals, context):
            original = super().generate_orders(signals, context)
            return original * 2

    result = engine().run(batch([100, 101, 102]), Duplicate())
    assert len(result["orders"]) == 1
    assert result["orders"][0]["status"] == "FILLED"
    assert len(result["fills"]) == 1
    assert any(event["reason"] == "DUPLICATE_ORDER" for event in result["events"])


def test_future_changes_leave_past_fills_unchanged():
    first = engine().run(batch([100, 101, 102, 103]), OneOrder())
    second = engine().run(batch([100, 101, 102, 200]), OneOrder())
    assert first["fills"] == second["fills"]
    assert first["equity_curve"][:3] == second["equity_curve"][:3]


def test_daily_loss_really_cancels_unfilled_quantity_not_merely_a_price_rejection():
    from quantum.backtesting.engine import BacktestEngine, SimulationConfig
    from quantum.execution.costs import CostSchedule
    from quantum.risk.engine import RiskLimits

    replay = BacktestEngine(
        SimulationConfig(
            initial_cash=10000,
            participation_rate=0.1,
            half_spread_bps=0,
            slippage_bps=0,
            impact_bps=0,
        ),
        CostSchedule.synthetic_example(),
        RiskLimits(
            max_position_weight=1,
            max_gross_exposure=1,
            max_net_exposure=1,
            max_daily_loss=0.0001,
            max_drawdown=0.5,
            max_price_deviation=0.5,
        ),
    )
    result = replay.run(batch([100, 100, 90, 90], [100, 100, 20, 20]), OneOrder(quantity=30))
    assert len(result["fills"]) == 1
    assert result["orders"][0]["status"] == "CANCELLED"
    assert any(event["reason"] == "RISK_CIRCUIT" for event in result["events"])
