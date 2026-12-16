"""Batch physical-reason codes (RD72-G91). Synthetic records only.

Default split and single-record bytes are locked to the pre-change JSON line
from 9111c2f. The print terminator is one platform newline and is not stripped.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal, Inexact, Rounded, Subnormal, Underflow, localcontext
from pathlib import Path

from tests.design_study.test_rd72_measurement_check import _control
from tools.qa import rd72_measurement_check as check
from tools.qa import rd72_measurement_conditions as cond
from tools.qa.rd72_measurement_check import assess, diagnose
from tools.qa.rd72_measurement_conditions import (
    PHYSICAL_REASON_ORDER,
    physical_condition_findings,
    physical_reason_codes,
)
from tools.qa.rd72_measurement_input import parse_record_text
from tools.qa.rd72_measurement_split import main as split_main

ROOT = Path(__file__).resolve().parents[2]
CLI = [sys.executable, "-B", "-m", "tools.qa.rd72_measurement_split"]
CHECK = [sys.executable, "-B", "-m", "tools.qa.rd72_measurement_check"]
DOC = ROOT / "tools" / "qa" / "rd72" / "MEASUREMENT_SPLIT.md"
FLAG = "--explain-conditions"

# JSON object only, without print()'s terminator. Captured before this change.
CHECK_LINE = "65b55117fefed62ebc38ef083a2a79d66215b242b58367c34709c174017141d3"
PAIR_LINE = "f315f453030c25b695fc7a7bc1e8a981eb143fc794407b39864ca1eb950f9808"
ZERO_LINE = "0b9a85eae016af2996838bf35000460cb4f7d089b73a12a98cc244c64986760f"
BARE_STDERR = (
    b"usage: rd72_measurement_split.py [-h] --record RECORDS\n"
    b"rd72_measurement_split.py: error: the following arguments are required: --record\n"
)
HELP_STDOUT = (
    b"usage: rd72_measurement_split.py [-h] --record RECORDS\n"
    b"\n"
    b"RD72 calibration/holdout reuse screen (readonly)\n"
    b"\n"
    b"options:\n"
    b"  -h, --help        show this help message and exit\n"
    b"  --record RECORDS\n"
)
BELOW = "-273.15000000000000000001"
ABOVE = "-273.14999999999999999999"
SECRET = "g91-secret-note"
PATH_MARK = "g91-secret-dir"


def _dump(record: dict) -> bytes:
    return json.dumps(record, sort_keys=True).encode("utf-8")


def _splice(raw: str, key: str, literal: str) -> str:
    needle = f'"{key}": '
    start = raw.find(needle)
    if start < 0:
        raise AssertionError(key)
    value_at = start + len(needle)
    end = value_at
    while end < len(raw) and raw[end] not in ",}":
        end += 1
    return raw[:value_at] + literal + raw[end:]


def _pair(tmp: Path, **overrides) -> tuple[Path, Path]:
    left = _control(
        intended_use="calibration", record_id="id-a", source_locator="src-a", **overrides,
    )
    right = _control(
        intended_use="holdout", record_id="id-b", source_locator="src-b", **overrides,
    )
    a = tmp / "a.json"
    b = tmp / "b.json"
    a.write_bytes(_dump(left))
    b.write_bytes(_dump(right))
    return a, b


def _stdio(raw: bytes) -> bytes:
    """Logical LF text. Windows streams must be CRLF; this host must be LF."""
    if sys.platform == "win32":
        if b"\r\n" not in raw or b"\r" in raw.replace(b"\r\n", b""):
            raise AssertionError(raw[-16:])
        return raw.replace(b"\r\n", b"\n")
    if b"\r" in raw:
        raise AssertionError(raw[-16:])
    return raw


def _line(raw: bytes) -> bytes:
    if sys.platform == "win32":
        if not raw.endswith(b"\r\n") or raw.endswith(b"\r\r\n"):
            raise AssertionError(raw[-8:])
        body = raw[:-2]
    else:
        if not raw.endswith(b"\n") or raw.endswith(b"\r\n"):
            raise AssertionError(raw[-8:])
        body = raw[:-1]
    if b"\n" in body or b"\r" in body:
        raise AssertionError("extra break")
    return body


class PhysicalReasonTests(unittest.TestCase):
    def _run(self, args: list[str]) -> subprocess.CompletedProcess[bytes]:
        return subprocess.run(CLI + args, cwd=ROOT, capture_output=True)

    def _records(self, paths: list[Path], *, explain: bool = False) -> subprocess.CompletedProcess[bytes]:
        args: list[str] = []
        if explain:
            args.append(FLAG)
        for path in paths:
            args.extend(["--record", str(path)])
        return self._run(args)

    def _body(self, proc: subprocess.CompletedProcess[bytes]) -> dict:
        self.assertEqual(proc.stderr, b"", proc.stderr)
        return json.loads(_line(proc.stdout))

    def _reasons(self, body: dict, index: int):
        row = body["records"][index - 1]
        self.assertEqual(row["index"], index)
        return row.get("physical_reasons", None)

    def test_manual_names_codes_example_and_handling(self):
        doc = DOC.read_text(encoding="utf-8")
        self.assertIn(FLAG, doc)
        self.assertIn("repeated_explain_conditions", doc)
        self.assertIn("physical_reasons", doc)
        self.assertIn("缺失不当作零", doc)
        self.assertIn("不要换算", doc)
        self.assertIn("pilot_write_approved", doc)
        self.assertIn("unvalidated", doc)
        for code in PHYSICAL_REASON_ORDER:
            self.assertIn(f"`{code}`", doc)
        self.assertIn("highly_similar_observation_cross_use", doc)
        self.assertIn("single_record_reject_structure", doc)
        self.assertIn("合成", doc)
        self.assertIn('["zero_load"]', doc)

    def test_default_bytes_match_baseline(self):
        bare = self._run([])
        self.assertEqual(bare.returncode, 2)
        self.assertEqual(bare.stdout, b"")
        self.assertEqual(_stdio(bare.stderr), BARE_STDERR)
        help_proc = self._run(["-h"])
        self.assertEqual(help_proc.returncode, 0)
        self.assertEqual(_stdio(help_proc.stdout), HELP_STDOUT)
        self.assertEqual(help_proc.stderr, b"")
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            check_path = tmp_path / "r.json"
            check_path.write_bytes(_dump(_control()))
            single = subprocess.run(
                CHECK + ["--input", str(check_path)], cwd=ROOT, capture_output=True,
            )
            self.assertEqual(single.returncode, 0)
            self.assertEqual(single.stderr, b"")
            self.assertEqual(hashlib.sha256(_line(single.stdout)).hexdigest(), CHECK_LINE)
            report = json.loads(single.stdout)
            self.assertEqual(report["report"]["verdict"], "pending_engineer_review")
            self.assertNotIn("physical_reasons", report["report"])
            a, b = _pair(tmp_path)
            batch = self._records([a, b])
            self.assertEqual(batch.returncode, 1)
            self.assertEqual(hashlib.sha256(_line(batch.stdout)).hexdigest(), PAIR_LINE)
            body = self._body(batch)
            self.assertNotIn("physical_reasons", json.dumps(body))
            self.assertEqual(
                [(item["code"], item["confidence"], item["indices"]) for item in body["findings"]],
                [
                    ("single_record_pending_review", "blocking_gap", [1]),
                    ("single_record_pending_review", "blocking_gap", [2]),
                    ("highly_similar_observation_cross_use", "high", [1, 2]),
                ],
            )
            z1, z2 = _pair(tmp_path, vertical_force_per_tire=0)
            zero = self._records([z1, z2])
            self.assertEqual(hashlib.sha256(_line(zero.stdout)).hexdigest(), ZERO_LINE)

    def test_untriggered_explain_matches_default_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = _pair(Path(tmp))
            before = {a: a.read_bytes(), b: b.read_bytes()}
            plain = self._records([a, b])
            explained = self._records([a, b], explain=True)
            self.assertEqual(a.read_bytes(), before[a])
            self.assertEqual(b.read_bytes(), before[b])
            self.assertEqual(explained.returncode, plain.returncode)
            self.assertEqual(explained.stdout, plain.stdout)
            self.assertEqual(explained.stderr, b"")
            self.assertIs(self._body(explained)["pilot_write_approved"], False)
            self.assertEqual(self._body(explained)["scientific_validation"], "unvalidated")

    def test_five_triggers_and_same_record_combination(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            cases = {
                "ambient_temperature_C": ("-280", "below_absolute_zero", "reject_structure"),
                "equals": ("-273.15", "equals_absolute_zero", "condition_gaps_for_review"),
                "vertical_force_per_tire": ("0", "zero_load", "condition_gaps_for_review"),
                "inflation_pressure": ("0", "zero_pressure", "condition_gaps_for_review"),
                "observed_quantity": ("-0.011", "negative_resistance_ratio_sign", "condition_gaps_for_review"),
            }
            clean = tmp_path / "clean.json"
            clean.write_bytes(_dump(_control(intended_use="engineering_review", record_id="clean", source_locator="src-clean")))
            for key, (literal, code, verdict) in cases.items():
                field = "ambient_temperature_C" if key == "equals" else key
                raw = _splice(_dump(_control(
                    intended_use="calibration", record_id="trig", source_locator="src-trig",
                )).decode(), field, literal)
                path = tmp_path / f"{code}.json"
                path.write_text(raw, encoding="utf-8")
                proc = self._records([path, clean], explain=True)
                body = self._body(proc)
                self.assertEqual(body["records"][0]["single_verdict"], verdict, code)
                self.assertEqual(self._reasons(body, 1), [code], code)
                self.assertIsNone(self._reasons(body, 2), code)
                joined = json.dumps(self._reasons(body, 1))
                for banned in (literal, "kPa", "N/kN", "src-trig", "-273.15", "0 K", "NIST"):
                    self.assertNotIn(banned, joined, code)
                if literal != "0":
                    self.assertNotIn(literal.encode(), proc.stdout, code)
            combo_raw = _dump(_control(
                intended_use="calibration", record_id="all", source_locator="src-all",
            )).decode()
            for key, literal in (
                ("ambient_temperature_C", "-280"),
                ("vertical_force_per_tire", "0"),
                ("inflation_pressure", "0"),
                ("observed_quantity", "-0.011"),
            ):
                combo_raw = _splice(combo_raw, key, literal)
            combo = tmp_path / "combo.json"
            combo.write_text(combo_raw, encoding="utf-8")
            proc = self._records([combo, clean], explain=True)
            body = self._body(proc)
            self.assertEqual(body["records"][0]["single_verdict"], "reject_structure")
            self.assertEqual(self._reasons(body, 1), [
                "below_absolute_zero",
                "zero_load",
                "zero_pressure",
                "negative_resistance_ratio_sign",
            ])
            self.assertIn("single_record_reject_structure", {item["code"] for item in body["findings"]})
            self.assertNotIn(b"-280", proc.stdout)
            self.assertNotIn(b"-0.011", proc.stdout)

    def test_reuse_alert_stays_with_each_physical_reason(self):
        with tempfile.TemporaryDirectory(prefix=PATH_MARK + "-") as tmp:
            tmp_path = Path(tmp)
            specs = (
                ("vertical_force_per_tire", "0", "zero_load"),
                ("inflation_pressure", "0", "zero_pressure"),
                ("observed_quantity", "-0.011", "negative_resistance_ratio_sign"),
            )
            for key, literal, code in specs:
                raw_left = _splice(_dump(_control(
                    intended_use="calibration",
                    record_id="id-a",
                    source_locator="src-a",
                    notes=SECRET,
                )).decode(), key, literal)
                raw_right = _splice(_dump(_control(
                    intended_use="holdout",
                    record_id="id-b",
                    source_locator="src-b",
                    notes=SECRET,
                )).decode(), key, literal)
                left = tmp_path / f"{code}-a.json"
                right = tmp_path / f"{code}-b.json"
                left.write_text(raw_left, encoding="utf-8")
                right.write_text(raw_right, encoding="utf-8")
                plain = self._records([left, right])
                explained = self._records([left, right], explain=True)
                self.assertEqual(explained.returncode, 1, code)
                self.assertEqual(plain.returncode, 1, code)
                base = self._body(plain)
                body = self._body(explained)
                self.assertEqual(body["verdict"], base["verdict"])
                self.assertEqual(body["findings"], base["findings"])
                self.assertEqual(
                    [(item["code"], item["confidence"]) for item in body["findings"]],
                    [
                        ("single_record_pending_review", "blocking_gap"),
                        ("single_record_pending_review", "blocking_gap"),
                        ("highly_similar_observation_cross_use", "high"),
                    ],
                    code,
                )
                self.assertEqual(self._reasons(body, 1), [code], code)
                self.assertEqual(self._reasons(body, 2), [code], code)
                self.assertIs(body["pilot_write_approved"], False)
                self.assertEqual(body["scientific_validation"], "unvalidated")
                blob = explained.stdout
                self.assertNotIn(SECRET.encode(), blob)
                self.assertNotIn(str(tmp_path).encode(), blob)
                self.assertNotIn(b"ratio denominator", blob)
                if literal != "0":
                    self.assertNotIn(literal.encode(), blob, code)
                for row in body["records"]:
                    self.assertEqual(row["physical_reasons"], [code])
                    rendered = json.dumps(row["physical_reasons"])
                    self.assertNotIn(row["sha256"], rendered)
                    for banned in (SECRET, "kPa", "N/kN", "-273.15", "0 K", literal, str(tmp_path)):
                        self.assertNotIn(banned, rendered, code)

    def test_below_absolute_zero_keeps_both_layers(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            clean = tmp_path / "clean.json"
            cold = tmp_path / "cold.json"
            clean.write_bytes(_dump(_control(
                intended_use="calibration", record_id="id-a", source_locator="src-a",
            )))
            cold_raw = _splice(_dump(_control(
                intended_use="holdout", record_id="id-c", source_locator="src-c",
            )).decode(), "ambient_temperature_C", "-280")
            cold.write_text(cold_raw, encoding="utf-8")
            plain = self._records([clean, cold])
            explained = self._records([clean, cold], explain=True)
            self.assertEqual(explained.returncode, plain.returncode)
            base = self._body(plain)
            body = self._body(explained)
            self.assertEqual(body["findings"], base["findings"])
            self.assertEqual(body["records"][1]["single_verdict"], "reject_structure")
            self.assertIsNone(self._reasons(body, 1))
            self.assertEqual(self._reasons(body, 2), ["below_absolute_zero"])
            self.assertIn(
                ("single_record_reject_structure", "definite", [2]),
                [(item["code"], item["confidence"], item["indices"]) for item in body["findings"]],
            )
            self.assertNotIn(
                "highly_similar_observation_cross_use",
                {item["code"] for item in body["findings"]},
            )
            single = subprocess.run(CHECK + ["--input", str(cold)], cwd=ROOT, capture_output=True)
            self.assertEqual(single.returncode, 1)
            self.assertIn(b"-280", single.stdout)
            self.assertNotIn(b"-280", explained.stdout)

    def test_negative_zero_neighbors_and_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            clean = tmp_path / "clean.json"
            clean.write_bytes(_dump(_control(record_id="clean", source_locator="src-clean")))
            triggered = {
                ("vertical_force_per_tire", "-0"): ["zero_load"],
                ("vertical_force_per_tire", "0E-20"): ["zero_load"],
                ("inflation_pressure", "-0.0"): ["zero_pressure"],
                ("inflation_pressure", "0.000"): ["zero_pressure"],
            }
            silent = (
                ("ambient_temperature_C", "-273"),
                ("ambient_temperature_C", ABOVE),
                ("vertical_force_per_tire", "1E-30"),
                ("inflation_pressure", "0.00000000000000000001"),
                ("observed_quantity", "-0"),
                ("observed_quantity", "-0.0"),
                ("observed_quantity", "1E-30"),
                ("vertical_force_per_tire", "null"),
                ("inflation_pressure", "null"),
                ("ambient_temperature_C", "null"),
                ("observed_quantity", "null"),
            )
            for (key, literal), codes in triggered.items():
                raw = _splice(_dump(_control(
                    intended_use="calibration", record_id="z", source_locator="src-z",
                )).decode(), key, literal)
                path = tmp_path / "trig.json"
                path.write_text(raw, encoding="utf-8")
                proc = self._records([path, clean], explain=True)
                body = self._body(proc)
                self.assertEqual(self._reasons(body, 1), codes, literal)
                self.assertNotIn(literal.encode(), proc.stdout, literal)
            for key, literal in silent:
                raw = _splice(_dump(_control(
                    intended_use="calibration", record_id="n", source_locator="src-n",
                )).decode(), key, literal)
                path = tmp_path / "quiet.json"
                path.write_text(raw, encoding="utf-8")
                proc = self._records([path, clean], explain=True)
                body = self._body(proc)
                self.assertIsNone(self._reasons(body, 1), (key, literal))
                if literal not in {"null"}:
                    self.assertNotIn(literal.encode(), proc.stdout, (key, literal))
            both = _splice(_splice(_dump(_control(
                intended_use="calibration", record_id="mix", source_locator="src-mix",
            )).decode(), "vertical_force_per_tire", "0"), "inflation_pressure", "null")
            path = tmp_path / "mix.json"
            path.write_text(both, encoding="utf-8")
            body = self._body(self._records([path, clean], explain=True))
            self.assertEqual(self._reasons(body, 1), ["zero_load"])
            self.assertIn("inflation_pressure", diagnose(parse_record_text(both))["missing_fields"])

    def test_extreme_decimal_context_and_in_memory_float(self):
        raw = _splice(_dump(_control()).decode(), "ambient_temperature_C", BELOW)
        parsed = parse_record_text(raw)
        self.assertEqual(parsed["ambient_temperature_C"], Decimal(BELOW))
        with localcontext() as ctx:
            ctx.prec = 1
            ctx.Emax = 1
            ctx.Emin = -1
            ctx.traps[Inexact] = True
            ctx.traps[Rounded] = True
            ctx.traps[Subnormal] = True
            ctx.traps[Underflow] = True
            report, reasons = assess(parsed)
            findings = physical_condition_findings(parsed)
        self.assertEqual(reasons, ("below_absolute_zero",))
        self.assertEqual(report["verdict"], "reject_structure")
        self.assertIn(BELOW, "\n".join(findings[0]))
        floated = _control()
        floated["ambient_temperature_C"] = -273.15
        _report, float_reasons = assess(floated)
        self.assertEqual(float_reasons, ())
        self.assertNotIn("absolute-zero", "\n".join(physical_condition_findings(floated)[0]))
        absent = _control()
        absent["vertical_force_per_tire"] = None
        absent["inflation_pressure"] = False
        _report, missing_reasons = assess(absent)
        self.assertEqual(missing_reasons, ())
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            cold = tmp_path / "cold.json"
            other = tmp_path / "other.json"
            cold.write_text(raw, encoding="utf-8")
            other.write_bytes(_dump(_control(record_id="other", source_locator="src-other")))
            script = (
                "import sys\n"
                "import decimal\n"
                "ctx = decimal.getcontext()\n"
                "ctx.prec = 1\n"
                "ctx.Emax = 1\n"
                "ctx.Emin = -1\n"
                "ctx.traps[decimal.Inexact] = True\n"
                "ctx.traps[decimal.Rounded] = True\n"
                "ctx.traps[decimal.Subnormal] = True\n"
                "ctx.traps[decimal.Underflow] = True\n"
                "from tools.qa.rd72_measurement_split import main\n"
                "raise SystemExit(main(sys.argv[1:]))\n"
            )
            proc = subprocess.run(
                [sys.executable, "-B", "-c", script, FLAG, "--record", str(cold), "--record", str(other)],
                cwd=ROOT,
                capture_output=True,
            )
            self.assertEqual(proc.returncode, 1, proc.stderr)
            self.assertEqual(proc.stderr, b"")
            body = json.loads(_line(proc.stdout))
            self.assertEqual(body["records"][0]["physical_reasons"], ["below_absolute_zero"])
            self.assertEqual(body["records"][0]["single_verdict"], "reject_structure")
            self.assertNotIn(BELOW.encode(), proc.stdout)

    def test_bad_record_index_is_unchanged_by_explain(self):
        with tempfile.TemporaryDirectory(prefix=PATH_MARK + "-") as tmp:
            tmp_path = Path(tmp)
            good = tmp_path / "good.json"
            good.write_bytes(_dump(_control(record_id="ok", source_locator="src-ok", notes=SECRET)))
            bad = tmp_path / "bad.json"
            bad.write_bytes(b"\xff")
            quoted = tmp_path / "quoted.json"
            payload = _control(record_id="q", source_locator="src-q")
            text = json.dumps(payload)
            needle = '"observed_quantity": ' + json.dumps(payload["observed_quantity"])
            quoted.write_text(
                text.replace(needle, '"observed_quantity": "77.125-quoted-secret"', 1),
                encoding="utf-8",
            )
            for paths, index, error in (
                ([good, bad], 2, "record is not valid UTF-8"),
                ([bad, good], 1, "record is not valid UTF-8"),
                ([good, quoted], 2, "observed_quantity: finite number required (bool rejected)"),
            ):
                plain = self._records(paths)
                explained = self._records(paths, explain=True)
                self.assertEqual(explained.returncode, plain.returncode, error)
                self.assertEqual(explained.stdout, plain.stdout, error)
                self.assertEqual(explained.stderr, b"", error)
                body = self._body(plain)
                self.assertEqual(set(body), {"error", "ok", "pilot_write_approved", "record_index"})
                self.assertEqual(body["error"], error)
                self.assertIsInstance(body["record_index"], int)
                self.assertNotIsInstance(body["record_index"], bool)
                self.assertEqual(body["record_index"], index)
                self.assertIs(body["pilot_write_approved"], False)
                blob = plain.stdout + explained.stdout + explained.stderr
                self.assertNotIn(str(tmp_path).encode(), blob)
                self.assertNotIn(SECRET.encode(), blob)
                self.assertNotIn(b"77.125-quoted-secret", blob)
                self.assertNotIn(b"physical_reasons", blob)

    def test_flag_forms_do_not_authorize_writes(self):
        with tempfile.TemporaryDirectory(prefix=PATH_MARK + "-") as tmp:
            tmp_path = Path(tmp)
            one = tmp_path / "only.json"
            one.write_bytes(_dump(_control()))
            missing = tmp_path / "missing-secret.json"
            repeated = self._run([FLAG, FLAG, "--record", str(missing), "--record", str(one)])
            self.assertEqual(repeated.returncode, 1)
            self.assertEqual(repeated.stderr, b"")
            body = self._body(repeated)
            self.assertEqual(set(body), {"error", "ok", "pilot_write_approved"})
            self.assertEqual(body["error"], "repeated_explain_conditions")
            self.assertIs(body["ok"], False)
            self.assertIs(body["pilot_write_approved"], False)
            self.assertNotIn(b"missing-secret", repeated.stdout + repeated.stderr)
            self.assertFalse(missing.exists())
            assigned = self._run([
                "--explain-conditions=true", "--record", str(one), "--record", str(one),
            ])
            self.assertEqual(assigned.returncode, 2)
            self.assertEqual(assigned.stdout, b"")
            self.assertIn(b"unrecognized arguments: --explain-conditions=true", assigned.stderr)
            short = self._run(["--explain", "--record", str(one), "--record", str(one)])
            self.assertEqual(short.returncode, 2)
            self.assertIn(b"unrecognized arguments: --explain", short.stderr)
            few = self._records([one])
            few_explain = self._run([FLAG, "--record", str(one)])
            self.assertEqual(few_explain.stdout, few.stdout)
            self.assertEqual(few_explain.returncode, 1)
            self.assertEqual(self._body(few)["error"], "need_at_least_two_records")
            unknown = self._run(["--record", str(one), "--record", str(one), "--nope"])
            unknown_explain = self._run([FLAG, "--record", str(one), "--record", str(one), "--nope"])
            self.assertEqual(unknown.returncode, 2)
            self.assertEqual(unknown_explain.stderr, unknown.stderr)
            self.assertEqual(unknown.stdout, b"")
            helped = self._run([FLAG, "-h"])
            self.assertEqual(helped.returncode, 0)
            self.assertEqual(_stdio(helped.stdout), HELP_STDOUT)

    def test_codes_are_deduped_without_parsing_text(self):
        facts = (
            ("zero_load", "gap", "vertical_force_per_tire SECRET-9 N is zero"),
            ("below_absolute_zero", "contradiction", "ambient_temperature_C -280 C"),
            ("zero_load", "gap", "vertical_force_per_tire SECRET-9 N is zero"),
        )
        self.assertEqual(
            physical_reason_codes(facts),
            ("below_absolute_zero", "zero_load"),
        )
        contradictions, gaps = cond.render_physical_findings(facts)
        self.assertEqual(contradictions, ["ambient_temperature_C -280 C"])
        self.assertEqual(len(gaps), 2)

    def test_each_file_is_assessed_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = _pair(Path(tmp), vertical_force_per_tire=0)
            seen = {"n": 0}
            original = cond.physical_condition_facts

            def wrapped(record):
                seen["n"] += 1
                return original(record)

            cond.physical_condition_facts = wrapped
            check.physical_condition_facts = wrapped
            try:
                from io import StringIO
                from contextlib import redirect_stdout
                buf = StringIO()
                with redirect_stdout(buf):
                    code = split_main([FLAG, "--record", str(a), "--record", str(b)])
            finally:
                cond.physical_condition_facts = original
                check.physical_condition_facts = original
            self.assertEqual(code, 1)
            self.assertEqual(seen["n"], 2)
            body = json.loads(buf.getvalue())
            self.assertEqual(body["records"][0]["physical_reasons"], ["zero_load"])
            direct = {"n": 0}

            def count_direct(record):
                direct["n"] += 1
                return original(record)

            cond.physical_condition_facts = count_direct
            try:
                text = physical_condition_findings(parse_record_text(a.read_text(encoding="utf-8")))
            finally:
                cond.physical_condition_facts = original
            self.assertEqual(direct["n"], 1)
            self.assertTrue(any("ratio denominator" in item for item in text[1]))


if __name__ == "__main__":
    unittest.main()
