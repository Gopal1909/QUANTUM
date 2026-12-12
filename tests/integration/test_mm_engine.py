from decimal import Decimal


def test_event_simulation_reconciles_and_enforces_inventory():
    from quantum.strategies.market_making.execution_simulator import MarketMakingSimulator
    from quantum.strategies.market_making.models import MMConfig, Scenario
    from quantum.strategies.market_making.scenarios import generate_scenario

    config = MMConfig(
        queue_scenario="optimistic",
        refresh_ms=100,
        inventory_limit=25,
        initial_inventory=10,
        target_inventory=10,
        hedge_threshold=3,
    )
    tape = generate_scenario(Scenario(steps=80))
    result = MarketMakingSimulator(config).run(tape)
    assert result["synthetic"] is True
    assert result["fills"]
    p = result["pnl"]
    assert abs(
        Decimal(p["net_pnl"])
        - (
            Decimal(p["gross_spread_capture"])
            + Decimal(p["inventory_holding_pnl"])
            + Decimal(p["hedge_execution_pnl"])
            - Decimal(p["total_costs"])
        )
    ) < Decimal("0.00000001")
    assert abs(
        Decimal(p["net_pnl"])
        - (Decimal(p["realized_pnl"]) + Decimal(p["unrealized_pnl"]) - Decimal(p["total_costs"]))
    ) < Decimal("0.00000001")
    assert all(0 <= pt["inventory"] <= config.inventory_limit for pt in result["curve"])
    assert all(f["synthetic"] for f in result["fills"])
    assert result["risk"]["live_execution"] == "UNAVAILABLE"


def test_latency_changes_execution_not_just_reported_time():
    from quantum.strategies.market_making.execution_simulator import MarketMakingSimulator
    from quantum.strategies.market_making.models import MMConfig, Scenario
    from quantum.strategies.market_making.scenarios import generate_scenario

    tape = generate_scenario(Scenario(steps=30))
    fast = MarketMakingSimulator(MMConfig(queue_scenario="optimistic", hedging=False)).run(tape)
    slow = MarketMakingSimulator(
        MMConfig(submission_ms=10000, quote_ttl_ms=500, queue_scenario="optimistic", hedging=False)
    ).run(tape)
    assert len(fast["fills"]) > len(slow["fills"])
    assert any(e["reason"] == "EXPIRED" for e in slow["order_events"])


def test_future_perturbation_preserves_past_quotes_and_fills():
    from quantum.strategies.market_making.execution_simulator import MarketMakingSimulator
    from quantum.strategies.market_making.models import MMConfig, Scenario
    from quantum.strategies.market_making.scenarios import SyntheticTape, generate_scenario

    tape = generate_scenario(Scenario(steps=30))
    prefix = SyntheticTape(tape.events[:30], tape.name, tape.seed)
    a = MarketMakingSimulator(MMConfig()).run(tape)
    b = MarketMakingSimulator(MMConfig()).run(prefix)
    end = prefix.events[-1].exchange_timestamp.isoformat()
    assert [f for f in a["fills"] if f["timestamp"] <= end] == b["fills"]
    assert [q for q in a["quotes"] if q["created_at"] <= end] == b["quotes"]
