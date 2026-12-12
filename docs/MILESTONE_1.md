# Phase 1 — Foundation milestone

Status: IMPLEMENTED AND EXERCISED; all four review blockers corrected with parent regression reruns, corrective independent review pending. See PHASE1_REVIEW_FIXES.md. This milestone is not approved yet.

## Integrated acceptance evidence

- Parent rerun: `.venv/Scripts/python.exe -m pytest -q --junitxml=artifacts/phase1-tests.xml` returned **137 passed in 12.06s**.
- `ruff check src tests` and `ruff format --check src tests` passed (28 formatted files).
- CLI generated 60 explicitly synthetic rows, validated them (honest missing-calendar warning), ingested CSV into Parquet/DuckDB and listed exactly one content-addressed version.
- Exact stored target read back through `DatasetStore.read`: version `v1_3f39ef416cafc7bf78b5910e5f332141398bbbf62f31c7b1fb2f37d7c09beebb`, **60 rows**, `synthetic=True`.
- Full data API contracts and vertical RED/GREEN evidence are in DATA.md; focused data coverage was 99% on 112 tests.
- Compliance ledger verification returned `citations OK`; 34 cited official sources have stored quotations. The register is bounded source research, not legal authorization.
- `git diff --cached --check` initially flagged whitespace inside raw downloaded evidence. Regulatory evidence is now marked `-text -diff` in `.gitattributes` to preserve byte-for-byte source content, rather than modifying evidence to satisfy source-code whitespace rules. The staged check then passed.
- Code-only staged static scan: 95,253 characters, no listed dangerous-pattern matches. Independent semantic review is a separate gate and remains pending.

## Scope

Repository/package setup, strict operating-mode configuration, immutable domain records, deterministic labelled synthetic data, CSV/Parquet provider boundary, quality reports, split/bonus research adjustments, content-versioned Parquet/DuckDB storage, knowledge-time filtering and offline CLI.

The architecture is a modular monolith rather than a collection of untested microservices. There is no live execution connector. A strategy is trusted local code, not a security sandbox.

## Environment/bootstrap evidence

- Inspected Git Bash on Windows, available Python launchers, Git, Node, npm and Docker CLI.
- No existing files were returned by the initial D:/Hermes workspace search; no existing application was overwritten.
- Used installed Python 3.11.6, created `.venv` under the project, installed scientific/storage/test dependencies there, and `pip check` returned `No broken requirements found.`
- Initial editable install failed because `src` did not exist; created the package directory and reran successfully. This was a setup failure, not a passing gate.
- Docker CLI exists; the Docker Desktop Linux daemon pipe was missing, so image execution is not verified.

## Parent-owned TDD evidence

The actual terminal sequence showed configuration tests fail because `quantum.config` did not yet exist, followed by 6 passing tests after implementation. CLI config tests failed because no module entry point existed, then passed after implementation. JSON logging tests failed for missing monitoring implementation, then passed. Order-domain validation tests failed for missing execution models, then all 12 passed.

Latest parent-only targeted invocation:

```text
.venv/Scripts/python.exe -m pytest tests/unit/test_order_models.py tests/unit/test_config.py tests/unit/test_logging.py tests/integration/test_cli_config.py -q
22 passed in 1.49s
```

The CLI data-path test was written and run before the data commands existed. It failed for the missing `synthetic` command, and the completed acceptance path subsequently passed. Detailed data TDD evidence is in DATA.md and the integrated acceptance results are above.

## Files (initial)

`pyproject.toml`, `requirements.lock`, `.gitignore`, `.gitattributes`, `.dockerignore`, `Dockerfile`, `.github/workflows/tests.yml`, `.vscode/settings.json`, `config/quantum.toml`, `src/quantum/{__init__,__main__,config,cli}.py`, `src/quantum/execution/models.py`, `src/quantum/monitoring/logging.py`, foundation tests, and the project documents. Data-plane files and acceptance results will be appended at verification.

## Limitations

No verified NSE data/calendar/universe/cost schedule, broker connection, trading returns or production authorization. Phase 1 does not include research strategy performance or a backtest engine. Container and remote CI execution remain unverified.
