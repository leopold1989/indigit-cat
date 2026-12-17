"""Offline CLI + parser tests for RD72 measurement intake (#156 + #172 ABC units)."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from decimal import Decimal
from pathlib import Path

from tools.qa.rd72_measurement_check import diagnose, main
from tools.qa.rd72_measurement_fields import SCHEMA, looks_private_identifier
from tools.qa.rd72_measurement_input import MeasurementInputError, parse_record_text, read_bounded_file

ROOT = Path(__file__).resolve().parents[2]
BLANK = ROOT / "tools" / "qa" / "rd72" / "measurement.blank.json"
CLI = [sys.executable, "-B", "-m", "tools.qa.rd72_measurement_check"]
ABC_DETAIL = "A:N B:N/(m/s) C:N/(m/s)^2; speed unit m/s"
ABC_DETAIL_KMH = "A:N B:N/(km/h) C:N/(km/h)^2; speed unit km/h"
ABC_DETAIL_MPH = "A:N B:N/(mph) C:N/(mph)^2; speed unit mph"
ABC_DETAIL_CN = "A:N B:N/(m/s) C:N/(m/s)^2; 速度单位 m/s"
# Windows #172 false-pass observed_detail strings (must reject_structure / exit 1).
ABC_FALSE_PASS_DETAILS = (
    "A:x B:y C:z speed unit m/s",
    "A:N B:N/(km/h) C:N/(km/h)^2 speed unit m/s",
    "A:N A:kg B:N/(m/s) C:N/(m/s)^2 speed unit m/s",
    "A:kg B:kg C:kg speed unit m/suffix",
)
# #178: duplicate speed-IV declarations must not keep only the first match.
ABC_DUP_SPEED_IV = "A:N B:N/(m/s) C:N/(m/s)^2 speed unit m/s; speed unit km/h"
# #141 / RD72-G155: wrong or multiple IV unit declarations (must structural-reject).
ABC_G155_REJECT_DETAILS = (
    "A:N B:N/(m/s) C:N/(m/s)^2; speed unit m/s^2",
    "A:N B:N/(m/s) C:N/(m/s)^2; speed unit M/S",
    "A:N B:N/(m/s) C:N/(m/s)^2; speed unit m/s; speed unit kg",
    "A:N B:N/(m/s) C:N/(m/s)^2; speed unit xm/s",
    "A:N B:N/(m/s) C:N/(m/s)^2; speed unit m/sx",
    "A:N B:N/(m/s) C:N/(m/s)^2; speed unit m/s; speed unit unknown",
)
# Windows absolute path with forward slash (#141); must redact like backslash/Unix/UNC.
WIN_SLASH_RECORD_ID = "Q:/synth-lab/redacted/fiction.txt"


def _base(**overrides):
    record = {
        "schema": SCHEMA,
        "record_id": "synth-review-001",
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
        "intended_use": "engineering_review",
        "notes": "temporary synthetic; not real lab data",
    }
    record.update(overrides)
    return record


def _control(**overrides):
    """Issue #156 Windows minimal control (synthetic self-test only)."""
    return _base(
        source_category="road_measurement",
        surface_or_drum="flat_road",
        observed_unit="1",
        observed_quantity=0.011,
        surface_description="synthetic",
        test_speed=60,
        **overrides,
    )


def _child_pipe_encoding(env: dict | None = None) -> str:
    """Encoding the child process uses for stdout/stderr pipes (not the parent locale alone)."""
    import locale

    environ = os.environ if env is None else env
    forced = environ.get("PYTHONIOENCODING")
    if forced:
        return forced.split(":", 1)[0] or "utf-8"
    return locale.getpreferredencoding(False) or "utf-8"


def _run_cli(path: Path, *, env: dict | None = None) -> tuple[int, str, str]:
    """Run CLI; decode pipes with the child process encoding (bytes in, no text=True)."""
    child_env = os.environ.copy() if env is None else dict(env)
    proc = subprocess.run(
        CLI + ["--input", str(path)],
        cwd=ROOT,
        capture_output=True,
        env=child_env,
        check=False,
    )
    encoding = _child_pipe_encoding(child_env)
    out = proc.stdout.decode(encoding)
    err = proc.stderr.decode(encoding)
    return proc.returncode, out, err


def _write(tmp: Path, name: str, payload) -> Path:
    path = tmp / name
    if isinstance(payload, (dict, list)):
        path.write_text(json.dumps(payload), encoding="utf-8")
    else:
        path.write_text(payload, encoding="utf-8")
    return path


class MeasurementCheckTests(unittest.TestCase):
    def test_blank_and_whitespace_identity_not_complete(self):
        blank = parse_record_text(BLANK.read_text(encoding="utf-8"))
        report = diagnose(blank)
        self.assertEqual(report["verdict"], "reject_structure")
        report = diagnose(_base(record_id="", source_locator="  ", tire_identity="   "))
        self.assertIn("record_id", report["missing_fields"])
        self.assertIn("tire_identity", report["missing_fields"])
        self.assertNotEqual(report["verdict"], "pending_engineer_review")

    def test_array_only_for_abc_tuple(self):
        with self.assertRaises(MeasurementInputError):
            parse_record_text(json.dumps(_base(observed_quantity=[1, 2, 3], observed_unit="N")))
        ok = diagnose(_base(
            source_category="vehicle_coastdown_poly",
            test_type="coastdown_poly_ABC",
            surface_or_drum="flat_road",
            surface_description="track",
            observed_quantity=[100.0, 0.5, 0.3],
            observed_unit="ABC_tuple",
            observed_detail=ABC_DETAIL,
        ))
        self.assertFalse(ok["pilot_write_approved"])
        self.assertNotEqual(ok["verdict"], "reject_structure")

    def test_coastdown_without_abc_speed_units_rejected(self):
        report = diagnose(_base(
            source_category="vehicle_coastdown_poly",
            test_type="coastdown_poly_ABC",
            surface_or_drum="flat_road",
            surface_description="synthetic",
            observed_quantity=[100, 0.5, 0.3],
            observed_unit="ABC_tuple",
            observed_detail="x",
        ))
        self.assertEqual(report["verdict"], "reject_structure")
        self.assertTrue(any("A/B/C" in c or "force" in c for c in report["contradictions"]))

    def _abc_poly(self, detail: str):
        return _base(
            source_category="vehicle_coastdown_poly",
            test_type="coastdown_poly_ABC",
            surface_or_drum="flat_road",
            surface_description="synthetic",
            observed_quantity=[100, 0.5, 0.3],
            observed_unit="ABC_tuple",
            observed_detail=detail,
        )

    def test_abc_self_consistent_ms_and_kmh_families_accepted(self):
        for detail in (ABC_DETAIL, ABC_DETAIL_KMH, ABC_DETAIL_MPH, ABC_DETAIL_CN):
            report = diagnose(self._abc_poly(detail))
            self.assertNotEqual(report["verdict"], "reject_structure", detail)
            self.assertFalse(report["pilot_write_approved"])

    def test_abc_windows_false_pass_details_rejected(self):
        for detail in ABC_FALSE_PASS_DETAILS:
            report = diagnose(self._abc_poly(detail))
            self.assertEqual(report["verdict"], "reject_structure", detail)
            self.assertTrue(report["contradictions"], detail)
            joined = " ".join(report["contradictions"])
            self.assertNotIn(detail, joined)

    def test_abc_duplicate_speed_unit_rejected(self):
        report = diagnose(self._abc_poly(ABC_DUP_SPEED_IV))
        self.assertEqual(report["verdict"], "reject_structure")
        self.assertTrue(report["contradictions"])
        # Case-changed dimension tokens also reject.
        report_case = diagnose(self._abc_poly(
            "A:N B:N/(M/S) C:N/(M/S)^2 speed unit m/s"
        ))
        self.assertEqual(report_case["verdict"], "reject_structure")

    def test_abc_g155_wrong_and_multiple_iv_units_rejected(self):
        """#141: m/s^2, M/S, and extra kg declarations must structural-reject."""
        for detail in ABC_G155_REJECT_DETAILS:
            report = diagnose(self._abc_poly(detail))
            self.assertEqual(report["verdict"], "reject_structure", detail)
            self.assertTrue(report["contradictions"], detail)
            joined = " ".join(report["contradictions"])
            self.assertNotIn(detail, joined)
            self.assertFalse(report["pilot_write_approved"])

    def test_abc_iv_independent_of_test_speed_unit(self):
        """Independent-variable family may differ from test_speed_unit; no conversion."""
        report = diagnose(self._abc_poly(ABC_DETAIL))  # IV m/s, test_speed km/h
        self.assertNotEqual(report["verdict"], "reject_structure")
        self.assertFalse(report["pilot_write_approved"])

    def test_windows_forward_slash_record_id_redacted(self):
        """#141: Q:/... is a Windows absolute path; redact to null, never echo."""
        self.assertTrue(looks_private_identifier(WIN_SLASH_RECORD_ID))
        report = diagnose(_control(record_id=WIN_SLASH_RECORD_ID))
        self.assertIsNone(report["record_id"])
        self.assertFalse(report["pilot_write_approved"])
        # Existing shapes still private; legal ids / URLs must not false-positive on s:/.
        for private in (
            r"Q:\synth-lab\redacted\fiction.txt",
            "/home/secret/private/rec-id",
            r"\\server\share\id",
            "C:/Windows/System32/synth",
        ):
            self.assertTrue(looks_private_identifier(private), private)
        for legal in (
            "synth-review-001",
            "https://example.com/a",
            "https://example.com/path/s:/not-a-drive",
            "ftp://host/path",
            "notes-without-path",
            "id:s:/not-windows-root",
        ):
            self.assertFalse(looks_private_identifier(legal), legal)
            keep = diagnose(_control(record_id=legal))
            self.assertEqual(keep["record_id"], legal, legal)

    def test_negative_load_pressure_speed(self):
        for kwargs, needle in (
            ({"vertical_force_per_tire": -4.0}, "vertical_force"),
            ({"inflation_pressure": -100.0}, "inflation_pressure"),
            ({"test_speed": -60.0}, "test_speed"),
        ):
            report = diagnose(_base(**kwargs))
            self.assertEqual(report["verdict"], "reject_structure")
            self.assertTrue(any(needle in c for c in report["contradictions"]))

    def test_ms_speed_not_rounded_to_pilot(self):
        """#178: long m/s literal must not Decimal-round into pilot 60 km/h."""
        text = json.dumps(self._abc_poly(ABC_DETAIL))
        text = text.replace('"test_speed_unit": "km/h"', '"test_speed_unit": "m/s"')
        text = text.replace('"test_speed": 60.0', '"test_speed": 16.66666666666666666666666666667')
        text = text.replace('"test_speed": 60', '"test_speed": 16.66666666666666666666666666667')
        rec = parse_record_text(text)
        self.assertEqual(rec["test_speed_unit"], "m/s")
        report = diagnose(rec)
        self.assertTrue(any(
            "pilot" in g and "16.66666666666666666666666666667" in g
            for g in report["condition_gaps"]
        ))
        high = diagnose(_base(test_speed=Decimal("60.001"), test_speed_unit="km/h"))
        low = diagnose(_base(test_speed=Decimal("59.999"), test_speed_unit="km/h"))
        self.assertTrue(any("pilot" in g for g in high["condition_gaps"]))
        self.assertTrue(any("pilot" in g for g in low["condition_gaps"]))
        exact = diagnose(_base(test_speed=Decimal("60"), test_speed_unit="km/h"))
        self.assertFalse(any("pilot" in g for g in exact["condition_gaps"]))

    def test_ascii_encoding_with_chinese_record_id(self):
        env = os.environ.copy()
        env.pop("PYTHONUTF8", None)
        env["PYTHONIOENCODING"] = "ascii"
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            path = _write(tmp_path, "zh.json", _base(record_id="合成记录甲"))
            result = subprocess.run(
                CLI + ["--input", str(path)],
                cwd=ROOT, capture_output=True, env=env,
            )
            self.assertEqual(result.stderr, b"")
            self.assertTrue(result.stdout.isascii())
            body = json.loads(result.stdout.decode("ascii"))
            self.assertTrue(body["ok"])
            self.assertIn(result.returncode, {0, 3})
            # Missing file still JSON under ascii.
            missing = subprocess.run(
                CLI + ["--input", str(tmp_path / "synthetic-private-missing.json")],
                cwd=ROOT, capture_output=True, env=env,
            )
            self.assertEqual(missing.returncode, 2)
            self.assertEqual(missing.stderr, b"")
            err = json.loads(missing.stdout.decode("ascii"))
            self.assertEqual(err["error"], "cannot_read_input")
            # Basename-only label is allowed; host directories must not appear.
            self.assertNotIn(str(tmp_path), missing.stdout.decode("ascii"))
            self.assertNotIn("/data1/", missing.stdout.decode("ascii"))

    def test_speed_any_difference_visible(self):
        report = diagnose(_base(test_speed=Decimal("60.04"), test_speed_unit="km/h"))
        self.assertTrue(any("60.04" in g and "60 km/h" in g for g in report["condition_gaps"]))
        self.assertEqual(report["verdict"], "condition_gaps_for_review")

    def test_speed_literal_not_float_crushed(self):
        raw = json.dumps(_control())
        raw = raw.replace('"test_speed": 60', '"test_speed": 60.00000000000000000001')
        rec = parse_record_text(raw)
        self.assertEqual(rec["test_speed"], Decimal("60.00000000000000000001"))
        report = diagnose(rec)
        self.assertTrue(any("60.00000000000000000001" in g for g in report["condition_gaps"]))
        self.assertNotEqual(report["verdict"], "pending_engineer_review")

    def test_unknown_control_visible(self):
        report = diagnose(_base(inflation_control="unknown", thermal_steady_state="unknown"))
        self.assertIn("inflation_control is unknown", report["uncertainties"])
        self.assertIn("thermal_steady_state is unknown", report["uncertainties"])

    def test_intended_use_calibration_and_holdout_separate(self):
        for use in ("calibration", "holdout"):
            report = diagnose(_control(intended_use=use))
            self.assertEqual(report["intended_use"], use)
            self.assertTrue(any("exclusive" in g for g in report["condition_gaps"]))
        with self.assertRaises(MeasurementInputError) as ctx:
            parse_record_text(json.dumps(_control(intended_use="calibration_holdout")))
        self.assertIn("ambiguous legacy", str(ctx.exception))
        self.assertNotIn("mapped", str(ctx.exception).lower())

    def test_steady_force_watt_not_direct_match(self):
        report = diagnose(_base(test_type="steady_force", observed_unit="W", observed_quantity=120.0))
        self.assertTrue(any("power" in g.lower() for g in report["condition_gaps"]))
        self.assertNotEqual(report["verdict"], "reject_structure")

    def test_bounded_read_cli_bytes_and_oversize(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rec.json"
            path.write_text(json.dumps(_base()), encoding="utf-8")
            data, nbytes = read_bounded_file(path)
            self.assertEqual(nbytes, len(data))
            self.assertEqual(main(["--input", str(path)]), 3)  # drum condition gap
            huge = Path(tmp) / "huge.json"
            huge.write_bytes(b"{" + (b"0" * 70_000) + b"}")
            self.assertEqual(main(["--input", str(huge)]), 1)

    def test_overflow_and_unknown_keys_controlled(self):
        with self.assertRaises(MeasurementInputError):
            parse_record_text(json.dumps(_base(test_speed=10**309)))
        with self.assertRaises(MeasurementInputError) as ctx:
            parse_record_text(json.dumps(_base() | {"evil_key": 1}))
        self.assertNotIn("evil_key", str(ctx.exception))
        huge_digits = json.dumps(_base(test_speed=0)).replace(
            '"test_speed": 0', '"test_speed": ' + ("9" * 4501)
        )
        with self.assertRaises(MeasurementInputError) as big:
            parse_record_text(huge_digits)
        msg = str(big.exception).lower()
        self.assertTrue("bound" in msg or "overflow" in msg, msg)

    def test_cli_blank_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "blank.json"
            path.write_text(BLANK.read_text(encoding="utf-8"), encoding="utf-8")
            self.assertEqual(main(["--input", str(path)]), 1)

    def test_cli_subprocess_control_blank_counterexamples_privacy(self):
        with tempfile.TemporaryDirectory() as tmp_name:
            tmp = Path(tmp_name)
            control = _write(tmp, "control.json", _control())
            code, out, err = _run_cli(control)
            self.assertEqual(code, 0, out + err)
            payload = json.loads(out)
            self.assertTrue(payload["ok"])
            self.assertFalse(payload["report"]["pilot_write_approved"])
            self.assertEqual(payload["report"]["verdict"], "pending_engineer_review")
            self.assertNotIn(str(control), out + err)

            blank = _write(tmp, "blank.json", BLANK.read_text(encoding="utf-8"))
            code, out, err = _run_cli(blank)
            self.assertEqual(code, 1, out + err)

            poly = _write(tmp, "poly.json", _base(
                source_category="vehicle_coastdown_poly",
                test_type="coastdown_poly_ABC",
                surface_or_drum="flat_road",
                surface_description="synthetic",
                observed_quantity=[100, 0.5, 0.3],
                observed_unit="ABC_tuple",
                observed_detail="x",
            ))
            code, out, err = _run_cli(poly)
            self.assertEqual(code, 1, out + err)
            self.assertIn("A/B/C", out)

            private = "/home/secret/private/rec-id"
            path_rec = _write(tmp, "private.json", _control(record_id=private))
            code, out, err = _run_cli(path_rec)
            self.assertEqual(code, 0, out + err)
            self.assertNotIn(private, out)
            self.assertNotIn("/home/secret", out + err)
            self.assertNotIn(str(path_rec.resolve()), out + err)
            self.assertFalse(json.loads(out)["report"]["pilot_write_approved"])

            literal = json.dumps(_control()).replace(
                '"test_speed": 60', '"test_speed": 60.00000000000000000001'
            )
            lit_path = _write(tmp, "literal.json", literal)
            code, out, err = _run_cli(lit_path)
            self.assertEqual(code, 3, out + err)
            self.assertIn("60.00000000000000000001", out)

            legacy = _write(tmp, "legacy.json", _control(intended_use="calibration_holdout"))
            code, out, err = _run_cli(legacy)
            self.assertEqual(code, 1, out + err)
            self.assertIn("ambiguous legacy", out)

            for use in ("calibration", "holdout"):
                path = _write(tmp, f"{use}.json", _control(intended_use=use))
                code, out, err = _run_cli(path)
                self.assertEqual(code, 3, out + err)
                self.assertIn(use, out)
                self.assertFalse(json.loads(out)["report"]["pilot_write_approved"])

            # #172: legitimate m/s, km/h, mph families accept; four Windows false-passes reject.
            for name, detail in (
                ("abc_ms.json", ABC_DETAIL),
                ("abc_kmh.json", ABC_DETAIL_KMH),
                ("abc_mph.json", ABC_DETAIL_MPH),
                ("abc_cn.json", ABC_DETAIL_CN),
            ):
                path = _write(tmp, name, self._abc_poly(detail))
                code, out, err = _run_cli(path)
                self.assertEqual(code, 0, out + err)
                payload = json.loads(out)
                self.assertEqual(payload["report"]["verdict"], "pending_engineer_review")
                self.assertFalse(payload["report"]["pilot_write_approved"])

            for idx, detail in enumerate(ABC_FALSE_PASS_DETAILS):
                path = _write(tmp, f"abc_false_{idx}.json", self._abc_poly(detail))
                code, out, err = _run_cli(path)
                self.assertEqual(code, 1, f"{detail!r}: {out}{err}")
                payload = json.loads(out)
                self.assertEqual(payload["report"]["verdict"], "reject_structure")
                self.assertNotIn(detail, out)
                self.assertNotIn(str(path), out + err)

            # #141 / G155: wrong IV units and Windows forward-slash record_id.
            for idx, detail in enumerate(ABC_G155_REJECT_DETAILS[:3]):
                path = _write(tmp, f"abc_g155_{idx}.json", self._abc_poly(detail))
                code, out, err = _run_cli(path)
                self.assertEqual(code, 1, f"{detail!r}: {out}{err}")
                payload = json.loads(out)
                self.assertEqual(payload["report"]["verdict"], "reject_structure")
                self.assertNotIn(detail, out + err)

            win_path = _write(tmp, "win_slash.json", _control(record_id=WIN_SLASH_RECORD_ID))
            code, out, err = _run_cli(win_path)
            self.assertEqual(code, 0, out + err)
            payload = json.loads(out)
            self.assertIsNone(payload["report"]["record_id"])
            self.assertNotIn(WIN_SLASH_RECORD_ID, out + err)
            self.assertNotIn("Q:/synth-lab", out + err)
            self.assertFalse(payload["report"]["pilot_write_approved"])

            # URL / legal id controls must not be corrupted by naive s:/ matching.
            for name, rid in (
                ("url_https.json", "https://example.com/a"),
                ("legal_id.json", "synth-review-001"),
            ):
                path = _write(tmp, name, _control(record_id=rid))
                code, out, err = _run_cli(path)
                self.assertEqual(code, 0, out + err)
                payload = json.loads(out)
                self.assertEqual(payload["report"]["record_id"], rid)
                self.assertNotIn(WIN_SLASH_RECORD_ID, out + err)

            # Chinese synthetic identity under ASCII-restricted stdout still parses.
            zh = _write(tmp, "zh.json", self._abc_poly(ABC_DETAIL) | {
                "record_id": "合成-复核-001",
                "tire_identity": "轮胎代号-合成",
                "notes": "临时合成；非真实试验",
            })
            code, out, err = _run_cli(zh)
            self.assertEqual(code, 0, out + err)
            json.loads(out.encode("ascii", errors="replace").decode("ascii"))
            self.assertNotIn(str(zh.resolve()), out + err)

    def test_cli_pipe_decoding_matches_child_encoding_matrix(self):
        """Decode subprocess pipes with the child's encoding across default/utf-8/gbk/ascii."""
        encodings = ("utf-8", "ascii", "gbk")
        for enc in encodings:
            with self.subTest(encoding=enc):
                env = os.environ.copy()
                env.pop("PYTHONUTF8", None)
                env["PYTHONIOENCODING"] = enc
                # Non-ASCII directory name must not break pipe decoding or privacy checks.
                with tempfile.TemporaryDirectory(prefix="预检目录_") as tmp_name:
                    tmp = Path(tmp_name)
                    path = _write(tmp, "控制.json", _control(record_id="合成记录甲"))
                    code, out, err = _run_cli(path, env=env)
                    self.assertEqual(err, "")
                    self.assertIn(code, {0, 3})
                    payload = json.loads(out)
                    self.assertTrue(payload["ok"])
                    self.assertIsInstance(payload["report"]["verdict"], str)
                    self.assertNotIn(str(tmp), out)
                    missing = _run_cli(tmp / "不存在.json", env=env)
                    self.assertEqual(missing[0], 2)
                    err_body = json.loads(missing[1])
                    self.assertEqual(err_body["error"], "cannot_read_input")
                    self.assertNotIn(str(tmp), missing[1] + missing[2])

    def test_main_stdout_redacts_without_subprocess(self):
        with tempfile.TemporaryDirectory() as tmp_name:
            path = Path(tmp_name) / "rec.json"
            secret = "/var/private/abs-path-id"
            path.write_text(json.dumps(_control(record_id=secret)), encoding="utf-8")
            buf, err = io.StringIO(), io.StringIO()
            with redirect_stdout(buf), redirect_stderr(err):
                code = main(["--input", str(path)])
            text = buf.getvalue() + err.getvalue()
            self.assertEqual(code, 0)
            self.assertNotIn(secret, text)
            self.assertIsNone(json.loads(buf.getvalue())["report"]["record_id"])


if __name__ == "__main__":
    unittest.main()
