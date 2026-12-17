"""Offline contracts for the frozen RD72 pilot under tools/qa/rd72/pilot.json.

Stdlib unittest only: no network, Git CLI, Qt, #114 worktree, or native solvers.
"""

from __future__ import annotations

import copy
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from tools.design_study.cli import main

ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "tools" / "qa" / "rd72" / "pilot.json"
EXPECTED_FILE_SHA256 = "8ccda10c0b00d7e08bb2e118bf48c72f2564a7674f301882e9481e8a89d23d38"
EXPECTED_STUDY_IDENTITY = "d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933"


class Rd72PilotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.pilot_bytes = PILOT.read_bytes()
        cls.raw = json.loads(cls.pilot_bytes.decode("utf-8"))

    def sha256(self, data: bytes) -> str:
        return hashlib.sha256(data).hexdigest()

    def write_temp(self, document: dict) -> Path:
        temporary = tempfile.TemporaryDirectory(prefix="rd72-pilot-")
        self.addCleanup(temporary.cleanup)
        path = Path(temporary.name) / "sample.json"
        path.write_text(json.dumps(document, ensure_ascii=True), encoding="utf-8")
        return path

    def invoke(self, command: str, path: Path) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-B", "-m", "tools.design_study", command, "--input", str(path)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )

    def invoke_inprocess_no_native(self, command: str, path: Path) -> tuple[int, str, str]:
        stdout, stderr = StringIO(), StringIO()
        with (
            patch("sys.argv", ["design-study", command, "--input", str(path)]),
            patch("subprocess.Popen", side_effect=AssertionError("unexpected native launch")),
            redirect_stdout(stdout),
            redirect_stderr(stderr),
        ):
            status = main()
        return status, stdout.getvalue(), stderr.getvalue()

    def test_pilot_file_bytes_and_encoding(self) -> None:
        self.assertTrue(PILOT.is_file(), PILOT)
        self.assertEqual(self.sha256(self.pilot_bytes), EXPECTED_FILE_SHA256)
        self.assertFalse(self.pilot_bytes.startswith(b"\xef\xbb\xbf"))
        self.assertNotIn(b"\r", self.pilot_bytes)
        self.assertTrue(self.pilot_bytes.endswith(b"\n"))
        self.assertEqual(self.raw["schema"], "longitudinal-design-study-1")
        self.assertEqual(len(self.raw["candidates"]), 3)
        self.assertEqual(len(self.raw["scenarios"]), 4)

    def test_validate_plan_preview_contracts(self) -> None:
        for command in ("validate", "plan", "preview"):
            with self.subTest(command=command):
                status, stdout, stderr = self.invoke_inprocess_no_native(command, PILOT)
                self.assertEqual((status, stderr), (0, ""), stderr)
                payload = json.loads(stdout)
                self.assertEqual(payload["study_identity"], EXPECTED_STUDY_IDENTITY)

        plan = json.loads(self.invoke("plan", PILOT).stdout)
        preview = json.loads(self.invoke("preview", PILOT).stdout)

        self.assertEqual(len(plan["cases"]), 12)
        self.assertEqual(plan["estimated_rows"], 48)
        self.assertEqual(sum(case["expected_rows"] for case in plan["cases"]), 48)
        self.assertEqual(len({case["case_id"] for case in plan["cases"]}), 12)

        self.assertEqual(len(preview["comparisons"]), 8)
        self.assertEqual(preview["invocations_started"], 0)
        self.assertEqual(
            (preview["estimated_runs"], preview["estimated_replays"], preview["estimated_invocations"]),
            (12, 12, 24),
        )
        self.assertEqual(preview["scientific_validation"], "unvalidated")
        self.assertTrue(all(item["source"] == "assumed" for item in preview["baseline"]))

        for pair in preview["comparisons"]:
            self.assertTrue(pair["single_variable"], pair)
            self.assertEqual(len(pair["changed_parameters"]), 1, pair["changed_parameters"])
            changed = next(iter(pair["changed_parameters"]))
            self.assertIn(changed, ("mass-kg", "drag-area-m2"))
            self.assertEqual(pair["baseline_candidate_id"], "baseline")

    def test_byte_change_vs_numeric_change(self) -> None:
        baseline_identity = json.loads(self.invoke("validate", PILOT).stdout)["study_identity"]

        reordered = json.loads(self.pilot_bytes.decode("utf-8"))
        reordered_path = self.write_temp(reordered)
        # Key order / float spelling that JSON round-trip may normalize must keep identity.
        reordered["baseline"]["mass-kg"]["value"] = 1600.0
        reordered["baseline"]["wind"]["value"] = -0.0
        reordered_path.write_text(json.dumps(reordered, sort_keys=True), encoding="utf-8")
        byte_only = self.invoke("validate", reordered_path)
        self.assertEqual(byte_only.returncode, 0, byte_only.stderr)
        self.assertEqual(json.loads(byte_only.stdout)["study_identity"], baseline_identity)
        self.assertNotEqual(self.sha256(reordered_path.read_bytes()), EXPECTED_FILE_SHA256)

        drifted = copy.deepcopy(self.raw)
        drifted["baseline"]["mass-kg"]["value"] = 1601
        numeric_path = self.write_temp(drifted)
        numeric = self.invoke("validate", numeric_path)
        self.assertEqual(numeric.returncode, 0, numeric.stderr)
        self.assertNotEqual(json.loads(numeric.stdout)["study_identity"], baseline_identity)

    def test_temp_bad_samples_unit_drift_unknown(self) -> None:
        unit_bad = copy.deepcopy(self.raw)
        unit_bad["baseline"]["mass-kg"]["unit"] = "g"
        unit_result = self.invoke("validate", self.write_temp(unit_bad))
        self.assertEqual(unit_result.returncode, 2, unit_result.stderr)
        unit_error = json.loads(unit_result.stderr)["error"]
        self.assertEqual(unit_error["path"], "$.baseline.mass-kg.unit")
        self.assertIn("SI", unit_error["reason"])

        range_bad = copy.deepcopy(self.raw)
        range_bad["baseline"]["mass-kg"]["value"] = 2500
        range_result = self.invoke("validate", self.write_temp(range_bad))
        self.assertEqual(range_result.returncode, 2, range_result.stderr)
        range_error = json.loads(range_result.stderr)["error"]
        self.assertEqual(range_error["path"], "$.baseline.mass-kg.value")
        self.assertEqual(range_error["code"], "out_of_domain")

        unknown = copy.deepcopy(self.raw)
        unknown["not_a_schema_field"] = True
        unknown_result = self.invoke("validate", self.write_temp(unknown))
        self.assertEqual(unknown_result.returncode, 2, unknown_result.stderr)
        unknown_error = json.loads(unknown_result.stderr)["error"]
        self.assertEqual(unknown_error["path"], "$.not_a_schema_field")
        self.assertEqual(unknown_error["reason"], "unknown field")


if __name__ == "__main__":
    unittest.main()
