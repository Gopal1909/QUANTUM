"""Scan all current project Python files, including untracked additions.

Pattern matches are review candidates, not security proof or automatic findings.
Downloaded regulatory evidence is intentionally not scanned/executed as source.
"""

import hashlib
import json
import re
from pathlib import Path

root = Path(__file__).resolve().parents[1]
output = root / "artifacts" / "review"
output.mkdir(parents=True, exist_ok=True)
patterns = {
    "hardcoded_secret": r"""(?i)(?:api_key|secret|password|token|passwd)\s*=\s*['\"][^'\"]{6,}['\"]""",
    "shell_injection": r"os\.system\(|shell\s*=\s*True",
    "dynamic_execution": r"\b(?:eval|exec)\(",
    "unsafe_deserialization": r"pickle\.loads?\(",
    "sql_interpolation": r"""execute\(f[\"']""",
}
files = []
findings = []
for area in ("src", "tests", "scripts"):
    for path in sorted((root / area).rglob("*.py")):
        content = path.read_text(encoding="utf-8")
        relative = path.relative_to(root).as_posix()
        files.append({"path": relative, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
        for number, line in enumerate(content.splitlines(), 1):
            for name, pattern in patterns.items():
                if re.search(pattern, line):
                    findings.append({"path": relative, "line": number, "rule": name, "text": line})
report = {
    "scope": "Current working tree including untracked Python files",
    "files": files,
    "findings": findings,
    "limitation": "Regex scanning does not substitute for semantic security review",
}
(output / "working-tree-static.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
print(
    json.dumps(
        {
            "scanned_files": len(files),
            "findings": findings,
            "report": str(output / "working-tree-static.json"),
        },
        indent=2,
    )
)
