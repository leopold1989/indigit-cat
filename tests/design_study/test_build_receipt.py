import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests/design_study/fixtures/four_cases.json"


class BuildReceiptTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="study-build-receipt-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_arbitrary_git_string_cannot_self_certify_source(self) -> None:
        from tools.design_study.build_receipt import load_build_receipt
        from tools.design_study.errors import StudyError
        receipt = self.root / "fabricated.json"
        raw = {"schema": "vehicle-cli-build-receipt-1", "source_root": str(ROOT),
               "source_commit": "f" * 40, "source_tree": "f" * 40, "solver_sha256": "0" * 64,
               "build_directory": str(self.root), "commands": [], "tools": [], "artifacts": [],
               "invocation_record": {}, "provenance": "operator_record_not_attestation"}
        receipt.write_text(json.dumps(raw), encoding="utf-8")
        with self.assertRaises(StudyError) as rejected:
            load_build_receipt(receipt, Path(sys.executable))
        self.assertEqual(rejected.exception.path, "$build.source")

    def receipt_fixture(self) -> tuple[Path, Path]:
        from tools.design_study.build_receipt import file_sha256
        source_root = self.root / "separate native source"
        build = source_root / "build"
        build.mkdir(parents=True)
        solver = build / "vehicle_cli.exe"
        solver.write_bytes(b"synthetic receipt parser fixture; never executed")
        cache = build / "CMakeCache.txt"
        cache.write_text("CMAKE_HOME_DIRECTORY:INTERNAL=" + source_root.as_posix(), encoding="utf-8")
        ninja = build / "build.ninja"
        ninja.write_text("synthetic build fixture", encoding="utf-8")
        results = {phase: build / (phase + "-result.json") for phase in ("configure", "build")}
        for result in results.values():
            result.write_text(json.dumps({"exitCode": 0, "stdout": str(result), "stderr": "", "timedOut": False}), encoding="utf-8")
        invocation = build / "invocations.json"
        invocation.write_text(json.dumps({"source_commit": "1" * 40, "source_tree": "2" * 40,
                              "resolved_argv": [{"phase": phase, "argv": ["fixture-only", phase], "result": results[phase].name,
                                                 "result_sha256": file_sha256(results[phase])}
                                                for phase in ("configure", "build")]}), encoding="utf-8")
        raw = {"schema": "vehicle-cli-build-receipt-1", "source_root": str(source_root),
               "source_commit": "1" * 40, "source_tree": "2" * 40, "solver_sha256": file_sha256(solver),
               "build_directory": str(build), "provenance": "operator_record_not_attestation",
               "artifacts": [{"path": str(path), "sha256": file_sha256(path)} for path in (cache, ninja, solver)],
               "invocation_record": {"path": str(invocation), "sha256": file_sha256(invocation)},
               "tools": [{"name": name, "path": str(solver), "sha256": file_sha256(solver),
                          "version": "synthetic-test-fixture", "measurement": "current_measurement"}
                         for name in ("cmake", "ninja", "cxx")],
               "commands": [{"phase": phase, "argv": ["fixture-only", phase], "cwd": str(source_root),
                             "result": {"path": str(results[phase]), "sha256": file_sha256(results[phase])}}
                            for phase in ("configure", "build")]}
        receipt = self.root / "synthetic-build.json"
        receipt.write_text(json.dumps(raw, indent=2), encoding="utf-8")
        return receipt, solver

    def source_check(self, root: Path, *arguments: str) -> str:
        if arguments == ("rev-parse", "--show-toplevel"):
            return root.as_posix()
        return "2" * 40 if arguments == ("rev-parse", "1" * 40 + "^{tree}") else ""

    def test_explicit_source_root_is_independent_of_wrapper_location(self) -> None:
        from tools.design_study.build_receipt import file_sha256, load_build_receipt
        from tools.design_study.errors import StudyError
        receipt, solver = self.receipt_fixture()
        installed = self.root / "installed bin" / "vehicle_cli.exe"
        installed.parent.mkdir()
        installed.write_bytes(solver.read_bytes())
        with patch("tools.design_study.build_receipt._git", side_effect=self.source_check):
            try:
                parsed = load_build_receipt(receipt, installed)
            except StudyError as error:
                self.fail("explicit source root and matching installed solver must be accepted: " + str(error))
        self.assertEqual(parsed.source_commit, "1" * 40)
        self.assertEqual(parsed.receipt_sha256, hashlib.sha256(parsed.canonical_receipt.encode()).hexdigest())
        self.assertNotEqual(parsed.receipt_sha256, file_sha256(receipt))
        installed.write_bytes(b"different untrusted binary")
        with patch("tools.design_study.build_receipt._git", side_effect=self.source_check), self.assertRaises(StudyError) as mismatch:
            load_build_receipt(receipt, installed)
        self.assertEqual(mismatch.exception.path, "$.solver_sha256")

    def test_phase_result_association_rejects_before_output_or_solver(self) -> None:
        from tools.design_study.build_receipt import file_sha256
        from tools.design_study.errors import StudyError
        from tools.design_study.execution import run_study
        receipt, solver = self.receipt_fixture()
        original = json.loads(receipt.read_text(encoding="utf-8"))
        invocation_path = Path(original["invocation_record"]["path"])
        invocations = json.loads(invocation_path.read_text(encoding="utf-8"))
        for defect in ("swapped", "missing", "hash"):
            with self.subTest(defect=defect):
                raw = json.loads(json.dumps(original))
                calls = json.loads(json.dumps(invocations))
                if defect == "swapped":
                    raw["commands"][1]["result"] = raw["commands"][0]["result"]
                elif defect == "missing":
                    del calls["resolved_argv"][1]["result"]
                else:
                    calls["resolved_argv"][1]["result_sha256"] = "0" * 64
                invocation_path.write_text(json.dumps(calls), encoding="utf-8")
                raw["invocation_record"]["sha256"] = file_sha256(invocation_path)
                receipt.write_text(json.dumps(raw), encoding="utf-8")
                output = self.root / defect
                with patch("tools.design_study.build_receipt._git", side_effect=self.source_check), \
                        patch("tools.design_study.execution.run_process", side_effect=AssertionError("unexpected solver launch")) as runner:
                    with self.assertRaises(StudyError):
                        run_study(FIXTURE, solver, output, receipt)
                    runner.assert_not_called()
                self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
