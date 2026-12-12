"""Produce a bounded code-only review diff and static safety findings."""

import json
import re
import subprocess
from pathlib import Path

root = Path(__file__).resolve().parents[1]
output = root / "artifacts" / "review"
output.mkdir(parents=True, exist_ok=True)
diff = subprocess.run(
    ["git", "diff", "--cached", "--", "src", "tests", "pyproject.toml", "Dockerfile", ".github"],
    cwd=root,
    capture_output=True,
    text=True,
    encoding="utf-8",
    check=True,
).stdout
(output / "phase1.diff").write_text(diff, encoding="utf-8")
patterns = {
    "hardcoded_secret": r"""(?i)(?:api_key|secret|password|token|passwd)\s*=\s*['\"][^'\"]{6,}['\"]""",
    "shell": r"os\.system\(|shell\s*=\s*True",
    "dynamic_execution": r"\b(?:eval|exec)\(",
    "pickle": r"pickle\.loads?\(",
    "sql_interpolation": r"""execute\(f[\"']""",
}
findings = []
for line in diff.splitlines():
    if line.startswith("+") and not line.startswith("+++"):
        for name, pattern in patterns.items():
            if re.search(pattern, line):
                findings.append({"rule": name, "line": line})
report = {
    "diff_characters": len(diff),
    "findings": findings,
    "baseline": "new repository; no pre-existing application/test suite",
}
(output / "phase1-static.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
print(json.dumps(report, indent=2))
