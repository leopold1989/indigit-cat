# /// script
# requires-python = "==3.12.*"
# dependencies = []
# ///
# How to run: rtk R:/.venv/Scripts/python.exe -X utf8 -B <this-file>
"""Retain every partial control artifact and report decisive unexpected outcomes."""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Final

HERE: Final = Path(__file__).resolve().parent


def main() -> None:
    attempt = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    parent = HERE / ("local-controls-" + str(attempt).zfill(2))
    raw = parent / "raw"
    artifacts, unexpected, incomplete, statuses = [], [], [], {}
    for path in sorted(raw.rglob("*")):
        if not path.is_file():
            continue
        content = path.read_bytes()
        artifacts.append({"path": str(path), "bytes": len(content), "sha256": hashlib.sha256(content).hexdigest()})
        if path.suffix != ".json":
            continue
        try:
            record = json.loads(content)
        except json.JSONDecodeError as error:
            incomplete.append({"path": str(path), "reason": str(error)})
            continue
        status = record.get("status")
        if status:
            statuses[status] = statuses.get(status, 0) + 1
        positive_failed = path.parent.name == "happy" and status is not None and status != "PASS"
        new_negative_passed = path.name.startswith(("source-mode-", "cast-mode-", "G")) and path.parent.name == "failure" and status == "PASS"
        if positive_failed or new_negative_passed:
            unexpected.append({"path": str(path), "status": status, "detail": record.get("detail"),
                               "firstPart": record.get("firstPart"), "secondPart": record.get("secondPart"),
                               "pairs": record.get("pairs"), "triangleTests": record.get("triangleTests")})
    recent = sorted(artifacts, key=lambda row: Path(row["path"]).stat().st_mtime)[-10:]
    report = {"observedUtc": datetime.now(timezone.utc).isoformat(), "status": "PARTIAL_CONTROLS_TIMEOUT_NOT_PASS", "artifacts": artifacts,
              "parsedStatusCounts": statuses, "decisiveUnexpected": unexpected, "incompleteJson": incomplete, "lastWritten": recent,
              "allControlsExecuted": False, "failureCount": attempt, "nativeRetries": 0,
              "limitation": "Unvisited controls have no outcome. Generic intentional UNKNOWN fixtures are retained without relabeling. No nominal inventory ran."}
    sequence = sorted(artifacts, key=lambda row: Path(row["path"]).stat().st_mtime)
    command = json.loads((parent / "command.json").read_text(encoding="utf-8"))
    previous = datetime.fromisoformat(command["observedUtc"]).timestamp()
    intervals = []
    for row in sequence:
        stamp = Path(row["path"]).stat().st_mtime
        intervals.append({"artifact": row["path"], "secondsSincePreviousArtifact": stamp - previous})
        previous = stamp
    report["longestObservedIntervals"] = sorted(intervals, key=lambda row: row["secondsSincePreviousArtifact"], reverse=True)[:20]
    (parent / "partial-analysis.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({"artifacts": len(artifacts), "statuses": statuses, "unexpected": unexpected, "incomplete": incomplete, "lastWritten": [row["path"] for row in recent]}, indent=2))
    print(json.dumps({"longestIntervals": report["longestObservedIntervals"]}, indent=2))


if __name__ == "__main__":
    main()
