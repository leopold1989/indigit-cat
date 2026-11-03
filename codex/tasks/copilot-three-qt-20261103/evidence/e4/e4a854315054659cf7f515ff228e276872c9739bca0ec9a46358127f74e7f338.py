# /// script
# requires-python = "==3.12.*"
# dependencies = []
# ///
# How to run after parent grant only:
# rtk R:/.venv/Scripts/python.exe -X utf8 -B <this-file> <grant.json> configure|build|controls
"""Execute one explicitly granted command with the existing owned-Job protocol."""
from __future__ import annotations

import ctypes
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from ctypes import wintypes
from datetime import datetime, timezone
from pathlib import Path
from typing import Final

HERE: Final = Path(__file__).resolve().parent
CHECKER: Final = Path("C:/Users/94720/Documents/Codex/2026-10-31/task/vehicle-three-renderer")
AGENT: Final = "01a19f5d-9e5c-76d1-8721-e97595b43d11"
DEADLINE: Final = datetime.fromisoformat("2026-11-03T07:04:35.002+00:00")


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    grant_path, phase = Path(sys.argv[1]), sys.argv[2]
    assert phase in {"configure", "build", "controls"}
    assert Path.cwd() == CHECKER and os.environ["CODEX_THREAD_ID"] == AGENT
    assert not (HERE / "IMPLEMENTATION_STOP.json").exists()
    grant = json.loads(grant_path.read_text(encoding="utf-8-sig"))
    assert grant["status"] == "granted" and grant["agent_id"] == AGENT
    assert grant["maxFeedbackAttempts"] == 1 and grant["automaticRetries"] == 0
    assert not grant["fullAcceptanceAuthorized"] and not grant["standaloneInventoryAuthorized"] and not grant["QtAuthorized"]
    request_path = HERE / "LEASE_REQUEST.json"
    request = json.loads(request_path.read_text(encoding="utf-8"))
    assert request["sourceManifest"] == grant["sourceManifest"] and request["commands"] == grant["commands"]
    assert request["tools"] == grant["tools"] and request["runner"] == grant["runner"]
    assert request["sourceFingerprint"] == grant["sourceFingerprint"] and request["buildDirectory"] == grant["buildDirectory"]
    attempt = request["attempt"]
    assert grant["owner"] == ("8-closure-controls" if attempt == 1 else "8-closure-controls-" + str(attempt).zfill(2))
    frozen_grant = HERE / ("granted-local-controls-" + str(attempt).zfill(2) + ".json")
    if phase == "configure":
        with frozen_grant.open("xb") as stream:
            stream.write(grant_path.read_bytes())
    assert digest(frozen_grant) == digest(grant_path)
    expiry = min(DEADLINE, datetime.fromisoformat(grant["deadline"].replace("Z", "+00:00")), datetime.fromisoformat(grant["expiresAtUtc"].replace("Z", "+00:00")))
    remaining = (expiry - datetime.now(timezone.utc)).total_seconds()
    assert remaining > 15
    command = next(row for row in request["commands"] if row["phase"] == phase)
    assert command in grant["commands"]
    assert all(digest(CHECKER / row["path"]) == row["sha256"] for row in request["sourceManifest"])
    assert all(digest(Path(row["path"])) == row["sha256"] for row in request["tools"])
    assert digest(Path(request["runner"]["path"])) == request["runner"]["sha256"]
    public = []
    for path in Path("C:/Users/94720/.codex/sessions/2026/11/03").glob("*" + AGENT + "*.jsonl"):
        with path.open(encoding="utf-8") as stream:
            for line_number, line in enumerate(stream, 1):
                row = json.loads(line)
                if row.get("type") == "turn_context":
                    public.append({"path": str(path), "line": line_number, "timestamp": row["timestamp"], "model": row["payload"].get("model"), "effort": row["payload"].get("effort")})
    latest = max(public, key=lambda row: row["timestamp"])
    assert latest["model"] == "gpt-6-astra" and latest["effort"] == "high"
    api = ctypes.WinDLL("kernel32", use_last_error=True)
    api.QueryDosDeviceW.argtypes, api.QueryDosDeviceW.restype = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD], wintypes.DWORD
    aliases = {}
    for drive, destination in grant["parentOwnedAliases"].items():
        buffer = ctypes.create_unicode_buffer(32768)
        assert api.QueryDosDeviceW(drive, buffer, len(buffer))
        assert buffer.value == "\\??\\" + destination.replace("/", "\\")
        aliases[drive] = buffer.value
    build = Path(request["buildDirectory"])
    assert build.is_relative_to(CHECKER / ".omo/build")
    directory = HERE / ("local-" + phase + "-" + str(attempt).zfill(2))
    directory.mkdir(exist_ok=False)
    build.mkdir(parents=True, exist_ok=True)
    (build / "tmp").mkdir(exist_ok=True)
    binary = build / "vehicle_studio_assembly_tests.exe"
    if phase == "controls":
        binding = json.loads((HERE / "last-local-build.json").read_text(encoding="utf-8"))
        assert binding["candidateDigestIncludingTests"] == request["candidateDigestIncludingTests"]
        assert digest(binary) == binding["binarySha256"]
    argv = command["argv"]
    assert argv[0] == "rtk" and "--material-inventory" not in argv
    rtk_path = shutil.which("rtk")
    assert rtk_path is not None
    argv = [rtk_path, *argv[1:]]
    environment = dict(os.environ)
    environment.update(PATH="R:/qt/Tools/mingw1310_64/bin;R:/.venv/Scripts;C:/Windows/System32;C:/Windows",
                       GCC_EXEC_PREFIX="R:/qt/Tools/mingw1310_64/lib/gcc/", TEMP=str(build / "tmp"), TMP=str(build / "tmp"),
                       PYTHONDONTWRITEBYTECODE="1", PYTHONNOUSERSITE="1", PYTHONIOENCODING="utf-8")
    record = {"phase": phase, "invocation": argv, "cwd": str(CHECKER), "grant": str(grant_path), "grantSha256": digest(grant_path),
              "requestSha256": digest(request_path), "sourceManifest": request["sourceManifest"], "sourceFingerprint": request["sourceFingerprint"],
              "candidateDigestIncludingTests": request["candidateDigestIncludingTests"], "publicMetadata": latest, "aliases": aliases,
              "rtkSha256": digest(Path(rtk_path)), "supervisorSha256": digest(Path(__file__)), "timeoutSeconds": min(command["timeoutSeconds"], remaining - 10), "timedOut": False,
              "observedUtc": datetime.now(timezone.utc).isoformat()}
    (directory / "command.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
    sys.path.insert(0, str(CHECKER))
    from tools.three_qa import OwnedJob

    started = time.monotonic()
    with (directory / "stdout.log").open("xb") as stdout, (directory / "stderr.log").open("xb") as stderr, OwnedJob() as job:
        with subprocess.Popen(argv, cwd=CHECKER, env=environment, stdout=stdout, stderr=stderr,
                              creationflags=subprocess.CREATE_NO_WINDOW | 0x4) as child:
            record.update(pid=child.pid, creationFileTime=job.birth(child))
            job.attach(child)
            try:
                record["exitCode"] = child.wait(timeout=record["timeoutSeconds"])
            except subprocess.TimeoutExpired:
                record["timedOut"] = True
                job.stop()
                record["exitCode"] = child.wait(timeout=5)
            record["remainingAtRootExit"] = job.active()
            if job.settle():
                job.stop()
            record["activeOwnedAfterCleanup"] = job.active()
            record["rootHandleExited"] = child.returncode is not None
    record["elapsedSeconds"] = time.monotonic() - started
    record["sourceUnchanged"] = all(digest(CHECKER / row["path"]) == row["sha256"] for row in request["sourceManifest"])
    record["passed"] = record["exitCode"] == 0 and not record["timedOut"] and record["sourceUnchanged"] and record["rootHandleExited"] and record["activeOwnedAfterCleanup"] == 0
    for name in ("stdout.log", "stderr.log"):
        record[name] = {"path": str(directory / name), "sha256": digest(directory / name)}
    if phase == "build" and record["passed"]:
        for name in ("compile_commands.json", "CMakeCache.txt"):
            shutil.copyfile(build / name, directory / name)
            record[name] = {"path": str(directory / name), "sha256": digest(directory / name)}
        record["binarySha256"] = digest(binary)
        (HERE / "last-local-build.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
    if not record["passed"]:
        failure_path = HERE / "implementation-failures.json"
        failures = json.loads(failure_path.read_text(encoding="utf-8")) if failure_path.exists() else []
        diagnostic = directory / "raw/material-control-failures.txt"
        stderr_text = (directory / "stderr.log").read_text(encoding="utf-8", errors="replace")
        signature_text = diagnostic.read_text(encoding="utf-8") if diagnostic.exists() else "\n".join(re.findall(r"(?:error:|what\(\):|check:).*", stderr_text)) or stderr_text
        signature = hashlib.sha256(signature_text.encode()).hexdigest()
        raw_files = list((directory / "raw").rglob("*.json"))
        stage = phase
        if raw_files:
            last = max(raw_files, key=lambda path: path.stat().st_mtime).stem
            match = re.search(r"source-mode-(\d+)-(socket|route|support|complete-host)", last)
            stage = "mode" + match[1] + match[2] if match else last
        families = set()
        for path in raw_files:
            try:
                outcome = json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                continue
            expected = outcome.get("expected", "PASS" if path.parent.name == "happy" else None)
            if expected is None or outcome.get("status") is None or outcome["status"] == expected:
                continue
            relation = str(outcome.get("firstPart", "")) + "/" + str(outcome.get("secondPart", ""))
            if "fan-support/" in relation and "radiator" in relation:
                families.add("fan-support-intersections")
            else:
                families.add(re.sub(r"[+-]?\d+(?:\.\d+)?", "*", relation) + ":" + str(outcome.get("detail", "")))
        normalized = ("timeout" + str(command["timeoutSeconds"]) + "/" + stage) if record["timedOut"] else phase + "/unexpected-results"
        if families:
            normalized += "+" + "+".join(sorted(families))
        elif not record["timedOut"]:
            normalized += ":" + re.sub(r"[+-]?\d+(?:\.\d+)?", "*", signature_text)
        repeated = bool(failures) and failures[-1].get("normalizedSignature") == normalized
        failures.append({"phase": phase, "attempt": attempt, "signature": signature, "normalizedSignature": normalized,
                         "diagnostic": signature_text, "receipt": str(directory / "receipt.json")})
        failure_path.write_text(json.dumps(failures, indent=2), encoding="utf-8")
        record["verificationFailureCount"] = len(failures)
        if repeated or len(failures) >= 3:
            (HERE / "IMPLEMENTATION_STOP.json").write_text(json.dumps({"reason": "repeated-signature" if repeated else "max3-failures", "failures": failures}, indent=2), encoding="utf-8")
    (directory / "receipt.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
    print(json.dumps({"phase": phase, "passed": record["passed"], "exitCode": record["exitCode"], "elapsedSeconds": record["elapsedSeconds"], "activeOwned": record["activeOwnedAfterCleanup"], "receipt": str(directory / "receipt.json")}))
    return 0 if record["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
