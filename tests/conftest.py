"""Keep pytest-generated temporary data in the project workspace."""

import tempfile
from pathlib import Path

_temp = Path(__file__).resolve().parents[1] / "artifacts" / "tmp"
_temp.mkdir(parents=True, exist_ok=True)
tempfile.tempdir = str(_temp)
