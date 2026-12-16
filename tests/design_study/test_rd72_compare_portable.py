"""CLI coverage for tools.qa.rd72_compare --portable (stdlib only; no native/network)."""

from __future__ import annotations

import io
import json
import subprocess
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tools.design_study.road_load import road_load_summary
from tools.qa import rd72_compare

from tests.design_study.test_rd72_compare import create_study, write_reference_from_summary


REPO = Path(__file__).resolve().parents[2]
MARKER = "HOSTMARK_G31_PORTABLE_7f3a9c"


def _cli(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-B", "-m", "tools.qa.rd72_compare", *args],
        cwd=REPO,
        capture_output=True,
        text=True,
        check=False,
    )


def _strip_path_fields(payload: dict) -> dict:
    clone = json.loads(json.dumps(payload, allow_nan=False, sort_keys=True))
    if "study" in clone and isinstance(clone["study"], dict):
        clone["study"].pop("path", None)
    if "reference" in clone and isinstance(clone["reference"], dict):
        clone["reference"].pop("directory", None)
    if "error" in clone and isinstance(clone["error"], dict):
        clone["error"].pop("path", None)
        reason = clone["error"].get("reason")
        if isinstance(reason, str) and reason.startswith("not a readable directory: "):
            clone["error"]["reason"] = "not a readable directory: <redacted>"
    note = clone.get("note")
    if isinstance(note, str) and "--portable" in note:
        clone["note"] = note.split(" --portable", 1)[0]
    diagnostics = []
    for item in clone.get("diagnostics", []):
        if not isinstance(item, str):
            diagnostics.append(item)
            continue
        if item.startswith("input_io:"):
            diagnostics.append("input_io:<redacted>")
        else:
            diagnostics.append(item)
    clone["diagnostics"] = diagnostics
    return clone


class Rd72ComparePortableTests(unittest.TestCase):
    def workspace(self, *, suffix: str = ""):
        temporary = TemporaryDirectory(prefix=f"{MARKER}_{suffix}")
        self.addCleanup(temporary.cleanup)
        return Path(temporary.name)

    def test_default_still_keeps_host_paths(self):
        root = self.workspace(suffix="default")
        private = root / "private root 空格"
        private.mkdir()
        study = create_study(private)
        summary = road_load_summary(study)
        reference = write_reference_from_summary(summary, private / "参考目录")
        proc = _cli(["--study", str(study), "--reference-dir", str(reference)])
        self.assertEqual(proc.returncode, 0)
        self.assertIn(MARKER, proc.stdout)
        self.assertNotIn(MARKER, proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["counts"]["matched_cases"], 12)
        self.assertEqual(payload["counts"]["matched_savings"], 8)
        self.assertEqual(len(payload["rankings"]), 4)
        self.assertIn(str(study.resolve()), payload["study"]["path"])

    def test_portable_success_hides_host_marker(self):
        root = self.workspace(suffix="ok")
        private = root / "private root 空格"
        private.mkdir()
        study = create_study(private)
        summary = road_load_summary(study)
        reference = write_reference_from_summary(summary, private / "参考目录")
        default = _cli(["--study", str(study), "--reference-dir", str(reference)])
        portable = _cli(["--study", str(study), "--reference-dir", str(reference), "--portable"])
        self.assertEqual(default.returncode, 0)
        self.assertEqual(portable.returncode, 0)
        self.assertNotIn(MARKER, portable.stdout)
        self.assertNotIn(MARKER, portable.stderr)
        left = json.loads(default.stdout)
        right = json.loads(portable.stdout)
        self.assertEqual(right["study"]["path"], rd72_compare.STUDY_REF)
        self.assertEqual(right["reference"]["directory"], rd72_compare.REFERENCE_REF)
        self.assertEqual(left["counts"], right["counts"])
        self.assertEqual(left["qualification"], right["qualification"])
        self.assertEqual(left["value_status"], right["value_status"])
        self.assertEqual(
            [(row["match"], row["delta"], row["units"], row["analytical_line"]) for row in left["cases"]],
            [(row["match"], row["delta"], row["units"], row["analytical_line"]) for row in right["cases"]],
        )
        self.assertEqual(
            [(row["match"], row["delta"], row["analytical_line"]) for row in left["savings"]],
            [(row["match"], row["delta"], row["analytical_line"]) for row in right["savings"]],
        )
        self.assertEqual(
            [(row["agreement"], row.get("diagnostic_agreement"), row["analytical_preferred"],
              row["native_preferred"], row["display_rounding_tie_1W"]) for row in left["rankings"]],
            [(row["agreement"], row.get("diagnostic_agreement"), row["analytical_preferred"],
              row["native_preferred"], row["display_rounding_tie_1W"]) for row in right["rankings"]],
        )
        self.assertEqual(_strip_path_fields(left), _strip_path_fields(right))

    def test_portable_missing_dirs_and_empty_study(self):
        root = self.workspace(suffix="miss")
        missing_study = root / "no-study"
        missing_ref = root / "no-ref"
        proc = _cli(["--study", str(missing_study), "--reference-dir", str(missing_ref), "--portable"])
        self.assertEqual(proc.returncode, 2)
        self.assertNotIn(MARKER, proc.stdout + proc.stderr)
        failed = json.loads(proc.stdout)
        self.assertEqual(failed["command_status"], "failed")
        self.assertEqual(failed["error"]["path"], rd72_compare.STUDY_REF)
        self.assertIn(rd72_compare.STUDY_REF, failed["error"]["reason"])
        self.assertIn(rd72_compare.STUDY_REF, failed["diagnostics"][0])

        empty = root / "empty-study"
        empty.mkdir()
        ref = root / "empty-ref"
        ref.mkdir()
        proc = _cli(["--study", str(empty), "--reference-dir", str(ref), "--portable"])
        self.assertEqual(proc.returncode, 2)
        self.assertNotIn(MARKER, proc.stdout + proc.stderr)
        failed = json.loads(proc.stdout)
        self.assertEqual(failed["error"]["path"], rd72_compare.STUDY_REF)
        self.assertEqual(failed["error"]["reason"], "unable to read study records")
        self.assertEqual(failed["reference"]["directory"], rd72_compare.REFERENCE_REF)
        self.assertTrue(any(rd72_compare.STUDY_REF in item for item in failed["diagnostics"]))

    def test_portable_partial_csv_and_invalid_reference(self):
        root = self.workspace(suffix="partial")
        private = root / "private root 空格"
        private.mkdir()
        study = create_study(private)
        summary = road_load_summary(study)
        reference = write_reference_from_summary(summary, private / "参考目录")
        lines = (reference / "reference.csv").read_text(encoding="utf-8").splitlines()
        (reference / "reference.csv").write_text("\n".join(lines[:-1]) + "\n", encoding="utf-8")
        default = _cli(["--study", str(study), "--reference-dir", str(reference)])
        portable = _cli(["--study", str(study), "--reference-dir", str(reference), "--portable"])
        self.assertEqual(default.returncode, 0)
        self.assertEqual(portable.returncode, 0)
        self.assertNotIn(MARKER, portable.stdout + portable.stderr)
        left = json.loads(default.stdout)
        right = json.loads(portable.stdout)
        self.assertEqual(left["counts"]["matched_cases"], right["counts"]["matched_cases"])
        self.assertLess(right["counts"]["matched_cases"], 12)
        self.assertEqual(left["qualification"]["status"], "diagnostic_only")
        self.assertEqual(right["qualification"]["status"], "diagnostic_only")
        self.assertTrue(any("missing_analytical" in item for item in right["diagnostics"]))
        self.assertEqual(_strip_path_fields(left), _strip_path_fields(right))

        bogus = root / "not-a-ref-file"
        bogus.write_text("x", encoding="utf-8")
        proc = _cli(["--study", str(study), "--reference-dir", str(bogus), "--portable"])
        self.assertEqual(proc.returncode, 2)
        self.assertNotIn(MARKER, proc.stdout + proc.stderr)
        failed = json.loads(proc.stdout)
        self.assertEqual(failed["error"]["path"], rd72_compare.REFERENCE_REF)
        self.assertIn("not a readable directory", failed["error"]["reason"])

    def test_portable_usage_error_fixed_channel(self):
        root = self.workspace(suffix="usage")
        study = root / "study"
        reference = root / "ref"
        study.mkdir()
        reference.mkdir()
        marked = f"--extra-{MARKER}"
        with (
            redirect_stdout(io.StringIO()) as out,
            redirect_stderr(io.StringIO()) as err,
        ):
            code = rd72_compare.main([
                "--study", str(study), "--reference-dir", str(reference), "--portable", marked,
            ])
        self.assertEqual(code, 2)
        self.assertEqual(out.getvalue(), "")
        self.assertEqual(err.getvalue().strip(), rd72_compare.PORTABLE_USAGE)
        self.assertNotIn(MARKER, err.getvalue())

        help_proc = _cli(["--help"])
        self.assertEqual(help_proc.returncode, 0)
        self.assertIn("--portable", help_proc.stdout)

    def test_api_portable_flag_matches_cli(self):
        root = self.workspace(suffix="api")
        private = root / "private root 空格"
        private.mkdir()
        study = create_study(private)
        summary = road_load_summary(study)
        reference = write_reference_from_summary(summary, private / "参考目录")
        api = rd72_compare.compare(study, reference, portable=True)
        with (
            redirect_stdout(io.StringIO()) as out,
            patch("subprocess.Popen", side_effect=AssertionError("unexpected child process")),
        ):
            code = rd72_compare.main([
                "--study", str(study), "--reference-dir", str(reference), "--portable",
            ])
        self.assertEqual(code, 0)
        self.assertEqual(api, json.loads(out.getvalue()))
        self.assertNotIn(MARKER, json.dumps(api, ensure_ascii=False))


if __name__ == "__main__":
    unittest.main()
