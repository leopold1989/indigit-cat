"""Offline tests for the RD72-G18 measurement intake precheck."""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from tools.qa import rd72_measurement_check as checker
from tools.qa.rd72_measurement_fields import MAX_BYTES, SCHEMA_ID

ROOT = Path(__file__).resolve().parents[2]
BLANK = ROOT / "tools" / "qa" / "rd72" / "measurement.blank.json"


def _reviewable() -> dict:
    return {
        "schema": SCHEMA_ID,
        "record": {"id": "SYN-ROAD-01", "locator": "synthetic lab sheet SYN-ROAD-01"},
        "source_class": "tire_road",
        "test_type": "road_measurement",
        "tire": {
            "brand": "SYNTH",
            "model": "ROAD-LAB",
            "size_marking": "225/45R17",
            "dot_code": "SYNTHDOT1",
        },
        "vertical_force": {"per_tire_value": 4000, "unit": "N"},
        "inflation": {"value": 250, "unit": "kPa", "control": "capped"},
        "temperature": {
            "ambient_value": 25,
            "tire_value": 30,
            "unit": "C",
            "thermal_state": "steady",
        },
        "speed": {"value": 60, "unit": "km/h"},
        "surface": {
            "kind": "flat_road",
            "drum_diameter_m": None,
            "grade": "level",
            "wind": "calm",
        },
        "quantity": {
            "family": "crr_dimensionless",
            "value": 0.011,
            "unit": "1",
            "vehicle_abc": {
                "a": None, "a_unit": None, "b": None, "b_unit": None, "c": None, "c_unit": None,
            },
        },
        "correction": {"applied": False, "method": None},
        "uncertainty": {"value": 0.0004, "unit": "1", "note": "synthetic coverage statement"},
        "purpose": {"calibration": False, "holdout": True},
    }


def _invoke(text: str, name: str = "rec.json"):
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / name
        path.write_text(text, encoding="utf-8")
        marker = Path(tmp) / "pilot.json"
        marker.write_text('{"rolling-coefficient":"do-not-touch"}\n', encoding="utf-8")
        before = path.read_bytes(), marker.read_bytes()
        stdout, stderr = StringIO(), StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = checker.main(["--input", str(path)])
        self_out, self_err = stdout.getvalue(), stderr.getvalue()
        joined = self_out + self_err
        if str(path) in joined or path.as_posix() in joined or str(marker) in joined:
            raise AssertionError("absolute path leaked into CLI output")
        if path.read_bytes() != before[0] or marker.read_bytes() != before[1]:
            raise AssertionError("checker wrote an input or pilot file")
        return code, self_out, self_err


def _run(record: dict, name: str = "rec.json"):
    return _invoke(json.dumps(record), name)


def _codes(payload: dict, key: str) -> set[str]:
    return {item["code"] for item in payload[key]}


class MeasurementCheckTests(unittest.TestCase):
    def test_blank_form_lists_missing_and_does_not_approve(self):
        code, out, err = _invoke(BLANK.read_text(encoding="utf-8"), BLANK.name)
        self.assertEqual((code, err), (1, ""))
        payload = json.loads(out)
        self.assertEqual(payload["schema"], "rd72-measurement-check-1")
        self.assertEqual(payload["input_name"], "measurement.blank.json")
        self.assertFalse(payload["pilot_write_allowed"])
        self.assertIsNone(payload["derived_crr"])
        self.assertIsNone(payload["regulatory_compliance"])
        self.assertEqual(payload["approval"], "not_approved")
        self.assertEqual(payload["scientific_validation"], "unvalidated")
        self.assertEqual(payload["record_status"], "incomplete")
        self.assertEqual(payload["question_fit"], "not_assessed")
        self.assertEqual(payload["contradictions"], [])
        self.assertEqual(payload["condition_differences"], [])
        for path in ("$.record.id", "$.tire.brand", "$.speed.value", "$.quantity.family", "$.uncertainty", "$.purpose.holdout"):
            self.assertIn(path, payload["missing"])
        self.assertNotIn("$.quantity.vehicle_abc.a", payload["missing"])
        self.assertNotIn("$.quantity.value", payload["missing"])
        blank = json.loads(BLANK.read_text(encoding="utf-8"))

        def leaves(obj, path="$"):
            if isinstance(obj, dict):
                for key, value in obj.items():
                    yield from leaves(value, f"{path}.{key}")
            else:
                yield path, obj

        for path, value in leaves(blank):
            if path != "$.schema":
                self.assertIsNone(value, path)
        self.assertNotIn("0.01", BLANK.read_text(encoding="utf-8"))

    def test_module_cli_on_blank_form(self):
        proc = subprocess.run(
            [sys.executable, "-B", "-m", "tools.qa.rd72_measurement_check", "--input", str(BLANK)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(proc.stderr, "")
        payload = json.loads(proc.stdout)
        self.assertGreaterEqual(len(payload["missing"]), 10)
        self.assertFalse(payload["pilot_write_allowed"])
        self.assertEqual(payload["approval"], "not_approved")
        self.assertNotIn(str(BLANK.parent), proc.stdout)

    def test_reviewable_record_stays_unapproved(self):
        code, out, err = _run(_reviewable())
        self.assertEqual((code, err), (0, ""))
        payload = json.loads(out)
        self.assertEqual(payload["record_status"], "pending_engineer_review")
        self.assertEqual(payload["question_fit"], "pending_review")
        self.assertEqual(payload["approval"], "not_approved")
        self.assertFalse(payload["pilot_write_allowed"])
        self.assertIsNone(payload["derived_crr"])
        self.assertEqual(payload["missing"], [])
        self.assertEqual(payload["contradictions"], [])
        self.assertEqual(payload["condition_differences"], [])
        self.assertNotIn("0.011", out)
        self.assertNotIn("0.0004", out)
        self.assertNotIn("rolling-coefficient", out)

    def test_nkN_is_not_dimensionless_and_not_rescaled(self):
        record = _reviewable()
        record["quantity"]["family"] = "rrc_n_per_kn"
        record["quantity"]["unit"] = "N/kN"
        record["quantity"]["value"] = 8.5
        record["uncertainty"] = {"value": 0.2, "unit": "N/kN", "note": "synthetic coverage statement"}
        code, out, err = _run(record)
        self.assertEqual((code, err), (1, ""))
        payload = json.loads(out)
        self.assertIn("unit_not_dimensionless", _codes(payload, "condition_differences"))
        self.assertNotIn("outside_declared_range", _codes(payload, "condition_differences"))
        self.assertIsNone(payload["derived_crr"])
        self.assertFalse(payload["pilot_write_allowed"])
        for token in ("8.5", "0.0085", "1000", "/1000"):
            self.assertNotIn(token, out)

        mismatched = _reviewable()
        mismatched["quantity"]["unit"] = "N/kN"
        mismatched["quantity"]["value"] = 8.5
        mismatched["uncertainty"] = {"value": None, "unit": None, "note": "synthetic coverage statement"}
        code, out, err = _run(mismatched)
        self.assertEqual(code, 1)
        payload = json.loads(out)
        self.assertIn("family_unit", _codes(payload, "contradictions"))
        self.assertNotIn("outside_declared_range", _codes(payload, "condition_differences"))
        self.assertNotIn("0.0085", out)

    def test_dimensionless_outside_declared_range(self):
        record = _reviewable()
        record["quantity"]["value"] = 0.03
        record["uncertainty"] = {"value": None, "unit": None, "note": "synthetic coverage statement"}
        code, out, err = _run(record)
        self.assertEqual(code, 1)
        self.assertIn("outside_declared_range", _codes(json.loads(out), "condition_differences"))
        self.assertNotIn("0.03", out)

    def test_vertical_force_units(self):
        for unit in ("kg", "kgf", "lbf", "Pa"):
            record = _reviewable()
            record["vertical_force"]["unit"] = unit
            code, out, err = _run(record)
            self.assertEqual(code, 2, unit)
            self.assertEqual(out, "")
            self.assertEqual(json.loads(err)["error"]["code"], "bad_unit")
            self.assertNotIn(unit, err)
        record = _reviewable()
        record["vertical_force"] = {"per_tire_value": 4, "unit": "kN"}
        code, out, err = _run(record)
        self.assertEqual((code, err), (0, ""))
        self.assertNotIn("4000", out)
        record["vertical_force"]["per_tire_value"] = True
        code, out, err = _run(record)
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(err)["error"]["code"], "bad_type")
        self.assertIn("bool", err)

    def test_speed_mismatch_does_not_convert(self):
        record = _reviewable()
        record["speed"] = {"value": 80, "unit": "km/h"}
        code, out, err = _run(record)
        self.assertEqual(code, 1)
        payload = json.loads(out)
        self.assertIn("speed_mismatch", _codes(payload, "condition_differences"))
        self.assertEqual(payload["question_fit"], "differs")
        self.assertEqual(payload["record_status"], "pending_engineer_review")
        self.assertFalse(payload["pilot_write_allowed"])
        self.assertNotIn("80", out)
        self.assertNotIn("3.6", out)

        record["speed"] = {"value": 16.666666666666668, "unit": "m/s"}
        code, out, err = _run(record)
        self.assertEqual(code, 1)
        self.assertIn("speed_mismatch", _codes(json.loads(out), "condition_differences"))
        self.assertNotIn("16.666", out)
        self.assertNotIn("60.0", out)

        record["speed"] = {"value": 60, "unit": "mph"}
        code, out, err = _run(record)
        self.assertEqual(code, 1)
        self.assertNotIn("96.56", out)
        self.assertNotIn("1.609", out)

    def test_pressure_unit_is_retained(self):
        record = _reviewable()
        record["inflation"] = {"value": 36, "unit": "psi", "control": "regulated"}
        code, out, err = _run(record)
        self.assertEqual((code, err), (0, ""))
        self.assertNotIn("248", out)

    def test_drum_is_not_a_road_target(self):
        record = _reviewable()
        record["source_class"] = "tire_bench"
        record["test_type"] = "steady"
        record["surface"] = {"kind": "tire_drum", "drum_diameter_m": 1.7, "grade": "level", "wind": "calm"}
        code, out, err = _run(record)
        self.assertEqual(code, 1)
        payload = json.loads(out)
        codes = _codes(payload, "condition_differences")
        self.assertIn("drum_not_road_target", codes)
        self.assertIn("bench_not_road_question", codes)
        self.assertFalse(payload["pilot_write_allowed"])
        self.assertNotIn("accepted as", out.lower())

        conflict = _reviewable()
        conflict["surface"] = {"kind": "tire_drum", "drum_diameter_m": 1.7, "grade": "level", "wind": "calm"}
        code, out, err = _run(conflict)
        self.assertEqual(code, 1)
        payload = json.loads(out)
        self.assertIn("source_surface", _codes(payload, "contradictions"))
        self.assertEqual(payload["record_status"], "conflict")

    def test_vehicle_polynomial_is_not_tire_crr(self):
        record = _reviewable()
        record["source_class"] = "vehicle_coastdown"
        record["test_type"] = "vehicle_coastdown"
        record["quantity"] = {
            "family": "vehicle_abc",
            "value": None,
            "unit": None,
            "vehicle_abc": {
                "a": 12.25, "a_unit": "lbf",
                "b": 0.33, "b_unit": "lbf/mph",
                "c": 0.0077, "c_unit": "lbf/mph^2",
            },
        }
        record["uncertainty"] = {"value": None, "unit": None, "note": "synthetic polynomial statement"}
        code, out, err = _run(record)
        self.assertEqual(code, 1)
        payload = json.loads(out)
        self.assertIn("abc_not_crr", _codes(payload, "condition_differences"))
        self.assertIsNone(payload["derived_crr"])
        self.assertFalse(payload["pilot_write_allowed"])
        self.assertEqual(payload["question_fit"], "differs")
        for token in ("12.25", "0.33", "0.0077", "rolling-coefficient"):
            self.assertNotIn(token, out)

        mixed = deepcopy(record)
        mixed["quantity"]["family"] = "crr_dimensionless"
        mixed["quantity"]["value"] = 0.011
        mixed["quantity"]["unit"] = "1"
        code, out, err = _run(mixed)
        self.assertEqual(code, 1)
        payload = json.loads(out)
        self.assertIn("source_family", _codes(payload, "contradictions"))
        self.assertIn("scalar_with_polynomial", _codes(payload, "contradictions"))

    def test_calibration_and_holdout_conflict(self):
        record = _reviewable()
        record["purpose"] = {"calibration": True, "holdout": True}
        code, out, err = _run(record)
        self.assertEqual(code, 1)
        payload = json.loads(out)
        self.assertIn("dual_purpose", _codes(payload, "contradictions"))
        self.assertEqual(payload["record_status"], "conflict")
        self.assertFalse(payload["pilot_write_allowed"])
        record["purpose"] = {"calibration": False, "holdout": False}
        code, out, err = _run(record)
        self.assertIn("purpose_unset", _codes(json.loads(out), "contradictions"))

    def test_unknown_uncertainty(self):
        record = _reviewable()
        record["uncertainty"] = {"value": None, "unit": None, "note": None}
        code, out, err = _run(record)
        self.assertEqual(code, 1)
        payload = json.loads(out)
        self.assertIn("$.uncertainty", payload["missing"])
        self.assertEqual(payload["record_status"], "incomplete")
        self.assertFalse(payload["pilot_write_allowed"])
        record["uncertainty"] = {"value": 0, "unit": "1", "note": "synthetic coverage statement"}
        code, out, err = _run(record)
        self.assertIn("uncertainty_zero", _codes(json.loads(out), "contradictions"))

    def test_correction_label_is_not_applied(self):
        record = _reviewable()
        record["correction"] = {"applied": True, "method": "label-only"}
        code, out, err = _run(record)
        self.assertEqual(code, 1)
        payload = json.loads(out)
        self.assertIn("correction_not_raw", _codes(payload, "condition_differences"))
        self.assertIsNone(payload["derived_crr"])
        self.assertNotIn("0.011", out)

    def test_oversize_duplicate_nan_unknown_and_privacy(self):
        huge = "{" + (" " * (MAX_BYTES + 8))
        code, out, err = _invoke(huge, "huge.json")
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertEqual(json.loads(err)["error"]["code"], "oversize")
        self.assertFalse(json.loads(err)["pilot_write_allowed"])

        code, out, err = _invoke(
            '{"schema":"rd72-measurement-record-1","schema":"x"}',
            "dup.json",
        )
        self.assertEqual(json.loads(err)["error"]["code"], "duplicate_key")
        self.assertEqual(out, "")

        record = _reviewable()
        record["speed"]["value"] = "NaN-placeholder"
        raw = json.dumps(record).replace('"NaN-placeholder"', "NaN")
        code, out, err = _invoke(raw, "nan.json")
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(err)["error"]["code"], "non_finite")
        self.assertNotIn("NaN", err)

        raw = json.dumps(record).replace('"NaN-placeholder"', "1e999")
        code, out, err = _invoke(raw, "inf.json")
        self.assertEqual(json.loads(err)["error"]["code"], "non_finite")

        record = _reviewable()
        record["pilot_patch"] = 0.011
        code, out, err = _run(record)
        self.assertEqual(json.loads(err)["error"]["code"], "unknown_structure")
        self.assertNotIn("0.011", err)

        record = _reviewable()
        record["record"]["locator"] = "owner synth@example.com"
        code, out, err = _run(record)
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        body = json.loads(err)
        self.assertEqual(body["error"]["code"], "privacy")
        self.assertNotIn("example.com", err)
        self.assertNotIn("synth@", err)

        record["record"]["locator"] = "/home/pilot/sheet"
        code, out, err = _run(record)
        self.assertEqual(json.loads(err)["error"]["code"], "privacy")
        self.assertNotIn("/home/pilot", err)

        record["record"]["locator"] = "run $(rm -rf /)"
        code, out, err = _run(record)
        self.assertEqual(json.loads(err)["error"]["code"], "locator_refused")
        self.assertNotIn("rm -rf", err)

    def test_missing_file_and_line_budget(self):
        stdout, stderr = StringIO(), StringIO()
        with TemporaryDirectory() as tmp:
            missing = Path(tmp) / "absent.json"
            with redirect_stdout(stdout), redirect_stderr(stderr):
                code = checker.main(["--input", str(missing)])
            self.assertNotIn(str(missing), stdout.getvalue() + stderr.getvalue())
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(stderr.getvalue())["error"]["code"], "io")
        root = ROOT / "tools" / "qa"
        for name in ("rd72_measurement_check.py", "rd72_measurement_fields.py"):
            text = (root / name).read_text(encoding="utf-8")
            count = sum(1 for line in text.splitlines() if line.strip() and not line.strip().startswith("#"))
            self.assertLessEqual(count, 250, name)
            for token in ("3.6", "1.609", "* 1000", "/ 1000", "9.80665", "rolling-coefficient"):
                self.assertNotIn(token, text, name)


if __name__ == "__main__":
    unittest.main()
