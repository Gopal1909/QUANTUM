from decimal import Decimal


def test_final_curve_matches_account_even_when_last_event_is_a_hedge_arrival():
    from quantum.strategies.market_making.execution_simulator import MarketMakingSimulator
    from quantum.strategies.market_making.models import MMConfig, Scenario
    from quantum.strategies.market_making.scenarios import generate_scenario

    result = MarketMakingSimulator(
        MMConfig(hedge_threshold=1, queue_scenario="optimistic", refresh_ms=100)
    ).run(generate_scenario(Scenario(steps=30)))
    assert Decimal(result["curve"][-1]["equity"]) == Decimal(
        result["parameters"]["initial_cash"]
    ) + Decimal(result["pnl"]["net_pnl"])
    assert result["curve"][-1]["inventory"] == result["risk"]["inventory"]


def test_decision_hedge_price_uses_received_book_not_unseen_exchange_book():
    from datetime import timedelta

    from quantum.strategies.market_making.execution_simulator import MarketMakingSimulator
    from quantum.strategies.market_making.models import MMConfig, Scenario
    from quantum.strategies.market_making.scenarios import SyntheticTape, generate_scenario

    tape = generate_scenario(Scenario(steps=10))
    # Delay all receive events enough that hidden newer prices exist at decisions.
    events = []
    from quantum.research.microstructure.models import PriceLevel

    for index, event in enumerate(tape.events):
        updates = {"receive_timestamp": event.exchange_timestamp + timedelta(milliseconds=150)}
        if index == 2:
            updates["bids"] = [PriceLevel(price=101.0, size=20)]
            updates["asks"] = [PriceLevel(price=101.1, size=20)]
        events.append(event.model_copy(update=updates))
    config = MMConfig(target_inventory=0, hedge_threshold=1, hedge_ms=500, refresh_ms=100)
    result = MarketMakingSimulator(config).run(SyntheticTape(events, "delayed", 42))
    first = result["quotes"][0]
    expected = Decimal(str(tape.events[0].bids[0].price)) * (
        1 - config.hedge_slippage_bps / Decimal(10000)
    )
    assert first["kind"] == "HEDGE"
    assert Decimal(first["price"]) == expected
