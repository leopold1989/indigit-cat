"""Exact JSON numbers for RD72 measurement intake. Synthetic records only."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import unittest
from decimal import (
    Context,
    Decimal,
    DivisionByZero,
    InvalidOperation,
    Overflow,
    getcontext,
    localcontext,
)
from pathlib import Path

from tools.qa.rd72_measurement_check import diagnose
from tools.qa.rd72_measurement_fields import SCHEMA
from tools.qa.rd72_measurement_input import (
    MeasurementInputError,
    parse_record_bytes,
    parse_record_text,
)

ROOT = Path(__file__).resolve().parents[2]
CLI = [sys.executable, "-B", "-m", "tools.qa.rd72_measurement_check"]
BELOW = "9." + ("9" * 37) + "e99"
HUGE = "1e1250000"
ABSURD = "1e123456789012345678901"
ABC_DETAIL = "A:N B:N/(m/s) C:N/(m/s)^2; speed unit m/s"
HOSTILE = Context(
    prec=9, Emax=20, Emin=-1, traps=[InvalidOperation, Overflow, DivisionByZero],
)
_VALUE = re.compile(
    r'"(?P<key>[^"]+)": (?:-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?|\[[^\[\]]*\])'
)


def _control() -> dict:
    return {
        "schema": SCHEMA,
        "record_id": "synth-number-001",
        "source_locator": "lab-log-page-12",
        "source_category": "road_measurement",
        "test_type": "steady_force",
        "tire_identity": "DOT-SYNTH-ONLY",
        "tire_specification": "205/55R16 synth",
        "vertical_force_per_tire": 4000,
        "vertical_force_unit": "N",
        "inflation_pressure": 210,
        "inflation_pressure_unit": "kPa",
        "inflation_control": "capped",
        "ambient_temperature_C": 25,
        "thermal_steady_state": "steady",
        "test_speed": 60,
        "test_speed_unit": "km/h",
        "surface_or_drum": "flat_road",
        "surface_description": "synthetic",
        "observed_quantity": 0.011,
        "observed_unit": "1",
        "observed_detail": None,
        "correction_applied": False,
        "correction_method": None,
        "uncertainty_note": "expanded uncertainty unknown; synthetic",
        "intended_use": "engineering_review",
        "notes": "temporary synthetic; not real lab data",
    }


def _text() -> str:
    return json.dumps(_control())


def _put(raw: str, key: str, literal: str) -> str:
    found = False

    def replace(match: re.Match[str]) -> str:
        nonlocal found
        if match.group("key") != key:
            return match.group(0)
        found = True
        return f'"{key}": {literal}'

    updated, _count = _VALUE.subn(replace, raw)
    if not found:
        raise AssertionError(key)
    return updated


def _abc(literal: str) -> str:
    raw = json.dumps(_control() | {
        "source_category": "vehicle_coastdown_poly",
        "test_type": "coastdown_poly_ABC",
        "surface_or_drum": "flat_road",
        "surface_description": "synthetic",
        "observed_quantity": [100, 0.5, 0.3],
        "observed_unit": "ABC_tuple",
        "observed_detail": ABC_DETAIL,
    })
    return _put(raw, "observed_quantity", literal)


def _parse(raw: str, *, hostile: bool):
    if not hostile:
        return parse_record_text(raw)
    with localcontext(HOSTILE):
        return parse_record_text(raw)


def _parse_layers(raw: str, *, hostile: bool) -> tuple[dict, dict]:
    """JSON text parse and parse_record_bytes on the same UTF-8 bytes."""
    encoded = raw.encode("utf-8")
    if hostile:
        with localcontext(HOSTILE):
            return parse_record_text(raw), parse_record_bytes(encoded)
    return parse_record_text(raw), parse_record_bytes(encoded)


def _same_value(left, right) -> bool:
    """Decimal sign is part of the tuple. Equality alone treats -0 and 0 as the same."""
    if isinstance(left, Decimal) or isinstance(right, Decimal):
        return (
            isinstance(left, Decimal)
            and isinstance(right, Decimal)
            and left.as_tuple() == right.as_tuple()
        )
    if isinstance(left, list) or isinstance(right, list):
        return (
            isinstance(left, list)
            and isinstance(right, list)
            and len(left) == len(right)
            and all(_same_value(item, other) for item, other in zip(left, right))
        )
    return left == right


def _cli(raw: str, *, hostile: bool) -> tuple[int, str, str]:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "observation.json"
        path.write_text(raw, encoding="utf-8")
        if hostile:
            script = (
                "import sys\n"
                "from decimal import getcontext\n"
                "getcontext().prec = 9\n"
                "getcontext().Emax = 20\n"
                "getcontext().Emin = -1\n"
                "from tools.qa.rd72_measurement_check import main\n"
                "raise SystemExit(main(['--input', sys.argv[1]]))\n"
            )
            argv = [sys.executable, "-B", "-c", script, str(path)]
        else:
            argv = CLI + ["--input", str(path)]
        proc = subprocess.run(argv, cwd=ROOT, capture_output=True, check=False)
    out = proc.stdout.decode()
    err = proc.stderr.decode()
    return proc.returncode, out, err


class MeasurementNumberTests(unittest.TestCase):
    def _reject(self, raw: str, *banned: str, hostile: bool) -> None:
        with self.assertRaises(MeasurementInputError) as caught:
            _parse(raw, hostile=hostile)
        message = str(caught.exception)
        self.assertNotIn("Traceback", message)
        self.assertLess(len(message), 200)
        for token in banned:
            self.assertNotIn(token, message)
        with self.assertRaises(MeasurementInputError) as via_bytes:
            if hostile:
                with localcontext(HOSTILE):
                    parse_record_bytes(raw.encode("utf-8"))
            else:
                parse_record_bytes(raw.encode("utf-8"))
        self.assertEqual(str(via_bytes.exception), message)
        code, out, err = _cli(raw, hostile=hostile)
        self.assertEqual(err, "")
        self.assertNotIn("Traceback", out)
        self.assertNotIn("/data1/", out)
        self.assertLess(len(out), 4000)
        body = json.loads(out)
        self.assertFalse(body["ok"])
        self.assertEqual(code, 1)
        self.assertEqual(body["input"], "observation.json")
        for token in banned:
            self.assertNotIn(token, out)

    def _parsed(self, raw: str, *, hostile: bool) -> dict:
        text, blob = _parse_layers(raw, hostile=hostile)
        self.assertEqual(set(text), set(blob))
        for key in text:
            self.assertTrue(_same_value(text[key], blob[key]), key)
        return text

    def _physical(self, raw: str, *, hostile: bool, exit_code: int) -> dict:
        code, out, err = _cli(raw, hostile=hostile)
        self.assertEqual(err, "")
        self.assertNotIn("Traceback", out)
        self.assertNotIn("/data1/", out)
        body = json.loads(out)
        self.assertTrue(body["ok"])
        self.assertEqual(code, exit_code)
        self.assertFalse(body["report"]["pilot_write_approved"])
        return body["report"]

    def _accept(self, raw: str, *, hostile: bool, exit_code: int = 0) -> dict:
        record = self._parsed(raw, hostile=hostile)
        self._physical(raw, hostile=hostile, exit_code=exit_code)
        return record

    def test_parser_does_not_change_decimal_context(self):
        before = (getcontext().prec, getcontext().Emax, getcontext().Emin)
        parse_record_text(_text())
        after = (getcontext().prec, getcontext().Emax, getcontext().Emin)
        self.assertEqual(before, after)

    def test_huge_exponents_are_json_errors_not_tracebacks(self):
        for hostile in (False, True):
            self._reject(_put(_text(), "vertical_force_per_tire", HUGE), HUGE, "1250000", hostile=hostile)
            self._reject(
                _put(_text(), "observed_quantity", ABSURD), ABSURD, "123456789012345678901",
                hostile=hostile,
            )
            self._reject(_put(_text(), "vertical_force_per_tire", "1e100"), hostile=hostile)
            self._reject(_put(_text(), "vertical_force_per_tire", "-1e100"), hostile=hostile)
            self._reject(_put(_text(), "test_speed", "NaN"), "NaN", hostile=hostile)
            self._reject(_put(_text(), "test_speed", "Infinity"), "Infinity", hostile=hostile)
            self._reject(_put(_text(), "test_speed", "-Infinity"), "Infinity", hostile=hostile)

    def test_under_limit_long_decimal_and_small_values_stay_exact(self):
        cold_tuple = Decimal((1, (9,) * 38, 62)).as_tuple()
        for hostile in (False, True):
            below = self._accept(_put(_text(), "vertical_force_per_tire", BELOW), hostile=hostile)
            self.assertEqual(below["vertical_force_per_tire"].as_tuple(), Decimal((0, (9,) * 38, 62)).as_tuple())

            # Below 1e100 stays a legal JSON number. Absolute zero is a separate physical reject.
            cold_raw = _put(_text(), "ambient_temperature_C", "-" + BELOW)
            cold = self._parsed(cold_raw, hostile=hostile)
            self.assertEqual(cold["ambient_temperature_C"].as_tuple(), cold_tuple)
            cold_report = self._physical(cold_raw, hostile=hostile, exit_code=1)
            self.assertEqual(cold_report["verdict"], "reject_structure")
            self.assertTrue(any(
                "ambient_temperature_C" in item
                and "below -273.15" in item
                and "impossible ambient" in item
                for item in cold_report["contradictions"]
            ))

            low = self._accept(_put(_text(), "vertical_force_per_tire", "1e99"), hostile=hostile)
            self.assertEqual(low["vertical_force_per_tire"].as_tuple(), Decimal((0, (1,), 99)).as_tuple())

            neg_raw = _put(_text(), "ambient_temperature_C", "-1e99")
            neg = self._parsed(neg_raw, hostile=hostile)
            self.assertEqual(neg["ambient_temperature_C"].as_tuple(), Decimal((1, (1,), 99)).as_tuple())
            neg_report = self._physical(neg_raw, hostile=hostile, exit_code=1)
            self.assertEqual(neg_report["verdict"], "reject_structure")
            self.assertTrue(any(
                "ambient_temperature_C" in item
                and "below -273.15" in item
                and "impossible ambient" in item
                for item in neg_report["contradictions"]
            ))

            tiny = self._accept(_put(_text(), "ambient_temperature_C", "1e-30"), hostile=hostile)
            self.assertEqual(tiny["ambient_temperature_C"].as_tuple(), Decimal((0, (1,), -30)).as_tuple())

            # JSON zero is exact. A complete record still cannot use it as a denominator.
            zero_raw = _put(_text(), "vertical_force_per_tire", "0")
            zero = self._parsed(zero_raw, hostile=hostile)
            zero_tuple = zero["vertical_force_per_tire"].as_tuple()
            self.assertEqual(zero_tuple.digits, (0,))
            self.assertEqual(zero_tuple.sign, 0)
            zero_report = self._physical(zero_raw, hostile=hostile, exit_code=3)
            self.assertEqual(zero_report["verdict"], "condition_gaps_for_review")
            self.assertEqual(zero_report["missing_fields"], [])
            self.assertEqual(zero_report["contradictions"], [])
            self.assertTrue(any(
                "vertical_force_per_tire" in gap and "cannot be a ratio denominator" in gap
                for gap in zero_report["condition_gaps"]
            ))

            long_speed = _put(_text(), "test_speed", "60.00000000000000000001")
            parsed = self._accept(long_speed, hostile=hostile, exit_code=3)
            self.assertEqual(
                parsed["test_speed"].as_tuple(),
                Decimal((0, (6, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1), -20)).as_tuple(),
            )

    def test_quoted_text_is_not_a_measurement(self):
        for hostile in (False, True):
            self._reject(_put(_text(), "test_speed", '"6_0"'), "6_0", hostile=hostile)
            self._reject(_put(_text(), "test_speed", '"60"'), hostile=hostile)
            self._reject(_put(_text(), "inflation_pressure", '" 210.0 "'), "210", hostile=hostile)
            self._reject(_put(_text(), "test_speed", "true"), hostile=hostile)
            self._reject(_abc("[1, true, 3]"), hostile=hostile)
            self._reject(_abc('["6_0", 0.5, 0.3]'), "6_0", hostile=hostile)
            self._reject(_abc("[1, null, 3]"), hostile=hostile)
            self._reject(_abc("[100, 0.5, 1e1250000]"), HUGE, "1250000", hostile=hostile)

    def test_null_stays_unknown_and_speed_bounds_stay_exact(self):
        for hostile in (False, True):
            missing = self._accept(_put(_text(), "ambient_temperature_C", "null"), hostile=hostile, exit_code=3)
            self.assertIsNone(missing["ambient_temperature_C"])
            report = diagnose(missing)
            self.assertIn("ambient_temperature_C", report["missing_fields"])
            exact = self._accept(_text(), hostile=hostile, exit_code=0)
            self.assertFalse(any("literal" in gap for gap in diagnose(exact)["condition_gaps"]))
            for literal in ("59.999", "60.001"):
                adjacent = self._accept(_put(_text(), "test_speed", literal), hostile=hostile, exit_code=3)
                gaps = diagnose(adjacent)["condition_gaps"]
                self.assertTrue(any(literal in gap and "60 km/h" in gap for gap in gaps))
            stopped = self._accept(_put(_text(), "test_speed", "0"), hostile=hostile, exit_code=1)
            self.assertEqual(stopped["test_speed"].as_tuple().digits, (0,))
            self.assertTrue(any("test_speed" in item for item in diagnose(stopped)["contradictions"]))
            abc = self._accept(_abc("[100, 0.5, 0.3]"), hostile=hostile, exit_code=0)
            self.assertEqual(len(abc["observed_quantity"]), 3)
            self.assertTrue(all(isinstance(item, Decimal) for item in abc["observed_quantity"]))

    def test_stdout_records_exit_stderr_for_both_precisions(self):
        """Receipt rows: result, stdout, stderr, exit. Hostile prec is 9 / Emax 20 / Emin -1."""
        samples = (
            ("huge-force", _put(_text(), "vertical_force_per_tire", HUGE), 1, False),
            ("absurd-observed", _put(_text(), "observed_quantity", ABSURD), 1, False),
            ("below-1e100", _put(_text(), "vertical_force_per_tire", BELOW), 0, True),
            ("legal-zero", _put(_text(), "vertical_force_per_tire", "0"), 3, True),
        )
        for hostile in (False, True):
            for name, raw, exit_code, ok in samples:
                if ok:
                    self._parsed(raw, hostile=hostile)
                code, out, err = _cli(raw, hostile=hostile)
                self.assertEqual(code, exit_code, name)
                self.assertEqual(err, "", name)
                body = json.loads(out)
                self.assertEqual(body["ok"], ok, name)
                self.assertNotIn(HUGE, out)
                self.assertNotIn(ABSURD, out)
                if name == "legal-zero":
                    self.assertEqual(body["report"]["verdict"], "condition_gaps_for_review", name)
                    self.assertEqual(body["report"]["missing_fields"], [], name)
                    self.assertTrue(any(
                        "vertical_force_per_tire" in gap and "cannot be a ratio denominator" in gap
                        for gap in body["report"]["condition_gaps"]
                    ), name)


if __name__ == "__main__":
    unittest.main()
