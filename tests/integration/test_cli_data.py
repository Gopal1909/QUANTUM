"""Black-box foundation acceptance path. No paid APIs or broker credentials."""

import json
import subprocess
import sys


def run_cli(*args):
    return subprocess.run(
        [sys.executable, "-m", "quantum", *map(str, args)], capture_output=True, text=True
    )


def test_synthetic_generation_validation_ingestion_and_readback(tmp_path):
    csv = tmp_path / "synthetic.csv"
    generated = run_cli("synthetic", "--output", csv, "--periods", "20", "--seed", "7")
    assert generated.returncode == 0, generated.stderr
    meta = json.loads(generated.stdout)
    assert meta["synthetic"] is True
    assert meta["rows"] == 40
    assert csv.exists()
    provenance = csv.with_suffix(".provenance.json")
    assert provenance.exists()

    validated = run_cli("validate", csv, "--provenance", provenance)
    assert validated.returncode == 0, validated.stderr
    assert json.loads(validated.stdout)["valid"] is True

    root = tmp_path / "store"
    ingested = run_cli("ingest", csv, "--provenance", provenance, "--store", root)
    assert ingested.returncode == 0, ingested.stderr
    version = json.loads(ingested.stdout)["version"]
    listing = run_cli("datasets", "--store", root)
    assert listing.returncode == 0, listing.stderr
    versions = json.loads(listing.stdout)
    assert len(versions) == 1
    assert versions[0]["version"] == version

    from quantum.data import DatasetStore

    restored = DatasetStore(root).read(version)
    assert len(restored.frame) == 40
    assert restored.provenance.synthetic is True


def test_invalid_data_is_not_ingested(tmp_path):
    csv = tmp_path / "bad.csv"
    csv.write_text("instrument,timestamp,open\nNSE:BAD,2024-01-01,-1\n", encoding="utf-8")
    result = run_cli("ingest", csv, "--store", tmp_path / "store")
    assert result.returncode != 0
    assert "error" in result.stderr.lower()


def test_synthetic_output_refuses_to_overwrite_evidence(tmp_path):
    path = tmp_path / "existing.csv"
    path.write_text("protected", encoding="utf-8")
    result = run_cli("synthetic", "--output", path)
    assert result.returncode != 0
    assert path.read_text(encoding="utf-8") == "protected"
