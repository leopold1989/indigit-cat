"""Offline integration checks for the RD72 reporting and comparison commands."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tests.design_study.test_rd72_compare import write_reference_from_summary
from tests.design_study.test_report_support import ParsedReport
from tests.design_study.test_road_load import create_study
from tests.design_study.test_road_load_report import sampled_definition
from tools.design_study.cli import main as design_study_main
from tools.qa.rd72_compare import main as compare_main


POINTS = (
    ("low", 0.010, 1.225),
    ("high", 0.012, 1.225),
    ("tie", 0.011, 1.225),
    ("mixed", 0.0101, 1.100),
)


def fixture_forces(options):
    weight_saving = {0.010: 0.5, 0.012: 2, 0.011: 1, 0.0101: 0.75}
    rolling = -20
    aero = -20
    if float(options["mass-kg"]) == 1550:
        rolling += weight_saving[float(options["rolling-coefficient"])]
    if float(options["drag-area-m2"]) == 0.62:
        aero += 0.5 if float(options["air-density-kg-m3"]) == 1.100 else 1
    return rolling, aero


def snapshot(directory):
    return {
        path.relative_to(directory): path.read_bytes() if path.is_file() else None
        for path in directory.rglob("*")
    }


class Rd72HandoffTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        definition = sampled_definition(POINTS)
        for scenario in definition["scenarios"]:
            scenario["overrides"]["initial-speed"]["value"] = 10
        self.study = create_study(self.root, definition, forces=fixture_forces)

    def invoke(self, main, *args):
        stdout, stderr = StringIO(), StringIO()
        with (
            patch("sys.argv", ["rd72", *args]),
            patch("subprocess.Popen", side_effect=AssertionError("unexpected process launch")),
            patch("socket.create_connection", side_effect=AssertionError("unexpected network connection")),
            redirect_stdout(stdout),
            redirect_stderr(stderr),
        ):
            status = main()
        self.assertEqual(stderr.getvalue(), "")
        return status, stdout.getvalue()

    def product_outputs(self, expected_status=0):
        arguments = ("road-load", "--study", str(self.study))
        status, raw = self.invoke(design_study_main, *arguments)
        self.assertEqual(status, expected_status)
        status, page = self.invoke(design_study_main, *arguments, "--format", "html")
        self.assertEqual(status, expected_status)
        data = json.loads(raw)
        parsed = ParsedReport(page.encode("utf-8"))
        self.assertEqual(parsed.attributes("p", "data-status"),
                         tuple(finding["status"] for finding in data["measurement_findings"]))
        self.assertIn(data["study_identity"], parsed.content)
        self.assertIn(data["index_sha256"], parsed.content)
        return data, page, parsed

    def compare(self, reference, expected_status=0):
        status, raw = self.invoke(compare_main, "--study", str(self.study), "--reference-dir", str(reference))
        self.assertEqual(status, expected_status)
        return json.loads(raw)

    def test_report_and_compare_keep_reversal_tie_and_mixed_controls_distinct(self):
        before = snapshot(self.study)
        data, page, parsed = self.product_outputs()
        self.assertEqual([len(data[key]) for key in ("cases", "savings", "comparisons")], [12, 8, 4])
        case_keys = {case["case_id"]: (case["scenario_id"], case["candidate_id"]) for case in data["cases"]}
        findings = {finding["status"]: finding for finding in data["measurement_findings"]}
        reversal = findings["strict_reversal"]
        self.assertEqual([(p["scenario_id"], p["preferred"]) for p in reversal["points"]],
                         [("high", "lighter"), ("low", "lower_drag")])
        self.assertEqual(reversal["recommended_parameter"], "rolling-coefficient")
        self.assertEqual(page.count("优先补测滚阻系数"), 1)
        for point in reversal["points"]:
            for candidate, case_id in point["case_ids"].items():
                self.assertEqual(case_keys[case_id], (point["scenario_id"], candidate))
                self.assertIn(case_id, parsed.content)
        mixed = findings["mixed_inputs"]
        self.assertIn("baseline.air-density-kg-m3", mixed["differing_inputs"])
        self.assertIsNone(mixed["recommended_parameter"])
        self.assertTrue(any(p["scenario_id"] == "tie" and p["preferred"] == "tie"
                            for p in findings["tie_boundary"]["points"]))
        savings = {(r["scenario_id"], r["candidate_id"]): r["saving_W"] for r in data["savings"]}
        expected = {"low": (5, 10), "high": (20, 10), "tie": (10, 10), "mixed": (7.5, 5)}
        self.assertEqual({scenario: tuple(savings[scenario, name] for name in ("lighter", "lower_drag"))
                          for scenario in expected}, expected)

        reference = write_reference_from_summary(data, self.root / "reference")
        reference_before = snapshot(reference)
        comparison = self.compare(reference)
        self.assertEqual((comparison["counts"]["matched_cases"], comparison["counts"]["matched_savings"]), (12, 8))
        self.assertEqual(comparison["value_status"], "equal")
        self.assertEqual(comparison["qualification"]["status"], "diagnostic_only")
        self.assertIn("study_identity_mismatch", comparison["qualification"]["reasons"])
        self.assertIn("reference_sha256_mismatch", comparison["qualification"]["reasons"])
        self.assertEqual({r["agreement"] for r in comparison["rankings"]}, {"diagnostic_only"})
        tie = next(r for r in comparison["rankings"] if r["scenario_id"] == "tie")
        self.assertEqual((tie["native_preferred"], tie["analytical_preferred"], tie["diagnostic_agreement"]),
                         ("tie", "tie", "tie"))
        self.assertEqual(snapshot(self.study), before)
        self.assertEqual(snapshot(reference), reference_before)

    def test_missing_case_loses_only_its_pair_and_cannot_support_reversal(self):
        data, _, _ = self.product_outputs()
        reference = write_reference_from_summary(data, self.root / "reference")
        missing = next(r for r in data["cases"] if (r["scenario_id"], r["candidate_id"]) == ("high", "lighter"))
        (self.study / missing["csv_path"]).unlink()
        before, reference_before = snapshot(self.study), snapshot(reference)
        partial, page, _ = self.product_outputs(expected_status=1)
        lost = next(r for r in partial["savings"] if r["case_id"] == missing["case_id"])
        self.assertIsNone(lost["saving_W"])
        self.assertFalse(partial["record_integrity_complete"])
        self.assertNotIn("strict_reversal", {r["status"] for r in partial["measurement_findings"]})
        self.assertNotIn("优先补测滚阻系数", page)
        comparison = self.compare(reference)
        self.assertEqual((comparison["counts"]["matched_cases"], comparison["counts"]["matched_savings"]), (11, 7))
        self.assertIn("incomplete_study_records", comparison["qualification"]["reasons"])
        lost_ranking = next(r for r in comparison["rankings"] if r["scenario_id"] == "high")
        self.assertEqual((lost_ranking["native_lighter_W"], lost_ranking["agreement"]),
                         (None, "insufficient_evidence"))
        self.assertEqual(snapshot(self.study), before)
        self.assertEqual(snapshot(reference), reference_before)
