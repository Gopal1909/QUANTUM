# Phase 1 independent-review fixes

## Scope and result

Fixed only the four reported offline/PIT/numeric blockers. No commits or staging.
Existing changes to instrument identifiers were preserved. No CLI, order,
storage, or other subsystem implementation was edited.

Changed implementation:

- `src/quantum/data/providers.py`
- `src/quantum/data/adjustments.py`
- `src/quantum/data/quality.py`
- `src/quantum/data/models.py`

Added `tests/regression/test_data_review_regressions.py` and this report.

## Contracts and minimal fixes

### 1. File providers are local-only

Both adapters validate input before calling pandas and pass a `Path`, not an
unvalidated URL-capable string. Absolute local paths (including ordinary Windows
`D:/...` and `D:\...` paths), relative paths, and `Path` inputs remain supported.
URL schemes, malformed scheme-prefixed inputs, `file://`, UNC/network paths,
and Windows network/device namespace prefixes are refused with a `ValueError`
mentioning `local filesystem`. Validation checks both original and pathlib-normalized
spellings so `./http://...` cannot acquire URL meaning after normalization.

Regression readers are replaced with fail-fast sentinels: rejected inputs must
never reach `read_csv` or `read_parquet`. Local generated CSV/Parquet files are
actually written and loaded using absolute/relative string and `Path` inputs.
No external HTTP service is contacted by these tests.

### 2. Split volumes remain exact int64

The split previously computed an exact integer, then assigned it back into a
float64 column, rounding `13510798882111491` to `13510798882111492`. It now checks
all input volumes, computes exact rational adjustments, checks int64 bounds, and
replaces the entire copied output column with an explicit int64 array. Untouched
future bars and other instruments retain their exact values. Fractional volumes,
input values outside nonnegative int64, and adjusted overflow are refused before
integer-array conversion. The caller's original frame is unchanged.

Regressions cover ordinary and nullable float/integer inputs, Parquet/store
readback of the exact large result, maximum-int64 untouched values, adjusted
int64 overflow, and oversized adjusted/future/other-instrument inputs.

### 3. OHLC bounds compare scalars without mixed-column promotion

The old rowwise pandas max/min promoted integer prices to floats when another
OHLC column was floating. Adjacent integers above float64's exact range could
then compare equal. Bounds checks now iterate typed column scalars, unbox NumPy
scalars, and use Python comparisons instead of mixed-dtype row reductions.
Existing real-numeric, nonmissing, finite, positive, bool/complex rejection checks
remain in place. No frame mutation or data repair occurs.

Regressions cover invalid high and low bounds above `2**53`, ordinary and nullable
numeric dtypes, valid neighboring controls, and store rejection with an empty
catalogue and no published version directory.

### 4. Action instants require exact microsecond precision

`effective_at` and `known_at` are rejected before pandas/Pydantic conversion if
precision would be lost. A shared guard checks pandas Timestamp nanoseconds and
all ISO fractional digits beyond six; extra zero digits are accepted. This also
rejects subnanosecond strings that pandas would truncate even before conversion
to Python datetime. `SplitAction` runs the guard in a before-validator, including
JSON input. Implicit numeric epoch inputs are refused rather than rounded by
Pydantic. Aware datetime/ISO action inputs remain supported.

Action lineage preserves supported microseconds through a store roundtrip.
Reads one nanosecond before either action's known/effective boundary are refused;
reads at the boundary succeed. Unsupported action precision produces a diagnostic
`ValueError`, not a truncation warning or publication. Nanosecond observation,
availability and `as_of` support is unchanged and independently roundtrip-tested.

## Vertical RED/GREEN execution ledger

Each blocker received its own failing regression execution before its minimal
implementation change. Commands were run from `D:/Hermes/quantum` with
`.venv/Scripts/python.exe -m pytest` and warnings configured as errors.

| Slice | RED invocation (arguments after pytest) | Observed RED | GREEN verification |
| --- | --- | --- | --- |
| Local-only adapters | `tests/regression/test_data_review_regressions.py -q` | 30 failed / 8 passed; nonlocal inputs reached pandas sentinel | Regression file + `tests/unit/test_data_providers.py`: 51 passed |
| Exact split volumes | `tests/regression/test_data_review_regressions.py -k split -q --tb=short` | 9 failed / 1 passed; float result rounded, oversized input accepted | Regression file + adjustment unit + PIT storage tests: 74 passed |
| Exact OHLC bounds | `tests/regression/test_data_review_regressions.py -k ohlc -q --tb=short` | 8 failed / 4 passed; bad bounds validated/published | Regression file + quality unit + storage-version tests: 113 passed |
| Action-time precision | `tests/regression/test_data_review_regressions.py -k "microsecond or pydantic_conversion" -q --tb=short` | 14 failed / 4 passed; truncation warnings and model/string acceptance | Regression file + models/adjustments unit + PIT storage tests: 124 passed |
| Numeric-epoch action bypass | `tests/regression/test_data_review_regressions.py -k "implicit_numeric or nanosecond_observation or zero_padded" -q --tb=short` | 2 failed / 3 passed; numeric actions silently converted | Included in subsequent 198-pass data-focused run |
| Normalized-path bypass | `tests/regression/test_data_review_regressions.py -k "normalized_path or exact_int64" -q --tb=short` | 4 failed / 4 passed; normalized URLs reached pandas sentinel | Included in subsequent 202-pass data-focused run |

## Final verification

All commands below completed with exit code 0 after the final test additions:

```bash
.venv/Scripts/python.exe -m ruff check src/quantum/data/providers.py src/quantum/data/quality.py src/quantum/data/adjustments.py src/quantum/data/models.py tests/regression/test_data_review_regressions.py
.venv/Scripts/python.exe -m ruff format --check src/quantum/data/providers.py tests/regression/test_data_review_regressions.py
.venv/Scripts/python.exe -m pytest tests/regression/test_data_review_regressions.py -q --tb=short
.venv/Scripts/python.exe -m pytest tests/unit/test_data_models.py tests/unit/test_data_providers.py tests/unit/test_data_quality.py tests/unit/test_data_adjustments.py tests/integration/test_storage_point_in_time.py tests/integration/test_storage_versions.py tests/integration/test_cli_data.py tests/regression/test_data_review_regressions.py -q --tb=short
.venv/Scripts/python.exe -m pytest tests -q --tb=short
git diff --check -- src/quantum/data/providers.py src/quantum/data/quality.py src/quantum/data/adjustments.py src/quantum/data/models.py
```

- Review regressions: **89 passed**.
- Data-focused suite, including real offline CLI integration tests: **204 passed**.
- Full current shared-worktree suite: **395 passed**, no warning/error output.
- Scoped Ruff check and checked-file formatting: passed.
- Scoped whitespace diff check: passed.
- Scoped static scan: no hardcoded-secret assignments, shell execution,
  eval/exec, or pickle deserialization matches in the four implementation files.

The first combined lint/test gate stopped on regression-test import ordering;
imports were corrected and all final gates above rerun. `git log` was unavailable
because the repository has no commits; existing dirty/staged work was preserved.
The editor language server reported unresolved pandas/pytest/type-narrowing
issues, but executable verification used the working project virtualenv (pandas
2.3.3 / Pydantic 2.14.3); no static type-check pass is claimed.

## Parent integration rerun

Parent reran the review regressions with existing adjustment/quality/provider/storage/CLI integration suites: **184 passed in 15.74s**. Ruff lint passed; a broader formatting check caught `models.py` omitted from the child's format-check selection. Parent formatted that file, reran **89 review regressions passed in 3.46s**, and all **9** scoped data/regression files then passed lint and format checks. Corrective independent review was dispatched; no full-platform approval is inferred.

## Supplemental re-review and epoch-string correction

First corrective reviewer independently passed **204** data tests, lint, format and whitespace, but withheld approval because its supplemental provider sentinel fired on an unlogged input. That probe is inconclusive, not a confirmed product defect. Parent added labelled URL/normalized URL/UNC probes that assert the exact source in any reader failure; all six paths were rejected before pandas for both providers.

The reviewer also suggested numeric-string timestamps. Parent reproduced a genuine bypass: Pydantic accepted `1704189600000.000001` and silently rounded its epoch representation. A new before-guard rejects numeric epoch strings (including exponent/sign/whitespace forms) as non-ISO inputs. New regressions first returned **12 failed, 10 passed** (including diagnostic mismatches for already-refused whitespace forms), then **111 combined regressions passed in 3.72s** after the minimal fix. Python and JSON lineage construction are covered. Final independent correction re-review is running; approval remains withheld until complete.

## Remaining limits

- This is a trusted local single-writer filesystem boundary, not a hostile-filesystem
  sandbox. Symlinks, junctions, mapped drives, mounted shares, and concurrent
  filesystem replacement are not policed by lexical input checks.
- Submicrosecond corporate-action instants are deliberately unsupported, not
  rounded. No migration can recover precision already discarded in old lineage.
- Previously rounded input floats cannot be reconstructed; exactness applies to
  the actual input values. Existing float64 price-adjustment semantics are unchanged.
- Storage hard-crash/orphan behavior, multiprocess publication, CLI/order work,
  and other review findings outside these four blockers are unchanged/out of scope.
- The full-suite result describes the shared worktree at this execution, not
  independent approval of all concurrently developed subsystems.
