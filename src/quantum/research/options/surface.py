"""Snapshot European continuous-yield baseline; interpolation is NOT arbitrage-free.

ACT/365F times are measured from as_of, not quote time. Supplied IVs remain
unverified metadata: only midpoint inversions contribute knots. No extrapolation,
repair, temporal replay or executable-arbitrage certification is provided.
"""

import math
from bisect import bisect_left
from dataclasses import dataclass
from datetime import UTC, datetime

from quantum.data.models import Provenance, _require_action_microseconds

from .implied_volatility import implied_volatility
from .models import OptionObservation
from .pricing import _moneyness, _number
from .providers import OptionDataset


@dataclass(frozen=True)
class SurfacePoint:
    observation: OptionObservation
    time: float
    strike: float
    volatility: float | None
    source: str
    status: str
    supplied_iv: float | None
    supplied_iv_status: str
    limitations: tuple[str, ...]


@dataclass(frozen=True)
class VolatilitySurface:
    observations: tuple[OptionObservation, ...]
    as_of: datetime
    rate: float
    dividend: float
    max_age_seconds: float
    provenance: Provenance
    dataset_version: str
    points: tuple[SurfacePoint, ...]

    @property
    def synthetic(self):
        return self.provenance.synthetic

    def volatility(self, strike: float, time: float) -> float:
        strike = _number(strike, "strike", nonnegative=True)
        time = _number(time, "time", nonnegative=True)
        if strike == 0 or time == 0:
            raise ValueError("strike and time must be positive")
        for point in self.points:
            if point.strike == strike and point.time == time and point.volatility is not None:
                return point.volatility
        times = sorted({p.time for p in self.points if p.volatility is not None})
        if not times or time < times[0] or time > times[-1]:
            raise ValueError("outside observed time support")
        k = -_moneyness(float(self.observations[0].spot), strike, time, self.rate, self.dividend)
        index = bisect_left(times, time)
        if times[index] == time:
            return math.sqrt(self._variance(time, k) / time)
        left, right = times[index - 1], times[index]
        weight = (time - left) / (right - left)
        w = (1 - weight) * self._variance(left, k) + weight * self._variance(right, k)
        return math.sqrt(w / time)

    def diagnostics(self) -> dict:
        """Fresh descriptive reports; grid checks are not a global certification."""
        from .diagnostics import strike_diagnostics
        from .pricing import bsm_price

        times = sorted({p.time for p in self.points if p.volatility is not None})
        violations = []
        checks = 0
        for left, right in zip(times, times[1:], strict=False):
            grids = [
                [
                    -_moneyness(float(p.observation.spot), p.strike, t, self.rate, self.dividend)
                    for p in self.points
                    if p.time == t and p.volatility is not None
                ]
                for t in (left, right)
            ]
            lo = max(min(grid) for grid in grids)
            hi = min(max(grid) for grid in grids)
            # Union of breakpoints on intersected support suffices for the
            # piecewise-linear total-variance difference at these expiries.
            ks = {k for grid in grids for k in grid if lo <= k <= hi}
            for k in sorted(ks):
                early, late = self._variance(left, k), self._variance(right, k)
                checks += 1
                if late < early:
                    violations.append(
                        dict(
                            earlier_time=left,
                            later_time=right,
                            k=k,
                            earlier_total_variance=early,
                            later_total_variance=late,
                        )
                    )
        shapes = []
        for time in times:
            grid = sorted(
                (p for p in self.points if p.time == time and p.volatility is not None),
                key=lambda p: p.strike,
            )
            if len(grid) < 3:
                shapes.append(dict(time=time, status="insufficient_strikes"))
                continue
            prices = [
                bsm_price(
                    float(p.observation.spot),
                    p.strike,
                    time,
                    self.rate,
                    p.volatility,
                    "CALL",
                    self.dividend,
                )
                for p in grid
            ]
            shape = strike_diagnostics([p.strike for p in grid], prices)
            shapes.append(
                dict(
                    time=time,
                    **{
                        key: tuple(value) if isinstance(value, list) else value
                        for key, value in shape.items()
                    },
                )
            )
        return dict(
            label="Baseline total-variance interpolation; not arbitrage-free",
            arbitrage_free=False,
            calendar_checks=checks,
            calendar_violations=tuple(violations),
            strike_checks=tuple(shapes),
            limitations="sampled repriced strike checks only; not executable arbitrage; "
            "no global butterfly guarantee, no repair, no extrapolation",
        )

    def _variance(self, time, k):
        grid = sorted(
            (
                -_moneyness(float(p.observation.spot), p.strike, time, self.rate, self.dividend),
                p.volatility**2 * time,
            )
            for p in self.points
            if p.time == time and p.volatility is not None
        )
        xs = [x for x, _ in grid]
        if k < xs[0] or k > xs[-1]:
            raise ValueError("outside observed moneyness support")
        index = bisect_left(xs, k)
        if xs[index] == k:
            return grid[index][1]
        x0, w0 = grid[index - 1]
        x1, w1 = grid[index]
        weight = (k - x0) / (x1 - x0)
        return (1 - weight) * w0 + weight * w1


def build_surface(observations, as_of, *, rate, dividend=0.0, max_age_seconds):
    if not isinstance(as_of, datetime) or as_of.tzinfo is None or as_of.utcoffset() is None:
        raise ValueError("as_of must be aware datetime")
    _require_action_microseconds(as_of)
    as_of = as_of.astimezone(UTC)
    rate = _number(rate, "rate")
    dividend = _number(dividend, "dividend")
    max_age_seconds = _number(max_age_seconds, "max_age_seconds", nonnegative=True)
    # Bound consumption even for generators, before performing numerical inversions.
    from itertools import islice

    observations = tuple(islice(observations, 2049))
    if not 1 <= len(observations) <= 2048:
        raise ValueError("surface requires 1..2048 observations")
    if any(not isinstance(o, OptionObservation) for o in observations):
        raise ValueError("surface inputs must be OptionObservation records")
    dataset = OptionDataset(observations, observations[0].provenance)
    first = dataset.observations[0]
    keys = set()
    contracts = set()
    for o in dataset.observations:
        o.require_available(as_of, max_age_seconds=max_age_seconds)
        if o.contract.exercise_style != "EUROPEAN":
            raise ValueError("EUROPEAN continuous yield only")
        if (
            o.contract.underlying,
            o.contract.currency,
            o.contract.multiplier,
            o.contract.settlement,
            o.spot,
            o.exchange_timestamp,
        ) != (
            first.contract.underlying,
            first.contract.currency,
            first.contract.multiplier,
            first.contract.settlement,
            first.spot,
            first.exchange_timestamp,
        ):
            raise ValueError("inconsistent underlying/currency/multiplier/settlement/spot snapshot")
        key = (o.contract.expiry, o.contract.strike)
        if key in keys or o.contract.contract_id in contracts:
            raise ValueError("duplicate surface knot or contract; snapshot is not temporal replay")
        keys.add(key)
        contracts.add(o.contract.contract_id)
        # Refuse float conversion collapse/overflow before filtering failed inversions.
        for value in (o.spot, o.contract.strike):
            converted = float(value)
            if not math.isfinite(converted) or converted <= 0:
                raise ValueError("unsupported numeric domain: spot/strike conversion")
    numeric_keys = set()
    expiries_by_time = {}
    for o in dataset.observations:
        time = o.contract.time_to_expiry(as_of)
        if time in expiries_by_time and expiries_by_time[time] != o.contract.expiry:
            raise ValueError("numeric time collapse of distinct surface expiries")
        expiries_by_time[time] = o.contract.expiry
        strike = float(o.contract.strike)
        k = -_moneyness(float(o.spot), strike, time, rate, dividend)
        key = (time, k)
        if key in numeric_keys:
            raise ValueError("numeric grid collapse of distinct surface knots")
        numeric_keys.add(key)
    points = []
    for o in dataset.observations:
        time = o.contract.time_to_expiry(as_of)
        strike = float(o.contract.strike)
        try:
            result = implied_volatility(
                float(o.mid), float(o.spot), strike, time, rate, o.contract.option_type, dividend
            )
        except ValueError as exc:
            result = dict(volatility=None, status="invalid_midpoint", limitations=[str(exc)])
        source = "MIDPOINT_DERIVED" if result["volatility"] is not None else "REFUSED"
        points.append(
            SurfacePoint(
                o,
                time,
                strike,
                result["volatility"],
                source,
                result["status"],
                o.implied_volatility,
                o.iv_status,
                tuple(result["limitations"]),
            )
        )
    return VolatilitySurface(
        dataset.observations,
        as_of.astimezone(UTC),
        rate,
        dividend,
        max_age_seconds,
        dataset.provenance,
        dataset.dataset_version,
        tuple(points),
    )
