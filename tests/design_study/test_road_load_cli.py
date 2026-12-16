from contextlib import redirect_stderr, redirect_stdout
from io import BytesIO, StringIO, TextIOWrapper
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tests.design_study.test_report_support import ParsedReport
from tests.design_study.test_road_load import create_study
from tools.design_study.cli import main
from tools.design_study.integrity import inspect_study
from tools.design_study.road_load import road_load_summary
from tools.design_study.road_load_report import render_road_load


class RoadLoadCliTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def invoke(self, *args, output=None):
        stdout = StringIO() if output is None else output
        stderr = StringIO()
        with (patch("sys.argv", ["design-study", "road-load", *args]),
              patch("subprocess.Popen", side_effect=AssertionError("unexpected process launch")),
              redirect_stdout(stdout), redirect_stderr(stderr)):
            status = main()
        return status, stdout.getvalue() if output is None else None, stderr.getvalue()

    def test_full_json_and_html_preserve_cases_savings_choices_and_source_files(self):
        study = create_study(self.root)

        def files():
            return {path.relative_to(study): path.read_bytes() for path in study.rglob("*") if path.is_file()}

        before = files()
        status, raw, stderr = self.invoke("--study", str(study))
        self.assertEqual((status, stderr), (0, ""))
        data = json.loads(raw)
        self.assertEqual([len(data[key]) for key in ("cases", "savings", "comparisons")], [12, 8, 4])
        self.assertEqual((data["numerical_reproduction"], data["scientific_validation"]), ("not_checked", "unvalidated"))
        status, page, stderr = self.invoke("--study", str(study), "--format", "html")
        self.assertEqual((status, stderr), (0, ""))
        parsed = ParsedReport(page.encode())
        for case in data["cases"]:
            for key in ("case_id", "csv_sha256", "manifest_sha256", "power_W"):
                self.assertIn(str(case[key]), parsed.content)
        pairs = {(pair["scenario_id"], pair["candidate_id"]): pair["saving_W"] for pair in data["savings"]}
        values = []
        choices = []
        for row in sorted(data["comparisons"], key=lambda r: (r["initial_speed_mps"], r["rolling_coefficient"])):
            light, drag = (pairs[row["scenario_id"], name] for name in ("lighter", "lower_drag"))
            values.extend([light, drag, abs(light - drag)])
            choices.append(row["preferred"])
        self.assertEqual(list(map(float, parsed.attributes("data", "value"))), values)
        self.assertEqual(list(parsed.attributes("strong", "class")), choices)
        self.assertIn(data["index_sha256"], parsed.content)
        self.assertIn(data["study_identity"], parsed.content)
        self.assertEqual(files(), before)

    def test_one_summary_per_request_and_utf8_html_even_on_legacy_stdout(self):
        study = create_study(self.root)
        snapshot = road_load_summary(study)
        with (patch("tools.design_study.road_load.road_load_summary", return_value=snapshot) as summarize,
              patch("tools.design_study.road_load_report.render_road_load", wraps=render_road_load) as render):
            status, data, stderr = self.invoke("--study", str(study), "--format", "json")
            self.assertEqual((status, stderr, json.loads(data)), (0, "", snapshot))
            summarize.assert_called_once_with(study)
            render.assert_not_called()
            summarize.reset_mock()
            with TextIOWrapper(BytesIO(), encoding="cp1252") as stdout:
                status, _, stderr = self.invoke("--study", str(study), "--format", "html", output=stdout)
                self.assertEqual((status, stderr), (0, ""))
                self.assertEqual(stdout.buffer.getvalue().decode("utf-8"), render_road_load(snapshot))
            summarize.assert_called_once_with(study)
            render.assert_called_once()
            self.assertIs(render.call_args.args[0], snapshot)

    def test_missing_baseline_loses_only_its_own_comparison_in_both_formats(self):
        study = create_study(self.root)
        baseline = next(case for case in inspect_study(study).cases if case.candidate_id == "baseline")
        (study / baseline.csv.path).unlink()
        status, raw, stderr = self.invoke("--study", str(study))
        self.assertEqual((status, stderr), (1, ""))
        data = json.loads(raw)
        self.assertFalse(data["record_integrity_complete"])
        missing = next(case for case in data["cases"] if case["case_id"] == baseline.case_id)
        self.assertEqual((missing["record_status"], missing["power_W"]), ("missing", None))
        self.assertEqual([p["scenario_id"] for p in data["savings"] if p["saving_W"] is None],
                         [baseline.scenario_id] * 2)
        self.assertEqual([c["scenario_id"] for c in data["comparisons"] if c["preferred"] == "unknown"],
                         [baseline.scenario_id])
        status, page, stderr = self.invoke("--study", str(study), "--format", "html")
        self.assertEqual((status, stderr), (1, ""))
        parsed = ParsedReport(page.encode())
        self.assertIn(missing["reason"], parsed.content)
        self.assertIn("证据不足", parsed.content)
        self.assertEqual(parsed.attributes("strong", "class").count("unknown"), 1)
        self.assertEqual(len(parsed.attributes("data", "value")), 9)
        self.assertEqual(page, render_road_load(data))

    def test_tampered_native_record_is_an_input_error_without_any_output(self):
        study = create_study(self.root)
        record = inspect_study(study).cases[0]
        csv = study / record.csv.path
        csv.write_bytes(csv.read_bytes() + b"\n")
        for fmt in ("json", "html"):
            with self.subTest(fmt=fmt):
                status, stdout, stderr = self.invoke("--study", str(study), "--format", fmt)
                self.assertEqual((status, stdout), (2, ""))
                error = json.loads(stderr)["error"]
                self.assertEqual((error["code"], error["path"]), ("invalid_input", record.case_id))
                self.assertIn("byte/hash mismatch", error["reason"])

    def test_only_study_directory_and_supported_stdout_formats_are_accepted(self):
        summary = self.root / "summary.json"
        summary.write_bytes(b'{"cases":[]}')
        for args in ([], ["--input", str(summary)], ["--study", str(self.root), "--format", "xml"],
                     ["--study", str(self.root), "--output", "new.html"]):
            with self.subTest(args=args):
                status, stdout, stderr = self.invoke(*args)
                self.assertEqual((status, stdout), (2, ""))
                self.assertEqual(json.loads(stderr)["error"]["path"], "$arguments")
        for path in (summary, self.root, self.root / "absent"):
            with self.subTest(path=path):
                status, stdout, stderr = self.invoke("--study", str(path))
                self.assertEqual((status, stdout), (2, ""))
                self.assertEqual(json.loads(stderr)["error"]["code"], "input_io")

    def test_budget_and_output_io_errors_are_reported_before_success(self):
        study = create_study(self.root)
        snapshot = road_load_summary(study)
        with patch("tools.design_study.road_load.road_load_summary", return_value=snapshot):
            for fmt, module in (("json", "record_io"), ("html", "road_load_report")):
                with self.subTest(fmt=fmt), patch(f"tools.design_study.{module}.MAX_METADATA_BYTES", 100):
                    status, stdout, stderr = self.invoke("--study", str(study), "--format", fmt)
                    self.assertEqual((status, stdout), (2, ""))
                    error = json.loads(stderr)["error"]
                    self.assertEqual((error["code"], error["path"]), ("resource_budget", "$stdout"))
            output = StringIO()
            with patch.object(output, "write", side_effect=OSError("full output device")):
                status, _, stderr = self.invoke("--study", str(study), "--format", "html", output=output)
            self.assertEqual(status, 1)
            error = json.loads(stderr)["error"]
            self.assertEqual((error["code"], error["path"]), ("output_io", "$stdout"))
