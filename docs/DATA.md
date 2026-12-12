# Market data foundation

`quantum.data` is offline-only. It reads supplied files and creates **synthetic demonstration data**, not genuine NSE/BSE prices. Nothing here connects to an exchange or broker.

## Public API

All listed names are exported from `quantum.data`:

```python
DataBatch(frame: pandas.DataFrame, provenance: Provenance)
Provenance(source, license, retrieved_at, synthetic, notes="", price_basis="raw",
           calendar=None, actions=())
generate_synthetic(symbols=("NSE:SYNTH_A", "NSE:SYNTH_B"), periods=60, seed=42,
                   start="2024-01-01", interval="1d") -> DataBatch
validate_bars(batch, expected_timestamps=None) -> QualityReport
CSVProvider(path, provenance, source_timezone=None).load() -> DataBatch
ParquetProvider(path, provenance, source_timezone=None).load() -> DataBatch
MarketDataProvider.load() -> DataBatch  # runtime-checkable Protocol
DatasetStore(root).write(batch) -> str
DatasetStore(root).read(version, as_of=None) -> DataBatch
DatasetStore(root).list_versions() -> list[dict]
apply_split(batch, instrument, effective_at, ratio, known_at, as_of) -> DataBatch
```

`Provenance` is a frozen Pydantic model. `model_dump(mode="json")` is supported; source, license and notes are preserved verbatim, while blank source/license labels, naive retrieval time, non-boolean synthetic flags and unknown fields are rejected. `DataBatch` is a frozen dataclass wrapping a **mutable** DataFrame; callers own their frame. Adapters, adjustments and storage do not mutate the input frame. Reads return fresh frames.

`QualityReport.valid` means no errors; `.errors` and `.warnings` are lists of strings. `.to_dict()` produces JSON-compatible output. Storage rejects invalid batches. Providers preserve malformed schema/values for inspection, except uninterpretable time values fail immediately. Do not bypass validation with `model_construct()` or assume `model_copy(update=...)` validates; `validate_bars` rechecks provenance.

### Canonical bars

Required columns, no unknown or duplicate columns:

| Column | Meaning |
|---|---|
| `instrument` | Qualified `EXCHANGE:SYMBOL`, e.g. `NSE:SYNTH_A`; not proof of an actual listing |
| `timestamp` | Timezone-aware **end of completed interval**, canonical `Asia/Kolkata` datetime dtype |
| `available_at` | Earliest knowledge time of this observation; aware, canonical, at least `timestamp` |
| `open`, `high`, `low`, `close` | Real numeric, positive and finite; high/low must bound open/close |
| `volume` | Real numeric, finite, nonnegative **integer-valued** (no fractional shares, text, or bool) |

Rows must be lexicographically sorted by `(instrument, timestamp)`. Duplicates are per instrument/event-time, not across instruments. Validation never sorts, deduplicates, forward-fills, clips outliers or silently coerces invalid numeric strings. Absolute close-to-close returns over 25% produce a warning, not an error or automatic repair; this is only a simple heuristic.

Missing timestamps can only be checked against an explicit expected schedule: pass an iterable of aware timestamps for each observed instrument, or a dictionary `{instrument: aware_instants}` to also detect wholly absent instruments. Iterators are materialized so all instruments get checked. Without a schedule a warning states that session gaps were not checked. There is **no verified exchange calendar** bundled here.

### Timezone interpretation

CSV/Parquet adapters convert already-aware instants to `Asia/Kolkata`. Naive external timestamps require an explicit `source_timezone` (IANA zone), applied independently to both time columns; DST ambiguity/nonexistence is rejected. Missing and invalid times fail instead of becoming `NaT`. Numeric epochs have no implicit unit: convert them explicitly upstream. Missing `available_at` is not filled from event time.

`DatasetStore.read(as_of=...)` and every corporate-action time require an aware datetime/Pandas Timestamp or an aware timestamp string. Naive strings/datetimes, `NaT`, numbers and invalid dates are rejected. `as_of=None` intentionally means the entire version, **not** a causal view.

### Synthetic generator

Default output is two `NSE:SYNTH_*` demonstration instruments and 60 bars **per instrument**. Seeded values **and provenance** are reproducible; seed must be a nonnegative integer. Retrieval time is the deterministic fixture horizon, not actual network retrieval. Generated provenance marks `synthetic=True`, `CC0-1.0`, a `DEMONSTRATION_WEEKDAYS_ONLY` calendar and explicitly states **NOT verified NSE holidays**.

Intervals: `1d` (end at 15:30), `1min`, `5min`, `15min`. Intraday demonstration sessions run 09:15–15:30; the first bar ends one interval after 09:15, never at the opening instant. Weekends are skipped; holidays, special sessions, auctions, suspensions and historical session changes are not modeled. `start` is a calendar **date** interpreted in the market zone (time component is ignored); a naive fixture start date is not an external naive observation.

### Versioned storage and PIT reads

Layout:

```text
<root>/catalogue.duckdb
<root>/versions/v1_<64 lowercase hexadecimal digits>/bars.parquet
<root>/versions/v1_<64 lowercase hexadecimal digits>/manifest.json
```

Identity is SHA-256 over schema version, canonical logical row values and the complete JSON provenance (including action lineage). Paths, frame indices and Parquet serialization bytes do not enter logical identity; integer prices are never collapsed through float conversion. `data_sha256` separately authenticates exact Parquet bytes. The DuckDB catalogue stores manifest SHA-256, data SHA-256, row count and provenance; listing returns `version`, `row_count`, `data_sha256`, `provenance`, ordered by version. SQL values are bound parameters. Version input strictly matches `v1_[0-9a-f]{64}` before filesystem access.

Writes copy and validate the batch, stage on the same filesystem, flush files, verify Parquet and manifest readback, atomically rename the complete directory, insert the catalogue record, and read back the published exact target. Failed serialization/ordinary catalogue insert errors clean up; existing versions are verified and never overwritten, including corrupted versions. A read checks both file hashes, manifest/catalogue agreement, quality, count and logical identity **before** applying any filter. Hash corruption raises `ValueError`; an unknown well-formed version raises `FileNotFoundError`.

A causal read requires **both** `timestamp <= as_of` **and** `available_at <= as_of`. A filtered view can legitimately be empty and keeps canonical datetime dtypes; persisting an empty batch is rejected. `retrieved_at` records provenance and is not substituted for row-level knowledge time.

**Local single-writer limitation:** directory rename and DuckDB commit are not a distributed/two-resource transaction. A hard kill or power loss between them can leave an unlisted orphan directory; reads fail closed for uncatalogued versions, and no orphan is auto-adopted/overwritten. Ordinary exceptions are rolled back. There is no multi-process writer coordination, crash recovery service, cryptographic signature, hostile-filesystem/symlink sandbox, or external tamper-proof storage. Full versions are verified in memory before PIT filtering; large-scale partitioned querying is deferred.

### Corporate actions

`ratio` is **new shares / old shares**: e.g. a 2-for-1 split uses `2`, a 1:1 bonus also uses `2`, and a reverse split can use `0.5`. Only target-instrument bars strictly **before** `effective_at` have OHLC divided by the ratio and volume multiplied by it. Raw frames/provenance and non-target row values are preserved. Nonintegral adjusted volume, int64 volume overflow, lossy integer-to-float price conversion, invalid ratios, and nonfinite/nonpositive adjusted prices are rejected; no rounding occurs.

Both `known_at <= as_of` and `effective_at <= as_of` are required. Transformed rows' `available_at` is raised to at least the later of known/effective time. The result is labeled `price_basis="split_adjusted"`, with immutable `SplitAction` lineage and an explicit warning that these are research prices, **not historical tradable cash prices**. Adjusted provenance without action lineage is invalid. Reapplying any adjustment to an already-adjusted batch is rejected (fail-closed idempotence); compose multi-action history from raw using a future dedicated implementation, not repeated calls.

Corporate-action `known_at` and `effective_at` inputs deliberately require exact microsecond precision; unsupported submicroseconds and unitless numeric epochs are rejected before conversion, not rounded. Observation/availability times and `as_of` still support nanoseconds. CSV/Parquet adapters accept local filesystem paths only (not URLs/UNC); trusted filesystem symlink/mapped-drive isolation is not provided. Split output volumes are exact int64; OHLC bounds avoid mixed integer/float promotion. See PHASE1_REVIEW_FIXES.md for the review reproductions and gates.

`apply_split` gates the action, **not** the batch horizon: future raw bars are retained. Store/read with `as_of` to obtain a causal view. Reading any adjusted version before its action was known **or effective** is rejected for the entire version; use the raw version instead. There are no dividend, rights, merger, delisting, total-return, or point-in-time universe adjustments.

### Instrument and event records

Frozen Pydantic types: `InstrumentMetadata(instrument, name, tick_size, lot_size, currency="INR", timezone="Asia/Kolkata")`, `TradeRecord(instrument, timestamp, available_at, price, quantity, trade_id)`, `QuoteRecord(instrument, timestamp, available_at, bid_price, ask_price, bid_size, ask_size)`, `BookLevel(price, size)` and `BookRecord(instrument, timestamp, available_at, bids, asks)`. Event times are normalized to the market zone; knowledge time cannot precede event time. Positive finite real prices, strict integral sizes and qualified identifiers are checked. Quotes/books cannot be crossed; book bids must strictly descend and asks strictly ascend. Equal best bid/ask is allowed. These are validated record foundations, **not** a tick ingestion service or queue simulator; only bars are persisted by `DatasetStore`.

## Minimal offline example

```python
from quantum.data import DatasetStore, generate_synthetic, validate_bars

batch = generate_synthetic(periods=60, seed=42)
quality = validate_bars(batch, expected_timestamps=batch.frame.timestamp.unique())
assert quality.valid, quality.to_dict()
store = DatasetStore("artifacts/example-data")
version = store.write(batch)
restored = store.read(version, as_of="2024-01-15T15:30:00+05:30")
print(version, len(restored.frame), restored.provenance.model_dump(mode="json"))
```

## Executed verification / vertical-slice TDD

All commands use `.venv/Scripts/python.exe` in `D:/Hermes/quantum`; pytest warnings are errors. Test execution temporary artifacts are routed under `artifacts/tmp` by the parent `tests/conftest.py`. Tests are real Pandas/Parquet/DuckDB operations; only the disk-failure and serializer-corruption boundary tests inject failures.

Each behavior below was written and run RED before its implementation, then GREEN against the accumulated data suite. Edge-case tests for already-supported behavior are separately identified below. No parent CLI/config/pyproject files were changed.

The following is the actual chronological run ledger. `P` denotes `.venv/Scripts/python.exe -m pytest`; `DATA` abbreviates the six explicit test files `tests/unit/test_data_models.py tests/unit/test_data_quality.py tests/unit/test_data_providers.py tests/unit/test_data_adjustments.py tests/integration/test_storage_versions.py tests/integration/test_storage_point_in_time.py` (early runs list the subset that existed). Exit 1 is expected for RED runs.

| Run | Actual command after `P` | Actual result |
|---|---|---|
| 1 RED | `tests/unit/test_data_models.py -q` | 1 failed: missing package |
| 2 GREEN | `tests/unit/test_data_models.py -q`; `tests -q` | 1 passed; 9 passed |
| 3 RED | `tests/unit/test_data_models.py::test_synthetic_is_deterministic_canonical_and_explicitly_demonstration_only -q` | 1 failed: missing generator |
| 4 GREEN | `tests/unit/test_data_models.py -q`; `tests -q` | 2 passed; 1 failed, 12 passed (parent CLI still under development; no `Namespace.path`) |
| 5 RED | `tests/unit/test_data_quality.py::test_validation_reports_valid_canonical_bars_without_mutating_them -q` | 1 failed: missing validator |
| 6 GREEN | `tests/unit/test_data_models.py tests/unit/test_data_quality.py -q` | 3 passed |
| 7 RED | `tests/unit/test_data_quality.py::test_validation_rejects_noncanonical_schema -q` | 6 failed |
| 8 GREEN | `tests/unit/test_data_models.py tests/unit/test_data_quality.py -q` | 9 passed |
| 9 RED | `tests/unit/test_data_quality.py -k 'event_or_knowledge or duplicates_order' -q` | 8 failed, 7 deselected |
| 10 GREEN | `tests/unit/test_data_models.py tests/unit/test_data_quality.py -q` | 17 passed |
| 11 RED | `tests/unit/test_data_quality.py -k 'ohlcv or outlier' -q` | 14 failed, 15 deselected |
| 12 GREEN | `tests/unit/test_data_models.py tests/unit/test_data_quality.py -q` | 31 passed |
| 13 RED | `tests/unit/test_data_providers.py -q` | 2 failed: missing adapters |
| 14 GREEN | `tests/unit/test_data_models.py tests/unit/test_data_quality.py tests/unit/test_data_providers.py -q` | 33 passed |
| 15 RED | `tests/unit/test_data_providers.py -q` | 5 failed, 3 passed: naive/missing/invalid time |
| 16 GREEN | `tests/unit/test_data_models.py tests/unit/test_data_quality.py tests/unit/test_data_providers.py -q` | 39 passed |
| 17 RED | `tests/integration/test_storage_versions.py -q` | 1 failed: missing store |
| 18 GREEN | first three unit files + `tests/integration/test_storage_versions.py -q`; `tests -q` | 40 passed; 65 passed |
| 19 RED | `tests/integration/test_storage_versions.py::test_storage_rejects_invalid_batch_without_publishing -q` | 5 failed |
| 20 GREEN | same four-file accumulated suite as run 18 | 45 passed |
| 21 RED | `tests/integration/test_storage_versions.py -k 'corruption or unsafe or identity' -q` | 8 failed, 1 passed, 6 deselected (provenance identity already supported) |
| 22 GREEN | same accumulated four-file suite | 54 passed |
| 23 RED | `tests/integration/test_storage_point_in_time.py -q` | 7 failed |
| 24 GREEN | accumulated five-file suite (DATA without adjustments) | 61 passed |
| 25 RED | `tests/integration/test_storage_versions.py -k 'failed_parquet or readback_before' -q` | 2 failed, 15 deselected |
| 26 attempted GREEN | accumulated five-file suite | 13 failed, 50 passed: Windows fsync on read-only descriptor |
| 27 GREEN | accumulated five-file suite; `tests -q` | 63 passed; 88 passed |
| 28 RED | `tests/unit/test_data_adjustments.py -q` | 1 failed: missing transform |
| 29 GREEN | `DATA -q` | 64 passed |
| 30 RED | `tests/unit/test_data_adjustments.py -q` | 9 failed, 7 passed (aware-time checks already supported) |
| 31 GREEN | `DATA -q` | 79 passed |
| 32 RED | `tests/integration/test_storage_point_in_time.py::test_adjusted_dataset_cannot_be_read_before_action_is_known_or_effective -q` | 1 failed |
| 33 GREEN | `DATA -q`; `tests -q` | 80 passed; 105 passed |
| 34 RED | `tests/unit/test_data_models.py -k 'intraday or missing_start' -q` | 4 failed, 2 deselected |
| 35 GREEN | `DATA -q` | 84 passed |
| 36 RED | `tests/unit/test_data_models.py::test_instrument_metadata_is_immutable_and_uses_qualified_identifiers -q` | 1 failed |
| 37 GREEN | `tests/unit/test_data_models.py -q` | 7 passed |
| 38 RED | `tests/unit/test_data_models.py::test_trade_record_enforces_knowledge_time_and_positive_price -q` | 1 failed |
| 39 GREEN | `tests/unit/test_data_models.py -q` | 8 passed |
| 40 RED | `tests/unit/test_data_models.py::test_quote_record_rejects_crossed_or_invalid_top_of_book -q` | 1 failed |
| 41 GREEN | `tests/unit/test_data_models.py -q` | 9 passed |
| 42 RED | `tests/unit/test_data_models.py::test_order_book_record_preserves_validated_ordered_immutable_depth -q` | 1 failed |
| 43 GREEN | `DATA -q`; `tests -q` | 88 passed; 113 passed |
| 44 RED | `tests/unit/test_data_models.py::test_provenance_requires_action_lineage_for_adjusted_price_basis -q` | 1 failed |
| 45 GREEN | `DATA -q` | 89 passed |
| 46 RED | `tests/unit/test_data_quality.py -k 'complex or iterator' -q` | 2 failed, 29 deselected |
| 47 GREEN | `DATA -q` | 91 passed |
| 48 RED | `tests/unit/test_data_adjustments.py::test_split_rejects_price_overflow_instead_of_returning_invalid_adjustment -q` | 1 failed |
| 49 GREEN | `DATA -q` | 92 passed |
| 50 RED | `tests/unit/test_data_models.py::test_all_public_market_data_apis_are_explicit_exports -q` | 1 failed (imports existed; `__all__` incomplete) |
| 51 GREEN | `DATA -q` | 93 passed |
| 52 RED | `tests/unit/test_data_quality.py::test_validation_does_not_trust_pydantic_copy_or_forged_adjusted_lineage -q` | 1 failed |
| 53 GREEN | `DATA -q` | 94 passed |
| 54 RED | `tests/integration/test_storage_versions.py::test_content_identity_does_not_collapse_distinct_large_integer_prices -q` | 1 failed |
| 55 GREEN | `DATA -q` | 95 passed |
| 56 RED | `tests/unit/test_data_providers.py::test_provider_rejects_ambiguous_dst_instead_of_guessing -q` | 1 failed: wrong exception contract, not guessed time |
| 57 GREEN | `DATA -q` | 96 passed |
| 58 REFACTOR | ruff check `--fix`, ruff format; `DATA -q`; `tests -q` | 11 lint issues fixed; 13 formatted; 96 passed; 121 passed |
| 59 coverage | `DATA -q --cov=quantum.data --cov-report=term-missing --cov-report=json:artifacts/data-coverage.json` | 96 passed; 97% statement coverage (451 statements, 12 missing) |
| 60 RED | `tests/unit/test_data_providers.py::test_provider_rejects_numeric_time_without_an_explicit_epoch_unit -q` | 2 failed, 1 passed |
| 61 GREEN | `DATA -q` | 99 passed |
| 62 RED | `tests/unit/test_data_models.py::test_record_prices_reject_booleans_instead_of_treating_true_as_one -q` | 1 failed |
| 63 GREEN | `DATA -q` | 100 passed |
| 64 RED | `tests/unit/test_data_adjustments.py::test_split_refuses_lossy_integer_price_conversion_for_untouched_instruments -q` | 1 failed |
| 65 GREEN | `DATA -q` | 101 passed |
| 66 existing safeguards | `tests/integration/test_storage_versions.py -k 'catalogue_failure or missing_version' -q`; ruff format/check; `tests -q` | 2 passed, 18 deselected; lint clean; 128 passed |
| 67 RED | `tests/unit/test_data_models.py::test_provenance_rejects_nonboolean_synthetic_labels -q` | 1 failed |
| 68 GREEN | `DATA -q` | 104 passed |
| 69 RED | `tests/unit/test_data_models.py::test_provenance_preserves_source_license_notes_exactly_and_rejects_blank_labels -q` | 1 failed |
| 70 GREEN | `DATA -q`; `tests -q` | 107 passed; 132 passed (also mapping/invalid-zone existing-safeguard tests) |
| 71 RED | `tests/unit/test_data_models.py::test_synthetic_requires_an_explicit_nonnegative_integer_seed -q` | 5 failed |
| 72 GREEN | `DATA -q` | 112 passed |

Windows fsync issue was isolated with a real file probe: `os.fsync` on `rb` raised `OSError(9, 'Bad file descriptor')`; `r+b` succeeded. The implementation now opens the staged Parquet file read/write for flushing. The parent-owned CLI failure in run 4 was transient and later full-suite runs passed without editing parent files.

Further final verification results:

- `.venv/Scripts/python.exe -m ruff format src/quantum/data tests/unit/test_data*.py tests/integration/test_storage*.py`: 3 files reformatted, 11 unchanged.
- `.venv/Scripts/python.exe -m ruff check src/quantum/data tests/unit/test_data*.py tests/integration/test_storage*.py`: all checks passed.
- `P DATA -q --cov=quantum.data --cov-report=term-missing --cov-report=json:artifacts/data-coverage.json`: **112 passed in 5.62s; 99% statement coverage**, 469 statements, 3 missing. All adjustment, validation, provider, generator and time-helper statements exercised; unexercised lines are the success return for an explicitly supplied metadata timezone and two defense-in-depth corruption branches.
- `P tests -q`: **137 passed in 10.80s** (entire concurrently developed project suite, not just this slice).
- `.venv/Scripts/python.exe -m ruff format --check src/quantum/data tests/unit/test_data*.py tests/integration/test_storage*.py`: 14 files already formatted; subsequent ruff check passed.
- `git diff --check`: exit 0 (repository files are untracked in the parent's initial build; scoped lint/test output, not an empty git diff, establishes implementation verification).
- Real documented example executed with `python -c` (generate → scheduled quality → write → readback → aware PIT read): version `v1_0975edf9e87a5fdc4c12fafddd0fb4d2991cf1fea1f80b32d846f56d778c4d73`; **120 stored rows, 22 rows as of 2024-01-15 15:30 +05:30, one catalogued version**, timezone `Asia/Kolkata`, synthetic `True`; quality `{"valid": true, "errors": [], "warnings": []}`. Artifacts: `artifacts/example-data/`, `artifacts/data-coverage.json`.

The run ledger lives in this allowed `docs/DATA.md` rather than a separate `docs/data-tdd.txt`, respecting the delegated edit boundary. No commits were made.
