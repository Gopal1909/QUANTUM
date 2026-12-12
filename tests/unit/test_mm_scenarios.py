def test_scenarios_are_seeded_and_explicitly_synthetic():
    from quantum.strategies.market_making.models import Scenario
    from quantum.strategies.market_making.scenarios import SCENARIOS, generate_scenario

    for name in SCENARIOS:
        tape = generate_scenario(Scenario(name=name, steps=12))
        assert tape.synthetic is True
        assert tape.events == generate_scenario(Scenario(name=name, steps=12)).events
        assert len(tape.events) >= 12
        assert all(e.source == "synthetic" for e in tape.events)
        assert all(e.receive_timestamp >= e.exchange_timestamp for e in tape.events)
    balanced = generate_scenario(Scenario(steps=12))
    assert balanced.dataset_version.startswith("v1_")
    assert (
        balanced.dataset_version != generate_scenario(Scenario(steps=12, seed=43)).dataset_version
    )
