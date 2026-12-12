import pandas as pd
import pytest


def test_split_adjusts_only_pre_effective_target_bars_preserves_raw_and_labels_basis():
    from quantum.data import apply_split, generate_synthetic, validate_bars

    raw = generate_synthetic(periods=4)
    before = raw.frame.copy(deep=True)
    effective = raw.frame.timestamp.iloc[2]
    known = effective - pd.Timedelta(days=1)
    adjusted = apply_split(
        raw, "NSE:SYNTH_A", effective_at=effective, ratio=2, known_at=known, as_of=effective
    )
    mask = (raw.frame.instrument == "NSE:SYNTH_A") & (raw.frame.timestamp < effective)
    prices = ["open", "high", "low", "close"]
    pd.testing.assert_frame_equal(adjusted.frame.loc[mask, prices], raw.frame.loc[mask, prices] / 2)
    pd.testing.assert_series_equal(
        adjusted.frame.loc[mask, "volume"], raw.frame.loc[mask, "volume"] * 2
    )
    pd.testing.assert_frame_equal(adjusted.frame.loc[~mask], raw.frame.loc[~mask])
    assert (adjusted.frame.loc[mask, "available_at"] >= effective).all()
    pd.testing.assert_frame_equal(raw.frame, before)
    assert adjusted.provenance.price_basis == "split_adjusted"
    assert raw.provenance.price_basis == "raw"
    action = adjusted.provenance.actions[0]
    assert action.instrument == "NSE:SYNTH_A"
    assert action.ratio == 2
    assert pd.Timestamp(action.known_at) == known
    assert pd.Timestamp(action.effective_at) == effective
    assert "research" in adjusted.provenance.notes
    assert validate_bars(adjusted).valid


@pytest.mark.parametrize(
    "which", ["unknown", "not_effective", "already_adjusted", "absent_instrument", "invalid_raw"]
)
def test_split_fails_closed_when_action_cannot_be_used(which):
    from quantum.data import DataBatch, apply_split, generate_synthetic

    raw = generate_synthetic(periods=4)
    effective = raw.frame.timestamp.iloc[2]
    known = effective - pd.Timedelta(days=1)
    cutoff = effective
    instrument = "NSE:SYNTH_A"
    if which == "unknown":
        known = effective + pd.Timedelta(days=1)
    elif which == "not_effective":
        cutoff = effective - pd.Timedelta(minutes=1)
    elif which == "already_adjusted":
        raw = apply_split(raw, instrument, effective, 2, known, cutoff)
    elif which == "absent_instrument":
        instrument = "NSE:ABSENT"
    else:
        raw = DataBatch(raw.frame.assign(close=-1.0), raw.provenance)
    with pytest.raises(ValueError):
        apply_split(raw, instrument, effective, 2, known, cutoff)


@pytest.mark.parametrize("ratio", [0, -1, float("nan"), float("inf"), True, "2"])
def test_split_rejects_invalid_ratio_before_math(ratio):
    from quantum.data import apply_split, generate_synthetic

    raw = generate_synthetic(periods=4)
    effective = raw.frame.timestamp.iloc[2]
    with pytest.raises(ValueError, match="ratio"):
        apply_split(raw, "NSE:SYNTH_A", effective, ratio, effective, effective)


@pytest.mark.parametrize("field", ["effective_at", "known_at", "as_of"])
def test_split_requires_aware_action_and_cutoff_times(field):
    from quantum.data import apply_split, generate_synthetic

    raw = generate_synthetic(periods=4)
    effective = raw.frame.timestamp.iloc[2]
    arguments = dict(effective_at=effective, ratio=2, known_at=effective, as_of=effective)
    arguments[field] = effective.tz_localize(None)
    with pytest.raises(ValueError, match="aware"):
        apply_split(raw, "NSE:SYNTH_A", **arguments)


def test_split_refuses_fractional_adjusted_volume_instead_of_rounding():
    from quantum.data import DataBatch, apply_split, generate_synthetic

    raw = generate_synthetic(periods=4)
    frame = raw.frame.assign(volume=1)
    effective = frame.timestamp.iloc[2]
    with pytest.raises(ValueError, match="integer|fractional"):
        apply_split(
            DataBatch(frame, raw.provenance), "NSE:SYNTH_A", effective, 1.5, effective, effective
        )


def test_split_refuses_lossy_integer_price_conversion_for_untouched_instruments():
    from quantum.data import DataBatch, apply_split, generate_synthetic

    raw = generate_synthetic(periods=4)
    frame = raw.frame.assign(open=2**53 + 1, high=2**53 + 1, low=2**53 + 1, close=2**53 + 1)
    effective = frame.timestamp.iloc[2]
    with pytest.raises(ValueError, match="precision|lossy"):
        apply_split(
            DataBatch(frame, raw.provenance), "NSE:SYNTH_A", effective, 2, effective, effective
        )


def test_split_rejects_price_overflow_instead_of_returning_invalid_adjustment():
    from quantum.data import DataBatch, apply_split, generate_synthetic

    raw = generate_synthetic(periods=4)
    frame = raw.frame.assign(open=1e308, high=1e308, low=1e308, close=1e308, volume=2)
    effective = frame.timestamp.iloc[2]
    with pytest.raises(ValueError, match="finite|overflow|invalid adjusted"):
        apply_split(
            DataBatch(frame, raw.provenance), "NSE:SYNTH_A", effective, 0.5, effective, effective
        )
