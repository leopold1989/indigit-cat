"""Stdlib tests for tools.qa.rd72_interval (RD72-G6). No native/network."""

from __future__ import annotations

import copy
import errno
import json
import math
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from fractions import Fraction
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from tools.qa import rd72_interval as interval


ROOT = Path(__file__).resolve().parents[2]
PILOT_CANDIDATES = [
    Path("/data1/rd72/pilot.json"),
    Path("/data1/rd72/pilot_from_issue.json"),
    Path("/data1/rd72/G5/tools/qa/rd72/pilot.json"),
    ROOT / "tools" / "qa" / "rd72" / "pilot.json",
]
EXPECTED_IDENTITY = interval.EXPECTED_STUDY_IDENTITY
RHO = Fraction("1.225")
SPEED_V60 = Fraction("16.666666666666668")
SPEED_V100 = Fraction("27.77777777777778")


def load_pilot_path() -> Path:
    for path in PILOT_CANDIDATES:
        if path.is_file():
            return path
    raise FileNotFoundError("frozen pilot.json not found for interval tests")


def write_json(document: dict, directory: Path, name: str = "sample.json") -> Path:
    path = directory / name
    path.write_text(json.dumps(document, ensure_ascii=True), encoding="utf-8")
    return path


class Rd72IntervalMathTests(unittest.TestCase):
    def test_critical_60_and_100_match_g4_text(self) -> None:
        expected = {
            SPEED_V60: "0.010409603007483019",
            SPEED_V100: "0.028915563909675052",
        }
        for speed, text in expected.items():
            critical = interval.crr_critical(speed, RHO)
            self.assertEqual(format(float(critical), ".17g"), text)
            self.assertEqual(interval.saving_mass(critical, speed), interval.saving_drag(speed, RHO))
            self.assertEqual(interval.preferred(critical, speed, RHO), "tie")

    def test_true_tie_exact_rational_without_name_breaker(self) -> None:
        speed = Fraction(10)
        critical = interval.crr_critical(speed, RHO)
        self.assertIsInstance(critical, Fraction)
        self.assertEqual(interval.saving_mass(critical, speed), interval.saving_drag(speed, RHO))
        self.assertEqual(interval.preferred(critical, speed, RHO), "tie")
        self.assertEqual(interval.classify_interval(critical, critical, critical), interval.REL_TIE)

    def test_neighbors_endpoints_and_display_equality(self) -> None:
        speed = SPEED_V60
        critical = interval.crr_critical(speed, RHO)
        below = critical - Fraction("1e-12")
        above = critical + Fraction("1e-12")
        self.assertEqual(interval.preferred(below, speed, RHO), "lower_drag")
        self.assertEqual(interval.preferred(above, speed, RHO), "lighter")
        left = float(interval.saving_mass(below, speed))
        right = float(interval.saving_drag(speed, RHO))
        self.assertNotEqual(left, right)
        self.assertEqual(round(left), round(right))
        self.assertEqual(
            interval.classify_interval(critical, critical + Fraction("1e-12"), critical),
            interval.REL_TOUCH,
        )
        self.assertEqual(
            interval.classify_interval(critical - Fraction("1e-12"), critical, critical),
            interval.REL_TOUCH,
        )
        self.assertEqual(interval.classify_interval(below, above, critical), interval.REL_CROSS)

    def test_classify_relations(self) -> None:
        critical = interval.crr_critical(SPEED_V60, RHO)
        self.assertEqual(interval.classify_interval(None, None, critical), interval.REL_UNKNOWN)
        self.assertEqual(interval.classify_interval(Fraction("0.01"), None, critical), interval.REL_ILLEGAL)
        self.assertEqual(
            interval.classify_interval(Fraction("0.012"), Fraction("0.01"), critical),
            interval.REL_ILLEGAL,
        )
        self.assertEqual(
            interval.classify_interval(Fraction("0.01"), Fraction("0.0102"), critical),
            interval.REL_STRICT,
        )
        self.assertEqual(
            interval.classify_interval(Fraction("0.011"), Fraction("0.012"), critical),
            interval.REL_STRICT,
        )
        self.assertEqual(
            interval.classify_interval(Fraction("0.01"), Fraction("0.012"), critical),
            interval.REL_CROSS,
        )
        self.assertEqual(interval.classify_interval(critical, critical, critical), interval.REL_TIE)
        self.assertEqual(
            interval.classify_interval(critical, Fraction("0.012"), critical),
            interval.REL_TOUCH,
        )


class Rd72IntervalCliTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.pilot = load_pilot_path()
        cls.raw = json.loads(cls.pilot.read_text(encoding="utf-8"))

    def test_pilot_interval_60_crosses_100_strict(self) -> None:
        result = interval.analyze(self.pilot, 0.010, 0.012)
        self.assertEqual(result["command_status"], "ok")
        self.assertEqual(result["study_identity"], EXPECTED_IDENTITY)
        self.assertEqual(result["constants"]["g_m_s2"], 9.80665)
        self.assertEqual(result["constants"]["rho_kg_m3"], 1.225)
        by_label = {row["speed_label"]: row for row in result["speeds"]}
        self.assertEqual(set(by_label), {"v60", "v100"})
        self.assertEqual(by_label["v60"]["interval_relation"], interval.REL_CROSS)
        self.assertTrue(by_label["v60"]["remeasure_priority"])
        self.assertEqual(by_label["v100"]["interval_relation"], interval.REL_STRICT)
        self.assertEqual(by_label["v100"]["stable_choice_in_interval"], "lower_drag")
        self.assertTrue(by_label["v100"]["out_of_domain_math"])
        self.assertFalse(by_label["v60"]["out_of_domain_math"])
        self.assertIn("v60", result["remeasure_priority_speeds"])
        ends = by_label["v60"]["endpoint_deltas_W"]
        self.assertEqual(ends["at_crr_min"]["preferred"], "lower_drag")
        self.assertEqual(ends["at_crr_max"]["preferred"], "lighter")
        self.assertGreater(ends["at_crr_min"]["drag_minus_mass_W"], 0.0)
        self.assertLess(ends["at_crr_max"]["drag_minus_mass_W"], 0.0)
        encoded = json.dumps(result, allow_nan=False, sort_keys=True)
        self.assertEqual(encoded, json.dumps(json.loads(encoded), allow_nan=False, sort_keys=True))

    def test_conditional_without_bounds(self) -> None:
        result = interval.analyze(self.pilot, None, None)
        self.assertEqual(result["command_status"], "ok")
        self.assertEqual(result["interval_relation"], interval.REL_UNKNOWN)
        self.assertIsNone(result["crr_interval"])
        for row in result["speeds"]:
            self.assertEqual(row["interval_relation"], interval.REL_UNKNOWN)
            self.assertIn("conditional", row)

    def test_one_bound_nonfinite_reversed_out_of_range_fail(self) -> None:
        one = interval.analyze(self.pilot, 0.01, None)
        self.assertEqual(one["command_status"], "failed")
        self.assertEqual(one["interval_relation"], interval.REL_ILLEGAL)
        self.assertEqual(interval.analyze(self.pilot, 0.012, 0.01)["command_status"], "failed")
        self.assertEqual(interval.analyze(self.pilot, float("nan"), 0.012)["command_status"], "failed")
        self.assertEqual(interval.analyze(self.pilot, 0.0, 0.03)["command_status"], "failed")

    def test_wrong_identity_and_mixed_inputs_fail(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)

        altered = copy.deepcopy(self.raw)
        altered["study_id"] = "not_the_pilot"
        result = interval.analyze(write_json(altered, root, "wrong-id.json"), 0.01, 0.012)
        self.assertEqual(result["command_status"], "failed")
        blob = result.get("error", {}).get("path", "") + " ".join(result.get("diagnostics", []))
        self.assertIn("study_identity", blob)

        graded = copy.deepcopy(self.raw)
        graded["baseline"]["road-grade"]["value"] = 0.01
        self.assertEqual(
            interval.analyze(write_json(graded, root, "grade.json"), 0.01, 0.012)["command_status"],
            "failed",
        )

        windy = copy.deepcopy(self.raw)
        windy["baseline"]["wind"]["value"] = 1.0
        self.assertEqual(
            interval.analyze(write_json(windy, root, "wind.json"), 0.01, 0.012)["command_status"],
            "failed",
        )

        wrong_delta = copy.deepcopy(self.raw)
        wrong_delta["candidates"][1]["overrides"]["mass-kg"]["value"] = 1500
        self.assertEqual(
            interval.analyze(write_json(wrong_delta, root, "delta.json"), 0.01, 0.012)["command_status"],
            "failed",
        )

    def test_cli_exit_codes(self) -> None:
        with patch("sys.stdout"):
            code_ok = interval.main(
                ["--input", str(self.pilot), "--crr-min", "0.010", "--crr-max", "0.012"]
            )
            code_bad = interval.main(
                ["--input", str(self.pilot), "--crr-min", "0.012", "--crr-max", "0.010"]
            )
            code_oor = interval.main(
                ["--input", str(self.pilot), "--crr-min", "0.0", "--crr-max", "0.03"]
            )
        self.assertEqual(code_ok, 0)
        self.assertEqual(code_bad, 2)
        self.assertEqual(code_oor, 2)

    def test_cli_precision_cross_reverse_and_ood_literals(self) -> None:
        """G15: float collapse must not merge distinct literals around critical / OOD."""
        cross_min = "0.0104096030074830191417"
        cross_max = "0.0104096030074830191419"
        from io import StringIO
        from contextlib import redirect_stdout, redirect_stderr

        stdout, stderr = StringIO(), StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = interval.main(
                ["--input", str(self.pilot), "--crr-min", cross_min, "--crr-max", cross_max]
            )
        self.assertEqual(code, 0)
        body = json.loads(stdout.getvalue())
        self.assertEqual(body["interval_relation"], interval.REL_CROSS)
        self.assertEqual(body["crr_interval"]["min_text"], cross_min)
        self.assertEqual(body["crr_interval"]["max_text"], cross_max)
        self.assertNotEqual(body["crr_interval"]["min_text"], body["crr_interval"]["max_text"])
        self.assertNotIn(str(self.pilot.resolve()), stdout.getvalue())
        self.assertEqual(stderr.getvalue(), "")

        with patch("sys.stdout", new=StringIO()) as out, patch("sys.stderr", new=StringIO()):
            code_rev = interval.main(
                ["--input", str(self.pilot), "--crr-min", cross_max, "--crr-max", cross_min]
            )
            rev = json.loads(out.getvalue())
        self.assertEqual(code_rev, 2)
        self.assertEqual(rev["command_status"], "failed")

        with patch("sys.stdout", new=StringIO()) as out, patch("sys.stderr", new=StringIO()):
            code_ood = interval.main(
                ["--input", str(self.pilot), "--crr-min", "0.01", "--crr-max", "0.0200000000000000001"]
            )
            ood = json.loads(out.getvalue())
        self.assertEqual(code_ood, 2)
        self.assertEqual(ood["error"]["code"], "out_of_domain")

        with patch("sys.stdout", new=StringIO()) as out, patch("sys.stderr", new=StringIO()):
            code_bad = interval.main(
                ["--input", str(self.pilot), "--crr-min", "not-a-number", "--crr-max", "0.01"]
            )
            bad = json.loads(out.getvalue())
        self.assertEqual(code_bad, 2)
        self.assertEqual(bad["command_status"], "failed")

    def test_synthetic_definition_with_direct_math(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        synthetic = copy.deepcopy(self.raw)
        synthetic["title"] = "synthetic G6 interval unit fixture"
        path = write_json(synthetic, root, "synthetic.json")
        from tools.design_study.definition import load_definition

        identity = load_definition(path).study_identity
        result = interval.analyze(path, 0.01, 0.012, expected_identity=identity)
        self.assertEqual(result["command_status"], "ok")
        v60 = next(row for row in result["speeds"] if row["speed_label"] == "v60")
        self.assertEqual(v60["interval_relation"], interval.REL_CROSS)
        expected_delta = float(
            interval.saving_drag(SPEED_V60, RHO) - interval.saving_mass(Fraction("0.01"), SPEED_V60)
        )
        self.assertEqual(v60["endpoint_deltas_W"]["at_crr_min"]["drag_minus_mass_W"], expected_delta)



    def test_missing_input_hides_host_paths_and_remeasure_note(self) -> None:
        missing = Path(self.pilot).resolve().parent / "PRIVATE_MARKER_DIR" / "missing-definition.json"
        result = interval.analyze(missing, None, None)
        blob = json.dumps(result)
        self.assertEqual(result["command_status"], "failed")
        self.assertNotIn("PRIVATE_MARKER_DIR", blob)
        self.assertNotIn(str(missing), blob)
        self.assertNotIn(str(missing.resolve()), blob)
        ok = interval.analyze(self.pilot, "0.01", "0.012")
        notes = [row.get("remeasure_note", "") for row in ok["speeds"] if row.get("remeasure_note")]
        self.assertTrue(notes)
        self.assertTrue(all("most likely" not in note.lower() for note in notes))

    def test_definition_io_diagnostics_distinguish_missing_permission_and_other_errors(self) -> None:
        with tempfile.TemporaryDirectory(prefix="PRIVATE_IO_MARKER_") as temporary:
            filename = Path(temporary).resolve() / "missing-definition.json"
            missing = interval.analyze(filename, None, None)
            self.assertEqual(missing["error"], {
                "code": "io", "path": "$input", "reason": "definition file not found",
            })
            self.assertNotIn("PRIVATE_IO_MARKER_", json.dumps(missing))

            for failure, reason in (
                (PermissionError(errno.EACCES, "private system error text", filename),
                 "permission denied reading definition file"),
                (OSError(errno.EIO, "private system error text", filename), "could not read definition file"),
            ):
                with self.subTest(error=type(failure).__name__), patch.object(Path, "open", side_effect=failure):
                    result = interval.analyze(filename, None, None)
                    self.assertEqual(result["error"], {"code": "io", "path": "$input", "reason": reason})
                    payload = json.dumps(result)
                    self.assertNotIn("PRIVATE_IO_MARKER_", payload)
                    self.assertNotIn("private system error text", payload)

    def test_wrong_definition_unit_preserves_field_and_expected_si_unit(self) -> None:
        data = copy.deepcopy(self.raw)
        data["baseline"]["air-density-kg-m3"]["unit"] = "g/cm^3"
        with tempfile.TemporaryDirectory(prefix="PRIVATE_UNIT_MARKER_") as temporary:
            filename = write_json(data, Path(temporary))
            result = interval.analyze(filename, None, None)
        self.assertEqual(result["error"], {
            "code": "invalid_input", "path": "$.baseline.air-density-kg-m3.unit",
            "reason": "exact SI unit required: kg/m^3",
        })
        self.assertEqual(result["diagnostics"], [result["error"]["reason"]])
        self.assertNotIn("PRIVATE_UNIT_MARKER_", json.dumps(result))

    def test_definition_content_cannot_echo_paths_in_unknown_fields_or_enum_values(self) -> None:
        with tempfile.TemporaryDirectory(prefix="PRIVATE_VALUE_MARKER_") as temporary:
            folder = Path(temporary).resolve()
            unrelated_path = str(folder / "private-other-file.txt")
            for data, field, reason in (
                (self.raw | {unrelated_path: True}, "$input", "unknown field"),
                (self.raw | {"model": unrelated_path}, "$.model", "unsupported value"),
            ):
                with self.subTest(field=field):
                    filename = write_json(data, folder)
                    result = interval.analyze(filename, None, None)
                    self.assertEqual(result["error"], {"code": "invalid_input", "path": field, "reason": reason})
                    self.assertNotIn("PRIVATE_VALUE_MARKER_", json.dumps(result))

    def test_malformed_cli_arguments_report_structured_json_without_echoing_paths(self) -> None:
        unexpected = self.pilot.resolve().parent / "PRIVATE_CLI_MARKER" / "unexpected.json"
        for args in ([], ["--input"], ["--input", str(self.pilot), str(unexpected)]):
            with self.subTest(args=args), redirect_stdout(StringIO()) as stdout, redirect_stderr(StringIO()) as stderr:
                self.assertEqual(interval.main(args), 2)
                result = json.loads(stdout.getvalue())
                self.assertEqual(result["command_status"], "failed")
                self.assertEqual(result["error"]["code"], "invalid_input")
                self.assertEqual(result["error"]["path"], "$arguments")
                self.assertIn("--input", result["error"]["reason"])
                self.assertNotIn("PRIVATE_CLI_MARKER", stdout.getvalue())
                self.assertEqual(stderr.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
