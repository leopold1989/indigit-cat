"""RD72-C18: real offline CLI, report semantics, provenance, escaping and precision."""

import copy
from fractions import Fraction
import hashlib
from html.parser import HTMLParser
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from tools.qa import rd72_equivalence as cli
from tools.qa.rd72_equivalence_report import render_html


ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "tools/qa/rd72/pilot.json"
# Captured stdout bytes of #182 under the verified Windows Python 3.12.6 pipe.
PARENT_WINDOWS_SHA256 = "e931e7e80d926617960037c58675a374f3324ac12a4f8f343b0c024b753d1809"


class Document(HTMLParser):
    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.tags = []
        self.values = []
        self.directions = []
        self.text = []
        self.scenarios = []
        self.conversions = []
        self.scenario = None
        self.conversion = None
        self.context_values = []
        self.displays = []
        self.field = None
        self.feed(html)

    def handle_starttag(self, tag, attributes):
        attributes = dict(attributes)
        self.tags.append((tag, attributes))
        if tag == "span" and self.field is not None:
            self.field["depth"] += 1
        if tag == "article":
            self.scenario = attributes.get("data-scenario")
        if "data-conversion" in attributes:
            self.conversion = attributes["data-conversion"]
        if "data-field" in attributes:
            self.values.append((attributes["data-field"], float(attributes["data-value"])))
            self.context_values.append((self.scenario, self.conversion, attributes["data-field"],
                                        float(attributes["data-value"])))
            self.field = {"depth": 1, "context": (self.scenario, self.conversion, attributes["data-field"]),
                          "text": []}
        if "data-direction" in attributes:
            self.directions.append(attributes["data-direction"])
        if tag == "article" and "data-scenario" in attributes:
            self.scenarios.append(attributes["data-scenario"])
        if "data-conversion" in attributes:
            self.conversions.append(attributes["data-conversion"])

    def handle_data(self, data):
        self.text.append(data)
        if self.field is not None:
            self.field["text"].append(data)

    def handle_endtag(self, tag):
        if tag == "span" and self.field is not None:
            self.field["depth"] -= 1
            if self.field["depth"] == 0:
                self.displays.append((*self.field["context"], "".join(self.field["text"])))
                self.field = None
        if tag == "article":
            self.scenario = None
        if tag == "section":
            self.conversion = None


class ReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snapshot = cli.analyze(PILOT)

    def run_cli(self, *arguments, cwd=ROOT, environment=None):
        env = os.environ.copy()
        for key in ("PYTHONIOENCODING", "PYTHONUTF8"):
            env.pop(key, None)
        if environment:
            env.update(environment)
        return subprocess.run([sys.executable, "-B", "-m", "tools.qa.rd72_equivalence", *map(str, arguments)],
                              cwd=cwd, capture_output=True, env=env)

    def test_default_and_explicit_json_preserve_parent_bytes(self):
        default = self.run_cli("--input", PILOT)
        explicit = self.run_cli("--input", PILOT, "--format", "json")
        self.assertEqual((default.returncode, explicit.returncode), (0, 0))
        self.assertEqual(default.stderr, b"")
        self.assertEqual(explicit.stderr, b"")
        self.assertEqual(default.stdout, explicit.stdout)
        self.assertEqual(json.loads(default.stdout), self.snapshot)
        if sys.platform == "win32":
            self.assertEqual(len(default.stdout), 10408)
            self.assertEqual(hashlib.sha256(default.stdout).hexdigest(), PARENT_WINDOWS_SHA256)
        else:
            # print uses the host newline. The parent's Windows bytes have CRLF.
            self.assertEqual(hashlib.sha256(default.stdout.replace(b"\n", b"\r\n")).hexdigest(),
                             PARENT_WINDOWS_SHA256)

    def test_real_html_is_utf8_even_with_ascii_stdout_configuration(self):
        result = self.run_cli("--input", PILOT, "--format", "html",
                              environment={"PYTHONIOENCODING": "ascii"})
        self.assertEqual((result.returncode, result.stderr), (0, b""))
        html = result.stdout.decode("utf-8")
        self.assertTrue(html.startswith('<!doctype html>\n<html lang="zh-CN">'))
        self.assertFalse(result.stdout.startswith(b"\xef\xbb\xbf"))
        self.assertIn("总共减少", html)
        self.assertEqual(html, render_html(self.snapshot))

    def test_all_four_by_two_conversions_match_json_numbers_and_exact_directions(self):
        result = self.run_cli("--input", PILOT, "--format", "html")
        self.assertEqual(result.returncode, 0)
        doc = Document(result.stdout.decode("utf-8"))
        rows = sorted(self.snapshot["scenarios"], key=lambda r: (r["initial_speed_mps"], r["rolling_coefficient_1"]))
        self.assertEqual(doc.scenarios, [row["scenario_id"] for row in rows])
        expected_conversions = [kind for _ in rows for kind in
                                ("mass_to_match_original_cda", "cda_to_match_original_mass")]
        self.assertEqual(doc.conversions, expected_conversions)
        expected_directions = []
        for row in rows:
            for kind, suffix in (("mass_to_match_original_cda", "mass_kg"),
                                  ("cda_to_match_original_mass", "cda_m2")):
                point = row[kind]
                expected_directions.append(point["extra_direction"])
                for prefix in ("total_reduction_", "signed_extra_reduction_", "target_"):
                    key = prefix + suffix
                    self.assertIn((row["scenario_id"], kind, key, point[key]), doc.context_values)
                    places, unit = (3, "kg") if suffix == "mass_kg" else (6, "m²")
                    displayed = abs(point[key]) if prefix == "signed_extra_reduction_" else point[key]
                    self.assertIn((row["scenario_id"], kind, key, f"{displayed:,.{places}f} {unit}"), doc.displays)
                power_key = "original_cda_saving_W" if suffix == "mass_kg" else "original_mass_saving_W"
                self.assertIn((row["scenario_id"], kind, power_key, f'{row[power_key]:,.3f} W'), doc.displays)
                self.assertIn(("original_mass_saving_W", row["original_mass_saving_W"]), doc.values)
                self.assertIn(("original_cda_saving_W", row["original_cda_saving_W"]), doc.values)
                direction = Fraction(point["exact_rationals"]["signed_extra_reduction_" + suffix])
                self.assertEqual(point["extra_direction"], "additional_reduction" if direction > 0
                                 else "less_reduction" if direction < 0 else "tie")
        self.assertEqual(doc.directions, expected_directions)
        text = "".join(doc.text)
        self.assertIn("还需多减", text)
        self.assertIn("可以少减", text)
        # The 60 km/h, higher-rolling case needs less than the proposed 50 kg.
        self.assertIn("43.373", text)
        self.assertIn("6.627", text)
        self.assertIn("1,556.627", text)

    def test_identity_and_scientific_limits_available_in_every_condition(self):
        html = render_html(self.snapshot)
        for row in self.snapshot["scenarios"]:
            start = html.index('<article class="condition"', html.index('id="equivalence"'))
            # Find by the escaped, fixed pilot scenario name rather than row ordering.
            marker = f'data-scenario="{row["scenario_id"]}"'
            article_start = html.rfind("<article", 0, html.index(marker, start))
            article = html[article_start:html.index("</article>", article_start)]
            for value in (self.snapshot["study_identity"], self.snapshot["input_sha256"],
                          self.snapshot["study_id"], row["model_version"], row["csv_schema"],
                          *row["case_ids"].values()):
                self.assertIn(value, article)
            for point in (row["mass_to_match_original_cda"], row["cda_to_match_original_mass"]):
                self.assertIn(point["target_range_relation"], article)
                self.assertIn(point["range_source"], article)
                self.assertIn(point["point_status"], article)
        for text in ("assumed", "analytical", "unvalidated", "设计点未运行", "数值来自输入参数的解析换算",
                     "未做原生重放、实车测量或科学验收",
                     "不等于车辆可制造", "未读取 CSV", "本次原生调用次数"):
            self.assertIn(text, html)

    def test_offline_structure_contains_no_remote_or_active_content_or_local_path(self):
        html = render_html(self.snapshot)
        doc = Document(html)
        self.assertNotIn(str(ROOT), html)
        self.assertNotIn(str(PILOT), html)
        self.assertNotIn("file:", html)
        self.assertNotIn("https:", html)
        self.assertNotIn("http:", html)
        for tag, attrs in doc.tags:
            self.assertNotIn(tag, ("script", "iframe", "object", "embed", "link", "img", "form", "svg"))
            self.assertFalse(any(key.startswith("on") for key in attrs))
            self.assertNotIn("src", attrs)
            self.assertNotIn("srcset", attrs)
            if "href" in attrs:
                self.assertTrue(attrs["href"].startswith("#"))
        self.assertIn("default-src 'none'", html)
        self.assertIn("@media print", html)
        self.assertIn("details > * { display:block !important; }", html)
        self.assertIn("@media (max-width:40rem)", html)
        self.assertIn("font-variant-numeric:tabular-nums", html)

    def test_non_ascii_source_host_and_input_are_equally_usable(self):
        with tempfile.TemporaryDirectory(prefix="rd72-c18-中文-") as directory:
            host = Path(directory)
            source = host / "输入 中文.json"
            source.write_bytes(PILOT.read_bytes())
            result = self.run_cli("--input", source, "--format", "html", cwd=host,
                                  environment={"PYTHONPATH": str(ROOT), "PYTHONIOENCODING": "ascii"})
            self.assertEqual((result.returncode, result.stderr), (0, b""))
            self.assertEqual(result.stdout.decode("utf-8"), render_html(self.snapshot))
            self.assertNotIn(str(host), result.stdout.decode("utf-8"))
            self.assertEqual(source.read_bytes(), PILOT.read_bytes())

    def test_documented_byte_preserving_export_refuses_overwrite_and_failed_html(self):
        documentation = (ROOT / "tools/qa/rd72/EQUIVALENCE.md").read_text(encoding="utf-8")
        helper = documentation.split("$saveEquivalence = @'\n", 1)[1].split("\n'@", 1)[0]
        with tempfile.TemporaryDirectory(prefix="rd72-c18-保存-") as directory:
            target = Path(directory) / "报告 中文.html"
            argv = [sys.executable, "-B", "-c", helper, str(target), "--input", str(PILOT), "--format", "html"]
            saved = subprocess.run(argv, cwd=ROOT, capture_output=True)
            self.assertEqual((saved.returncode, saved.stdout, saved.stderr), (0, b"", b""))
            original = target.read_bytes()
            self.assertEqual(original, render_html(self.snapshot).encode("utf-8"))
            refused = subprocess.run(argv, cwd=ROOT, capture_output=True)
            self.assertNotEqual(refused.returncode, 0)
            self.assertIn(b"preserved unchanged", refused.stderr)
            self.assertEqual(target.read_bytes(), original)
            missing = Path(directory) / "PRIVATE_MARKER"
            output = Path(directory) / "must-not-exist.html"
            failed = subprocess.run([sys.executable, "-B", "-c", helper, str(output), "--input", str(missing),
                                     "--format", "html"], cwd=ROOT, capture_output=True)
            self.assertEqual((failed.returncode, failed.stderr), (2, b""))
            self.assertEqual(json.loads(failed.stdout)["command_status"], "failed")
            self.assertNotIn(b"PRIVATE_MARKER", failed.stdout)
            self.assertFalse(output.exists())

    def test_failure_is_nonzero_json_for_html_and_never_echoes_input(self):
        with tempfile.TemporaryDirectory(prefix="rd72-c18-PRIVATE_MARKER-") as directory:
            source = Path(directory) / "PRIVATE_MARKER.json"
            invalid_inputs = [b'\xff', b'{"PRIVATE_MARKER":', b' ' * 262145]
            altered = json.loads(PILOT.read_text(encoding="utf-8"))
            altered["title"] = '<script src="https://PRIVATE_MARKER/"></script>'
            invalid_inputs.append(json.dumps(altered).encode("utf-8"))
            for raw in invalid_inputs:
                source.write_bytes(raw)
                for fmt in ("json", "html"):
                    with self.subTest(raw=raw[:30], fmt=fmt):
                        result = self.run_cli("--input", source, "--format", fmt)
                        self.assertEqual((result.returncode, result.stderr), (2, b""))
                        self.assertEqual(json.loads(result.stdout)["command_status"], "failed")
                        self.assertNotIn(b"PRIVATE_MARKER", result.stdout)
                        self.assertNotIn(b"<!doctype", result.stdout)
                        self.assertEqual(source.read_bytes(), raw)
            for args in (("--format", "html"), ("--input", source, "--format", "PRIVATE_MARKER"),
                         ("--input", source, "--fo", "html"),
                         ("--input", Path(directory) / "missing-PRIVATE_MARKER", "--format", "html")):
                result = self.run_cli(*args)
                self.assertEqual((result.returncode, result.stderr), (2, b""))
                self.assertEqual(json.loads(result.stdout)["command_status"], "failed")
                self.assertNotIn(b"PRIVATE_MARKER", result.stdout)

    def test_rendering_is_read_only_once_analyzed_and_never_launches_process(self):
        before = copy.deepcopy(self.snapshot)
        output = io.BytesIO()
        stdout = io.TextIOWrapper(output, encoding="ascii")
        with patch.object(cli, "analyze", return_value=self.snapshot) as analyze, \
             patch("pathlib.Path.open", side_effect=AssertionError("no reread")), \
             patch("subprocess.Popen", side_effect=AssertionError("no processes")), \
             patch("sys.stdout", stdout):
            code = cli.main(["--input", str(PILOT), "--format", "html"])
        self.assertEqual(code, 0)
        analyze.assert_called_once_with(PILOT)
        self.assertEqual(self.snapshot, before)
        self.assertEqual(output.getvalue().decode("utf-8"), render_html(before))

    def test_escaping_inert_text_in_every_external_text_position(self):
        snapshot = copy.deepcopy(self.snapshot)
        attack = '<script src="https://bad.invalid/">中文 & \'</script>'
        snapshot.update(study_id=attack, study_identity=attack, input_sha256=attack, scope=attack,
                        labels=[attack], limitations=[attack], numeric_basis=attack)
        snapshot["formulae"] = {attack: attack}
        snapshot["constants"] = {attack: attack}
        for row in snapshot["scenarios"]:
            row.update(scenario_id=attack, model_version=attack, csv_schema=attack, case_ids={attack: attack})
            for kind in ("mass_to_match_original_cda", "cda_to_match_original_mass"):
                row[kind].update(range_source=attack, point_status=attack, target_range_relation=attack)
        html = render_html(snapshot)
        self.assertNotIn(attack, html)
        self.assertIn("&lt;script", html)
        doc = Document(html)
        self.assertIn(attack, "".join(doc.text))
        self.assertNotIn("script", [tag for tag, _ in doc.tags])
        self.assertFalse(any("src" in attrs for _, attrs in doc.tags))

    def test_near_zero_and_exact_tie_directions_do_not_use_display_rounding(self):
        for direction, exact, expected in (("additional_reduction", "1/1000000000000", "还需多减"),
                                            ("less_reduction", "-1/1000000000000", "可以少减"),
                                            ("tie", "0", "无需追加")):
            snapshot = copy.deepcopy(self.snapshot)
            for row in snapshot["scenarios"]:
                row["original_mass_saving_W"] = row["original_cda_saving_W"] = 1.0
                for kind, suffix in (("mass_to_match_original_cda", "mass_kg"),
                                      ("cda_to_match_original_mass", "cda_m2")):
                    point = row[kind]
                    key = "signed_extra_reduction_" + suffix
                    point.update(extra_direction=direction)
                    point[key] = float(Fraction(exact))
                    point["exact_rationals"][key] = exact
            html = render_html(snapshot)
            doc = Document(html)
            self.assertEqual(doc.directions, [direction] * 8)
            self.assertEqual("".join(doc.text).count(expected), 8)
            if exact != "0":
                self.assertIn("&lt;0.001", html)
                self.assertIn("&lt;0.000001", html)
                self.assertNotIn("无需追加", html)
                self.assertIn("降低 CdA 节省更多" if direction == "additional_reduction" else "减重节省更多", html)
            else:
                self.assertIn("两项节省相同", html)
                self.assertNotIn("可以少减", html)

    def test_failed_snapshot_and_output_failure_cannot_become_success(self):
        with self.assertRaises(ValueError):
            render_html({"command_status": "failed"})
        output = io.StringIO()
        with patch("tools.qa.rd72_equivalence_report.render_html", side_effect=ValueError("PRIVATE_MARKER")), \
             patch("sys.stdout", output):
            code = cli.main(["--input", str(PILOT), "--format", "html"])
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(output.getvalue())["command_status"], "failed")
        self.assertNotIn("PRIVATE_MARKER", output.getvalue())
        sink = type("Sink", (), {"buffer": type("Buffer", (), {
            "write": lambda self, data: (_ for _ in ()).throw(OSError("broken output"))})()})()
        with patch("sys.stdout", sink):
            self.assertEqual(cli.main(["--input", str(PILOT), "--format", "html"]), 1)


if __name__ == "__main__":
    unittest.main()
