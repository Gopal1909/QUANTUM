def test_held_inventory_bootstrap_and_pending_buys_obey_mandatory_risk():
    import pytest

    from quantum.risk.engine import RiskLimits
    from quantum.strategies.market_making.execution_simulator import MarketMakingSimulator
    from quantum.strategies.market_making.models import MMConfig, Scenario
    from quantum.strategies.market_making.scenarios import generate_scenario

    tape = generate_scenario(Scenario(steps=10))
    with pytest.raises(ValueError, match="Initial inventory risk: RESTRICTED_INSTRUMENT"):
        MarketMakingSimulator(MMConfig(), RiskLimits(restricted_instruments=("NSE:SYNTH_MM",))).run(
            tape
        )
    r = MarketMakingSimulator(
        MMConfig(initial_inventory=0, target_inventory=0), RiskLimits(max_order_quantity=1)
    ).run(tape)
    assert not r["fills"]
    assert any(e["reason"] == "ORDER_QUANTITY" for e in r["order_events"])


def test_delayed_feed_is_not_treated_as_fresh_at_receipt():
    from quantum.strategies.market_making.execution_simulator import MarketMakingSimulator
    from quantum.strategies.market_making.models import MMConfig, Scenario
    from quantum.strategies.market_making.scenarios import generate_scenario

    tape = generate_scenario(Scenario(name="stale", steps=80))
    result = MarketMakingSimulator(
        MMConfig(feed_ms=10000, initial_inventory=0, target_inventory=0)
    ).run(tape)
    assert not result["fills"] and not result["quotes"]
