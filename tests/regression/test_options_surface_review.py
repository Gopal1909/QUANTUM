"""Review regressions for synthetic snapshot precision and slice identity."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pandas as pd
import pytest

from quantum.research.options.surface import build_surface
from tests.unit.test_options_surface import AS_OF, quote


@pytest.mark.parametrize("nanoseconds", [1, 999])
def test_surface_rejects_submicrosecond_cutoff_before_age_truncation(nanoseconds):
    observation = quote()
    surface = build_surface((observation,), AS_OF, rate=0, max_age_seconds=0)
    assert surface.volatility(100, 1) == pytest.approx(0.2)
    cutoff = pd.Timestamp(AS_OF) + pd.Timedelta(nanoseconds, unit="ns")
    with pytest.raises(ValueError, match="microsecond precision"):
        build_surface((observation,), cutoff, rate=0, max_age_seconds=0)


def test_surface_refuses_observation_one_nanosecond_after_cutoff():
    cutoff = pd.Timestamp(AS_OF) - pd.Timedelta(1, unit="ns")
    with pytest.raises(ValueError, match="microsecond precision|future"):
        build_surface((quote(),), cutoff, rate=0, max_age_seconds=0)


def test_surface_rejects_distinct_expiries_collapsing_to_one_float_time():
    expiry = datetime(9000, 1, 1, tzinfo=UTC)
    observations = tuple(
        observation.model_copy(
            update={
                "contract": observation.contract.model_copy(update={"expiry": instant}),
                "bid": Decimal("50"),
                "ask": Decimal("50"),
            }
        )
        for observation, instant in (
            (quote(90), expiry),
            (quote(110), expiry + timedelta(microseconds=1)),
        )
    )
    first, second = observations
    assert first.contract.expiry != second.contract.expiry
    time = first.contract.time_to_expiry(AS_OF)
    assert time == second.contract.time_to_expiry(AS_OF) == 6980.632876712329
    # Each real slice has only its own strike; merging them fabricates K=100 support.
    for observation in observations:
        surface = build_surface((observation,), AS_OF, rate=0, max_age_seconds=0)
        assert surface.points[0].volatility is not None
        with pytest.raises(ValueError, match="support"):
            surface.volatility(100, time)
    with pytest.raises(ValueError, match="collapse"):
        build_surface(observations, AS_OF, rate=0, max_age_seconds=0)
