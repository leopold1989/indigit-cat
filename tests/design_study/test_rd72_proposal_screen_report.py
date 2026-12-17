"""C29: byte compatibility, one-snapshot HTML, precision and offline semantics."""

import copy
from decimal import Decimal
import hashlib
from html.parser import HTMLParser
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from tools.qa import rd72_proposal_screen as cli
from tools.qa import rd72_proposal_input as input_module
from tools.qa.rd72_proposal_screen_report import render_html

ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "tools/qa/rd72/pilot.json"
BASE_ARGS = ["--input", "tools/qa/rd72/pilot.json"]
TARGETS = (("--mass-kg", "1540"), ("--drag-area-m2", "0.61"), ("--mass-kg", "1570"),
           ("--mass-kg", "1547.951984962585"), ("--drag-area-m2", "0.6499999999999999"))
# Actual #228 command captures on Windows Python 3.12.6, before editing C29.
# Each entry: argv, exit code, SHA256(stdout), SHA256(stderr), including CRLF.
PARENT_CAPTURES = [(['--input', 'tools/qa/rd72/pilot.json', '--mass-kg', '1540'],
  0,
  'd620d38f4d8c4c96c3375579a8c57798c629e51ec3c0681f3dd6003d823f7216',
  'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'),
 (['--input', 'tools/qa/rd72/pilot.json', '--drag-area-m2', '0.61'],
  0,
  'bfd108072a97afd3a64fe981557cd7050907275872553c0684a2e1093fc308b4',
  'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'),
 (['--input', 'tools/qa/rd72/pilot.json', '--mass-kg', '1570'],
  0,
  '7d778814cdc50f80c3f7d7111fde48149425595aaebcf67ee00d3cf933b9b4ac',
  'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'),
 (['--input', 'tools/qa/rd72/pilot.json', '--mass-kg', '1547.951984962585'],
  0,
  '8428670f54abdbd5634477b2d762817a68d98598178368689e80406edd1c6602',
  'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'),
 (['--input', 'tools/qa/rd72/pilot.json', '--drag-area-m2', '0.6499999999999999'],
  0,
  '970c8c23ab3cf0e9591542edf1034726fb5612cb534490ad0215019cfd3a7e89',
  'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'),
 (['--input', 'tools/qa/rd72/pilot.json', '--mass-kg', '1550'],
  2,
  'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
  '3c390e2210496f0c1653a19533d97666f95561d4045388b92ef50edaaeebcd21'),
 (['--input', 'tools/qa/rd72/pilot.json', '--mass-kg', 'PRIVATE_VALUE'],
  2,
  'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
  'e10a0be5090be0b6c18dea425e2067b633b2e3e46003df5afbc1ebf47bba297b'),
 (['--input', 'tools/qa/rd72/pilot.json', '--mass-kg', '1540', '--drag-area-m2', '0.61'],
  2,
  'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
  '8785d2409726017e580e025bc48650362f8f4acb6294d9bce7a8a113bd5456af'),
 (['--input', 'tools/qa/rd72/pilot.json', '--mass-kg', '1540', '--mass-kg', '1530'],
  2,
  'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
  '8785d2409726017e580e025bc48650362f8f4acb6294d9bce7a8a113bd5456af'),
 (['--input', 'tools/qa/rd72/pilot.json', '--mass', '1540'],
  2,
  'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
  '8785d2409726017e580e025bc48650362f8f4acb6294d9bce7a8a113bd5456af'),
 (['--input', 'PRIVATE_PATH/no-such.json', '--mass-kg', '1540'],
  2,
  'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
  '257590eca31e99b2abbb4217cae98312674faa02f1cf09721f83bcd239e5028f'),
 (['--input', 'file:///PRIVATE_PATH.json', '--mass-kg', '1540'],
  2,
  'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
  '3f57efd9b2a068e647fcd3df734ba458ee8092b69e10e34c00205f489df2290f'),
 (['--input', 'tools/qa/rd72/pilot.json', '--mass-kg=nan'],
  2,
  'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
  '8e7b88d283b73b1a51d8eac882b802075fd06c18c80cbcc7b13f7e4494ad014b'),
 ([],
  2,
  'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
  '8785d2409726017e580e025bc48650362f8f4acb6294d9bce7a8a113bd5456af')]


class Document(HTMLParser):
    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.tags = []
        self.text = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))

    def handle_data(self, data):
        self.text.append(data)


class ReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snapshots = [cli.screen(PILOT, **{"mass_kg" if flag == "--mass-kg" else "drag_area_m2": value})
                         for flag, value in TARGETS]
        cls.pilot_bytes = PILOT.read_bytes()

    def tearDown(self):
        self.assertEqual(PILOT.read_bytes(), self.pilot_bytes)

    def run_cli(self, args, encoding=None, cwd=ROOT):
        env = os.environ.copy()
        if encoding:
            env["PYTHONIOENCODING"] = encoding
        env["PYTHONPATH"] = str(ROOT)
        return subprocess.run([sys.executable, "-B", "-m", "tools.qa.rd72_proposal_screen", *args],
                              cwd=cwd, capture_output=True, env=env)

    def test_default_and_explicit_json_both_streams_match_actual_parent_bytes(self):
        self.assertEqual(len(PARENT_CAPTURES), 14)
        for args, exit_code, stdout_sha, stderr_sha in PARENT_CAPTURES:
            for fmt in ([], ["--format", "json"]):
                with self.subTest(args=args, fmt=fmt):
                    result = self.run_cli([*args, *fmt])
                    self.assertEqual(result.returncode, exit_code)
                    for actual, expected in ((result.stdout, stdout_sha), (result.stderr, stderr_sha)):
                        if sys.platform != "win32":
                            actual = actual.replace(b"\n", b"\r\n")
                        self.assertEqual(hashlib.sha256(actual).hexdigest(), expected)

    def test_five_targets_html_is_deterministic_utf8_without_bom_and_locale_independent(self):
        for target, snapshot in zip(TARGETS, self.snapshots):
            result = self.run_cli([*BASE_ARGS, *target, "--format", "html"], encoding="ascii")
            self.assertEqual((result.returncode, result.stderr), (0, b""))
            self.assertFalse(result.stdout.startswith(b"\xef\xbb\xbf"))
            self.assertEqual(result.stdout, render_html(snapshot).encode("utf-8"))
            self.assertTrue(result.stdout.startswith(b"<!doctype html>\n"))
            self.assertNotIn(b"\r\n", result.stdout)
            self.assertLess(len(result.stdout), 65536)

    def test_four_case_ids_conditions_and_raw_values_match_the_same_snapshot(self):
        for snapshot in self.snapshots:
            html = render_html(snapshot)
            doc = Document(html)
            expected = sorted(snapshot["scenarios"], key=lambda row: (row["speed_m_s"], row["crr"]))
            scenarios = [attrs["data-scenario"] for _, attrs in doc.tags if "data-scenario" in attrs]
            self.assertEqual(scenarios, [row["scenario_id"] for row in expected])
            for row in expected:
                marker = f'<code>{row["scenario_id"]}</code> · 数值与案例身份</summary>'
                start = html.rfind("<details", 0, html.index(marker))
                case = html[start:html.index("</details>", start)]
                for key in ("before_case_id", "after_case_id", "candidate_id", "other_candidate_id", "speed_m_s",
                            "crr", "rho_kg_m3", "before_saving_W", "after_saving_W", "other_saving_W",
                            "change_in_saving_W", "margin_after_W"):
                    self.assertIn(str(row[key]), case, key)
            for key in ("original_study_identity", "source_sha256", "proposal_study_identity"):
                self.assertIn(snapshot[key], html)
            target = re.search(r'<strong class="new num">([^<]+)</strong>', html)[1]
            self.assertEqual(Decimal(target), Decimal(str(snapshot["parameter"]["absolute_target"])))

    def test_nominal_choices_and_change_flags_are_authoritative(self):
        snapshot = copy.deepcopy(self.snapshots[0])
        # Deliberately inconsistent synthetic presentation input: the report must not reclassify.
        for row in snapshot["scenarios"]:
            row.update(preferred_before="lower_drag", preferred_after="lighter", preference_changed=False,
                       margin_after_W=-1e-15)
        html = render_html(snapshot)
        self.assertEqual(html.count("减重方案占优"), 4)
        self.assertEqual(html.count("选择未变"), 4)
        self.assertIn("0 / 4 个工况改变选择", html)
        self.assertNotIn("选择反转", html)
        for row in snapshot["scenarios"]:
            row.update(preferred_after="tie", preference_changed=True, margin_after_W=0)
        tied = render_html(snapshot)
        self.assertEqual(tied.count("<strong>两方案并列</strong>"), 4)
        self.assertIn("4 / 4 个工况改变选择", tied)

    def test_near_zero_sign_and_graph_scale_are_not_amplified_or_rounded_to_tie(self):
        for snapshot in self.snapshots:
            html = render_html(snapshot)
            extent = float(re.search(r'data-extent-w="([^"]+)"', html)[1])
            bars = re.findall(r'style="left:([^%]+)%;width:([^%]+)%"', html)
            ordered = sorted(snapshot["scenarios"], key=lambda row: (row["speed_m_s"], row["crr"]))
            self.assertEqual(len(bars), 4)
            for (left, width), row in zip(bars, ordered):
                expected = abs(row["margin_after_W"]) / extent * 50
                self.assertAlmostEqual(float(width), expected, places=10)
                self.assertAlmostEqual(float(left), 50 if row["margin_after_W"] >= 0 else 50 - expected, places=10)
                if 0 < abs(row["margin_after_W"]) < .001:
                    self.assertIn(f'{row["margin_after_W"]:+.8g} W', html)
                    self.assertNotIn("两方案并列</strong>", html)
        near = self.snapshots[3]
        row = next(row for row in near["scenarios"] if row["scenario_id"] == "v60_rr10")
        self.assertLess(row["margin_after_W"], 0)
        self.assertLess(abs(row["margin_after_W"]), 1e-10)
        self.assertNotEqual(row["preferred_after"], "tie")
        self.assertIn("0.6499999999999999", render_html(self.snapshots[4]))

    def test_weaker_target_names_both_comparison_bases(self):
        snapshot = self.snapshots[2]
        self.assertTrue(all(row["change_in_saving_W"] < 0 < row["after_saving_W"] for row in snapshot["scenarios"]))
        html = render_html(snapshot)
        self.assertIn("目标比上一版差", html)
        self.assertIn("相对原基准仍改善", html)
        self.assertEqual(html.count("节省减少</small>"), 4)
        self.assertIn("change_in_saving_W = 新候选 − 原候选", html)
        self.assertIn("margin_after_W = 新候选 − 固定对照", html)

    def test_both_adjacent_sides_of_the_critical_mass_keep_their_signs(self):
        positive = cli.screen(PILOT, mass_kg="1547.951984962584")
        negative = self.snapshots[3]
        for snapshot, direction, sign in ((positive, "lighter", "+"), (negative, "lower_drag", "-")):
            row = next(row for row in snapshot["scenarios"] if row["scenario_id"] == "v60_rr10")
            self.assertEqual(row["preferred_after"], direction)
            self.assertTrue(0 < abs(row["margin_after_W"]) < 1e-10)
            self.assertIn(sign + f'{abs(row["margin_after_W"]):.8g} W', render_html(snapshot))

    def test_documented_export_preserves_bytes_and_refuses_existing_or_failed_output(self):
        text = (ROOT / "tools/qa/rd72/PROPOSAL_SCREEN.md").read_text(encoding="utf-8")
        helper = text.split("$saveScreen = @'\n", 1)[1].split("\n'@", 1)[0]
        with tempfile.TemporaryDirectory(prefix="c29-保存-") as directory:
            target = Path(directory) / "报告.html"
            argv = [sys.executable, "-B", "-c", helper, str(target), *BASE_ARGS, "--mass-kg", "1540", "--format", "html"]
            saved = subprocess.run(argv, cwd=ROOT, capture_output=True)
            self.assertEqual((saved.returncode, saved.stdout, saved.stderr), (0, b"", b""))
            original = target.read_bytes()
            self.assertEqual(original, render_html(self.snapshots[0]).encode("utf-8"))
            refused = subprocess.run(argv, cwd=ROOT, capture_output=True)
            self.assertEqual(refused.returncode, 1)
            self.assertIn(b"preserved unchanged", refused.stderr)
            self.assertEqual(target.read_bytes(), original)
            missing = Path(directory) / "PRIVATE_PATH.json"
            failed_output = Path(directory) / "failed.html"
            failed = subprocess.run([sys.executable, "-B", "-c", helper, str(failed_output), "--input", str(missing),
                                     "--mass-kg", "1540", "--format", "html"], cwd=ROOT, capture_output=True)
            self.assertEqual((failed.returncode, failed.stdout), (2, b""))
            self.assertNotIn(b"PRIVATE_PATH", failed.stderr)
            self.assertFalse(failed_output.exists())

    def test_one_screen_one_proposal_one_file_read_and_renderer_cannot_do_io(self):
        buffer = io.BytesIO()
        stdout = io.TextIOWrapper(buffer, encoding="ascii")
        with patch.object(cli, "screen", wraps=cli.screen) as screen, \
             patch.object(cli, "propose", wraps=cli.propose) as propose, \
             patch.object(input_module, "read_bounded_bytes", wraps=input_module.read_bounded_bytes) as read, \
             patch("subprocess.Popen", side_effect=AssertionError("no process")), patch("sys.stdout", stdout):
            code = cli.main(["--input", str(PILOT), "--mass-kg", "1540", "--format", "html"])
        self.assertEqual(code, 0)
        screen.assert_called_once()
        propose.assert_called_once()
        read.assert_called_once()
        original = copy.deepcopy(self.snapshots[0])
        with patch("pathlib.Path.open", side_effect=AssertionError("no input I/O")), \
             patch("builtins.open", side_effect=AssertionError("no I/O")), \
             patch.object(cli, "screen", side_effect=AssertionError("no second screen")):
            html = render_html(original)
        self.assertEqual(original, self.snapshots[0])
        self.assertEqual(buffer.getvalue().decode("utf-8"), html)

    def test_offline_semantics_accessibility_hooks_and_scientific_limits(self):
        html = render_html(self.snapshots[0])
        doc = Document(html)
        for tag, attrs in doc.tags:
            self.assertNotIn(tag, ("script", "iframe", "object", "embed", "link", "img", "form", "svg"))
            self.assertFalse(any(key.startswith("on") for key in attrs))
            self.assertNotIn("src", attrs)
            if "href" in attrs:
                self.assertTrue(attrs["href"].startswith("#"))
        for text in ("assumed", "unvalidated", "unknown", "静风", "平路", "零油门", "零制动",
                     "已启动调用 0", "后续运行未授权", "写回未批准", "未校准研究原型", "default-src 'none'",
                     ":focus-visible", "@media(max-width:", "@media print", "details::details-content"):
            self.assertIn(text, html)
        self.assertNotIn(str(ROOT), html)

    def test_external_text_is_escaped_in_content_and_attribute_contexts(self):
        snapshot = copy.deepcopy(self.snapshots[0])
        attack = '<script src="https://bad.invalid/">中文 & \'</script>'
        for key in ("original_study_identity", "proposal_study_identity", "source_sha256", "source", "results", "scientific_validation"):
            snapshot[key] = attack
        for row in snapshot["scenarios"]:
            row.update(scenario_id=attack, before_case_id=attack, after_case_id=attack, candidate_id=attack, other_candidate_id="lower_drag")
        html = render_html(snapshot)
        self.assertNotIn(attack, html)
        self.assertIn("&lt;script", html)
        self.assertIn("&quot;", html)
        doc = Document(html)
        self.assertNotIn("script", [tag for tag, _ in doc.tags])
        self.assertIn(attack, ''.join(doc.text))

    def test_invalid_format_is_rejected_before_analysis_without_echo(self):
        invalid = (["--format", "PRIVATE_VALUE"], ["--format", "html", "--format", "html"],
                   ["--format", "json", "--format", "html"], ["--for", "html"], ["--format"])
        for suffix in invalid:
            out, error = io.StringIO(), io.StringIO()
            with patch.object(cli, "screen", side_effect=AssertionError("no analysis")), \
                 patch("sys.stdout", out), patch("sys.stderr", error):
                self.assertEqual(cli.main([*BASE_ARGS, "--mass-kg", "1540", *suffix]), 2)
            self.assertEqual(out.getvalue(), "")
            self.assertNotIn("PRIVATE_VALUE", error.getvalue())
            self.assertEqual(json.loads(error.getvalue())["error"]["path"], "$arguments")

    def test_errors_stay_json_on_stderr_and_preserve_input_bytes(self):
        with tempfile.TemporaryDirectory(prefix="c29-PRIVATE_PATH-") as directory:
            source = Path(directory) / "PRIVATE_PATH.json"
            for raw in (b'\xff', b'{"PRIVATE_INPUT":', b'x' * 262145, self.pilot_bytes.replace(b'planning', b'PRIVATE_INPUT')):
                source.write_bytes(raw)
                result = self.run_cli(["--input", str(source), "--mass-kg", "1540", "--format", "html"])
                self.assertEqual((result.returncode, result.stdout), (2, b""))
                self.assertEqual(json.loads(result.stderr)["command_status"], "failed")
                self.assertNotIn(b"PRIVATE", result.stderr)
                self.assertNotIn(b"<!doctype", result.stderr)
                self.assertEqual(source.read_bytes(), raw)

    def test_unicode_path_and_ascii_console_still_produce_the_same_utf8(self):
        with tempfile.TemporaryDirectory(prefix="c29-中文-") as directory:
            source = Path(directory) / "输入 中文.json"
            source.write_bytes(self.pilot_bytes)
            result = self.run_cli(["--input", str(source), "--mass-kg", "1540", "--format", "html"],
                                  encoding="ascii", cwd=directory)
            self.assertEqual((result.returncode, result.stderr), (0, b""))
            self.assertEqual(result.stdout, render_html(self.snapshots[0]).encode("utf-8"))

    def test_real_closed_pipe_returns_one_without_shutdown_traceback(self):
        for fmt in ("json", "html"):
            process = subprocess.Popen([sys.executable, "-B", "-m", "tools.qa.rd72_proposal_screen",
                                        *BASE_ARGS, "--mass-kg", "1540", "--format", fmt],
                                       cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            process.stdout.close()
            error = process.stderr.read()
            process.stderr.close()
            self.assertEqual(process.wait(timeout=10), 1)
            self.assertEqual(json.loads(error)["error"]["code"], "output_io")
            self.assertNotIn(b"Traceback", error)
            self.assertNotIn(b"Exception ignored", error)

    def test_output_write_and_flush_failures_have_explicit_nonzero_diagnostic(self):
        class Broken:
            def __init__(self, fail_on):
                self.buffer = self
                self.fail_on = fail_on

            def write(self, data):
                if self.fail_on == "write":
                    raise OSError("PRIVATE_OUTPUT")
                return 0 if self.fail_on == "short" else len(data)

            def flush(self):
                raise OSError("PRIVATE_OUTPUT")

            def close(self):
                raise OSError("PRIVATE_OUTPUT")

        for fmt in ("json", "html"):
            for fail_on in ("write", "flush"):
                error = io.StringIO()
                with patch.object(cli, "screen", return_value=self.snapshots[0]), \
                     patch("sys.stdout", Broken(fail_on)), patch("sys.stderr", error):
                    code = cli.main([*BASE_ARGS, "--mass-kg", "1540", "--format", fmt])
                self.assertEqual(code, 1)
                failure = json.loads(error.getvalue())
                self.assertEqual(failure["error"]["code"], "output_io")
                self.assertEqual(failure["error"]["path"], "$stdout")
                self.assertNotIn("PRIVATE_OUTPUT", error.getvalue())
        error = io.StringIO()
        with patch.object(cli, "screen", return_value=self.snapshots[0]), \
             patch("sys.stdout", Broken("short")), patch("sys.stderr", error):
            self.assertEqual(cli.main([*BASE_ARGS, "--mass-kg", "1540", "--format", "html"]), 1)
        self.assertEqual(json.loads(error.getvalue())["error"]["code"], "output_io")


if __name__ == "__main__":
    unittest.main()
