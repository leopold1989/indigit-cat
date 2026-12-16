"""C27 CLI ambiguity protection and offline interval presentation contracts."""

import copy
from contextlib import redirect_stderr, redirect_stdout
from html.parser import HTMLParser
from io import BytesIO, StringIO, TextIOWrapper
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from tools.qa import rd72_interval as interval
from tools.qa.rd72_interval_report import render_html


ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "tools/qa/rd72/pilot.json"
BOUNDS = ["--crr-min", "0.010", "--crr-max", "0.012"]


class _Document(HTMLParser):
    def __init__(self, document):
        super().__init__(convert_charrefs=True)
        self.tags = []
        self.text = []
        self.feed(document)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))

    def handle_data(self, data):
        self.text.append(data)


class IntervalArgumentTests(unittest.TestCase):
    def test_every_duplicate_option_is_rejected_before_file_access(self):
        options = {"--input": str(PILOT), "--crr-min": "0.010",
                   "--crr-max": "0.012", "--format": "html"}
        for option, value in options.items():
            for first_equals in (False, True):
                for second_equals in (False, True):
                    first = [f"{option}={value}"] if first_equals else [option, value]
                    second = [f"{option}={value}"] if second_equals else [option, value]
                    args = ([] if option == "--input" else ["--input", str(PILOT)]) + first + second
                    with self.subTest(option=option, forms=(first_equals, second_equals)):
                        with patch.object(interval, "load_definition") as load:
                            with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
                                self.assertEqual(interval.main(args), 2)
                            load.assert_not_called()
                        result = json.loads(out.getvalue())
                        self.assertEqual(result["command_status"], "failed")
                        self.assertEqual(result["error"]["path"], "$arguments")
                        self.assertEqual(result["error"]["reason"], f"duplicate option: {option}")
                        self.assertEqual(err.getvalue(), "")
                        self.assertNotIn("<!doctype", out.getvalue())

    def test_both_decision_changing_orders_fail(self):
        for values in (("0.010", "0.011"), ("0.011", "0.010")):
            args = ["--input", str(PILOT), "--crr-min", values[0], "--crr-min", values[1],
                    "--crr-max", "0.012", "--format", "html"]
            with patch.object(interval, "analyze") as analyze, redirect_stdout(StringIO()) as out:
                self.assertEqual(interval.main(args), 2)
            analyze.assert_not_called()
            self.assertEqual(json.loads(out.getvalue())["interval_relation"], "illegal")

    def test_invalid_format_fails_without_input_io(self):
        with patch.object(interval, "load_definition") as load, redirect_stdout(StringIO()) as out:
            self.assertEqual(interval.main(["--input", "missing", "--format", "HTML"]), 2)
        load.assert_not_called()
        self.assertEqual(json.loads(out.getvalue())["error"]["path"], "$arguments")

    def test_html_errors_keep_original_json_stream(self):
        for bounds in (["--crr-min", "0.01"], ["--crr-min", "<script>", "--crr-max", "0.01"],
                       ["--crr-min", "0.012", "--crr-max", "0.010"],
                       ["--crr-min", "0.01", "--crr-max", "0.03"]):
            with self.subTest(bounds=bounds), redirect_stdout(StringIO()) as out:
                code = interval.main(["--input", str(PILOT), *bounds, "--format", "html"])
            self.assertEqual(code, 2)
            self.assertEqual(json.loads(out.getvalue())["command_status"], "failed")
            self.assertNotIn("<!doctype", out.getvalue())

    def test_single_analysis_and_utf8_bytes_ignore_text_wrapper_encoding(self):
        snapshot = interval.analyze(PILOT, "0.010", "0.012")
        for encoding in ("ascii", "cp1252", "gbk", "utf-8"):
            stream = BytesIO()
            wrapper = TextIOWrapper(stream, encoding=encoding)
            with self.subTest(encoding=encoding), patch.object(interval, "analyze", return_value=snapshot) as analyze:
                with patch.object(sys, "stdout", wrapper):
                    self.assertEqual(interval.main(["--input", str(PILOT), *BOUNDS, "--format", "html"]), 0)
                analyze.assert_called_once_with(PILOT, "0.010", "0.012")
            data = stream.getvalue()
            self.assertEqual(data, render_html(snapshot).encode("utf-8"))
            self.assertFalse(data.startswith(b"\xef\xbb\xbf"))
            wrapper.detach()

    def test_real_process_encoding_and_explicit_default_json(self):
        base = [sys.executable, "-B", "-m", "tools.qa.rd72_interval", "--input", str(PILOT), *BOUNDS]
        default = subprocess.run(base, cwd=ROOT, capture_output=True, timeout=30)
        explicit = subprocess.run(base + ["--format=json"], cwd=ROOT, capture_output=True, timeout=30)
        self.assertEqual((default.returncode, explicit.returncode), (0, 0))
        self.assertEqual(default.stdout, explicit.stdout)
        expected = render_html(interval.analyze(PILOT, "0.010", "0.012")).encode("utf-8")
        for encoding in ("ascii", "cp1252", "gbk", "utf-8"):
            with self.subTest(encoding=encoding):
                process = subprocess.run(base + ["--format", "html"], cwd=ROOT,
                                         env=os.environ | {"PYTHONIOENCODING": encoding},
                                         capture_output=True, timeout=30)
                self.assertEqual(process.returncode, 0)
                self.assertEqual(process.stderr, b"")
                self.assertEqual(process.stdout, expected)

    def test_html_write_failure_is_an_explicit_nonzero_exit(self):
        with patch.object(sys, "stdout") as out:
            out.buffer.write.side_effect = OSError("output stream unavailable")
            self.assertEqual(interval.main(["--input", str(PILOT), *BOUNDS, "--format", "html"]), 1)
            out.write.assert_not_called()


class IntervalReportTests(unittest.TestCase):
    def snapshot(self, lo="0.010", hi="0.012"):
        result = interval.analyze(PILOT, lo, hi)
        self.assertEqual(result["command_status"], "ok")
        return result

    def test_crossing_decision_domain_and_both_endpoint_power_values(self):
        snapshot = self.snapshot()
        original = copy.deepcopy(snapshot)
        document = render_html(snapshot)
        self.assertEqual(snapshot, original)
        parsed = _Document(document)
        text = " ".join(parsed.text)
        self.assertIn("优先补测：60 km/h（v60）", text)
        self.assertIn("100 km/h（v100）", text)
        self.assertIn("不按名义值取整", text)
        self.assertIn("域外数学交点", text)
        axes = [attrs for tag, attrs in parsed.tags if attrs.get("class") == "axis"]
        self.assertEqual(len(axes), 2)
        critical_marks = [attrs for tag, attrs in parsed.tags if attrs.get("class") == "critical-mark"]
        self.assertEqual(len(critical_marks), 1)
        self.assertEqual(critical_marks[0]["style"], "left:52.0480150374%")
        for row in snapshot["speeds"]:
            self.assertIn(row["crr_critical_text"], text)
            for endpoint in row["endpoint_deltas_W"].values():
                for key in ("saving_mass_W", "saving_drag_W", "drag_minus_mass_W"):
                    self.assertIn(format(endpoint[key], ".8g") + " W", text)

    def test_stable_zero_unknown_and_exact_relation_explanations(self):
        for lo, hi, expected in (("0.011", "0.012", "区间内稳定"),
                                 ("0.010", "0.010", "零宽区间：单点假设"),
                                 (None, None, "区间未知，补测优先级未确定")):
            with self.subTest(lo=lo, hi=hi):
                document = render_html(self.snapshot(lo, hi))
                self.assertIn(expected, document)
                self.assertNotIn("优先补测：60 km/h（v60）", document)
                if lo is None:
                    self.assertNotIn('class="endpoint"', document)
        for relation, expected in (("touches boundary", "端点触碰临界"), ("only tie", "仅真并列")):
            snapshot = self.snapshot()
            snapshot["speeds"][0]["interval_relation"] = relation
            snapshot["speeds"][0]["stable_choice_in_interval"] = "tie" if relation == "only tie" else None
            snapshot["remeasure_priority_speeds"] = []
            self.assertIn(expected, render_html(snapshot))

    def test_narrow_keeps_distinct_literals_without_widening_the_diagram(self):
        lo, hi = "0.0104096030074830191417", "0.0104096030074830191419"
        snapshot = self.snapshot(lo, hi)
        self.assertEqual(float(lo), float(hi))
        document = render_html(snapshot)
        self.assertIn(lo, document)
        self.assertIn(hi, document)
        self.assertIn("区间极窄", document)
        self.assertIn("优先补测：60 km/h（v60）", document)
        self.assertNotIn('class="band"', document)
        self.assertEqual(document.count('class="point"'), 2)

    def test_displayed_critical_never_controls_classification(self):
        snapshot = self.snapshot("0.0104096030074830191417", "0.0104096030074830191419")
        snapshot["speeds"][0]["crr_critical_text"] = snapshot["crr_interval"]["min_text"]
        self.assertIn("区间内会反转", render_html(snapshot))
        self.assertIn("优先补测：60 km/h（v60）", render_html(snapshot))

    def test_long_decimal_retention_text_escaping_and_no_remote_or_executable_content(self):
        lo, hi = "0.010" + "0" * 59, "0.012" + "0" * 59
        snapshot = self.snapshot(lo, hi)
        attack = '<script src="https://example.invalid/">&bad</script>'
        snapshot["input"] = attack
        snapshot["study_id"] = attack
        document = render_html(snapshot)
        parsed = _Document(document)
        self.assertIn(lo, document)
        self.assertIn(hi, document)
        self.assertIn(attack, " ".join(parsed.text))
        self.assertNotIn(attack, document)
        for tag, attrs in parsed.tags:
            self.assertNotIn(tag, {"script", "iframe", "object", "embed", "link", "img"})
            self.assertNotIn("src", attrs)
            self.assertTrue(all(not key.startswith("on") for key in attrs))
            if "href" in attrs:
                self.assertTrue(attrs["href"].startswith("#"))
        self.assertIn("overflow-wrap:anywhere", document)
        self.assertNotIn("white-space:nowrap", document)
        self.assertIn("@media print", document)
        self.assertIn("default-src 'none'", document)

    def test_failed_snapshot_is_not_rendered(self):
        with self.assertRaises(ValueError):
            render_html(interval.analyze(PILOT, "0.012", "0.01"))


if __name__ == "__main__":
    unittest.main()
