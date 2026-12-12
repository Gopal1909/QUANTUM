import pytest

from quantum.research.microstructure.models import PriceLevel
from quantum.strategies.market_making.models import MMConfig, Scenario
from quantum.strategies.market_making.scenarios import SyntheticTape, generate_scenario
from quantum.strategies.market_making.validation import walk_forward


@pytest.mark.parametrize("invalid", ["tick", "locked", "duplicate", "zero"])
def test_walk_forward_validates_entire_original_depth_contract(invalid):
    tape = generate_scenario(Scenario(steps=8))
    first = tape.events[0]
    update = {
        "tick": {"bids": [PriceLevel(price=99.951, size=20)]},
        "locked": {"asks": [PriceLevel(price=first.bids[0].price, size=20)]},
        "duplicate": {"bids": [first.bids[0], first.bids[0]]},
        "zero": {"bids": [PriceLevel(price=first.bids[0].price, size=0)]},
    }[invalid]
    tape = SyntheticTape((first.model_copy(update=update), *tape.events[1:]), "bad_training", 42)
    with pytest.raises(ValueError, match="tick|Invalid snapshot"):
        walk_forward(tape, MMConfig(), train_steps=2, test_steps=2)
