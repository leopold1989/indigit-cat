"""Run one command in the current directory, retaining exact argv, timestamps and exit."""
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from sys import argv


def receipt(directory: Path, label: str, command: list[str]) -> int:
    def digest(file: Path) -> str:
        return hashlib.sha256(file.read_bytes()).hexdigest()
    out = directory / (label + ".stdout.log")
    err = directory / (label + ".stderr.log")
    started = datetime.now(timezone.utc)
    with out.open("xb") as stdout, err.open("xb") as stderr:
        child = subprocess.run(command, stdout=stdout, stderr=stderr, check=False)
    ended = datetime.now(timezone.utc)
    summary = {
        "label": label, "argv": command, "cwd": str(Path.cwd()),
        "startUtc": started.isoformat(), "endUtc": ended.isoformat(), "exitCode": child.returncode,
        "stdout": out.name, "stdoutSha256": digest(out), "stderr": err.name, "stderrSha256": digest(err),
    }
    (directory / (label + ".command.json")).write_text(json.dumps(summary, indent=2) + "\n")
    print(f"{label}: exit={child.returncode} elapsed={(ended-started).total_seconds():.3f}s", flush=True)
    return child.returncode


if __name__ == "__main__":
    raise SystemExit(receipt(Path(argv[1]), argv[2], argv[3:]))
