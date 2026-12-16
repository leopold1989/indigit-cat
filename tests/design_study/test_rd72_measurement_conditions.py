"""Synthetic checks for impossible ambient temperature, zero load/pressure, and negative ratios.

Uses the #208 _control() sample. Does not change published inputs, formulas, or schema.
Stdlib only. No pilot write, native run, or private original.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal, localcontext
from pathlib import Path

from tests.design_study.test_rd72_measurement_check import ABC_DETAIL, _base, _control, _run_cli
from tools.qa.rd72_measurement_check import diagnose
from tools.qa.rd72_measurement_input import parse_record_text

ROOT = Path(__file__).resolve().parents[2]
INTAKE = ROOT / "tools" / "qa" / "rd72" / "MEASUREMENT_INTAKE.md"
QA = ROOT / "tools" / "qa"


def _replace(raw: str, key: str, literal: str) -> str:
    needle = f'"{key}": '
    start = raw.find(needle)
    if start < 0:
        raise AssertionError(f"missing {key}")
    value_at = start + len(needle)
    end = value_at
    while end < len(raw) and raw[end] not in ",}":
        end += 1
    if end == value_at:
        raise AssertionError(f"empty value for {key}")
    return raw[:value_at] + literal + raw[end:]


def _assigned(**fields):
    """_control() sample with fields replaced after construction (one field at a time)."""
    record = _control()
    record.update(fields)
    return record


def _control_json(replacements: dict[str, str] | None = None, **overrides) -> str:
    raw = json.dumps(_assigned(**overrides))
    for key, literal in (replacements or {}).items():
        raw = _replace(raw, key, literal)
    return raw


def _cli(raw: str, *, hostile: bool = False) -> tuple[int, str, str, bytes, bytes]:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "record.json"
        path.write_text(raw, encoding="utf-8")
        before = path.read_bytes()
        if hostile:
            # Same prec/Emax/Emin as the numbers receipt. Traps stay off: this is the CLI entry.
            script = (
                "import sys\n"
                "from decimal import getcontext\n"
                "getcontext().prec = 9\n"
                "getcontext().Emax = 20\n"
                "getcontext().Emin = -1\n"
                "from tools.qa.rd72_measurement_check import main\n"
                "raise SystemExit(main(['--input', sys.argv[1]]))\n"
            )
            proc = subprocess.run(
                [sys.executable, "-B", "-c", script, str(path)],
                cwd=ROOT,
                capture_output=True,
                check=False,
            )
            code, out, err = proc.returncode, proc.stdout.decode(), proc.stderr.decode()
        else:
            code, out, err = _run_cli(path)
        after = path.read_bytes()
    return code, out, err, before, after


def _joined(report: dict) -> str:
    return "\n".join(report["contradictions"] + report["condition_gaps"] + report["uncertainties"])


class MeasurementConditionTests(unittest.TestCase):
    def assert_cli(self, raw: str, code: int, verdict: str) -> dict:
        exit_code, out, err, before, after = _cli(raw)
        self.assertEqual(err, "")
        self.assertTrue(out.isascii())
        self.assertEqual(before, after)
        self.assertEqual(before, raw.encode("utf-8"))
        self.assertEqual(hashlib.sha256(before).hexdigest(), hashlib.sha256(after).hexdigest())
        body = json.loads(out)
        self.assertTrue(body["ok"])
        report = body["report"]
        self.assertFalse(report["pilot_write_approved"])
        self.assertEqual(exit_code, code, out)
        self.assertEqual(report["verdict"], verdict)
        self.assertNotIn("/data1/", out)
        return report

    def test_control_and_four_single_field_counterexamples(self):
        unchanged = self.assert_cli(json.dumps(_assigned()), 0, "pending_engineer_review")
        self.assertEqual(unchanged["condition_gaps"], [])
        self.assertEqual(unchanged["contradictions"], [])

        cold = self.assert_cli(
            json.dumps(_assigned(ambient_temperature_C=-280)), 1, "reject_structure",
        )
        self.assertIn(
            "ambient_temperature_C -280 C is below -273.15 C",
            "\n".join(cold["contradictions"]),
        )
        self.assertEqual(cold["condition_gaps"], [])

        load = self.assert_cli(
            json.dumps(_assigned(vertical_force_per_tire=0)), 3, "condition_gaps_for_review",
        )
        self.assertEqual(load["contradictions"], [])
        self.assertIn("vertical_force_per_tire 0 N is zero and cannot be a ratio denominator", _joined(load))
        self.assertIn("original value and unit retained", _joined(load))

        pressure = self.assert_cli(
            json.dumps(_assigned(inflation_pressure=0)), 3, "condition_gaps_for_review",
        )
        self.assertEqual(pressure["contradictions"], [])
        self.assertIn("inflation_pressure 0 kPa is zero", _joined(pressure))
        self.assertIn("pressure basis is not stated and is not inferred", _joined(pressure))

        ratio = self.assert_cli(
            json.dumps(_assigned(observed_quantity=-0.011)), 3, "condition_gaps_for_review",
        )
        self.assertEqual(ratio["contradictions"], [])
        self.assertIn(
            "observed_quantity -0.011 observed_unit 1 is a negative resistance ratio",
            _joined(ratio),
        )
        self.assertIn("sign definition needs review; record retained", _joined(ratio))

    def test_direct_control_assignment_matches_cli(self):
        """The Windows probe assigned one field on _control() and called the checker."""
        cold = diagnose(_assigned(ambient_temperature_C=-280))
        self.assertEqual(cold["verdict"], "reject_structure")
        self.assertFalse(cold["pilot_write_approved"])
        zero_load = diagnose(_assigned(vertical_force_per_tire=0))
        self.assertEqual(zero_load["verdict"], "condition_gaps_for_review")
        zero_pressure = diagnose(_assigned(inflation_pressure=0))
        self.assertEqual(zero_pressure["verdict"], "condition_gaps_for_review")
        negative = diagnose(_assigned(observed_quantity=-0.011))
        self.assertEqual(negative["verdict"], "condition_gaps_for_review")
        normal = diagnose(_assigned())
        self.assertEqual(normal["verdict"], "pending_engineer_review")
        self.assertEqual(normal["condition_gaps"], [])

    def test_celsius_bound_is_exact_decimal_not_float(self):
        bound = self.assert_cli(
            _control_json({"ambient_temperature_C": "-273.15"}), 3, "condition_gaps_for_review",
        )
        self.assertEqual(bound["contradictions"], [])
        self.assertIn("ambient_temperature_C -273.15 C equals -273.15 C", _joined(bound))
        self.assertIn("no comfort band and no tire-temperature threshold", _joined(bound))

        trailed = self.assert_cli(
            _control_json({"ambient_temperature_C": "-273.150"}), 3, "condition_gaps_for_review",
        )
        self.assertIn("ambient_temperature_C -273.150 C equals -273.15 C", _joined(trailed))
        self.assertEqual(trailed["contradictions"], [])

        scientific_raw = _control_json({"ambient_temperature_C": "-2.7315E+2"})
        scientific_value = parse_record_text(scientific_raw)["ambient_temperature_C"]
        self.assertEqual(scientific_value, Decimal("-273.15"))
        self.assertNotIsInstance(scientific_value, float)
        scientific = self.assert_cli(scientific_raw, 3, "condition_gaps_for_review")
        self.assertIn("equals -273.15 C", _joined(scientific))
        self.assertNotIn("impossible ambient", _joined(scientific))

        below_literal = "-273.15000000000000000001"
        self.assertEqual(float(below_literal), -273.15)
        self.assertEqual(Decimal(str(float(below_literal))), Decimal("-273.15"))
        parsed = parse_record_text(_control_json({"ambient_temperature_C": below_literal}))
        self.assertEqual(parsed["ambient_temperature_C"], Decimal(below_literal))
        self.assertLess(parsed["ambient_temperature_C"], Decimal("-273.15"))
        with localcontext() as ctx:
            ctx.prec = 1
            in_process = diagnose(parsed)
        self.assertEqual(in_process["verdict"], "reject_structure")
        self.assertIn(below_literal, "\n".join(in_process["contradictions"]))
        below = self.assert_cli(
            _control_json({"ambient_temperature_C": below_literal}), 1, "reject_structure",
        )
        self.assertIn(below_literal, "\n".join(below["contradictions"]))
        self.assertIn("source decimal compared, not float", _joined(below))

        above_literal = "-273.14999999999999999999"
        self.assertEqual(float(above_literal), -273.15)
        above = self.assert_cli(
            _control_json({"ambient_temperature_C": above_literal}), 0, "pending_engineer_review",
        )
        self.assertNotIn("273.14999999999999999999", _joined(above))
        self.assertNotIn("impossible ambient", _joined(above))
        self.assertNotIn("absolute-zero", _joined(above))

        # In-memory binary float is not the source decimal, even when its repr looks exact.
        floated = diagnose(_assigned(ambient_temperature_C=-273.15))
        self.assertEqual(floated["verdict"], "pending_engineer_review")
        self.assertNotIn("absolute-zero", _joined(floated))
        self.assertNotIn("impossible ambient", _joined(floated))

    def test_nearby_and_ordinary_temperatures_have_no_comfort_band(self):
        for literal in ("-273", "-273.0", "-40", "0", "-0", "25", "80", "200.5"):
            report = self.assert_cli(
                _control_json({"ambient_temperature_C": literal}), 0, "pending_engineer_review",
            )
            self.assertEqual(report["contradictions"], [], literal)
            self.assertEqual(report["condition_gaps"], [], literal)

    def _normalized_zero(self, key: str, literal: str, unit: str, phrase: str) -> None:
        """File bytes keep the spelling. The parser normalizes a zero exponent and keeps the sign."""
        raw = _control_json({key: literal})
        self.assertIn(f'"{key}": {literal}', raw)
        number = parse_record_text(raw)[key]
        sign = 1 if literal.startswith("-") else 0
        self.assertIsInstance(number, Decimal)
        self.assertEqual(number.as_tuple().digits, (0,))
        self.assertEqual(number.as_tuple().exponent, 0)
        self.assertEqual(number.as_tuple().sign, sign)
        report = self.assert_cli(raw, 3, "condition_gaps_for_review")
        self._zero_text(report, key, unit, phrase, number, raw, literal)
        code, out, err, before, after = _cli(raw, hostile=True)
        self.assertEqual(err, "")
        self.assertEqual(before, after)
        self.assertEqual(before, raw.encode("utf-8"))
        self.assertEqual(hashlib.sha256(before).hexdigest(), hashlib.sha256(after).hexdigest())
        self.assertEqual(code, 3)
        body = json.loads(out)
        self.assertTrue(body["ok"])
        self.assertEqual(body["report"]["verdict"], "condition_gaps_for_review")
        self.assertFalse(body["report"]["pilot_write_approved"])
        self._zero_text(body["report"], key, unit, phrase, number, raw, literal)

    def _zero_text(self, report: dict, key: str, unit: str, phrase: str, number: Decimal, raw: str, literal: str) -> None:
        text = _joined(report)
        shown = str(number)
        self.assertIn(key, text)
        self.assertIn(unit, text)
        self.assertIn(phrase, text)
        self.assertIn(f"{key} {shown} {unit}", text)
        self.assertNotIn("non-negative", text)
        self.assertNotIn(raw, text)
        if literal != shown:
            self.assertNotIn(literal, text)

    def test_negative_zero_missing_and_tiny_positive(self):
        self._normalized_zero("vertical_force_per_tire", "-0", "N", "cannot be a ratio denominator")
        self._normalized_zero("vertical_force_per_tire", "0E-20", "N", "cannot be a ratio denominator")
        self._normalized_zero(
            "inflation_pressure", "-0.0", "kPa", "pressure basis is not stated and is not inferred",
        )
        self._normalized_zero(
            "inflation_pressure", "0.000", "kPa", "pressure basis is not stated and is not inferred",
        )

        for key, literal in (
            ("vertical_force_per_tire", "1E-30"),
            ("inflation_pressure", "0.00000000000000000001"),
            ("observed_quantity", "1E-30"),
            ("observed_quantity", "-0"),
            ("observed_quantity", "-0.0"),
        ):
            raw = _control_json({key: literal})
            number = parse_record_text(raw)[key]
            report = self.assert_cli(raw, 0, "pending_engineer_review")
            self.assertNotIn("ratio denominator", _joined(report), literal)
            self.assertNotIn("pressure basis", _joined(report), literal)
            self.assertNotIn("negative resistance ratio", _joined(report), literal)
            self.assertIsInstance(number, Decimal)
            if literal in {"-0", "-0.0"}:
                self.assertEqual(number.as_tuple().sign, 1, literal)
                self.assertEqual(number.as_tuple().digits, (0,), literal)
                self.assertEqual(number.as_tuple().exponent, 0, literal)
            else:
                self.assertEqual(number.as_tuple().sign, 0, literal)
                self.assertNotEqual(number.as_tuple().digits, (0,), literal)
                self.assertGreater(number, 0, literal)
            self.assertFalse(any(
                key in item and "is zero" in item
                for item in report["contradictions"] + report["condition_gaps"]
            ), literal)

        for key, banned in (
            ("ambient_temperature_C", ("below -273.15", "equals -273.15", "is zero")),
            ("vertical_force_per_tire", ("ratio denominator", "is zero")),
            ("inflation_pressure", ("pressure basis", "is zero")),
            ("observed_quantity", ("negative resistance ratio", "is zero")),
        ):
            raw = _control_json({key: "null"})
            self.assertIsNone(parse_record_text(raw)[key])
            report = self.assert_cli(raw, 3, "gaps_for_review")
            self.assertIn(key, report["missing_fields"])
            text = _joined(report)
            for phrase in banned:
                self.assertNotIn(phrase, text, key)
            self.assertFalse(any(
                key in item and "is zero" in item
                for item in report["contradictions"] + report["condition_gaps"]
            ), key)

    def test_signed_force_moment_deceleration_and_polynomial_not_ratio_errors(self):
        signed = (
            {"observed_unit": "N", "observed_quantity": -12.5},
            {"observed_unit": "lbf", "observed_quantity": -12.5},
            {"test_type": "steady_torque", "observed_unit": "Nm", "observed_quantity": -3},
            {"test_type": "deceleration", "observed_unit": "m/s^2", "observed_quantity": -0.2},
            {"test_type": "power", "observed_unit": "W", "observed_quantity": -10},
        )
        for overrides in signed:
            report = self.assert_cli(json.dumps(_assigned(**overrides)), 0, "pending_engineer_review")
            self.assertNotIn("negative resistance ratio", _joined(report), overrides)
            self.assertNotIn("abs", _joined(report).lower(), overrides)

        poly = _base(
            source_category="vehicle_coastdown_poly",
            test_type="coastdown_poly_ABC",
            surface_or_drum="flat_road",
            surface_description="synthetic",
            observed_quantity=[-100, -0.5, 0.3],
            observed_unit="ABC_tuple",
            observed_detail=ABC_DETAIL,
        )
        report = self.assert_cli(json.dumps(poly), 0, "pending_engineer_review")
        self.assertNotIn("negative resistance ratio", _joined(report))
        stored = parse_record_text(json.dumps(poly))
        self.assertEqual(stored["observed_quantity"][0], Decimal("-100"))
        self.assertLess(stored["observed_quantity"][1], 0)

        component = self.assert_cli(
            json.dumps(_assigned(test_type="other", observed_unit="N_const", observed_quantity=-5)),
            3,
            "condition_gaps_for_review",
        )
        self.assertNotIn("negative resistance ratio", _joined(component))
        self.assertIn("A/B/C", _joined(component))

        nk = self.assert_cli(
            _control_json({"observed_quantity": "-0.011"}, observed_unit="N/kN"),
            3,
            "condition_gaps_for_review",
        )
        self.assertIn("observed_unit N/kN is a negative resistance ratio", _joined(nk))
        self.assertIn("report-type RRC", _joined(nk))

    def test_prior_negative_load_pressure_and_speed_rules_unchanged(self):
        load = self.assert_cli(
            _control_json({"vertical_force_per_tire": "-4"}), 1, "reject_structure",
        )
        self.assertTrue(any("vertical_force" in item and "non-negative" in item for item in load["contradictions"]))
        self.assertNotIn("ratio denominator", _joined(load))
        pressure = self.assert_cli(
            _control_json({"inflation_pressure": "-100"}), 1, "reject_structure",
        )
        self.assertTrue(any("inflation_pressure" in item and "non-negative" in item for item in pressure["contradictions"]))
        self.assertNotIn("pressure basis", _joined(pressure))
        for literal in ("0", "-60"):
            speed = self.assert_cli(_control_json({"test_speed": literal}), 1, "reject_structure")
            self.assertTrue(any("test_speed" in item and "positive" in item for item in speed["contradictions"]))

    def test_combinations_keep_originals_and_do_not_approve_pilot(self):
        all_four = self.assert_cli(
            _control_json({
                "ambient_temperature_C": "-280",
                "vertical_force_per_tire": "0",
                "inflation_pressure": "0",
                "observed_quantity": "-0.011",
            }),
            1,
            "reject_structure",
        )
        text = _joined(all_four)
        self.assertIn("below -273.15 C", text)
        self.assertIn("cannot be a ratio denominator", text)
        self.assertIn("pressure basis is not stated", text)
        self.assertIn("negative resistance ratio", text)
        self.assertIn("-0.011", text)
        self.assertIn(" 0 N ", text)
        self.assertIn(" 0 kPa ", text)

        three = self.assert_cli(
            _control_json({
                "vertical_force_per_tire": "0",
                "inflation_pressure": "-0",
                "observed_quantity": "-1E-30",
            }),
            3,
            "condition_gaps_for_review",
        )
        self.assertEqual(three["contradictions"], [])
        self.assertIn("vertical_force_per_tire 0 N", _joined(three))
        self.assertIn("inflation_pressure -0 kPa", _joined(three))
        self.assertIn("observed_quantity -1E-30 observed_unit 1", _joined(three))

        bound_and_load = self.assert_cli(
            _control_json({
                "ambient_temperature_C": "-273.15",
                "vertical_force_per_tire": "0",
            }),
            3,
            "condition_gaps_for_review",
        )
        self.assertEqual(bound_and_load["contradictions"], [])
        self.assertIn("equals -273.15 C", _joined(bound_and_load))
        self.assertIn("ratio denominator", _joined(bound_and_load))

        both_rejects = self.assert_cli(
            _control_json({
                "ambient_temperature_C": "-280",
                "vertical_force_per_tire": "-4",
            }),
            1,
            "reject_structure",
        )
        joined = "\n".join(both_rejects["contradictions"])
        self.assertIn("below -273.15 C", joined)
        self.assertIn("non-negative", joined)

        missing_pressure = self.assert_cli(
            _control_json({"vertical_force_per_tire": "0", "inflation_pressure": "null"}),
            3,
            "gaps_for_review",
        )
        self.assertIn("inflation_pressure", missing_pressure["missing_fields"])
        self.assertIn("ratio denominator", _joined(missing_pressure))
        self.assertNotIn("pressure basis", _joined(missing_pressure))

        source = parse_record_text(_control_json({
            "ambient_temperature_C": "-280",
            "vertical_force_per_tire": "0",
            "observed_quantity": "-0.011",
        }))
        snapshot = json.dumps(source, default=str, sort_keys=True)
        diagnose(source)
        self.assertEqual(json.dumps(source, default=str, sort_keys=True), snapshot)
        control_report = diagnose(parse_record_text(json.dumps(_assigned())))
        self.assertEqual(set(control_report), set(diagnose(source)))

    def test_line_budget_and_intake_wording(self):
        for name in ("rd72_measurement_check.py", "rd72_measurement_conditions.py"):
            text = (QA / name).read_text(encoding="utf-8")
            count = sum(1 for line in text.splitlines() if line.strip() and not line.strip().startswith("#"))
            self.assertLessEqual(count, 250, name)
        doc = INTAKE.read_text(encoding="utf-8")
        for phrase in (
            "-273.15",
            "https://www.nist.gov/pml/owm/si-units-temperature",
            "不设舒适区",
            "不能作比值分母",
            "压力基准未注明",
            "不推断",
            "符号定义",
            "不取绝对值",
            "也不按比值报错",
            "unvalidated",
            "pilot_write_approved",
        ):
            self.assertIn(phrase, doc, phrase)
