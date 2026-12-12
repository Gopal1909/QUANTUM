# Development and milestone operations

## Environment

The inspected machine has Windows, Git Bash, Python 3.11/3.13 via the Windows launcher, and a separate Hermes Python 3.14. The project explicitly uses `.venv/Scripts/python.exe` created by `py -3.11`. No application packages were initially installed in that Python. The project virtualenv now holds the scientific/storage/testing dependencies. See ENVIRONMENT.json for the actual inspected versions and free-disk snapshot.

Do not use an unqualified global `pip`; it may target Python 3.7. Do not modify the Hermes runtime. Temporary test data lives in `artifacts/tmp`, not the operating system's shared temp directory.

## Quality gates

```powershell
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m ruff check src tests
.\.venv\Scripts\python.exe -m ruff format --check src tests
.\.venv\Scripts\python.exe -m pytest -q --cov=quantum --cov-report=term-missing
.\.venv\Scripts\python.exe -m quantum doctor
```

Use strict vertical-slice TDD. Write and run a failing behavior test, implement that behavior, run the specific test, run the regression suite, then refactor. Financial correctness and fail-closed behavior matter more than a coverage percentage.

## Reproducibility

`requirements.lock` captures exact dependency versions actually installed for this environment, without editable project paths. To reproduce: create a compatible Python virtualenv, install `-r requirements.lock`, then install the project with `--no-deps -e .`. The lock is a version snapshot, not a hash-pinned software-supply-chain policy. CI is provided but has not been remotely executed merely by creating its YAML file.

## Docker

A non-root Dockerfile includes an offline test gate during image construction. The Docker CLI was found, but `docker info` failed because the DockerDesktopLinuxEngine named pipe was unavailable. No image build or container run is claimed. Start Docker Desktop and run `docker build -t quantum-research .` then `docker run --rm quantum-research doctor` when available. Native virtualenv execution is the verified route on this machine.

## Research rollout

Do not introduce a new model before deterministic baselines and accounting tests pass. Do not silently replace missing real data with generated data. New connectors must preserve provider/source/license/time metadata and fail closed on missing prerequisites. Any later API should bind to localhost by default and remain read-only until permissions and mutation audit have been designed.
