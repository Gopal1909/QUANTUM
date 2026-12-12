def test_adverse_selection_fixture_has_forward_informed_price_innovations():
    from quantum.research.microstructure.models import AggressorSide
    from quantum.strategies.market_making.models import Scenario
    from quantum.strategies.market_making.scenarios import generate_scenario

    tape = generate_scenario(Scenario(name="adverse_selection", steps=20))
    comparisons = []
    for i in range(1, len(tape.events) - 2, 2):
        trade = tape.events[i]
        before = tape.events[i - 1]
        after = tape.events[i + 1]
        pre = (before.bids[0].price + before.asks[0].price) / 2
        post = (after.bids[0].price + after.asks[0].price) / 2
        sign = 1 if trade.aggressor_side == AggressorSide.BUY else -1
        comparisons.append(sign * (post - pre))
    assert comparisons and all(change > 0 for change in comparisons)
