"""C30: CLI wiring, published #248 margins, and offline candidate reports."""

from __future__ import annotations

import copy
from contextlib import redirect_stdout
from fractions import Fraction
from html.parser import HTMLParser
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from tools.design_study.definition import load_definition
from tools.design_study.errors import ErrorCode, StudyError
from tools.design_study.planning import make_plan
from tools.qa import rd72_interval as interval
from tools.qa.rd72_candidate_crr import candidate_sensitivity
from tools.qa.rd72_interval_report import render_html

ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "tools/qa/rd72/pilot.json"
BASE = ["--input", str(PILOT)]
# #248 worst-case-boxes.csv, pilot-formula Fraction column (not CSV-force roots).
STARS = {
    "v60_rr10": Fraction(14345833333333391666666666666669, 2206496250000000000000000000000000000),
    "v60_rr12": Fraction(18567222222222202777777777777777, 735498750000000000000000000000000000),
    "v100_rr10": Fraction(26499759259259265740740740740741, 88259850000000000000000000000000000),
    "v100_rr12": Fraction(7899286419753088580246913580247, 29419950000000000000000000000000000),
}


def run_cli(*options):
    out = StringIO()
    with redirect_stdout(out):
        code = interval.main(BASE + list(options))
    return code, out.getvalue()


def decimal_neighbor(value, above):
    denominator = 10**60
    numerator = value.numerator * denominator // value.denominator + int(above)
    return "0." + str(numerator).zfill(60)


class Document(HTMLParser):
    def __init__(self, document):
        super().__init__(convert_charrefs=True)
        self.tags, self.text = [], []
        self.feed(document)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))

    def handle_data(self, data):
        self.text.append(data)


class CandidateCliTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.definition = load_definition(PILOT)
        cls.plan = make_plan(cls.definition)

    def test_zero_small_and_maximum_legal_bound_match_kernel_and_published_table(self):
        for text in ("0", "0.00001", "0.008"):
            with self.subTest(bound=text):
                code, stdout = run_cli("--candidate-crr-bound", text)
                result = json.loads(stdout)
                self.assertEqual(code, 0)
                self.assertEqual(result, candidate_sensitivity(self.definition, self.plan, Fraction(text)))
                self.assertNotIn("command_status", result)
                self.assertEqual(result["invocations_started"], 0)
                self.assertEqual(result["results"], "unknown")
                for row in result["scenarios"]:
                    name = row["scenario_id"]
                    star = STARS[name]
                    self.assertEqual(row["independent_tie_bound"], float(star))
                    speed = Fraction("16.666666666666668" if name.startswith("v60") else "27.77777777777778")
                    # Independent fixture reconstructs #248's force margins, then N*m/s=W.
                    slope = Fraction("9.80665") * 3150 * speed
                    nominal = star * slope * (-1 if name == "v60_rr12" else 1)
                    self.assertEqual(row["nominal_gap_W"], float(nominal))
                    self.assertEqual(row["min_gap_W"], float(nominal - slope * Fraction(text)))
                    self.assertEqual(row["max_gap_W"], float(nominal + slope * Fraction(text)))
                    expected = "strictly one side" if Fraction(text) < star else "crosses"
                    self.assertEqual(row["relation"], expected)
                    self.assertEqual(row["nominal_preferred"], "lighter" if name == "v60_rr12" else "lower_drag")

    def test_four_near_boundary_pairs_keep_exact_classification_despite_same_float(self):
        for name, star in STARS.items():
            lower, upper = decimal_neighbor(star, False), decimal_neighbor(star, True)
            self.assertEqual(float(lower), float(upper))
            self.assertLess(Fraction(lower), star)
            self.assertGreater(Fraction(upper), star)
            for literal, relation in ((lower, "strictly one side"), (upper, "crosses")):
                with self.subTest(scenario=name, literal=literal):
                    code, stdout = run_cli("--candidate-crr-bound", literal)
                    self.assertEqual(code, 0)
                    row = next(row for row in json.loads(stdout)["scenarios"] if row["scenario_id"] == name)
                    self.assertEqual(row["relation"], relation)
                    code, html = run_cli("--candidate-crr-bound", literal, "--format", "html")
                    self.assertEqual(code, 0)
                    self.assertIn(literal, html)
                    self.assertIn('data-relation="' + relation + '"', html)

    def test_single_input_plan_and_kernel_call_for_each_format(self):
        for output_format in ("json", "html"):
            with patch.object(interval, "load_definition", wraps=load_definition) as load, \
                    patch.object(interval, "make_plan", wraps=make_plan) as plan, \
                    patch.object(interval, "candidate_sensitivity", wraps=candidate_sensitivity) as kernel, \
                    patch.object(interval, "analyze", side_effect=AssertionError("second analysis")), \
                    patch("subprocess.Popen", side_effect=AssertionError("external process")):
                code, _ = run_cli("--candidate-crr-bound", "0.00001", "--format", output_format)
            self.assertEqual(code, 0)
            load.assert_called_once_with(PILOT)
            self.assertEqual(plan.call_count, 1)
            self.assertEqual(kernel.call_count, 1)
            self.assertIs(kernel.call_args.args[0], plan.call_args.args[0])
            self.assertEqual(kernel.call_args.args[2], Fraction("0.00001"))

    def test_bad_literals_are_not_coerced_clipped_or_allowed_to_open_input(self):
        for literal in ("-0.00001", "nan", "Inf", "true", "1e-5", "0x1", "", "0/1", "0." + "0" * 63):
            with self.subTest(literal=literal), patch.object(interval, "load_definition") as load:
                code, stdout = run_cli("--candidate-crr-bound=" + literal, "--format", "html")
                self.assertEqual(code, 2)
                load.assert_not_called()
                result = json.loads(stdout)
                self.assertEqual(result["command_status"], "failed")
                self.assertEqual(result["error"]["path"], "--candidate-crr-bound")
                self.assertNotIn("<!doctype", stdout)
        code, stdout = run_cli("--candidate-crr-bound", "0.008000000000000000000000000001")
        self.assertEqual(code, 2)
        self.assertIn("not truncated", json.loads(stdout)["error"]["reason"])
        self.assertEqual(json.loads(stdout)["error"]["code"], "out_of_domain")

    def test_duplicate_mutual_abbreviated_and_missing_arguments_fail_before_input(self):
        options = [
            ["--candidate-crr-bound", "0", "--candidate-crr-bound=0"],
            ["--candidate-crr-bound=0", "--candidate-crr-bound", "0.00001"],
            ["--candidate-crr-bound", "0", "--crr-min", "0.01"],
            ["--crr-max", "0.012", "--candidate-crr-bound", "0"],
            ["--candidate-crr-b", "0"], ["--candidate-crr-bound"],
        ]
        for args in options:
            with self.subTest(args=args), patch.object(interval, "load_definition") as load:
                code, stdout = run_cli(*args)
                self.assertEqual(code, 2)
                load.assert_not_called()
                self.assertEqual(json.loads(stdout)["command_status"], "failed")

    def test_identity_drift_permission_and_kernel_diagnostic_are_not_hidden(self):
        raw = json.loads(PILOT.read_bytes())
        raw["title"] += " drift"
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "drift.json"
            path.write_text(json.dumps(raw), encoding="utf-8")
            with redirect_stdout(StringIO()) as stdout:
                self.assertEqual(interval.main(["--input", str(path), "--candidate-crr-bound", "0"]), 2)
            self.assertEqual(json.loads(stdout.getvalue())["error"]["path"], "$.study_identity")
        cause = PermissionError("access denied")
        error = StudyError(ErrorCode.IO, str(PILOT), "native detail")
        error.__cause__ = cause
        with patch.object(interval, "load_definition", side_effect=error):
            code, stdout = run_cli("--candidate-crr-bound", "0")
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(stdout)["error"]["reason"], "permission denied reading definition file")
        error = StudyError(ErrorCode.DOMAIN, "$.baseline.rolling-coefficient.range", "precise original reason")
        with patch.object(interval, "candidate_sensitivity", side_effect=error):
            code, stdout = run_cli("--candidate-crr-bound", "0")
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(stdout)["error"]["reason"], error.reason)

    def test_legacy_json_bytes_default_explicit_and_failure_protocol(self):
        for options, status in (([], 0), (["--crr-min", "0.010", "--crr-max", "0.012"], 0),
                                (["--crr-min", "0.01"], 2), (["--crr-min", "nan", "--crr-max", "0.01"], 2)):
            code, implicit = run_cli(*options)
            explicit_code, explicit = run_cli(*options, "--format", "json")
            self.assertEqual((code, explicit_code), (status, status))
            self.assertEqual(implicit, explicit)
            lo = options[1] if options else None
            hi = options[3] if len(options) == 4 else None
            expected = json.dumps(interval.analyze(PILOT, lo, hi), allow_nan=False, sort_keys=True) + "\n"
            self.assertEqual(implicit, expected)


class ShortStream:
    def __init__(self, *, fail=None, binary=False):
        self.data = b"" if binary else ""
        self.fail, self.flushed, self.closed = fail, False, False
        self.calls = 0

    def write(self, data):
        self.calls += 1
        if self.fail == "write":
            raise OSError("original write failure")
        if self.fail == "prefix" and self.calls > 1:
            raise OSError("original failure after prefix")
        if self.fail in ("zero", "none"):
            return 0 if self.fail == "zero" else None
        count = min(7, len(data))
        self.data += data[:count]
        return count

    def flush(self):
        self.flushed = True
        if self.fail == "flush":
            raise OSError("original flush failure")

    def close(self):
        self.closed = True


class CandidateOutputTests(unittest.TestCase):
    def test_short_writes_complete_text_json_and_utf8_html_without_closing_borrowed_streams(self):
        for output_format in ("json", "html"):
            with self.subTest(output_format=output_format):
                stream = ShortStream(binary=output_format == "html")
                wrapper = type("Borrowed", (), {"buffer": stream})() if output_format == "html" else stream
                with patch.object(sys, "stdout", wrapper):
                    code = interval.main(BASE + ["--candidate-crr-bound", "0.00001", "--format", output_format])
                    self.assertIs(sys.stdout, wrapper)
                self.assertEqual(code, 0)
                self.assertTrue(stream.flushed)
                self.assertFalse(stream.closed)
                if output_format == "json":
                    self.assertEqual(json.loads(stream.data)["bound"], 0.00001)
                else:
                    self.assertIn("各自滚阻偏移后", stream.data.decode("utf-8"))

    def test_write_flush_zero_none_and_prefix_failures_never_append_error_to_report(self):
        for output_format in ("json", "html"):
            for failure in ("write", "flush", "zero", "none", "prefix"):
                with self.subTest(format=output_format, failure=failure):
                    stream = ShortStream(fail=failure, binary=output_format == "html")
                    wrapper = type("Borrowed", (), {"buffer": stream})() if output_format == "html" else stream
                    with patch.object(sys, "stdout", wrapper):
                        self.assertEqual(interval.main(BASE + ["--candidate-crr-bound", "0", "--format", output_format]), 1)
                        self.assertIs(sys.stdout, wrapper)
                    self.assertFalse(stream.closed)
                    self.assertNotIn('"error"', stream.data.decode("utf-8", errors="ignore") if isinstance(stream.data, bytes) else stream.data)

    def test_closed_and_read_only_streams_fail_without_detach_or_replacement(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "read-only-output"
            path.write_bytes(b"original")
            for output_format in ("json", "html"):
                with path.open("r", encoding="utf-8") as borrowed, patch.object(sys, "stdout", borrowed):
                    self.assertEqual(interval.main(BASE + ["--candidate-crr-bound", "0", "--format", output_format]), 1)
                    self.assertIs(sys.stdout, borrowed)
                    self.assertFalse(borrowed.closed)
                self.assertEqual(path.read_bytes(), b"original")
            stream = StringIO()
            stream.close()
            with patch.object(sys, "stdout", stream):
                self.assertEqual(interval.main(BASE + ["--candidate-crr-bound", "0"]), 1)

    def test_process_read_only_output_handle_is_exit_one(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "read-only-output"
            path.write_bytes(b"original")
            for output_format in ("json", "html"):
                argv = [sys.executable, "-B", "-m", "tools.qa.rd72_interval", *BASE,
                        "--candidate-crr-bound", "0", "--format", output_format]
                with path.open("rb") as stream:
                    process = subprocess.run(argv, cwd=ROOT, stdout=stream, stderr=subprocess.PIPE)
                self.assertEqual(process.returncode, 1, process.stderr)
                self.assertNotIn(b"Exception ignored", process.stderr)
                self.assertEqual(path.read_bytes(), b"original")

    def test_process_encoding_unbuffered_closed_pipe_and_shutdown_exit_code(self):
        base = [sys.executable, "-B", "-m", "tools.qa.rd72_interval", *BASE, "--candidate-crr-bound", "0.00001"]
        for output_format in ("json", "html"):
            expected = None
            for encoding, unbuffered in (("ascii", False), ("gbk", False), ("utf-8", True)):
                env = os.environ | {"PYTHONIOENCODING": encoding, "PYTHONUNBUFFERED": "1" if unbuffered else "0"}
                process = subprocess.run(base + ["--format", output_format], cwd=ROOT, env=env, capture_output=True)
                self.assertEqual(process.returncode, 0, process.stderr)
                self.assertEqual(process.stderr, b"")
                if expected is None:
                    expected = process.stdout
                self.assertEqual(process.stdout, expected)
                if output_format == "html":
                    self.assertFalse(process.stdout.startswith(b"\xef\xbb\xbf"))
                    self.assertIn("各自滚阻偏移后", process.stdout.decode("utf-8"))
                else:
                    self.assertEqual(json.loads(process.stdout)["schema"], "rd72-candidate-crr-sensitivity-1")
            read_fd, write_fd = os.pipe()
            os.close(read_fd)
            try:
                process = subprocess.run(base + ["--format", output_format], cwd=ROOT, stdout=write_fd, stderr=subprocess.PIPE)
            finally:
                os.close(write_fd)
            self.assertEqual(process.returncode, 1, process.stderr)
            self.assertNotEqual(process.returncode, 120)
            self.assertNotIn(b"Exception ignored", process.stderr)


class CandidateReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.definition = load_definition(PILOT)
        cls.plan = make_plan(cls.definition)

    def test_four_shared_zero_axes_signed_values_priorities_and_snapshot_immutability(self):
        snapshot = candidate_sensitivity(self.definition, self.plan, Fraction("0.00001"))
        original = copy.deepcopy(snapshot)
        document = render_html(snapshot)
        parsed = Document(document)
        text = " ".join(parsed.text)
        self.assertEqual(snapshot, original)
        self.assertEqual(sum(attrs.get("class") == "gap-zero" for _, attrs in parsed.tags), 4)
        self.assertEqual(sum(attrs.get("class") == "gap-axis" for _, attrs in parsed.tags), 4)
        self.assertIn("1 个工况可能反转", text)
        self.assertIn("减重方案车重 1550 kg", text)
        self.assertIn("相对名义值偏移", text)
        self.assertIn("先测两种实际载荷", text)
        self.assertIn("1550 kg / 1600 kg", text)
        self.assertIn("100 km/h 的共用 Crr 交点域外", text)
        self.assertIn("不是车体 +X 的力分量", text)
        priorities = [row["scenario_id"] for row in sorted(snapshot["scenarios"], key=lambda row: row["independent_tie_bound"])]
        self.assertEqual(priorities, ["v60_rr10", "v60_rr12", "v100_rr12", "v100_rr10"])
        for row in snapshot["scenarios"]:
            for key in ("nominal_gap_W", "min_gap_W", "max_gap_W", "tie_extra_lighter_N"):
                self.assertIn(format(row[key], "+.12g"), text)
            for key in ("lighter_only_tie_crr", "lower_drag_only_tie_crr", "common_tie_crr", "independent_tie_bound"):
                self.assertIn(format(row[key], ".12g"), text)
            for case_id in row["case_ids"].values():
                self.assertIn(case_id, text)

    def test_exact_touch_and_tiny_nonzero_values_keep_backend_relation(self):
        for name, star in STARS.items():
            snapshot = candidate_sensitivity(self.definition, self.plan, star)
            row = next(row for row in snapshot["scenarios"] if row["scenario_id"] == name)
            self.assertEqual(row["relation"], "touches boundary")
            self.assertIn("触边 · 最坏端点恰好持平", render_html(snapshot))
        snapshot = candidate_sensitivity(self.definition, self.plan, Fraction(0))
        row = snapshot["scenarios"][0]
        row.update(nominal_gap_W=1e-200, min_gap_W=1e-200, max_gap_W=1e-200)
        html = render_html(snapshot)
        self.assertIn("+1e-200 W", html)
        self.assertIn("确定 · 区间内保持名义领先", html)
        row.update(relation="only tie", nominal_preferred="tie", nominal_gap_W=0, min_gap_W=0, max_gap_W=0)
        self.assertIn("真并列 · 区间仅含零", render_html(snapshot))

    def test_offline_escape_responsive_print_and_limitations_in_both_modes(self):
        snapshot = candidate_sensitivity(self.definition, self.plan, Fraction(0))
        attack = '<script src="https://example.invalid/">&bad</script>'
        snapshot["study_id"] = attack
        document = render_html(snapshot, candidate_bound_text="0." + "0" * 60)
        parsed = Document(document)
        self.assertNotIn(attack, document)
        self.assertIn(attack, " ".join(parsed.text))
        self.assertIn("0." + "0" * 60, document)
        for tag, attrs in parsed.tags:
            self.assertNotIn(tag, {"script", "iframe", "object", "embed", "link", "img"})
            self.assertNotIn("src", attrs)
            self.assertTrue(all(not key.startswith("on") for key in attrs))
            if "href" in attrs:
                self.assertTrue(attrs["href"].startswith("#"))
        legacy = render_html(interval.analyze(PILOT, "0.010", "0.012"))
        self.assertIn("共同假定限制", legacy)
        for html in (document, legacy):
            for phrase in ("--candidate-crr-bound", "静风", "初始", "无驱动制动", "授权", "未经验证", "unvalidated"):
                self.assertIn(phrase, html)
            self.assertIn("@media print", html)
            self.assertIn("@media(max-width:40rem)", html)
            self.assertNotIn("white-space:nowrap", html)
            self.assertNotIn("overflow:hidden", html)
            self.assertNotIn("min-width:600", html)


if __name__ == "__main__":
    unittest.main()
