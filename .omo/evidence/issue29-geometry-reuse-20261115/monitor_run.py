# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Run one native command and retain exit status plus ten-second macOS snapshots.

Use the project's fixed Python 3.12.6: monitor_run.py NEW_OUTPUT_DIR COMMAND...
Only process names are captured, never arguments, environment variables or tokens.
pmset limits are not actual CPU-frequency or temperature measurements.
"""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def capture(command: list[str]) -> tuple[int, str]:
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=8)
    except subprocess.TimeoutExpired:
        return 124, "Environment query timed out after 8 seconds; measurement unavailable"
    return result.returncode, result.stdout + result.stderr


def main() -> int:
    if len(sys.argv) < 3:
        return 2
    output = Path(sys.argv[1])
    output.mkdir(parents=True, exist_ok=False)
    command = sys.argv[2:]
    (output / "invocation.json").write_text(json.dumps({
        "command": command, "cwd": str(Path.cwd()), "started": now(),
        "monitor_pid": os.getpid(), "sample_interval_s": 10,
        "limits": "pmset limits only; actual CPU temperature/frequency unavailable",
    }, indent=2) + "\n")
    start = time.monotonic()
    with (output / "command.log").open("w") as log, (output / "environment.jsonl").open("w") as env:
        process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        (output / "child.pid").write_text(str(process.pid) + "\n")
        try:
            while True:
                thermal_code, thermal = capture(["/usr/bin/pmset", "-g", "therm"])
                battery_code, battery = capture(["/usr/bin/pmset", "-g", "batt"])
                ps_code, ps_text = capture(["/bin/ps", "-axo", "pid=,ppid=,%cpu=,rss=,comm="])
                rows = [line.split(maxsplit=4) for line in ps_text.splitlines() if line.strip()]
                top = sorted(rows, key=lambda row: float(row[2]), reverse=True)[:10] if ps_code == 0 else []
                descendants = {process.pid}
                if ps_code == 0:
                    for _ in rows:
                        updated = descendants | {int(row[0]) for row in rows if int(row[1]) in descendants}
                        if updated == descendants:
                            break
                        descendants = updated
                env.write(json.dumps({
                    "utc": now(), "elapsed_s": time.monotonic() - start,
                    "load_average": os.getloadavg(), "thermal_exit": thermal_code,
                    "thermal": thermal, "battery_exit": battery_code, "battery": battery,
                    "ps_exit": ps_code, "ps_error": ps_text if ps_code else "",
                    "process_columns": ["pid", "ppid", "cpu_percent", "rss_kib", "comm"],
                    "top_cpu_processes": top,
                    "owned_processes": [row for row in rows if ps_code == 0 and int(row[0]) in descendants],
                }) + "\n")
                env.flush()
                try:
                    code = process.wait(timeout=10)
                    break
                except subprocess.TimeoutExpired:
                    continue
        finally:
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGTERM)
                process.wait()
        (output / "result.json").write_text(json.dumps({
            "exit_code": code, "elapsed_s": time.monotonic() - start, "finished": now(),
        }, indent=2) + "\n")
        (output / "exit-code.txt").write_text(str(code) + "\n")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
