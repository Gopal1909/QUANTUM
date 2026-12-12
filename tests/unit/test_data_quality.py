import json

import pandas as pd
import pytest


def test_validation_reports_valid_canonical_bars_without_mutating_them():
    from quantum.data import generate_synthetic, validate_bars

    batch = generate_synthetic(periods=3)
    before = batch.frame.copy(deep=True)
    report = validate_bars(batch)
    assert report.valid
    assert report.errors == []
    assert isinstance(report.warnings, list)
    assert json.loads(json.dumps(report.to_dict()))["valid"] is True
    pd.testing.assert_frame_equal(batch.frame, before)


@pytest.mark.parametrize(
    "mutation, message",
    [
        (lambda f: f.drop(columns="close"), "missing columns"),
        (lambda f: f.assign(adj_close=100.0), "unknown columns"),
        (lambda f: pd.concat([f, f[["close"]]], axis=1), "duplicate columns"),
        (lambda f: f.iloc[:0], "empty"),
        (lambda f: f.assign(instrument="SYNTH_A"), "instrument"),
        (lambda f: f.assign(instrument=None), "instrument"),
    ],
)
def test_validation_rejects_noncanonical_schema(mutation, message):
    from quantum.data import DataBatch, generate_synthetic, validate_bars

    batch = generate_synthetic(periods=3)
    report = validate_bars(DataBatch(mutation(batch.frame), batch.provenance))
    assert not report.valid
    assert message in " ".join(report.errors)


@pytest.mark.parametrize(
    "column,value,message",
    [
        ("timestamp", lambda s: s.dt.tz_localize(None), "timezone"),
        ("timestamp", lambda s: s.dt.tz_convert("UTC"), "Asia/Kolkata"),
        ("timestamp", lambda s: s.astype(str), "timezone"),
        ("available_at", lambda s: s.dt.tz_localize(None), "timezone"),
        ("available_at", lambda s: s - pd.Timedelta(days=1), "available_at"),
        ("timestamp", lambda s: s.mask(s.index == 0), "missing timestamp"),
        ("available_at", lambda s: s.mask(s.index == 0), "missing available_at"),
    ],
)
def test_validation_rejects_invalid_event_or_knowledge_time(column, value, message):
    from quantum.data import DataBatch, generate_synthetic, validate_bars

    batch = generate_synthetic(periods=3)
    frame = batch.frame.copy()
    frame[column] = value(frame[column])
    report = validate_bars(DataBatch(frame, batch.provenance))
    assert not report.valid
    assert message in " ".join(report.errors)


def test_validation_detects_duplicates_order_and_expected_gaps_per_instrument():
    from quantum.data import DataBatch, generate_synthetic, validate_bars

    batch = generate_synthetic(periods=3)
    expected = batch.frame.timestamp.unique()
    duplicate = pd.concat([batch.frame, batch.frame.iloc[[0]]], ignore_index=True)
    assert "duplicate" in " ".join(validate_bars(DataBatch(duplicate, batch.provenance)).errors)
    reversed_frame = batch.frame.iloc[::-1].reset_index(drop=True)
    assert "sorted" in " ".join(validate_bars(DataBatch(reversed_frame, batch.provenance)).errors)
    incomplete = DataBatch(batch.frame.drop(index=1), batch.provenance)
    report = validate_bars(incomplete, expected_timestamps=expected)
    assert not report.valid
    assert "missing timestamps" in " ".join(report.errors)
    assert "NSE:SYNTH_A" in " ".join(report.errors)
    assert validate_bars(batch, expected_timestamps=expected).valid
    # No calendar/frequency guessing when expected sessions are not supplied.
    assert validate_bars(incomplete).valid
    assert "not checked" in " ".join(validate_bars(incomplete).warnings)
    with pytest.raises(ValueError, match="timezone|aware"):
        validate_bars(batch, expected_timestamps=[pd.Timestamp("2024-01-01")])


@pytest.mark.parametrize(
    "column,value",
    [
        ("open", 0.0),
        ("close", -1.0),
        ("high", float("inf")),
        ("low", float("nan")),
        ("open", "100"),
        ("close", True),
        ("volume", -1),
        ("volume", 1.5),
        ("volume", float("inf")),
        ("volume", "100"),
        ("volume", True),
        ("high", 1.0),
        ("low", 100_000.0),
    ],
)
def test_validation_rejects_invalid_ohlcv_without_coercion(column, value):
    from quantum.data import DataBatch, generate_synthetic, validate_bars

    batch = generate_synthetic(periods=3)
    frame = batch.frame.assign(**{column: value})
    report = validate_bars(DataBatch(frame, batch.provenance))
    assert not report.valid
    assert column in " ".join(report.errors) or "OHLC" in " ".join(report.errors)


def test_outlier_is_warning_not_silent_clipping():
    from quantum.data import DataBatch, generate_synthetic, validate_bars

    batch = generate_synthetic(symbols=("NSE:SYNTH_A",), periods=3)
    frame = batch.frame.copy()
    frame.loc[1:, ["open", "high", "low", "close"]] *= 2
    frame["volume"] = 0
    before = frame.copy(deep=True)
    report = validate_bars(DataBatch(frame, batch.provenance))
    assert report.valid
    assert "outlier" in " ".join(report.warnings)
    pd.testing.assert_frame_equal(frame, before)


def test_validation_rejects_complex_prices_and_unhashable_instruments_as_reports():
    from quantum.data import DataBatch, generate_synthetic, validate_bars

    batch = generate_synthetic(periods=3)
    complex_prices = batch.frame.assign(close=100 + 2j)
    report = validate_bars(DataBatch(complex_prices, batch.provenance))
    assert not report.valid
    assert "close" in " ".join(report.errors)
    invalid_ids = batch.frame.assign(instrument=[["NSE:SYNTH_A"]] * len(batch.frame))
    report = validate_bars(
        DataBatch(invalid_ids, batch.provenance), expected_timestamps=batch.frame.timestamp.unique()
    )
    assert not report.valid
    assert "instrument" in " ".join(report.errors)


def test_expected_timestamp_iterator_is_checked_for_every_instrument():
    from quantum.data import DataBatch, generate_synthetic, validate_bars

    raw = generate_synthetic(periods=3)
    frame = raw.frame.drop(index=4)
    expected = (timestamp for timestamp in raw.frame.timestamp.unique())
    report = validate_bars(DataBatch(frame, raw.provenance), expected_timestamps=expected)
    assert not report.valid
    assert "NSE:SYNTH_B" in " ".join(report.errors)


def test_expected_calendar_mapping_detects_whole_absent_instrument():
    from quantum.data import DataBatch, generate_synthetic, validate_bars

    raw = generate_synthetic(periods=3)
    frame = raw.frame.loc[raw.frame.instrument == "NSE:SYNTH_A"]
    report = validate_bars(
        DataBatch(frame, raw.provenance),
        expected_timestamps={
            "NSE:SYNTH_A": raw.frame.timestamp.unique(),
            "NSE:ABSENT": raw.frame.timestamp.unique(),
        },
    )
    assert not report.valid
    assert "NSE:ABSENT" in " ".join(report.errors)


def test_validation_does_not_trust_pydantic_copy_or_forged_adjusted_lineage():
    from quantum.data import DataBatch, generate_synthetic, validate_bars

    batch = generate_synthetic(periods=3)
    forged = batch.provenance.model_copy(update={"price_basis": "split_adjusted"})
    report = validate_bars(DataBatch(batch.frame, forged))
    assert not report.valid
    assert "provenance" in " ".join(report.errors)
    naive = batch.provenance.model_copy(
        update={"retrieved_at": pd.Timestamp("2024-01-01").to_pydatetime()}
    )
    assert not validate_bars(DataBatch(batch.frame, naive)).valid
