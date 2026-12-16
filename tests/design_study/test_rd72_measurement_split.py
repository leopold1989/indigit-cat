"""Offline CLI tests for RD72-G40 calibration/holdout reuse screen."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tools.qa.rd72_measurement_check import diagnose
from tools.qa.rd72_measurement_fields import SCHEMA
from tools.qa.rd72_measurement_input import parse_record_text
from tools.qa.rd72_measurement_split import MAX_RECORDS, screen

ROOT = Path(__file__).resolve().parents[2]
CLI = [sys.executable, "-B", "-m", "tools.qa.rd72_measurement_split"]
CHECK = [sys.executable, "-B", "-m", "tools.qa.rd72_measurement_check"]


def _base(**overrides):
    record = {
        "schema": SCHEMA,
        "record_id": "synth-split-001",
        "source_locator": "lab-log-page-12",
        "source_category": "tire_bench",
        "test_type": "steady_force",
        "tire_identity": "DOT-SYNTH-ONLY",
        "tire_specification": "205/55R16 synth",
        "vertical_force_per_tire": 4000.0,
        "vertical_force_unit": "N",
        "inflation_pressure": 210.0,
        "inflation_pressure_unit": "kPa",
        "inflation_control": "capped",
        "ambient_temperature_C": 25.0,
        "thermal_steady_state": "steady",
        "test_speed": 60.0,
        "test_speed_unit": "km/h",
        "surface_or_drum": "drum",
        "surface_description": "1.7 m steel drum (synthetic)",
        "observed_quantity": 8.5,
        "observed_unit": "N/kN",
        "observed_detail": None,
        "correction_applied": False,
        "correction_method": None,
        "uncertainty_note": "expanded uncertainty unknown; synthetic",
        "intended_use": "calibration",
        "notes": "temporary synthetic; not real lab data",
    }
    record.update(overrides)
    return record


def _write(tmp: Path, name: str, payload: dict) -> Path:
    path = tmp / name
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _run(paths: list[Path], *, env: dict | None = None):
    args = []
    for path in paths:
        args.extend(["--record", str(path)])
    child = os.environ.copy() if env is None else env
    return subprocess.run(CLI + args, cwd=ROOT, capture_output=True, env=child)


class MeasurementSplitTests(unittest.TestCase):
    def test_docs_and_line_budget(self):
        doc = (ROOT / "tools" / "qa" / "rd72" / "MEASUREMENT_SPLIT.md").read_text(encoding="utf-8")
        self.assertIn("rd72_measurement_split", doc)
        self.assertIn("pilot_write_approved", doc)
        src = (ROOT / "tools" / "qa" / "rd72_measurement_split.py").read_text(encoding="utf-8")
        effective = [ln for ln in src.splitlines() if ln.strip() and not ln.strip().startswith("#")]
        self.assertLessEqual(len(effective), 250)

    def test_cross_use_record_id_reuse(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            a = _write(tmp_path, "a.json", _base(intended_use="calibration", record_id="same-id"))
            b = _write(tmp_path, "b.json", _base(
                intended_use="holdout",
                record_id="same-id",
                observed_quantity=9.1,
                source_locator="other-page",
            ))
            result = _run([a, b])
            self.assertEqual(result.returncode, 1, result.stdout)
            body = json.loads(result.stdout.decode("utf-8"))
            self.assertFalse(body["pilot_write_approved"])
            codes = {f["code"] for f in body["findings"]}
            self.assertIn("record_id_reuse_calibration_holdout", codes)
            blob = result.stdout.decode("utf-8")
            self.assertNotIn("a.json", blob)
            self.assertNotIn(str(tmp_path), blob)
            self.assertNotIn("lab-log-page-12", blob)
            self.assertNotIn("temporary synthetic", blob)

    def test_identical_bytes_renamed_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            payload = _base(intended_use="calibration")
            a = _write(tmp_path, "copy-a.json", payload)
            b = _write(tmp_path, "copy-b.json", payload)
            # Force identical bytes including holdout label change would differ;
            # here same bytes mean same intended_use too — still identical_raw_bytes.
            result = _run([a, b])
            body = json.loads(result.stdout.decode("utf-8"))
            self.assertIn("identical_raw_bytes", {f["code"] for f in body["findings"]})
            self.assertEqual(body["records"][0]["sha256"], body["records"][1]["sha256"])

    def test_within_batch_duplicate_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            a = _write(tmp_path, "a.json", _base(intended_use="calibration", record_id="dup"))
            b = _write(tmp_path, "b.json", _base(
                intended_use="calibration",
                record_id="dup",
                observed_quantity=1.0,
                source_locator="page-2",
            ))
            result = _run([a, b])
            body = json.loads(result.stdout.decode("utf-8"))
            self.assertIn("within_batch_duplicate_record_id", {f["code"] for f in body["findings"]})

    def test_same_source_different_trials(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            a = _write(tmp_path, "a.json", _base(
                intended_use="calibration",
                record_id="id-a",
                source_locator="shared-log",
                observed_quantity=8.5,
            ))
            b = _write(tmp_path, "b.json", _base(
                intended_use="holdout",
                record_id="id-b",
                source_locator="shared-log",
                observed_quantity=9.9,
                test_speed=55.0,
            ))
            result = _run([a, b])
            body = json.loads(result.stdout.decode("utf-8"))
            codes = {f["code"] for f in body["findings"]}
            self.assertIn("same_source_locator", codes)
            self.assertNotIn("record_id_reuse_calibration_holdout", codes)
            self.assertNotIn("shared-log", result.stdout.decode("utf-8"))

    def test_same_scalar_or_tire_alone_not_reuse(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            a = _write(tmp_path, "a.json", _base(
                intended_use="calibration",
                record_id="id-a",
                source_locator="src-a",
                observed_quantity=8.5,
                tire_identity="SAME-TIRE",
                test_speed=60.0,
            ))
            # Same tire + same scalar quantity, but different speed/condition → not highly_similar
            b = _write(tmp_path, "b.json", _base(
                intended_use="holdout",
                record_id="id-b",
                source_locator="src-b",
                observed_quantity=8.5,
                tire_identity="SAME-TIRE",
                test_speed=80.0,
            ))
            result = _run([a, b])
            body = json.loads(result.stdout.decode("utf-8"))
            codes = {f["code"] for f in body["findings"]}
            self.assertNotIn("highly_similar_observation_cross_use", codes)
            self.assertNotIn("record_id_reuse_calibration_holdout", codes)

    def test_highly_similar_cross_use(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            common = dict(
                tire_identity="DOT-SAME",
                observed_quantity=8.5,
                observed_unit="N/kN",
                test_speed=60.0,
                test_speed_unit="km/h",
                vertical_force_per_tire=4000.0,
                inflation_pressure=210.0,
            )
            a = _write(tmp_path, "a.json", _base(
                intended_use="calibration", record_id="id-a", source_locator="src-a", **common
            ))
            b = _write(tmp_path, "b.json", _base(
                intended_use="holdout", record_id="id-b", source_locator="src-b", **common
            ))
            result = _run([a, b])
            self.assertEqual(result.returncode, 1)
            body = json.loads(result.stdout.decode("utf-8"))
            self.assertIn("highly_similar_observation_cross_use", {f["code"] for f in body["findings"]})

    def test_missing_fields_and_privacy(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            marker = "synthetic-private-split-path"
            a = _write(tmp_path, "a.json", _base(
                intended_use="calibration",
                record_id="",
                source_locator="",
                observed_quantity=8.5,
                test_speed=60.0,
            ))
            b = _write(tmp_path, "b.json", _base(
                intended_use="holdout",
                record_id="ok",
                source_locator="src",
                observed_quantity=1.2,
                test_speed=70.0,
                tire_identity="OTHER-TIRE",
            ))
            result = _run([a, b])
            self.assertEqual(result.returncode, 3)
            body = json.loads(result.stdout.decode("utf-8"))
            codes = {f["code"] for f in body["findings"]}
            self.assertIn("missing_record_id", codes)
            self.assertIn("missing_source_locator", codes)
            self.assertEqual(body["verdict"], "insufficient_to_claim_independence")
            missing = subprocess.run(
                CLI + ["--record", str(tmp_path / f"{marker}.json"), "--record", str(b)],
                cwd=ROOT, capture_output=True,
            )
            self.assertEqual(missing.returncode, 2)
            self.assertNotIn(marker.encode(), missing.stdout)
            self.assertEqual(json.loads(missing.stdout)["error"], "cannot_read_input")

    def test_single_record_diagnose_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            payload = _base(intended_use="engineering_review")
            path = _write(tmp_path, "one.json", payload)
            direct = diagnose(parse_record_text(path.read_text(encoding="utf-8")))
            via = subprocess.run(CHECK + ["--input", str(path)], cwd=ROOT, capture_output=True)
            self.assertEqual(via.returncode in {0, 3}, True)
            report = json.loads(via.stdout.decode("utf-8"))["report"]
            self.assertEqual(report["verdict"], direct["verdict"])
            self.assertFalse(report["pilot_write_approved"])

    def test_encoding_and_limits(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            a = _write(tmp_path, "a.json", _base(intended_use="calibration", record_id="a", source_locator="s1"))
            b = _write(tmp_path, "b.json", _base(
                intended_use="holdout",
                record_id="b",
                source_locator="s2",
                observed_quantity=1.0,
                test_speed=70.0,
            ))
            env = os.environ.copy()
            env.pop("PYTHONIOENCODING", None)
            env["PYTHONIOENCODING"] = "ascii"
            result = _run([a, b], env=env)
            self.assertIn(result.returncode, {0, 3})
            self.assertTrue(result.stdout.isascii())
            too_few = subprocess.run(CLI + ["--record", str(a)], cwd=ROOT, capture_output=True)
            self.assertEqual(too_few.returncode, 1)
            self.assertEqual(json.loads(too_few.stdout)["error"], "need_at_least_two_records")
            many = []
            for i in range(MAX_RECORDS + 1):
                many.append(_write(tmp_path, f"m{i}.json", _base(record_id=f"id-{i}", source_locator=f"s{i}")))
            too_many = _run(many)
            self.assertEqual(too_many.returncode, 1)
            self.assertEqual(json.loads(too_many.stdout)["error"], "too_many_records")

    def test_screen_helper_different_id_not_independence_claim(self):
        # Library-level: two distinct IDs with gaps still cannot claim independence via empty findings
        # when units missing on one side.
        entries = [
            {
                "index": 1,
                "bytes_read": 10,
                "sha256": "a" * 64,
                "intended_use": "calibration",
                "single_verdict": "pending_engineer_review",
                "record_id_present": True,
                "source_locator_present": True,
                "record_id_token": "t1",
                "source_token": "s1",
                "tire_token": "tire",
                "obs_key": None,
                "unit_clear": False,
                "condition_clear": True,
            },
            {
                "index": 2,
                "bytes_read": 10,
                "sha256": "b" * 64,
                "intended_use": "holdout",
                "single_verdict": "pending_engineer_review",
                "record_id_present": True,
                "source_locator_present": True,
                "record_id_token": "t2",
                "source_token": "s2",
                "tire_token": "tire",
                "obs_key": None,
                "unit_clear": True,
                "condition_clear": True,
            },
        ]
        report = screen(entries)
        self.assertEqual(report["verdict"], "insufficient_to_claim_independence")
        self.assertFalse(report["pilot_write_approved"])


if __name__ == "__main__":
    unittest.main()
