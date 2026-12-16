from copy import deepcopy
from html import escape
import unittest
from unittest.mock import patch

from tests.design_study.test_report_support import ParsedReport
from tools.design_study.errors import StudyError
from tools.design_study.road_load_report import render_road_load


def sample():
    """Synthetic values exercise both preferences, a tie and a sub-display difference."""
    result = {
        "study_identity": "a" * 64, "index_sha256": "b" * 64,
        "execution_status": "completed", "record_integrity_complete": True,
        "numerical_reproduction": "not_checked", "scientific_validation": "unvalidated",
        "cases": [], "savings": [], "comparisons": [],
    }
    for scenario, speed, crr, light, drag, preferred in (
        ("low_a", 10, 0.010, 10, 20, "lower_drag"),
        ("low_b", 10, 0.012, 30, 20, "lighter"),
        ("high_a", 20, 0.010, 12, 12, "tie"),
        ("high_b", 20, 0.012, 12.000000001, 12, "lighter"),
    ):
        ids = {name: f"{scenario}-{name}" for name in ("baseline", "lighter", "lower_drag")}
        result["comparisons"].append({
            "scenario_id": scenario, "initial_speed_mps": speed, "rolling_coefficient": crr,
            "baseline_case_id": ids["baseline"], "lighter_case_id": ids["lighter"],
            "lower_drag_case_id": ids["lower_drag"], "preferred": preferred, "reason": "synthetic order",
        })
        for candidate, saving in (("baseline", 0), ("lighter", light), ("lower_drag", drag)):
            case_id = ids[candidate]
            result["cases"].append({
                "case_id": case_id, "candidate_id": candidate, "scenario_id": scenario,
                "status": "available", "reason": "synthetic case",
                "speed_mps": speed, "rolling_x_N": -20, "aero_x_N": -20 + saving / speed,
                "power_W": speed * 40 - saving, "row_index": 0,
                "csv_sha256": "csv-" + case_id, "manifest_sha256": "manifest-" + case_id,
            })
            if candidate != "baseline":
                result["savings"].append({
                    "scenario_id": scenario, "candidate_id": candidate,
                    "case_id": case_id, "baseline_case_id": ids["baseline"],
                    "saving_W": saving, "status": "available", "reason": "synthetic pair",
                })
    return result


class RoadLoadReportTests(unittest.TestCase):
    def test_full_table_and_collapsible_sources_match_unrounded_values(self):
        summary = sample()
        original = deepcopy(summary)
        with patch("pathlib.Path.open", side_effect=AssertionError("renderer accessed the filesystem")):
            page = render_road_load(summary)
        self.assertEqual(summary, original)
        parsed = ParsedReport(page.encode("utf-8"))
        self.assertEqual(parsed.attributes("a", "href"), tuple(f"#evidence-{n}" for n in range(4)))
        for tag, count in (("details", 4), ("article", 12), ("data", 12)):
            self.assertEqual(sum(element == tag for element, _ in parsed.elements), count)
        for case in summary["cases"]:
            for key in ("case_id", "csv_sha256", "manifest_sha256", "power_W"):
                self.assertIn(str(case[key]), parsed.content)
        self.assertEqual(parsed.attributes("strong", "class"), ("lower_drag", "lighter", "tie", "lighter"))
        self.assertIn("12.000000001", parsed.attributes("data", "value"))
        self.assertIn("优先补测", page)
        for label in ("初速 / km/h", "减重 / W", "减风阻 / W", "滚阻系数", "领先量 / W"):
            self.assertIn(label, parsed.content)
            self.assertIn(label, parsed.attributes("td", "data-label") + parsed.attributes("th", "data-label"))
        for key in ("study_identity", "index_sha256", "execution_status", "numerical_reproduction", "scientific_validation"):
            self.assertIn(summary[key], parsed.content)
        self.assertIn("未校准研究原型", page)

    def test_association_uses_ids_and_is_invariant_to_all_three_orders(self):
        summary = sample()
        expected = render_road_load(summary)
        for key in ("cases", "comparisons", "savings"):
            summary[key].reverse()
        self.assertEqual(render_road_load(summary), expected)

    def test_recommendation_requires_distinct_coefficients_and_comparable_records(self):
        summary = sample()
        summary["comparisons"][1]["rolling_coefficient"] = 0.010
        summary["cases"][6]["record_status"] = "invalid"
        summary["comparisons"][2]["reason"] = "obsolete tie"
        page = render_road_load(summary)
        self.assertIn("invalid", page)
        self.assertNotIn("obsolete tie", page)
        self.assertNotIn("优先补测", page)
        self.assertEqual(ParsedReport(page.encode()).attributes("strong", "class")[2], "unknown")

    def test_missing_partial_invalid_or_mismatched_evidence_cannot_win(self):
        for defect in ("missing_case", "wrong_case", "missing_pair", "partial", "wrong_base", "invalid", "unknown", "failed"):
            with self.subTest(defect=defect):
                summary = sample()
                if defect == "missing_case":
                    summary["cases"].pop(1)
                elif defect == "wrong_case":
                    summary["cases"][1]["scenario_id"] = "high_a"
                elif defect == "missing_pair":
                    summary["savings"].pop(0)
                elif defect == "partial":
                    summary["savings"][0].update(status="partial", saving_W=None, reason="partial measurement")
                elif defect == "wrong_base":
                    summary["savings"][0]["baseline_case_id"] = "high_b-baseline"
                elif defect == "invalid":
                    summary["cases"][1].update(status="unknown", power_W=None, reason="bad hash")
                    summary["record_integrity_complete"] = False
                elif defect == "unknown":
                    summary["comparisons"][0].update(preferred="unknown", reason="no choice")
                else:
                    summary["execution_status"] = "failed"
                page = render_road_load(summary)
                parsed = ParsedReport(page.encode())
                self.assertEqual(parsed.attributes("strong", "class")[0], "unknown")
                self.assertIn("证据不足", page)
                first_row = page.split("<tbody>")[1].split("</tr>")[0]
                self.assertIn("缺失", first_row)
                self.assertNotIn('<data value="0', first_row)
                if defect == "invalid":
                    self.assertIn("bad hash", page)
                    self.assertIn("不完整", page)
                if defect == "partial":
                    self.assertIn("partial measurement", page)

    def test_external_text_is_escaped_and_no_remote_resources_are_loaded(self):
        summary = sample()
        attack = '''<script>alert('x')</script>" & C:\\private\\<img src=x onerror=alert(1)>'''
        summary["study_identity"] = attack
        summary["comparisons"][0].update(scenario_id=attack, reason=attack, preferred=attack)
        for row in summary["cases"] + summary["savings"]:
            if row["scenario_id"] == "low_a":
                row["scenario_id"] = attack
        summary["cases"][1].update(status="unknown", reason=attack, csv_sha256=attack)
        page = render_road_load(summary)
        self.assertNotIn(attack, page)
        self.assertIn(escape(attack, quote=True), page)
        parsed = ParsedReport(page.encode())
        self.assertFalse({"script", "link", "iframe", "img", "object", "form"} & {tag for tag, _ in parsed.elements})
        self.assertTrue(all(href.startswith("#evidence-") for href in parsed.attributes("a", "href")))
        self.assertIn("default-src 'none'", page)

    def test_duplicate_ids_and_oversized_output_fail_explicitly(self):
        for key in ("cases", "savings", "comparisons"):
            summary = sample()
            summary[key].append(summary[key][0])
            with self.subTest(key=key), self.assertRaisesRegex(StudyError, "duplicate report identity"):
                render_road_load(summary)
        with patch("tools.design_study.road_load_report.MAX_METADATA_BYTES", 100):
            with self.assertRaisesRegex(StudyError, "exceeds bounded metadata"):
                render_road_load(sample())

    def test_empty_comparisons_keep_status_and_identity_without_a_choice(self):
        summary = sample()
        summary.update(cases=[], savings=[], comparisons=[], execution_status="failed", record_integrity_complete=False)
        page = render_road_load(summary)
        self.assertIn("暂无可比较的工况", page)
        self.assertIn("failed", page)
        self.assertIn(summary["study_identity"], page)
        self.assertNotIn("<strong", page)
