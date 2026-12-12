import pytest

from quantum.strategies.market_making.models import MMConfig, Scenario
from quantum.strategies.market_making.scenarios import SyntheticTape, generate_scenario
from quantum.strategies.market_making.validation import walk_forward


def test_walk_forward_cannot_certify_a_non_synthetic_input():
    tape = generate_scenario(Scenario(steps=8))
    with pytest.raises(ValueError, match="synthetic"):
        walk_forward(
            SyntheticTape(tape.events, "not_synthetic", 42, False),
            MMConfig(),
            train_steps=2,
            test_steps=2,
        )


def test_walk_forward_validates_training_events_not_just_test_slices():
    tape = generate_scenario(Scenario(steps=8))
    events = list(tape.events)
    events[1] = events[1].model_copy(update={"source": "unverified_external"})
    with pytest.raises(ValueError, match="source"):
        walk_forward(
            SyntheticTape(tuple(events), "invalid_training", 42),
            MMConfig(),
            train_steps=2,
            test_steps=2,
        )
