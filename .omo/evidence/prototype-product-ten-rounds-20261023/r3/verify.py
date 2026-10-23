# /// script
# requires-python = "==3.12.*"
# dependencies = []
# ///
# Run: PYTHONDONTWRITEBYTECODE=1 C:/Python312/python.exe .omo/evidence/prototype-product-ten-rounds-20261023/r3/verify.py

from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from typing import TypedDict

ROOT = Path(__file__).resolve().parents[4]
EVIDENCE = Path(__file__).resolve().parent
LABEL = sys.argv[1] if len(sys.argv) > 1 else ""
sys.path.insert(0, str(ROOT))

from tools.design_study.build_receipt import file_sha256
from tools.design_study.execution import ENVIRONMENT_KEYS
from tools.design_study.process import ProcessBudget, run_process


class CommandEvidence(TypedDict):
    argv: list[str]
    cwd: str
    exit_code: int
    stdout: str
    stderr: str
    elapsed_s: float


def capture(argv: tuple[str, ...]) -> CommandEvidence:
    start = time.monotonic()
    result = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=60, check=False)
    return {"argv": list(argv), "cwd": str(ROOT), "exit_code": result.returncode,
            "stdout": result.stdout, "stderr": result.stderr, "elapsed_s": time.monotonic() - start}


def save(name: str, payload) -> None:
    if LABEL:
        name = LABEL + "-" + name
    with (EVIDENCE / name).open("x", encoding="utf-8") as stream:
        json.dump(payload, stream, indent=2, ensure_ascii=True, sort_keys=True)
        stream.write("\n")


def main() -> int:
    product = [ROOT / "tools/design_study" / name for name in
               ("build_receipt.py", "execution.py", "process.py", "result_types.py", "cli.py", "README.md")]
    product.append(ROOT / "tests/design_study/test_execution.py")
    before = {str(path.relative_to(ROOT)): file_sha256(path) for path in product}
    source = capture(("git", "rev-parse", "HEAD"))
    solver = ROOT / "build/ten-rounds-baseline/vehicle_cli.exe"
    receipt = EVIDENCE / "build-receipt.json"
    definition = ROOT / "tests/design_study/fixtures/four_cases.json"
    base = (sys.executable, "-m", "tools.design_study")
    run = (*base, "run", "--input", str(definition), "--solver", str(solver), "--build-receipt", str(receipt))
    output = EVIDENCE / ((LABEL + " " if LABEL else "") + "verified native 中文 study")
    happy = capture((*run, "--output", str(output)))
    save("native-happy.json", happy)
    assert happy["exit_code"] == 0, happy
    execution = json.loads((output / "execution.json").read_text(encoding="utf-8"))
    assert execution["build_receipt_sha256"] == file_sha256(output / "build-receipt.json")
    assert execution["invocations_started"] == 4
    assert execution["replay_invocations_remaining"] == 4
    assert execution["replay_wall_s_remaining"] == 40
    cases = []
    for case in execution["cases"]:
        csv = output / case["csv"]
        lines = [line for line in csv.read_text(encoding="utf-8").splitlines() if not line.startswith("#")]
        assert len(lines) == 5
        assert case["process"]["exit_code"] == 0 and case["process"]["reaped"]
        assert case["process"]["pid"] is not None
        assert case["process"]["environment"]
        manifest = output / case["manifest"]
        cases.append({"case_id": case["case_id"], "csv_sha256": file_sha256(csv), "rows": 4,
                      "manifest_sha256": file_sha256(manifest), "process": case["process"]})
    save("native-observations.json", {"cases": cases, "status": execution["status"], "scientific_validation": "unvalidated"})
    with tempfile.TemporaryDirectory(prefix="study-r3-qa-") as scratch_name:
        scratch = Path(scratch_name)
        sentinel = scratch / "old 中文 study"
        sentinel.mkdir()
        old = sentinel / "sentinel.bin"
        old.write_bytes(b"user existing output\x00\xff")
        initial = file_sha256(old)
        existing = capture((*run, "--output", str(sentinel)))
        assert existing["exit_code"] == 1
        assert file_sha256(old) == initial and tuple(sentinel.iterdir()) == (old,)
        save("existing-output.json", {"command": existing, "before_sha256": initial, "after_sha256": file_sha256(old)})
        install = scratch / "installed bin 中文"
        install.mkdir()
        installed = install / solver.name
        shutil.copyfile(solver, installed)
        installed_output = scratch / "installed run 中文"
        installed_run = capture((*base, "run", "--input", str(definition), "--solver", str(installed),
                                  "--build-receipt", str(receipt), "--output", str(installed_output)))
        assert installed_run["exit_code"] == 0, installed_run
        installed_receipt = json.loads((installed_output / "execution.json").read_text(encoding="utf-8"))
        assert all(case["process"]["argv"][0] == str(installed) for case in installed_receipt["cases"])
        save("installed-copy.json", {"command": installed_run, "receipt": installed_receipt,
                                      "solver_sha256": file_sha256(installed), "original_sha256": file_sha256(solver)})
        installed.write_bytes(b"different binary; never executed")
        mismatch = capture((*base, "run", "--input", str(definition), "--solver", str(installed),
                            "--build-receipt", str(receipt), "--output", str(scratch / "must not exist")))
        assert mismatch["exit_code"] == 2 and not (scratch / "must not exist").exists()
        save("mismatched-copy.json", mismatch)
        environment = tuple((name, os.environ[name]) for name in ENVIRONMENT_KEYS if name in os.environ)
        faults = []
        with subprocess.Popen((sys.executable, "-c", "import time; time.sleep(30)"), stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as unrelated:
            try:
                for label in ("timeout", "cancelled", "failed", "resource_limit"):
                    directory = scratch / label
                    directory.mkdir()
                    cancel = threading.Event()
                    program = "import time; print('fault fixture ready', flush=True); time.sleep(30)"
                    timer = None
                    if label == "cancelled":
                        timer = threading.Timer(0.2, cancel.set)
                        timer.start()
                    if label == "failed":
                        program = "from pathlib import Path; import sys; Path('partial.csv').write_text('partial'); sys.exit(7)"
                    if label == "resource_limit":
                        program = "import os\nwhile True: os.write(1, b'x' * 8192)"
                    try:
                        observed = run_process((sys.executable, "-c", program), directory, environment,
                                               ProcessBudget(0.3, 4096, 1048576, 1048576), directory, cancel=cancel)
                    finally:
                        if timer is not None:
                            timer.join()
                    assert observed.status == label and observed.reaped and observed.pid is not None
                    assert unrelated.poll() is None
                    faults.append({"label": label, "process": asdict(observed),
                                   "stdout_prefix": (directory / "stdout.log").read_text(encoding="utf-8"),
                                   "stderr_prefix": (directory / "stderr.log").read_text(encoding="utf-8"),
                                   "unrelated_process_alive": True})
            finally:
                unrelated.kill()
                unrelated.wait()
            save("process-faults.json", {"scope": "Python fault fixtures, not native solver evidence", "faults": faults,
                                         "unrelated_fixture_pid": unrelated.pid, "unrelated_fixture_reaped": unrelated.returncode is not None})
        short_definition = scratch / "short.json"
        raw = json.loads(definition.read_text(encoding="utf-8"))
        raw["limits"]["case_timeout_s"] = 1e-9
        short_definition.write_text(json.dumps(raw), encoding="utf-8")
        timeout_output = scratch / "timeout run"
        timeout_run = capture((*base, "run", "--input", str(short_definition), "--solver", str(solver),
                               "--build-receipt", str(receipt), "--output", str(timeout_output)))
        assert timeout_run["exit_code"] == 1
        timeout_receipt = json.loads((timeout_output / "execution.json").read_text(encoding="utf-8"))
        assert timeout_receipt["status"] == "timeout" and timeout_receipt["invocations_started"] == 0
        save("cli-timeout.json", {"command": timeout_run, "receipt": timeout_receipt,
                                  "scope": "admitted study run-wall deadline exhausted before native spawn"})
        cleaned_scratch = str(scratch)
    help_result = capture((*base, "--help"))
    run_help = capture((*base, "run", "--help"))
    tests = capture((sys.executable, "-m", "unittest", "discover", "-s", "tests/design_study", "-p", "test_*.py", "-v"))
    assert tests["exit_code"] == help_result["exit_code"] == run_help["exit_code"] == 0
    save("verification.json", {"source_before_commit": source, "product_sha256": before,
                               "unchanged_after": before == {str(path.relative_to(ROOT)): file_sha256(path) for path in product},
                               "help": help_result, "run_help": run_help, "tests": tests,
                               "solver_sha256": file_sha256(solver), "scientific_validation": "unvalidated",
                               "independent_review": "not_independently_reviewed"})
    save("cleanup.json", {"scratch": cleaned_scratch, "scratch_removed": not Path(cleaned_scratch).exists(),
                          "all_recorded_processes_waited": all(item["process"]["reaped"] for item in faults),
                          "native_processes_waited": all(case["process"]["reaped"] for case in execution["cases"]),
                          "retained_outputs": str(output), "services_started": 0})
    print(json.dumps({"status": "passed", "real_native_runs": 8, "fault_fixture_processes": 4,
                      "cleanup": "owned scratch removed; immutable native evidence retained"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
