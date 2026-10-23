from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from unittest.mock import patch

from tools.design_study.cli import main
from tests.design_study.test_report_support import ParsedReport, ReportFixture


class ReportCliTests(ReportFixture):
    def invoke(self, arguments: list[str]):
        stdout, stderr = StringIO(), StringIO()
        with patch("sys.argv", ["design-study", *arguments]), redirect_stdout(stdout), redirect_stderr(stderr):
            status = main()
        return status, stdout.getvalue(), stderr.getvalue()

    def test_report_cli_publishes_new_artifact_receipt(self) -> None:
        output = self.study / "report.html"
        status, stdout, stderr = self.invoke(["report", "--study", str(self.study), "--output", str(output)])
        self.assertEqual((status, stderr), (0, ""))
        receipt = json.loads(stdout)
        self.assertEqual(receipt["artifact"]["path"], "report.html")
        self.assertTrue(output.is_file())

    def test_report_cli_overwrite_returns_nonzero_preserving_user_bytes(self) -> None:
        output = self.study / "report.html"
        output.write_bytes(b"prior document")
        status, stdout, stderr = self.invoke(["report", "--study", str(self.study), "--output", str(output)])
        self.assertEqual((status, stdout), (1, ""))
        self.assertEqual(json.loads(stderr)["error"]["path"], str(output))
        self.assertEqual(output.read_bytes(), b"prior document")

    def test_report_cli_tamper_returns_input_error_without_output(self) -> None:
        output = self.study / "report.html"
        self.csv().write_bytes(self.csv().read_bytes() + b"\n")
        status, stdout, stderr = self.invoke(["report", "--study", str(self.study), "--output", str(output)])
        self.assertEqual((status, stdout), (2, ""))
        self.assertEqual(json.loads(stderr)["error"]["code"], "invalid_input")
        self.assertFalse(output.exists())

    def test_report_cli_missing_record_can_generate_without_claiming_integrity(self) -> None:
        output = self.study / "incomplete.html"
        self.csv().rename(self.csv().with_suffix(".omitted"))
        status, stdout, stderr = self.invoke(["report", "--study", str(self.study), "--output", str(output)])
        self.assertEqual((status, stderr), (0, ""))
        self.assertEqual(json.loads(stdout)["numerical_reproduction"], "not_checked")
        parsed = ParsedReport(output.read_bytes())
        for state in ("missing", "unknown", "incomplete"):
            self.assertIn(state, parsed.content)
