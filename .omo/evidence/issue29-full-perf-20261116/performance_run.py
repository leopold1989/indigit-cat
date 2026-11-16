# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
# How to run: fixed CPython 3.12.6 performance_run.py CLI MODEL RAW_DIR RECEIPT_DIR
# Uses the documented repository toolchain; no new runtime or package dependency.
"""Measure one fresh CLI process for the frozen macOS 600s/1ms protocol."""
from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import resource
import subprocess
import sys
import time


def main() -> int:
    """Retain actual CLI exit, separate process timing, and Darwin RSS bytes."""
    assert sys.platform == "darwin"
    cli, model, raw_path, receipt_path = sys.argv[1:]
    raw = Path(raw_path)
    receipt = Path(receipt_path)
    raw.mkdir(parents=True, exist_ok=False)
    receipt.mkdir(parents=True, exist_ok=False)
    command = [cli, "--model", model, "--powertrain", "combustion", "--duration", "600",
               "--step-s", "0.001", "--output", str(raw / "run.csv"),
               "--perf-report", str(receipt / "run.json")]
    before = os.getloadavg()
    started = datetime.now(timezone.utc).isoformat()
    (receipt / "invocation.json").write_text(json.dumps({"command": command, "cwd": str(Path.cwd()),
                                                       "started": started,
                                                       "address_space_limits_bytes": resource.getrlimit(resource.RLIMIT_AS),
                                                       "cpu_time_limits_s": resource.getrlimit(resource.RLIMIT_CPU),
                                                       "limit_minus_one_means_unlimited": True}, indent=2) + "\n")
    with (receipt / "stdout.log").open("x") as stdout, (receipt / "stderr.log").open("x") as stderr:
        start = time.monotonic()
        process = subprocess.run(command, stdout=stdout, stderr=stderr, check=False)
        elapsed = time.monotonic() - start
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    (receipt / "process.json").write_text(json.dumps({
        "argv": command, "cwd": str(Path.cwd()), "exit_code": process.returncode,
        "started_utc": started, "finished_utc": datetime.now(timezone.utc).isoformat(),
        "full_process_wall_s": elapsed, "cpu_user_s": usage.ru_utime,
        "cpu_system_s": usage.ru_stime, "peak_rss_bytes": usage.ru_maxrss,
        "rss_unit": "bytes (Darwin ru_maxrss)",
        "load_avg_before": before, "load_avg_after": os.getloadavg(),
        "timing_scope": "whole CLI process including manifest hashing; not the CLI run-loop timer",
    }, indent=2) + "\n")
    (receipt / "exit-code.txt").write_text(str(process.returncode) + "\n")
    return process.returncode


if __name__ == "__main__":
    raise SystemExit(main())
