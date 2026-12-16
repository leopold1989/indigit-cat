"""Synthetic CLI checks for flat-belt contact and pound-force intake (RD72-G60).

No published table values. Stdlib only. Does not write the pilot.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.design_study.test_rd72_measurement_check import ABC_DETAIL, _base, _control

ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "tools" / "qa" / "rd72" / "pilot.json"
CLI = [sys.executable, "-B", "-m", "tools.qa.rd72_measurement_check"]


def _run(path: Path) -> tuple[int, bytes, bytes]:
    env = os.environ.copy()
    env.pop("PYTHONUTF8", None)
    env["PYTHONIOENCODING"] = "ascii"
    proc = subprocess.run(
        CLI + ["--input", str(path)],
        cwd=ROOT,
        capture_output=True,
        env=env,
        check=False,
    )
    return proc.returncode, proc.stdout, proc.stderr


def _write(directory: Path, name: str, payload) -> Path:
    path = directory / name
    if isinstance(payload, str):
        path.write_text(payload, encoding="utf-8")
    else:
        path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _road(**overrides):
    """Complete road-coefficient control, then apply one counterexample override."""
    record = _control()
    record.update(overrides)
    return record


def _joined(payload: dict) -> str:
    report = payload["report"]
    return "\n".join(
        report["contradictions"] + report["condition_gaps"] + report["uncertainties"]
    )


class BenchForceMethodTests(unittest.TestCase):
    def test_cli_shows_50mph_belt_lbf_unknown_load_and_temperature(self):
        """50 mph, regulated, flat belt, original lbf, unknown load and temperature."""
        pilot_hash = hashlib.sha256(PILOT.read_bytes()).hexdigest()
        record = _base(
            record_id="/home/secret/合成平带",
            inflation_control="regulated",
            ambient_temperature_C=None,
            thermal_steady_state="unknown",
            test_speed=50,
            test_speed_unit="mph",
            surface_or_drum="flat_belt",
            surface_description="synthetic flat belt; not a drum and not a road",
            vertical_force_per_tire=None,
            vertical_force_unit=None,
            observed_quantity=12.5,
            observed_unit="lbf",
            notes="synthetic; nominal load not entered; measured load unknown",
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = _write(Path(tmp), "belt.json", record)
            original = path.read_bytes()
            digest = hashlib.sha256(original).hexdigest()
            code, out, err = _run(path)
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest)
            self.assertEqual(err, b"")
            self.assertTrue(out.isascii())
            self.assertNotIn(b"/home/secret", out + err)
            self.assertNotIn("合成".encode(), out + err)
            self.assertNotIn(str(path).encode(), out + err)
            self.assertNotIn(b"/data1/", out + err)
            body = json.loads(out.decode("ascii"))
            self.assertTrue(body["ok"])
            self.assertEqual(body["bytes_read"], len(original))
            self.assertEqual(code, 3, out)
            report = body["report"]
            self.assertFalse(report["pilot_write_approved"])
            self.assertIsNone(report["record_id"])
            self.assertEqual(report["observed_unit"], "lbf")
            self.assertIn("vertical_force_per_tire", report["missing_fields"])
            self.assertIn("vertical_force_unit", report["missing_fields"])
            self.assertIn("ambient_temperature_C", report["missing_fields"])
            text = _joined(body)
            self.assertIn("flat_belt", text)
            self.assertIn("not flat_road", text)
            self.assertIn("no Crr conversion", text)
            self.assertTrue(any("50" in gap and "mph" in gap and "60 km/h" in gap for gap in report["condition_gaps"]))
            self.assertTrue(any("thermal_steady_state is unknown" in item for item in report["uncertainties"]))
            self.assertNotIn("4.448", out.decode("ascii"))
            stored = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(stored["test_speed"], 50)
            self.assertEqual(stored["test_speed_unit"], "mph")
            self.assertEqual(stored["inflation_control"], "regulated")
            self.assertEqual(stored["surface_or_drum"], "flat_belt")
            self.assertEqual(stored["observed_unit"], "lbf")
            self.assertEqual(stored["observed_quantity"], 12.5)
            self.assertIsNone(stored["vertical_force_per_tire"])
            self.assertIsNone(stored["ambient_temperature_C"])
        self.assertEqual(hashlib.sha256(PILOT.read_bytes()).hexdigest(), pilot_hash)

    def test_flat_belt_and_lbf_are_legal_mass_units_are_not_mapped(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            belt = _write(tmp_path, "force.json", _base(
                surface_or_drum="flat_belt",
                surface_description="synthetic steel belt",
                vertical_force_unit="lbf",
                vertical_force_per_tire=1000,
                observed_unit="lbf",
                observed_quantity=12.5,
                test_speed=60,
                test_speed_unit="km/h",
            ))
            code, out, err = _run(belt)
            self.assertEqual(err, b"")
            self.assertEqual(code, 3, out)
            body = json.loads(out.decode("ascii"))
            self.assertNotEqual(body["report"]["verdict"], "reject_structure")
            self.assertFalse(body["report"]["pilot_write_approved"])
            self.assertEqual(body["report"]["contradictions"], [])
            text = _joined(body)
            self.assertIn("flat_belt", text)
            self.assertIn("not flat_road", text)
            self.assertNotIn("4.448", out.decode("ascii"))
            for name, payload, label in (
                ("obs_lb.json", _base(observed_unit="lb", observed_quantity=12.5), "observed_unit"),
                ("vf_lbm.json", _base(vertical_force_unit="lbm"), "vertical_force_unit"),
            ):
                path = _write(tmp_path, name, payload)
                code, out, err = _run(path)
                self.assertEqual(code, 1, out)
                self.assertEqual(err, b"")
                self.assertIn(f"{label}: value not in allowed set", out.decode("ascii"))
                self.assertNotIn(b"mapped", out.lower())
                self.assertNotIn(b"lbf", out)

    def test_unknown_and_other_contact_do_not_exit_0(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            unknown = _write(tmp_path, "unknown.json", _road(surface_or_drum="unknown"))
            code, out, err = _run(unknown)
            self.assertEqual(code, 3, out)
            self.assertEqual(err, b"")
            body = json.loads(out.decode("ascii"))
            self.assertNotEqual(body["report"]["verdict"], "pending_engineer_review")
            self.assertTrue(any("surface_or_drum is unknown" in item for item in body["report"]["uncertainties"]))
            other = _write(tmp_path, "other.json", _road(
                surface_or_drum="other",
                surface_description="synthetic unclarified contact",
                observed_unit="N",
                observed_quantity=10,
            ))
            code, out, err = _run(other)
            self.assertEqual(code, 3, out)
            body = json.loads(out.decode("ascii"))
            self.assertNotEqual(body["report"]["verdict"], "pending_engineer_review")
            self.assertFalse(body["report"]["pilot_write_approved"])
            self.assertIn("unclarified", _joined(body))
            self.assertEqual(body["report"]["observed_unit"], "N")

    def test_method_role_counterexamples_name_the_mismatch(self):
        cases = (
            ("nm.json", {"observed_unit": "Nm", "observed_quantity": 4}, 3, "torque"),
            ("torque_w.json", {"test_type": "steady_torque", "observed_unit": "W", "observed_quantity": 80}, 3, "power"),
            ("power_n.json", {"test_type": "power", "observed_unit": "N", "observed_quantity": 10}, 3, "force"),
            ("dec_w.json", {"test_type": "deceleration", "observed_unit": "W", "observed_quantity": 80}, 3, "power"),
            ("nconst.json", {"observed_unit": "N_const", "observed_quantity": 3}, 3, "single A/B/C component"),
            (
                "abc_force.json",
                {
                    "observed_unit": "ABC_tuple",
                    "observed_quantity": [1, 2, 3],
                    "observed_detail": ABC_DETAIL,
                },
                1,
                "coastdown_poly_ABC",
            ),
        )
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            for name, overrides, expect, needle in cases:
                path = _write(tmp_path, name, _road(**overrides))
                code, out, err = _run(path)
                self.assertEqual(err, b"", name)
                self.assertEqual(code, expect, f"{name}: {out!r}")
                body = json.loads(out.decode("ascii"))
                self.assertNotEqual(body["report"]["verdict"], "pending_engineer_review", name)
                self.assertIn(needle, _joined(body), name)
                self.assertFalse(body["report"]["pilot_write_approved"], name)
                if expect == 3:
                    self.assertNotEqual(body["report"]["verdict"], "reject_structure", name)
                else:
                    self.assertEqual(body["report"]["verdict"], "reject_structure", name)
                    self.assertIn("steady_force", _joined(body))

    def test_report_coefficients_and_prior_control_stay_admissible(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            control = _write(tmp_path, "control.json", _control())
            code, out, err = _run(control)
            self.assertEqual(code, 0, out)
            self.assertEqual(err, b"")
            body = json.loads(out.decode("ascii"))
            self.assertEqual(body["report"]["verdict"], "pending_engineer_review")
            self.assertFalse(body["report"]["pilot_write_approved"])
            bench = _write(tmp_path, "bench.json", _base())
            code, out, err = _run(bench)
            self.assertEqual(code, 3, out)
            body = json.loads(out.decode("ascii"))
            self.assertNotEqual(body["report"]["verdict"], "reject_structure")
            self.assertEqual(body["report"]["observed_unit"], "N/kN")
            coeff = _write(tmp_path, "coeff.json", _road(
                test_type="steady_torque",
                observed_unit="N/kN",
                observed_quantity=8,
            ))
            code, out, err = _run(coeff)
            self.assertEqual(code, 3, out)
            body = json.loads(out.decode("ascii"))
            self.assertNotEqual(body["report"]["verdict"], "reject_structure")
            self.assertIn("not rejected", _joined(body))
            self.assertIn("N/kN", _joined(body))
