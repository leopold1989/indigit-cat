# /// script
# requires-python = "==3.12.*"
# dependencies = []
# ///
# How to run (registered interpreter, no environment changes):
# rtk R:/.venv/Scripts/python.exe -X utf8 -B <this-file>
"""Freeze the proposed local construction-control inputs; execute no native tool."""
from __future__ import annotations

import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Final

CHECKER: Final = Path("C:/Users/94720/Documents/Codex/2026-10-31/task/vehicle-three-renderer")
HERE: Final = Path(__file__).resolve().parent
BUILD: Final = CHECKER / ".omo/build/task-8-closure-20261103T030435Z"
DEADLINE: Final = datetime.fromisoformat("2026-11-03T07:04:35.002+00:00")


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    assert Path.cwd() == CHECKER and datetime.now(timezone.utc) < DEADLINE
    attempt = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    assert 1 <= attempt <= 3
    build_path = BUILD if attempt == 1 else Path(str(BUILD) + "-" + str(attempt).zfill(2))
    baseline = json.loads((HERE / "baseline.json").read_text(encoding="utf-8"))
    manifest = [
        {"path": row["path"], "beforeSha256": row["sha256"], "sha256": digest(CHECKER / row["path"]), "bytes": (CHECKER / row["path"]).stat().st_size}
        for row in baseline["sourceManifest"]
    ]
    inputs = re.search(r"foreach\(display_input (.*?)\)", (CHECKER / "CMakeLists.txt").read_text(encoding="utf-8"), re.S)
    assert inputs is not None
    fingerprint = hashlib.sha256("".join(name + ":" + digest(CHECKER / name) + ";" for name in inputs[1].split()).encode()).hexdigest()
    candidate_digest = hashlib.sha256("".join(row["path"] + ":" + row["sha256"] + ";" for row in sorted(manifest, key=lambda row: row["path"])).encode()).hexdigest()
    tools = ["R:/.venv/Scripts/cmake.exe", "R:/.venv/Scripts/ninja.exe", "R:/qt/Tools/mingw1310_64/bin/g++.exe", "R:/.venv/Scripts/python.exe"]
    configure = ["rtk", tools[0], "-S", str(CHECKER), "-B", str(build_path), "-G", "Ninja", "-DCMAKE_BUILD_TYPE=Release", "-DBUILD_TESTING=ON", "-DVEHICLE_DESKTOP=OFF", "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON", "-DCMAKE_CXX_COMPILER=" + tools[2], "-DCMAKE_MAKE_PROGRAM=" + tools[1]]
    build = ["rtk", tools[0], "--build", str(build_path), "--target", "vehicle_studio_assembly_tests", "--parallel", "2"]
    controls = ["rtk", str(build_path / "vehicle_studio_assembly_tests.exe"), str(HERE / ("local-controls-" + str(attempt).zfill(2)) / "raw"), "--material-controls"]
    request = {
        "status": "REQUESTED_NOT_GRANTED", "observedUtc": datetime.now(timezone.utc).isoformat(),
        "attempt": attempt,
        "agentId": "01a19f5d-9e5c-76d1-8721-e97595b43d11", "model": baseline["publicMetadata"],
        "cwd": str(CHECKER), "buildDirectory": str(build_path), "sourceManifest": manifest, "sourceFingerprint": fingerprint, "candidateDigestIncludingTests": candidate_digest,
        "commands": [{"phase": "configure", "argv": configure, "timeoutSeconds": 120}, {"phase": "build", "argv": build, "timeoutSeconds": 180}, {"phase": "controls", "argv": controls, "timeoutSeconds": 60}],
        "tools": [{"path": name, "sha256": digest(Path(name))} for name in tools],
        "runner": {"path": str(CHECKER / "tools/three_qa.py"), "sha256": digest(CHECKER / "tools/three_qa.py"), "protocol": "Existing OwnedJob: suspended RTK child, attach before resume, raw logs, PID/string-FILETIME, bounded waits, descendant active0, binary/source bindings. Borrow R/V without alteration."},
        "supervisor": {"path": str(HERE / "run_local_controls.py"), "sha256": digest(HERE / "run_local_controls.py"), "executed": False},
        "scope": "One targeted configure/build/construction-control feedback attempt: all source sockets, route terminals, changed supports, four-mode/both-volute occupied engagement, and finite named circuit fixtures. No complete nominal inventory or acceptance, no Qt/browser. Existing --material-controls exits before auditStudioEnginePackagingPhase.",
        "fullAcceptanceAuthorized": False, "standaloneInventoryAuthorized": False, "nativeCommandsExecuted": 0,
        "failureLimit": 3, "repeatSignatureStop": True, "deadlineUtc": DEADLINE.isoformat(), "sourceReady": False,
    }
    name = HERE / "LEASE_REQUEST.json"
    name.write_text(json.dumps(request, indent=2), encoding="utf-8")
    print(json.dumps({"request": str(name), "fingerprint": fingerprint, "nativeCommandsExecuted": 0}))


if __name__ == "__main__":
    main()
