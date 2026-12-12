"""Uncalibrated scenario probabilities and descriptive reliability diagnostics."""

import math


def fill_probability(
    distance: float,
    seconds: float,
    *,
    arrival_rate: float = 1.0,
    decay: float = 10.0,
    queue_ahead: float = 0.0,
    size: int = 1,
    volatility: float = 0.0,
    flow: float = 0.0,
) -> float:
    """Uncalibrated chance of a scenario fill event over ``seconds``.

    Assumed intensity: arrival_rate * exp(-decay * distance / (1 + volatility)
    + flow) / (size + queue_ahead). Distance is nonnegative absolute price;
    volatility is a dimensionless sensitivity multiplier, and signed flow is
    dimensionless pressure *toward this order*. These arbitrary features require
    external estimation/validation. This is not a full-size queue fill law.
    """
    for name, value in (
        ("distance", distance),
        ("seconds", seconds),
        ("arrival_rate", arrival_rate),
        ("decay", decay),
        ("queue_ahead", queue_ahead),
        ("volatility", volatility),
        ("flow", flow),
    ):
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
        ):
            raise ValueError(f"{name} must be finite numeric")
        if name != "flow" and value < 0:
            raise ValueError(f"{name} must be nonnegative")
    if type(size) is not int or size < 1:
        raise ValueError("size must be a positive integer")
    if seconds == 0 or arrival_rate == 0:
        return 0.0
    log_exposure = (
        math.log(arrival_rate)
        + math.log(seconds)
        - decay * (distance / (1 + volatility))
        + flow
        - math.log(size)
        - math.log1p(queue_ahead / size)
    )
    if log_exposure > 7:
        return 1.0
    return -math.expm1(-math.exp(log_exposure))


def reliability(predictions, outcomes) -> dict:
    """Describe supplied binary observations using Brier score and ten fixed bins.

    Calibration error is count-weighted absolute bin prediction/outcome error.
    These in-sample diagnostics neither fit a model nor establish calibration.
    Empty bins are omitted; probability 1 belongs to the last bin.
    """
    pairs = list(zip(predictions, outcomes, strict=True))
    count = len(pairs)
    if not count:
        raise ValueError("at least one observation is required")
    for p, y in pairs:
        if not isinstance(p, (int, float)) or not math.isfinite(p) or not 0 <= p <= 1:
            raise ValueError("predictions must be finite probabilities in [0, 1]")
        if not isinstance(y, (int, float)) or not math.isfinite(y) or y not in (0, 1):
            raise ValueError("outcomes must be binary 0/1")
    bins = []
    for index in range(10):
        bucket = [(p, y) for p, y in pairs if min(int(p * 10), 9) == index]
        if bucket:
            bins.append(
                {
                    "lower": index / 10,
                    "upper": (index + 1) / 10,
                    "count": len(bucket),
                    "mean_prediction": math.fsum(p for p, _ in bucket) / len(bucket),
                    "observed_rate": math.fsum(y for _, y in bucket) / len(bucket),
                }
            )
    return {
        "count": count,
        "brier_score": math.fsum((p - y) ** 2 for p, y in pairs) / count,
        "mean_prediction": math.fsum(p for p, _ in pairs) / count,
        "observed_rate": math.fsum(y for _, y in pairs) / count,
        "calibration_error": math.fsum(
            b["count"] * abs(b["mean_prediction"] - b["observed_rate"]) for b in bins
        )
        / count,
        "bins": bins,
        "evidence": "descriptive_only_not_calibration",
    }
