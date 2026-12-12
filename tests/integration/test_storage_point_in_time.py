from datetime import datetime

import pandas as pd
import pytest


def test_as_of_requires_both_event_time_and_knowledge_time(tmp_path):
    from quantum.data import DataBatch, DatasetStore, generate_synthetic

    raw = generate_synthetic(symbols=("NSE:SYNTH_A",), periods=4)
    frame = raw.frame.copy()
    cutoff = frame.timestamp.iloc[1]
    frame.loc[0, "available_at"] = cutoff + pd.Timedelta(minutes=1)
    store = DatasetStore(tmp_path)
    version = store.write(DataBatch(frame, raw.provenance))
    loaded = store.read(version, as_of=cutoff.tz_convert("UTC"))
    assert len(loaded.frame) == 1
    assert loaded.frame.timestamp.iloc[0] == cutoff
    assert (loaded.frame.available_at <= cutoff).all()
    assert (loaded.frame.timestamp <= cutoff).all()
    assert len(store.read(version).frame) == 4
    empty = store.read(version, as_of=frame.timestamp.iloc[0] - pd.Timedelta(seconds=1))
    assert empty.frame.empty
    assert str(empty.frame.timestamp.dt.tz) == "Asia/Kolkata"


@pytest.mark.parametrize(
    "cutoff", [datetime(2024, 1, 3), "2024-01-03", "NaT", pd.NaT, 0, "not-a-date"]
)
def test_as_of_rejects_naive_missing_or_invalid_cutoffs(tmp_path, cutoff):
    from quantum.data import DatasetStore, generate_synthetic

    store = DatasetStore(tmp_path)
    version = store.write(generate_synthetic(periods=3))
    with pytest.raises(
        ValueError, match="as_of.*aware|as_of.*timezone|invalid as_of|missing as_of"
    ):
        store.read(version, as_of=cutoff)


def test_adjusted_dataset_cannot_be_read_before_action_is_known_or_effective(tmp_path):
    from quantum.data import DatasetStore, apply_split, generate_synthetic

    raw = generate_synthetic(periods=4)
    effective = raw.frame.timestamp.iloc[2]
    # Announcement arrives after effective date; corrections must respect both.
    known = effective + pd.Timedelta(hours=1)
    adjusted = apply_split(raw, "NSE:SYNTH_A", effective, 2, known, known)
    store = DatasetStore(tmp_path)
    version = store.write(adjusted)
    with pytest.raises(ValueError, match="action.*unknown|action.*known"):
        store.read(version, as_of=known - pd.Timedelta(seconds=1))
    result = store.read(version, as_of=known)
    assert result.provenance.price_basis == "split_adjusted"
    assert len(result.frame) == 6
    assert (result.frame.available_at <= known).all()
    early_known = effective - pd.Timedelta(days=1)
    early_version = store.write(
        apply_split(raw, "NSE:SYNTH_A", effective, 2, early_known, effective)
    )
    with pytest.raises(ValueError, match="effective"):
        store.read(early_version, as_of=effective - pd.Timedelta(seconds=1))
