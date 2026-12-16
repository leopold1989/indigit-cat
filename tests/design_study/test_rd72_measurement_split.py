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
        self.assertIn("rd72_measurement_match", doc)
        for name in ("rd72_measurement_split.py", "rd72_measurement_match.py"):
            src = (ROOT / "tools" / "qa" / name).read_text(encoding="utf-8")
            effective = [ln for ln in src.splitlines() if ln.strip() and not ln.strip().startswith("#")]
            self.assertLessEqual(len(effective), 250, name)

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
            # blank record_id → single reject_structure → batch definite (exit 1)
            self.assertEqual(result.returncode, 1)
            body = json.loads(result.stdout.decode("utf-8"))
            codes = {f["code"] for f in body["findings"]}
            self.assertIn("missing_record_id", codes)
            self.assertIn("missing_source_locator", codes)
            self.assertIn("single_record_reject_structure", codes)
            self.assertEqual(body["verdict"], "reuse_or_conflict_for_review")
            self.assertEqual(body["records"][0]["single_verdict"], "reject_structure")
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
                "usable_for_similarity": False,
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
                "usable_for_similarity": False,
                "unit_clear": True,
                "condition_clear": True,
            },
        ]
        report = screen(entries)
        self.assertEqual(report["verdict"], "insufficient_to_claim_independence")
        self.assertFalse(report["pilot_write_approved"])

    def test_g44_trailing_zero_and_sci_literal_match(self):
        """0.011 vs 0.0110 / 1.1e-2 must still flag highly similar; SHA stays independent."""
        from tests.design_study.test_rd72_measurement_check import _control

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            a_obj = _control(intended_use="calibration", record_id="id-a", source_locator="src-a")
            b_obj = _control(intended_use="holdout", record_id="id-b", source_locator="src-b")
            a = _write(tmp_path, "a.json", a_obj)
            raw_b = json.dumps(b_obj).replace("0.011", "0.0110")
            b = tmp_path / "b.json"
            b.write_text(raw_b, encoding="utf-8")
            result = _run([a, b])
            self.assertEqual(result.returncode, 1, result.stdout)
            body = json.loads(result.stdout.decode("utf-8"))
            self.assertIn("highly_similar_observation_cross_use", {f["code"] for f in body["findings"]})
            self.assertNotEqual(body["records"][0]["sha256"], body["records"][1]["sha256"])
            # scientific notation
            raw_sci = json.dumps(b_obj).replace("0.011", "1.1e-2")
            b2 = tmp_path / "b_sci.json"
            b2.write_text(raw_sci, encoding="utf-8")
            sci = _run([a, b2])
            self.assertEqual(sci.returncode, 1)
            self.assertIn(
                "highly_similar_observation_cross_use",
                {f["code"] for f in json.loads(sci.stdout.decode("utf-8"))["findings"]},
            )

    def test_g44_reject_structure_propagates_no_similarity(self):
        from tests.design_study.test_rd72_measurement_check import _control

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            a = _write(tmp_path, "a.json", _control(
                intended_use="calibration", record_id="id-a", source_locator="src-a",
            ))
            bad = _control(intended_use="holdout", record_id="id-b", source_locator="src-b")
            bad["observed_unit"] = "ABC_tuple"
            bad["observed_quantity"] = [100, 0.5, 0.3]
            bad["observed_detail"] = "x"
            bad["source_category"] = "vehicle_coastdown_poly"
            bad["test_type"] = "coastdown_poly_ABC"
            b = _write(tmp_path, "b.json", bad)
            single = subprocess.run(CHECK + ["--input", str(b)], cwd=ROOT, capture_output=True)
            self.assertEqual(single.returncode, 1)
            self.assertEqual(json.loads(single.stdout)["report"]["verdict"], "reject_structure")
            result = _run([a, b])
            self.assertEqual(result.returncode, 1)
            body = json.loads(result.stdout.decode("utf-8"))
            codes = {f["code"] for f in body["findings"]}
            self.assertIn("single_record_reject_structure", codes)
            self.assertNotIn("highly_similar_observation_cross_use", codes)
            self.assertEqual(body["records"][1]["single_verdict"], "reject_structure")

    def test_g44_different_temp_or_surface_not_same_condition(self):
        from tests.design_study.test_rd72_measurement_check import _control

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            a = _write(tmp_path, "a.json", _control(
                intended_use="calibration", record_id="id-a", source_locator="src-a",
            ))
            b_temp = _write(tmp_path, "b_temp.json", _control(
                intended_use="holdout", record_id="id-b", source_locator="src-b",
                ambient_temperature_C=60.0,
            ))
            r1 = _run([a, b_temp])
            codes1 = {f["code"] for f in json.loads(r1.stdout.decode("utf-8"))["findings"]}
            self.assertNotIn("highly_similar_observation_cross_use", codes1)
            b_surf = _control(intended_use="holdout", record_id="id-c", source_locator="src-c")
            b_surf["surface_description"] = "another road entirely"
            b2 = _write(tmp_path, "b_surf.json", b_surf)
            r2 = _run([a, b2])
            codes2 = {f["code"] for f in json.loads(r2.stdout.decode("utf-8"))["findings"]}
            self.assertNotIn("highly_similar_observation_cross_use", codes2)

    def test_g44_near_but_not_equal_and_abc_match(self):
        from tests.design_study.test_rd72_measurement_check import _control, _base

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            a = _write(tmp_path, "a.json", _control(
                intended_use="calibration", record_id="id-a", source_locator="src-a",
            ))
            raw_near = json.dumps(_control(
                intended_use="holdout", record_id="id-b", source_locator="src-b",
            )).replace("0.011", "0.0110001")
            b = tmp_path / "b.json"
            b.write_text(raw_near, encoding="utf-8")
            near = _run([a, b])
            self.assertNotIn(
                "highly_similar_observation_cross_use",
                {f["code"] for f in json.loads(near.stdout.decode("utf-8"))["findings"]},
            )
            detail = "A: N B: N/(km/h) C: N/(km/h)^2 speed unit: km/h"
            common = dict(
                source_category="vehicle_coastdown_poly",
                test_type="coastdown_poly_ABC",
                observed_unit="ABC_tuple",
                observed_quantity=[100, 0.5, 0.3],
                observed_detail=detail,
                tire_identity="DOT-ABC",
                surface_or_drum="flat_road",
                ambient_temperature_C=25.0,
                surface_description="track-A",
                correction_applied=False,
                correction_method=None,
            )
            ca = _write(tmp_path, "ca.json", _base(
                intended_use="calibration", record_id="ca", source_locator="sa", **common,
            ))
            # trailing zero on one coefficient
            raw_cb = json.dumps(_base(
                intended_use="holdout", record_id="cb", source_locator="sb", **common,
            )).replace("0.5", "0.50")
            cb = tmp_path / "cb.json"
            cb.write_text(raw_cb, encoding="utf-8")
            abc = _run([ca, cb])
            self.assertEqual(abc.returncode, 1)
            self.assertIn(
                "highly_similar_observation_cross_use",
                {f["code"] for f in json.loads(abc.stdout.decode("utf-8"))["findings"]},
            )

    def test_g44_input_swap_and_long_literal(self):
        from tests.design_study.test_rd72_measurement_check import _control

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            a = _write(tmp_path, "a.json", _control(
                intended_use="calibration", record_id="id-a", source_locator="src-a",
            ))
            b = _write(tmp_path, "b.json", _control(
                intended_use="holdout", record_id="id-b", source_locator="src-b",
            ))
            forward = _run([a, b])
            swapped = _run([b, a])
            self.assertEqual(forward.returncode, swapped.returncode)
            self.assertIn(
                "highly_similar_observation_cross_use",
                {f["code"] for f in json.loads(forward.stdout.decode("utf-8"))["findings"]},
            )
            obj = _control(intended_use="holdout", record_id="id-long", source_locator="src-long")
            raw = json.dumps(obj).replace("0.011", "1.1000000000000000000E-2")
            long_path = tmp_path / "long.json"
            long_path.write_text(raw, encoding="utf-8")
            long_run = _run([a, long_path])
            self.assertEqual(long_run.returncode, 1)
            self.assertIn(
                "highly_similar_observation_cross_use",
                {f["code"] for f in json.loads(long_run.stdout.decode("utf-8"))["findings"]},
            )


def _codes(result):
    body = json.loads(result.stdout.decode("utf-8"))
    return body, {f["code"] for f in body["findings"]}


class MeasurementConditionIdentityTests(unittest.TestCase):
    """RD72-G56: known-condition identity and exact pure-scale equivalence."""

    def _road(self, **overrides):
        from tests.design_study.test_rd72_measurement_check import _control

        record = _control()
        record.update(overrides)
        return record

    def _pair(self, tmp: Path, name: str, left: dict, right: dict):
        a = _write(tmp, f"{name}-a.json", left)
        b = _write(tmp, f"{name}-b.json", right)
        result = _run([a, b])
        body, codes = _codes(result)
        return result, body, codes, a, b

    def test_g56_counterexamples_are_not_highly_similar(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            common = dict(record_id="id-a", source_locator="origin-page-g56-secret", tire_identity="DOT-SAME")
            hold = dict(record_id="id-b", source_locator="origin-page-g56-other", tire_identity="DOT-SAME")
            cases = {
                "inflation": self._road(intended_use="holdout", inflation_control="regulated", **hold),
                "thermal": self._road(intended_use="holdout", thermal_steady_state="not_steady", **hold),
                "thermal_unknown": self._road(intended_use="holdout", thermal_steady_state="unknown", **hold),
                "inflation_unknown": self._road(intended_use="holdout", inflation_control="unknown", **hold),
                "spec": self._road(intended_use="holdout", tire_specification="SPEC-PRIVATE-G56-BETA", **hold),
            }
            left = self._road(intended_use="calibration", **common)
            for name, right in cases.items():
                result, body, codes, _a, _b = self._pair(tmp_path, name, left, right)
                self.assertNotIn("highly_similar_observation_cross_use", codes, name)
                self.assertNotEqual(result.returncode, 0, name)
                self.assertFalse(body["pilot_write_approved"], name)
                pending = [f for f in body["findings"] if f["code"] == "single_record_pending_review"]
                self.assertEqual([f["indices"] for f in pending], [[1], [2]], name)
                self.assertTrue(all(f["confidence"] == "blocking_gap" for f in pending), name)
            both_unknown_l = self._road(intended_use="calibration", thermal_steady_state="unknown", **common)
            both_unknown_r = self._road(intended_use="holdout", thermal_steady_state="unknown", **hold)
            _result, _body, codes, _a, _b = self._pair(tmp_path, "both-unknown", both_unknown_l, both_unknown_r)
            self.assertNotIn("highly_similar_observation_cross_use", codes)
            missing_force = dict(vertical_force_per_tire=None, vertical_force_unit=None)
            _result, body, codes, _a, _b = self._pair(
                tmp_path, "no-force",
                self._road(intended_use="calibration", **common, **missing_force),
                self._road(intended_use="holdout", **hold, **missing_force),
            )
            self.assertNotIn("highly_similar_observation_cross_use", codes)
            self.assertIn("single_record_pending_review", codes)
            self.assertEqual(body["verdict"], "insufficient_to_claim_independence")
            missing_pressure = dict(inflation_pressure=None, inflation_pressure_unit=None)
            _result, _body, codes, _a, _b = self._pair(
                tmp_path, "no-pressure",
                self._road(intended_use="calibration", **common, **missing_pressure),
                self._road(intended_use="holdout", **hold, **missing_pressure),
            )
            self.assertNotIn("highly_similar_observation_cross_use", codes)
            _result, _body, codes, _a, _b = self._pair(
                tmp_path, "one-force",
                self._road(intended_use="calibration", **common, **missing_force),
                self._road(intended_use="holdout", **hold),
            )
            self.assertNotIn("highly_similar_observation_cross_use", codes)
            spec_l = self._road(
                intended_use="calibration", record_id="same-id", source_locator="origin-page-g56-secret",
                tire_specification="SPEC-PRIVATE-G56-ALPHA",
            )
            spec_r = self._road(
                intended_use="holdout", record_id="same-id", source_locator="origin-page-g56-other",
                tire_specification="SPEC-PRIVATE-G56-BETA",
            )
            result, _body, codes, _a, _b = self._pair(tmp_path, "spec-id", spec_l, spec_r)
            self.assertEqual(result.returncode, 1)
            self.assertIn("record_id_reuse_calibration_holdout", codes)
            self.assertNotIn("highly_similar_observation_cross_use", codes)
            blob = result.stdout.decode("utf-8")
            self.assertNotIn("SPEC-PRIVATE-G56-ALPHA", blob)
            self.assertNotIn("SPEC-PRIVATE-G56-BETA", blob)
            self.assertNotIn("origin-page-g56-secret", blob)
            self.assertNotIn(str(tmp_path), blob)
            corrected = self._road(
                intended_use="holdout", correction_applied=True,
                correction_method="curvature-note-private-g56", **hold,
            )
            result, _body, codes, _a, _b = self._pair(tmp_path, "correction", left, corrected)
            self.assertNotIn("highly_similar_observation_cross_use", codes)
            self.assertNotIn("curvature-note-private-g56", result.stdout.decode("utf-8"))

    def test_g56_exact_pure_scale_matches_and_sha_stays_raw(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            ident = dict(tire_identity="DOT-SAME", tire_specification="205/55R16 synth")

            def cross(name, **right):
                left = _base(intended_use="calibration", record_id="id-a", source_locator="src-a", **ident)
                other = _base(intended_use="holdout", record_id="id-b", source_locator="src-b", **ident, **right)
                return self._pair(tmp_path, name, left, other)

            result, body, codes, a, b = cross(
                "force", vertical_force_per_tire=4, vertical_force_unit="kN",
            )
            self.assertEqual(result.returncode, 1, result.stdout)
            self.assertIn("highly_similar_observation_cross_use", codes)
            self.assertEqual(body["records"][0]["sha256"], hashlib.sha256(a.read_bytes()).hexdigest())
            self.assertEqual(body["records"][1]["sha256"], hashlib.sha256(b.read_bytes()).hexdigest())
            self.assertNotEqual(body["records"][0]["sha256"], body["records"][1]["sha256"])
            self.assertEqual(
                body["records"][0]["single_verdict"],
                diagnose(parse_record_text(a.read_text(encoding="utf-8")))["verdict"],
            )
            swapped, swap_body, swap_codes, _sa, _sb = self._pair(
                tmp_path, "force-swap",
                _base(intended_use="holdout", record_id="id-b", source_locator="src-b", **ident,
                      vertical_force_per_tire=4, vertical_force_unit="kN"),
                _base(intended_use="calibration", record_id="id-a", source_locator="src-a", **ident),
            )
            self.assertEqual(swapped.returncode, 1)
            self.assertIn("highly_similar_observation_cross_use", swap_codes)
            self.assertEqual(swap_body["records"][0]["index"], 1)
            near, _body, near_codes, _a, _b = cross(
                "force-near", vertical_force_per_tire=4.001, vertical_force_unit="kN",
            )
            self.assertNotEqual(near.returncode, 0)
            self.assertNotIn("highly_similar_observation_cross_use", near_codes)
            self.assertNotIn("unsupported_unit_comparison", near_codes)
            result, body, codes, a, b = cross(
                "pressure", inflation_pressure=2.1, inflation_pressure_unit="bar",
            )
            self.assertIn("highly_similar_observation_cross_use", codes)
            self.assertNotEqual(body["records"][0]["sha256"], body["records"][1]["sha256"])
            raw_bar = json.dumps(_base(
                intended_use="holdout", record_id="id-b", source_locator="src-b", **ident,
                inflation_pressure=2.1, inflation_pressure_unit="bar",
            )).replace('"inflation_pressure": 2.1', '"inflation_pressure": 2.10')
            bar_path = tmp_path / "bar-trail.json"
            bar_path.write_text(raw_bar, encoding="utf-8")
            trailed = _run([
                _write(tmp_path, "kpa.json", _base(
                    intended_use="calibration", record_id="id-a", source_locator="src-a", **ident,
                )),
                bar_path,
            ])
            trailed_body, trailed_codes = _codes(trailed)
            self.assertIn("highly_similar_observation_cross_use", trailed_codes)
            self.assertNotEqual(trailed_body["records"][0]["sha256"], trailed_body["records"][1]["sha256"])
            off_left = _base(
                intended_use="calibration", record_id="id-a", source_locator="src-a", **ident,
                inflation_pressure=211, inflation_pressure_unit="kPa",
            )
            off_right = _base(
                intended_use="holdout", record_id="id-b", source_locator="src-b", **ident,
                inflation_pressure=2.1, inflation_pressure_unit="bar",
            )
            _off, _body, off_codes, _a, _b = self._pair(tmp_path, "pressure-off", off_left, off_right)
            self.assertNotIn("highly_similar_observation_cross_use", off_codes)
            speed, _body, speed_codes, _a, _b = self._pair(
                tmp_path, "speed",
                _base(intended_use="calibration", record_id="id-a", source_locator="src-a", **ident,
                      test_speed=72, test_speed_unit="km/h"),
                _base(intended_use="holdout", record_id="id-b", source_locator="src-b", **ident,
                      test_speed=20, test_speed_unit="m/s"),
            )
            self.assertEqual(speed.returncode, 1)
            self.assertIn("highly_similar_observation_cross_use", speed_codes)
            speed_near, _body, speed_near_codes, _a, _b = self._pair(
                tmp_path, "speed-near",
                _base(intended_use="calibration", record_id="id-a", source_locator="src-a", **ident,
                      test_speed=72, test_speed_unit="km/h"),
                _base(intended_use="holdout", record_id="id-b", source_locator="src-b", **ident,
                      test_speed=20.001, test_speed_unit="m/s"),
            )
            self.assertNotIn("highly_similar_observation_cross_use", speed_near_codes)
            self.assertNotIn("unsupported_unit_comparison", speed_near_codes)
            road_l = self._road(intended_use="calibration", record_id="id-a", source_locator="src-a")
            road_r = self._road(
                intended_use="holdout", record_id="id-b", source_locator="src-b",
                observed_quantity=11, observed_unit="N/kN",
            )
            rrc, rrc_body, rrc_codes, rrc_a, rrc_b = self._pair(tmp_path, "rrc", road_l, road_r)
            self.assertEqual(rrc.returncode, 1, rrc.stdout)
            self.assertIn("highly_similar_observation_cross_use", rrc_codes)
            self.assertNotEqual(rrc_body["records"][0]["sha256"], rrc_body["records"][1]["sha256"])
            self.assertEqual(rrc_body["records"][0]["sha256"], hashlib.sha256(rrc_a.read_bytes()).hexdigest())
            sci_raw = json.dumps(road_l).replace("0.011", "1.1e-2")
            sci_path = tmp_path / "rrc-sci.json"
            sci_path.write_text(sci_raw, encoding="utf-8")
            sci = _run([sci_path, rrc_b])
            self.assertIn("highly_similar_observation_cross_use", _codes(sci)[1])
            unscaled, _body, unscaled_codes, _a, _b = self._pair(
                tmp_path, "rrc-unscaled",
                road_l,
                self._road(
                    intended_use="holdout", record_id="id-b", source_locator="src-b",
                    observed_quantity=0.011, observed_unit="N/kN",
                ),
            )
            self.assertNotIn("highly_similar_observation_cross_use", unscaled_codes)
            detail_r = self._road(
                intended_use="holdout", record_id="id-b", source_locator="src-b",
                observed_quantity=11, observed_unit="N/kN", observed_detail="report-type RRC",
            )
            _detail, detail_body, detail_codes, _a, _b = self._pair(tmp_path, "rrc-detail", road_l, detail_r)
            self.assertNotIn("highly_similar_observation_cross_use", detail_codes)
            self.assertIn("unsupported_unit_comparison", detail_codes)
            self.assertEqual(detail_body["verdict"], "insufficient_to_claim_independence")
            typed = self._road(
                intended_use="holdout", record_id="id-b", source_locator="src-b",
                observed_quantity=11, observed_unit="N/kN", test_type="deceleration",
            )
            _typed, _body, typed_codes, _a, _b = self._pair(tmp_path, "rrc-type", road_l, typed)
            self.assertNotIn("highly_similar_observation_cross_use", typed_codes)
            other_cat = self._road(
                intended_use="holdout", record_id="id-b", source_locator="src-b",
                observed_quantity=11, observed_unit="N/kN", source_category="other_documented",
            )
            _cat, _body, cat_codes, _a, _b = self._pair(tmp_path, "rrc-cat", road_l, other_cat)
            self.assertNotIn("highly_similar_observation_cross_use", cat_codes)
            steady = self._pair(
                tmp_path, "not-steady",
                self._road(intended_use="calibration", record_id="id-a", source_locator="src-a",
                           thermal_steady_state="not_steady"),
                self._road(intended_use="holdout", record_id="id-b", source_locator="src-b",
                           thermal_steady_state="not_steady"),
            )
            self.assertIn("highly_similar_observation_cross_use", steady[2])
            capped = self._pair(
                tmp_path, "regulated",
                self._road(intended_use="calibration", record_id="id-a", source_locator="src-a",
                           inflation_control="regulated"),
                self._road(intended_use="holdout", record_id="id-b", source_locator="src-b",
                           inflation_control="regulated"),
            )
            self.assertIn("highly_similar_observation_cross_use", capped[2])

    def test_g56_unsupported_units_and_abc_are_not_guessed(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            ident = dict(tire_identity="DOT-SAME", tire_specification="205/55R16 synth")

            def bench(name, right_over, left_over=None):
                left = _base(intended_use="calibration", record_id="id-a", source_locator="src-a", **ident)
                if left_over:
                    left.update(left_over)
                right = _base(intended_use="holdout", record_id="id-b", source_locator="src-b", **ident)
                right.update(right_over)
                return self._pair(tmp_path, name, left, right)

            same_kgf, _body, kgf_codes, _a, _b = bench(
                "kgf-same",
                {"vertical_force_per_tire": 4, "vertical_force_unit": "kgf"},
                {"vertical_force_per_tire": 4, "vertical_force_unit": "kgf"},
            )
            self.assertEqual(same_kgf.returncode, 1)
            self.assertIn("highly_similar_observation_cross_use", kgf_codes)
            mixed_force, mixed_body, mixed_codes, _a, _b = bench(
                "kgf-n",
                {"vertical_force_per_tire": 4000, "vertical_force_unit": "N"},
                {"vertical_force_per_tire": 4, "vertical_force_unit": "kgf"},
            )
            self.assertNotIn("highly_similar_observation_cross_use", mixed_codes)
            self.assertIn("unsupported_unit_comparison", mixed_codes)
            self.assertEqual(mixed_body["verdict"], "insufficient_to_claim_independence")
            self.assertNotEqual(mixed_force.returncode, 0)
            same_psi, _body, psi_codes, _a, _b = bench(
                "psi-same",
                {"inflation_pressure": 30, "inflation_pressure_unit": "psi"},
                {"inflation_pressure": 30, "inflation_pressure_unit": "psi"},
            )
            self.assertIn("highly_similar_observation_cross_use", psi_codes)
            mixed_p, _body, mixed_p_codes, _a, _b = bench(
                "psi-kpa",
                {"inflation_pressure": 210, "inflation_pressure_unit": "kPa"},
                {"inflation_pressure": 30, "inflation_pressure_unit": "psi"},
            )
            self.assertNotIn("highly_similar_observation_cross_use", mixed_p_codes)
            self.assertIn("unsupported_unit_comparison", mixed_p_codes)
            same_mph, _body, mph_codes, _a, _b = bench(
                "mph-same",
                {"test_speed": 45, "test_speed_unit": "mph"},
                {"test_speed": 45, "test_speed_unit": "mph"},
            )
            self.assertIn("highly_similar_observation_cross_use", mph_codes)
            mixed_s, _body, mixed_s_codes, _a, _b = bench(
                "mph-ms",
                {"test_speed": 20, "test_speed_unit": "m/s"},
                {"test_speed": 45, "test_speed_unit": "mph"},
            )
            self.assertNotIn("highly_similar_observation_cross_use", mixed_s_codes)
            self.assertIn("unsupported_unit_comparison", mixed_s_codes)
            force_unit, _body, force_unit_codes, _a, _b = bench(
                "obs-n",
                {"observed_quantity": 11, "observed_unit": "N"},
                {"observed_quantity": 0.011, "observed_unit": "1"},
            )
            self.assertNotIn("highly_similar_observation_cross_use", force_unit_codes)
            self.assertIn("unsupported_unit_comparison", force_unit_codes)
            ms_detail = "A: N B: N/(m/s) C: N/(m/s)^2 speed unit: m/s"
            kmh_detail = "A: N B: N/(km/h) C: N/(km/h)^2 speed unit: km/h"
            abc_common = dict(
                source_category="vehicle_coastdown_poly",
                test_type="coastdown_poly_ABC",
                observed_unit="ABC_tuple",
                observed_quantity=[100, 0.5, 0.3],
                tire_identity="DOT-ABC",
                surface_or_drum="flat_road",
                surface_description="track-A",
                correction_applied=False,
                correction_method=None,
            )
            abc, abc_body, abc_codes, _a, _b = self._pair(
                tmp_path, "abc-family",
                _base(intended_use="calibration", record_id="id-a", source_locator="src-a",
                      observed_detail=ms_detail, **abc_common),
                _base(intended_use="holdout", record_id="id-b", source_locator="src-b",
                      observed_detail=kmh_detail, **abc_common),
            )
            self.assertNotEqual(abc.returncode, 0)
            self.assertNotIn("highly_similar_observation_cross_use", abc_codes)
            self.assertIn("unsupported_unit_comparison", abc_codes)
            self.assertEqual(abc_body["verdict"], "insufficient_to_claim_independence")
            self.assertNotIn("track-A", abc.stdout.decode("utf-8"))
            self.assertNotIn(ms_detail, abc.stdout.decode("utf-8"))


class MeasurementUnresolvedIdentityTests(unittest.TestCase):
    """RD72-G67: unresolved contact, notes, and exponents are not one observation."""

    def _road(self, **overrides):
        from tests.design_study.test_rd72_measurement_check import _control

        record = _control()
        record.update(overrides)
        return record

    def _pair(self, tmp: Path, name: str, left: dict, right: dict):
        a = _write(tmp, f"{name}-a.json", left)
        b = _write(tmp, f"{name}-b.json", right)
        before = {a: a.read_bytes(), b: b.read_bytes()}
        result = _run([a, b])
        self.assertEqual(a.read_bytes(), before[a])
        self.assertEqual(b.read_bytes(), before[b])
        body, codes = _codes(result)
        return result, body, codes, a, b

    def _single(self, path: Path):
        proc = subprocess.run(CHECK + ["--input", str(path)], cwd=ROOT, capture_output=True)
        report = json.loads(proc.stdout.decode("utf-8"))["report"]
        return proc, report

    def test_unresolved_enums_stay_gaps_and_same_id_still_wins(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            ident = dict(record_id="id-a", source_locator="src-secret-g67", tire_identity="DOT-SAME")
            hold = dict(record_id="id-b", source_locator="src-other-g67", tire_identity="DOT-SAME")
            cases = {
                "surface-unknown": dict(surface_or_drum="unknown"),
                "surface-other": dict(surface_or_drum="other"),
                "test-other": dict(test_type="other"),
                "source-other": dict(source_category="other_documented"),
            }
            for name, patch in cases.items():
                result, body, codes, a, _b = self._pair(
                    tmp_path, name,
                    self._road(intended_use="calibration", **ident, **patch),
                    self._road(intended_use="holdout", **hold, **patch),
                )
                single, report = self._single(a)
                self.assertEqual(single.returncode, 3, name)
                self.assertEqual(single.stderr, b"", name)
                self.assertEqual(report["verdict"], "condition_gaps_for_review", name)
                self.assertFalse(report["pilot_write_approved"], name)
                self.assertEqual(result.returncode, 3, result.stdout)
                self.assertEqual(result.stderr, b"", name)
                self.assertNotIn("highly_similar_observation_cross_use", codes, name)
                self.assertNotIn("same_observation_values_cross_use", codes, name)
                self.assertEqual(body["verdict"], "insufficient_to_claim_independence", name)
                self.assertEqual(body["scientific_validation"], "unvalidated", name)
                self.assertFalse(body["pilot_write_approved"], name)
                pending = [f["indices"] for f in body["findings"] if f["code"] == "single_record_pending_review"]
                self.assertEqual(pending, [[1], [2]], name)
                blob = result.stdout.decode("utf-8")
                self.assertNotIn("src-secret-g67", blob)
                self.assertNotIn(str(tmp_path), blob)
            same_id, same_body, same_codes, _a, _b = self._pair(
                tmp_path, "same-id-unknown",
                self._road(intended_use="calibration", record_id="same-g67", source_locator="src-a",
                           surface_or_drum="unknown"),
                self._road(intended_use="holdout", record_id="same-g67", source_locator="src-b",
                           surface_or_drum="unknown"),
            )
            self.assertEqual(same_id.returncode, 1)
            self.assertIn("record_id_reuse_calibration_holdout", same_codes)
            self.assertNotIn("highly_similar_observation_cross_use", same_codes)
            self.assertEqual(same_body["verdict"], "reuse_or_conflict_for_review")
            same_src, _body, src_codes, _a, _b = self._pair(
                tmp_path, "same-src-unknown",
                self._road(intended_use="calibration", record_id="id-a", source_locator="shared-g67",
                           surface_or_drum="unknown"),
                self._road(intended_use="holdout", record_id="id-b", source_locator="shared-g67",
                           surface_or_drum="unknown"),
            )
            self.assertEqual(same_src.returncode, 3)
            self.assertIn("same_source_locator", src_codes)
            self.assertNotIn("highly_similar_observation_cross_use", src_codes)
            self.assertNotIn("shared-g67", same_src.stdout.decode("utf-8"))

    def test_measurement_notes_need_exact_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            left = self._road(
                intended_use="calibration", record_id="id-a", source_locator="src-a",
                observed_detail="raw tire ratio", observed_quantity=0.011, observed_unit="1",
            )
            right = self._road(
                intended_use="holdout", record_id="id-b", source_locator="src-b",
                observed_detail="adjusted tire ratio", observed_quantity=0.011, observed_unit="1",
            )
            result, body, codes, a, _b = self._pair(tmp_path, "notes", left, right)
            single, report = self._single(a)
            self.assertEqual(single.returncode, 3)
            self.assertEqual(single.stderr, b"")
            self.assertIn("condition_gaps", report["verdict"])
            self.assertEqual(result.returncode, 3, result.stdout)
            self.assertEqual(result.stderr, b"")
            self.assertNotIn("highly_similar_observation_cross_use", codes)
            self.assertIn("unsupported_unit_comparison", codes)
            self.assertEqual(body["verdict"], "insufficient_to_claim_independence")
            self.assertFalse(body["pilot_write_approved"])
            blob = result.stdout.decode("utf-8")
            self.assertNotIn("raw tire ratio", blob)
            self.assertNotIn("adjusted tire ratio", blob)
            same, _body, same_codes, _a, _b = self._pair(
                tmp_path, "notes-same",
                self._road(intended_use="calibration", record_id="id-a", source_locator="src-a",
                           observed_detail="raw tire ratio"),
                self._road(intended_use="holdout", record_id="id-b", source_locator="src-b",
                           observed_detail="raw tire ratio"),
            )
            self.assertEqual(same.returncode, 1)
            self.assertIn("highly_similar_observation_cross_use", same_codes)
            self.assertNotIn("raw tire ratio", same.stdout.decode("utf-8"))

    def test_out_of_budget_exponent_is_undetermined(self):
        from decimal import Decimal

        from tools.qa.rd72_measurement_input import parse_record_text
        from tools.qa.rd72_measurement_match import observation_relation

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            left = self._road(intended_use="calibration", record_id="id-a", source_locator="src-a")
            right = self._road(intended_use="holdout", record_id="id-b", source_locator="src-b")
            raw_l = json.dumps(left).replace("0.011", "1e-101")
            raw_r = json.dumps(right).replace("0.011", "1e-101")
            a = tmp_path / "exp-a.json"
            b = tmp_path / "exp-b.json"
            a.write_text(raw_l, encoding="utf-8")
            b.write_text(raw_r, encoding="utf-8")
            before = a.read_bytes()
            single, report = self._single(a)
            parsed = parse_record_text(a.read_text(encoding="utf-8"))
            self.assertEqual(parsed["observed_quantity"].as_tuple().exponent, -101)
            self.assertNotEqual(parsed["observed_quantity"], Decimal(0))
            self.assertEqual(single.returncode, 3)
            self.assertEqual(single.stderr, b"")
            self.assertEqual(report["verdict"], "condition_gaps_for_review")
            self.assertFalse(report["pilot_write_approved"])
            result = _run([a, b])
            self.assertEqual(a.read_bytes(), before)
            self.assertEqual(result.returncode, 3, result.stdout)
            self.assertEqual(result.stderr, b"")
            body, codes = _codes(result)
            self.assertNotIn("highly_similar_observation_cross_use", codes)
            self.assertIn("unsupported_unit_comparison", codes)
            self.assertEqual(body["verdict"], "insufficient_to_claim_independence")
            self.assertEqual(body["scientific_validation"], "unvalidated")
            self.assertEqual(body["records"][0]["sha256"], hashlib.sha256(before).hexdigest())
            again = parse_record_text(a.read_text(encoding="utf-8"))
            self.assertEqual(again["observed_quantity"].as_tuple(), parsed["observed_quantity"].as_tuple())
            within_l = json.dumps(left).replace("0.011", "1e-100")
            within_r = json.dumps(right).replace("0.011", "1.0e-100")
            wa = tmp_path / "within-a.json"
            wb = tmp_path / "within-b.json"
            wa.write_text(within_l, encoding="utf-8")
            wb.write_text(within_r, encoding="utf-8")
            within = _run([wa, wb])
            self.assertEqual(within.returncode, 1, within.stdout)
            self.assertIn("highly_similar_observation_cross_use", _codes(within)[1])
            tiny = Decimal((0, (1,), -100_000))
            base = parse_record_text(json.dumps(left))
            other = parse_record_text(json.dumps(right))
            base["observed_quantity"] = tiny
            other["observed_quantity"] = Decimal((0, (2,), -100_000))
            self.assertEqual(observation_relation(base, other), "inconclusive")
            other["observed_quantity"] = tiny
            self.assertEqual(observation_relation(base, other), "inconclusive")
            self.assertEqual(base["observed_quantity"].as_tuple().exponent, -100_000)

    def test_flat_belt_and_lbf_stay_in_comparison_layer(self):
        from decimal import Decimal

        from tools.qa.rd72_measurement_input import MeasurementInputError, parse_record_text
        from tools.qa.rd72_measurement_match import observation_relation

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            left = self._road(intended_use="calibration", record_id="id-a", source_locator="src-a")
            right = self._road(intended_use="holdout", record_id="id-b", source_locator="src-b")
            raw = json.dumps(left)
            raw = raw.replace('"surface_or_drum": "flat_road"', '"surface_or_drum": "flat_belt"')
            with self.assertRaises(MeasurementInputError):
                parse_record_text(raw)
            lbf = raw.replace('"vertical_force_unit": "N"', '"vertical_force_unit": "lbf"')
            with self.assertRaises(MeasurementInputError):
                parse_record_text(lbf)
            # #200 parser rejects these enums, so the split CLI is not run for them.
            parsed_l = parse_record_text(json.dumps(left))
            parsed_r = parse_record_text(json.dumps(right))
            belt_l = dict(parsed_l, surface_or_drum="flat_belt")
            belt_r = dict(parsed_r, surface_or_drum="flat_belt")
            single = diagnose(belt_l)
            self.assertFalse(single["pilot_write_approved"])
            self.assertNotEqual(single["verdict"], "reject_structure")
            self.assertEqual(observation_relation(belt_l, belt_r), "equivalent")
            drum = dict(belt_r, surface_or_drum="drum")
            road = dict(belt_r, surface_or_drum="flat_road")
            self.assertEqual(observation_relation(belt_l, drum), "different")
            self.assertEqual(observation_relation(belt_l, road), "different")
            unknown = dict(belt_r, surface_or_drum="unknown")
            self.assertEqual(observation_relation(belt_l, unknown), "incomplete")
            force = Decimal(4000)
            lbf_l = dict(belt_l, vertical_force_per_tire=force, vertical_force_unit="lbf")
            lbf_r = dict(belt_r, vertical_force_per_tire=force, vertical_force_unit="lbf")
            self.assertEqual(observation_relation(lbf_l, lbf_r), "equivalent")
            newtons = dict(lbf_r, vertical_force_unit="N")
            self.assertEqual(observation_relation(lbf_l, newtons), "inconclusive")
            coeff = dict(lbf_r, observed_quantity=Decimal("0.011"), observed_unit="1")
            mixed = dict(
                lbf_l, observed_quantity=force, observed_unit="lbf",
            )
            self.assertNotEqual(observation_relation(mixed, coeff), "equivalent")
            entries = []
            for index, use, record in ((1, "calibration", lbf_l), (2, "holdout", lbf_r)):
                entries.append({
                    "index": index,
                    "bytes_read": 8,
                    "sha256": f"{index:064x}",
                    "intended_use": use,
                    "single_verdict": "condition_gaps_for_review",
                    "record_id_present": True,
                    "source_locator_present": True,
                    "record_id_token": f"id-{index}",
                    "source_token": f"src-{index}",
                    "tire_token": "same-tire",
                    "match_record": record,
                    "usable_for_similarity": True,
                    "unit_clear": True,
                    "condition_clear": True,
                })
            report = screen(entries)
            self.assertIn(
                "highly_similar_observation_cross_use",
                {f["code"] for f in report["findings"]},
            )
            self.assertFalse(report["pilot_write_approved"])
            self.assertEqual(report["scientific_validation"], "unvalidated")
            entries[1]["match_record"] = drum
            crossed = screen(entries)
            self.assertNotIn(
                "highly_similar_observation_cross_use",
                {f["code"] for f in crossed["findings"]},
            )
            self.assertEqual(crossed["verdict"], "insufficient_to_claim_independence")
            self.assertFalse((tmp_path / "flat_belt.json").exists())


if __name__ == "__main__":
    unittest.main()

