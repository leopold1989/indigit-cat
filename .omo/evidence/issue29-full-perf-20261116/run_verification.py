# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
# How to run: fixed CPython 3.12.6 -I -B run_verification.py
# Must be run natively, once, after successful prepare.py; never resumes by rerunning.
"""Run the complete registered CTest set, then six consecutive performance runs."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
from typing import Final

ROOT: Final = Path(__file__).resolve().parent
PROJECT: Final = ROOT.parents[2]
BUILD: Final = PROJECT / "build-issue29-full-perf-20261116"
CTEST: Final = "/Users/wuray/Downloads/digit-cat/project/tools/.venv/bin/ctest"
MONITOR: Final = PROJECT / ".omo/evidence/issue29-geometry-reuse-20261115/monitor_run.py"


def main() -> int:
    """Never retry a failed case; continue later cases and retain all real exits."""
    assert (ROOT / "prepare.exit").read_text().strip() == "0"
    frozen = json.loads((ROOT / "frozen-inputs.json").read_text())
    for name, expected in frozen["files"].items():
        with (PROJECT / name).open("rb") as stream:
            assert hashlib.file_digest(stream, "sha256").hexdigest() == expected["sha256"], name
    with (ROOT / "run-started.json").open("x") as stream:
        json.dump({"started": datetime.now(timezone.utc).isoformat(), "candidate": frozen["candidate"]}, stream)
    command = ["/usr/bin/caffeinate", "-i", CTEST, "--test-dir", str(BUILD), "-j", "1",
               "--no-tests=error", "--output-on-failure", "--output-junit", str(ROOT / "full-ctest.xml")]
    code = subprocess.run([sys.executable, "-I", "-B", str(MONITOR), str(ROOT / "full-ctest"), *command],
                          cwd=PROJECT, check=False).returncode
    print(f"full-ctest exit={code}", flush=True)
    last_log = BUILD / "Testing/Temporary/LastTest.log"
    if last_log.exists():
        shutil.copyfile(last_log, ROOT / "full-ctest/LastTest.log")
    codes = {"full-ctest": code}
    (ROOT / "execution-exits.json").write_text(json.dumps(codes, indent=2) + "\n")
    for model in ("legacy", "extended"):
        for repetition in (1, 2, 3):
            label = f"{model}-{repetition}"
            memory = subprocess.run(["/usr/bin/vm_stat"], capture_output=True, text=True, check=False)
            (ROOT / f"{label}-memory.json").write_text(json.dumps({
                "recorded_at": datetime.now(timezone.utc).isoformat(), "command": ["/usr/bin/vm_stat"],
                "exit": memory.returncode, "stdout": memory.stdout, "stderr": memory.stderr,
            }, indent=2) + "\n")
            command = ["/usr/bin/caffeinate", "-i", sys.executable, "-I", "-B", str(ROOT / "performance_run.py"),
                       str(BUILD / "vehicle_cli"), model, str(BUILD / "formal-perf" / label),
                       str(ROOT / "perf" / label)]
            code = subprocess.run([sys.executable, "-I", "-B", str(MONITOR), str(ROOT / "perf-monitor" / label),
                                   *command], cwd=PROJECT, check=False).returncode
            codes[label] = code
            (ROOT / "execution-exits.json").write_text(json.dumps(codes, indent=2) + "\n")
            print(f"{label} exit={code}", flush=True)
    return 0 if all(code == 0 for code in codes.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
