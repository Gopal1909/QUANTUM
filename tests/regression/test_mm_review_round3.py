"""Round-three financial blockers: causal risk circuits and sell exposure."""

from datetime import timedelta

import pytest
from test_mm_review_round2 import START, D, config, funded_sim, run, snapshot, trade

from quantum.execution.models import Side
from quantum.risk.engine import RiskLimits
from quantum.strategies.market_making.execution_simulator import MarketMakingSimulator
from quantum.strategies.market_making.scenarios import SyntheticTape


def test_mm_received_risk_circuit_is_invariant_to_undelivered_price_loss():
    results = [
        run(
            (
                snapshot(received=100),
                snapshot(50, 2, mid=hidden, received=500),
                trade(200, 3, received=500),
            ),
            config(
                initial_inventory=100,
                target_inventory=100,
                inventory_limit=200,
                submission_ms=500,
            ),
            RiskLimits(max_daily_loss=0.0001),
        )
        for hidden in (100, 99.85)
    ]
    assert results[0]["quotes"] == results[1]["quotes"]
    assert results[0]["order_events"] == results[1]["order_events"]
    assert [e["status"] for e in results[1]["order_events"]] == ["SUBMITTED", "SUBMITTED"]
    assert all(
        e["timestamp"] == (START + timedelta(milliseconds=100)).isoformat()
        for e in results[1]["order_events"]
    )


def test_mm_exchange_circuit_refuses_arrival_without_halting_received_decision():
    sim = MarketMakingSimulator(
        config(initial_inventory=100, target_inventory=100, inventory_limit=200, submission_ms=50),
        RiskLimits(max_daily_loss=0.0001),
    )
    result = sim.run(
        SyntheticTape(
            (
                snapshot(received=100),
                snapshot(50, 2, mid=99.85, received=500),
                trade(200, 3, received=500),
            ),
            "exchange-circuit",
            42,
        )
    )
    assert [e["status"] for e in result["order_events"]] == [
        "SUBMITTED",
        "SUBMITTED",
        "REJECTED",
        "REJECTED",
    ]
    assert all(e["reason"] == "DAILY_LOSS" for e in result["order_events"][2:])
    assert sim._exchange_risk.halted
    assert not sim.risk.halted
    assert not result["fills"]


def test_mm_received_circuit_halts_when_loss_is_delivered():
    sim = MarketMakingSimulator(
        config(initial_inventory=100, target_inventory=100, inventory_limit=200, submission_ms=500),
        RiskLimits(max_daily_loss=0.0001),
    )
    result = sim.run(
        SyntheticTape(
            (snapshot(received=100), snapshot(50, 2, mid=99.85, received=150), trade(200, 3)),
            "received-circuit",
            42,
        )
    )
    cancellations = [e for e in result["order_events"] if e["status"] == "CANCELLED"]
    assert len(cancellations) == 2
    assert all(
        e["timestamp"] == (START + timedelta(milliseconds=150)).isoformat() for e in cancellations
    )
    assert sim.risk.halted


def test_mm_manual_kill_halts_both_risk_clocks():
    sim = MarketMakingSimulator(config())
    sim.kill("MANUAL_STOP")
    result = sim.run(SyntheticTape((snapshot(), trade(200, 2)), "manual-stop", 42))
    assert sim.risk.halted and sim._exchange_risk.halted
    assert not result["quotes"] and not result["fills"]


@pytest.mark.parametrize(
    ("overrides", "reason"),
    [
        ({}, "POSITION_EXPOSURE"),
        ({"max_position_weight": 1, "max_gross_exposure": 0.25}, "GROSS_EXPOSURE"),
        ({"max_position_weight": 1, "max_net_exposure": 0.25}, "NET_EXPOSURE"),
    ],
)
def test_mm_sell_exposure_uses_post_cost_nav(overrides, reason):
    result = run(
        (snapshot(), trade(200, 2, received=500)),
        config(
            initial_cash=D(1000),
            initial_inventory=2,
            target_inventory=0,
            hedging=True,
            hedge_threshold=1,
            hedge_fraction=0.5,
            hedge_slippage_bps=0,
            taker_bps=70000,
        ),
        RiskLimits(max_daily_loss=0.99, max_drawdown=0.99, **overrides),
    )
    assert not result["fills"]
    assert result["order_events"][0]["reason"] == reason


@pytest.mark.parametrize("pending_side", [Side.BUY, Side.SELL])
def test_mm_sale_exposure_reserves_pending_worst_case(pending_side):
    sim = funded_sim(initial_cash=D(1000), maker_bps=0)
    sim.account.apply_fill("inventory", sim.config.instrument, Side.BUY, 2, D(100))
    sim._submit(pending_side, D(100), 1)
    assert sim._tickets["q1"].status == "SUBMITTED"
    sim.risk.limits = RiskLimits(max_position_weight=0.25)
    # Without pending risk the sale leaves 100 / 500 = 20%. A pending
    # buy reserves another 100, or a pending sell reserves its 200 fee
    # without being credited with an unconfirmed inventory reduction.
    sim.config = sim.config.model_copy(
        update={
            "operational_cost_per_fill": D(200 if pending_side == Side.SELL else 0),
            "taker_bps": D(30000 if pending_side == Side.SELL else 50000),
        }
    )
    sim._submit(Side.SELL, D(100), 1, "HEDGE")
    assert sim._events[-1]["reason"] == "POSITION_EXPOSURE"


def test_mm_fill_rechecks_sale_exposure_after_cash_cost_change():
    sim = funded_sim(initial_cash=D(1000), maker_bps=0, taker_bps=10000)
    sim.account.apply_fill("inventory", sim.config.instrument, Side.BUY, 2, D(100))
    sim._submit(Side.SELL, D(100), 1, "HEDGE")
    ticket = sim._tickets["q1"]
    assert ticket.status == "SUBMITTED"
    sim._exchange_risk.limits = RiskLimits(max_position_weight=0.25)
    sim.account.apply_fill("other-fee", sim.config.instrument, Side.BUY, 1, D(100), D(400))
    # The extra holding plus fee changes execution exposure to 200 / 500.
    assert sim._fill(ticket, 1, D(100)) == 0
    assert sim._events[-1]["reason"] == "POSITION_EXPOSURE"


def test_mm_sale_proceeds_can_still_fund_own_fees():
    sim = funded_sim(initial_cash=D(1000), maker_bps=0, taker_bps=10000)
    sim.account.apply_fill("inventory", sim.config.instrument, Side.BUY, 10, D(100))
    sim._submit(Side.SELL, D(100), 1, "HEDGE")
    assert sim._fill(sim._tickets["q1"], 1, D(100)) == 1
    assert sim.account.cash == 0


def test_mm_known_fill_costs_update_received_risk_immediately():
    sim = MarketMakingSimulator(
        config(
            initial_cash=D(1000),
            initial_inventory=2,
            target_inventory=0,
            hedging=True,
            hedge_threshold=1,
            hedge_fraction=0.5,
            hedge_slippage_bps=0,
            taker_bps=100,
        ),
        RiskLimits(max_daily_loss=0.0001),
    )
    result = sim.run(SyntheticTape((snapshot(), trade(200, 2, received=500)), "own-fill", 42))
    assert len(result["fills"]) == 1
    assert sim.risk.halted
    assert sim.risk._last_observed == START + timedelta(milliseconds=20)
    assert sim.risk._previous_equity == sim.account.nav({sim.config.instrument: D(100)})
