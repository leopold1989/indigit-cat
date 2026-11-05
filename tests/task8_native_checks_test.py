"""Real suspended-root fault injections, each in a bounded owned driver Job."""
import argparse
import json
import os
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import task8_native_checks as checks

SCENARIOS = ("birth", "attach", "attach-after-assignment", "communicate", "nonzero", "timeout")


def worker(scenario, output):
    error = OSError("injected " + scenario)
    roots = []
    original_job = checks.OwnedJob

    class InjectedJob(original_job):
        def birth(self, process):
            roots.append(process)
            if scenario == "birth":
                raise error
            if scenario == "communicate":
                def rejected_communicate(*args, **kwargs):
                    raise error
                process.communicate = rejected_communicate
            return super().birth(process)

        def attach(self, process):
            if scenario == "attach":
                raise error
            super().attach(process)
            if scenario == "attach-after-assignment":
                raise error

    command = [sys.executable, "-X", "utf8", "-B", "-c",
               "import sys; sys.exit(7)" if scenario == "nonzero" else "import time; time.sleep(300)"]
    started = time.monotonic()
    with patch.object(checks, "OwnedJob", InjectedJob):
        try:
            checks.run(command, output / "child", .1 if scenario == "timeout" else 20, dict(os.environ))
        except OSError as caught:
            if scenario not in SCENARIOS[:4] or caught is not error:
                raise AssertionError("original failure was replaced") from caught
        except SystemExit as caught:
            if caught.code != (7 if scenario == "nonzero" else 124 if scenario == "timeout" else None):
                raise
        else:
            raise AssertionError("injected failure became success")
    receipt = json.loads((output / "child.json").read_bytes())
    assert len(roots) == 1 and roots[0].poll() is not None, "retained root handle is still active"
    assert receipt["ownedJobActiveAfterCleanup"] == 0, "owned descendants leaked"
    assert receipt["exitCode"] != 0 and not receipt["cleanupErrors"], "lost error/cleanup evidence"
    assert time.monotonic() - started < 20, "fault cleanup exceeded its bound"
    if scenario in SCENARIOS[:4]:
        assert receipt["failure"] == repr(error), "failure not recorded"
        assert receipt["cleanupOwner"] == ("unattached-root" if scenario in ("birth", "attach") else "owned-job")
    print("PASS injection=" + scenario + " rootPid=" + str(roots[0].pid), flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--worker", choices=SCENARIOS)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    os.chdir(checks.ROOT)
    if args.worker:
        worker(args.worker, args.output)
        return
    output = args.output
    if output.is_absolute() or ".." in output.parts or not output.parts or output.parts[0] != ".omo":
        parser.error("output must be a new owned .omo-relative directory")
    output.mkdir(parents=True, exist_ok=False)
    (output / "source-hashes.json").write_text(json.dumps(
        {p: checks.digest(checks.ROOT / p) for p in (
            "tests/task8_native_checks.py", "tests/task8_native_checks_test.py", "tools/three_qa.py")}, indent=2),
        encoding="utf-8")

    class CleanupTests(unittest.TestCase):
        def test_injections(self):
            for scenario in SCENARIOS:
                with self.subTest(scenario=scenario):
                    case = output / scenario
                    case.mkdir(exist_ok=False)
                    # If a future regression blocks cleanup, this outer Job's
                    # 30 s driver limit kills both driver and suspended root.
                    checks.run([sys.executable, "-X", "utf8", "-B", __file__,
                                "--worker", scenario, "--output", str(case)],
                               case / "driver", 30, dict(os.environ))

    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(CleanupTests))
    (output / "summary.json").write_text(json.dumps(
        {"passed": result.wasSuccessful(), "scenarios": list(SCENARIOS), "driverTimeoutSeconds": 30}, indent=2),
        encoding="utf-8")
    raise SystemExit(0 if result.wasSuccessful() else 1)


if __name__ == "__main__":
    main()
