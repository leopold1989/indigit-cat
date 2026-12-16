from copy import deepcopy
from html import escape
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tests.design_study.test_report_support import ParsedReport
from tests.design_study.test_road_load import create_study, fixture_definition, refresh_manifest
from tools.design_study.errors import StudyError
from tools.design_study.integrity import inspect_study
from tools.design_study.road_load import road_load_summary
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


def sampled_definition(points):
    definition = fixture_definition()
    options = definition["baseline"]
    definition["scenarios"] = [{"id": name, "label": "same label", "overrides": {
        "initial-speed": options["initial-speed"] | {"value": 60 / 3.6},
        "rolling-coefficient": options["rolling-coefficient"] | {"value": crr},
        "air-density-kg-m3": options["air-density-kg-m3"] | {"value": density},
    }} for name, crr, density in points]
    definition["comparison_groups"][0]["scenario_ids"] = [name for name, _, _ in points]
    return definition


def physical_forces(options) -> tuple[float, float]:
    """The issue's flat-road analytic forces, solely for synthetic CSV rows."""
    mass, crr, density, cda, speed = map(float, (options[name] for name in (
        "mass-kg", "rolling-coefficient", "air-density-kg-m3", "drag-area-m2", "initial-speed")))
    return -mass * 9.80665 * crr, -0.5 * density * cda * speed**2


class RoadLoadReportTests(unittest.TestCase):
    def study(self, definition=None, *, forces=None):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        return create_study(Path(temp.name), definition, forces=forces)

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
        self.assertNotIn("优先补测", page)
        self.assertIn("旧摘要缺少控制变量证据", page)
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

    def test_checked_synthetic_points_report_ties_and_same_direction_without_reversal(self):
        data = road_load_summary(self.study())
        self.assertEqual([f["status"] for f in data["measurement_findings"]], ["tie_boundary", "same_direction"])
        page = render_road_load(data)
        self.assertEqual(ParsedReport(page.encode()).attributes("p", "data-status"), ("tie_boundary", "same_direction"))
        self.assertNotIn("优先补测", page)

    def test_same_direction_assumed_outputs_use_given_crr_wording_not_measured(self):
        """JSON, HTML, and brief must share the assumption-accurate finding text (not a source scan)."""
        from contextlib import redirect_stderr, redirect_stdout
        from io import StringIO
        from tools.design_study.cli import main

        study = self.study()
        definition = fixture_definition()
        self.assertEqual(definition["baseline"]["rolling-coefficient"]["source"], "assumed")
        data = road_load_summary(study)
        same = next(f for f in data["measurement_findings"] if f["status"] == "same_direction")
        expected = "在本研究给定的滚阻系数下，同一方案节省的初始阻力功率更多。"
        self.assertEqual(same["reason"], expected)
        self.assertNotIn("已测", same["reason"])
        page = render_road_load(data)
        finding_attrs = ParsedReport(page.encode()).attributes("p", "data-status")
        self.assertIn("same_direction", finding_attrs)
        self.assertIn(expected, page)
        self.assertNotIn("已测", page)
        stdout, stderr = StringIO(), StringIO()
        with (patch("sys.argv", ["design-study", "road-load", "--study", str(study), "--format", "brief"]),
              patch("subprocess.Popen", side_effect=AssertionError("unexpected process launch")),
              redirect_stdout(stdout), redirect_stderr(stderr)):
            self.assertEqual(main(), 0, stderr.getvalue())
        brief = json.loads(stdout.getvalue())
        brief_same = next(f for f in brief["measurement_findings"] if f["status"] == "same_direction")
        self.assertEqual(brief_same["reason"], expected)
        self.assertEqual(brief_same["reason"], same["reason"])
        self.assertNotIn("已测", json.dumps(brief, ensure_ascii=False))

    def test_density_counterexample_keeps_only_a_and_c_comparable(self):
        definition = sampled_definition([("b", 0.0101, 1.100), ("c", 0.0101, 1.225), ("a", 0.0100, 1.225)])
        data = road_load_summary(self.study(definition, forces=physical_forces))
        self.assertEqual({r["scenario_id"]: r["preferred"] for r in data["comparisons"]},
                         {"a": "lower_drag", "b": "lighter", "c": "lower_drag"})
        grouped = {f["status"]: f for f in data["measurement_findings"]}
        self.assertEqual(set(grouped), {"mixed_inputs", "same_direction", "insufficient_evidence"})
        self.assertTrue(all(f["recommended_parameter"] is None for f in grouped.values()))
        self.assertEqual([p["scenario_id"] for p in grouped["same_direction"]["points"]], ["a", "c"])
        self.assertEqual({k.split(".")[1] for k in grouped["mixed_inputs"]["differing_inputs"]}, {"air-density-kg-m3"})
        self.assertNotIn("优先补测", render_road_load(data))

    def test_distinct_coefficients_can_reverse_despite_replicates_and_unrelated_missing_case(self):
        definition = sampled_definition([("d", 0.012, 1.225), ("a", 0.010, 1.225),
                                         ("b", 0.010, 1.225), ("missing", 0.011, 1.100)])
        study = self.study(definition, forces=physical_forces)
        lost = next(case for case in inspect_study(study).cases if case.scenario_id == "missing")
        (study / lost.csv.path).unlink()
        data = road_load_summary(study)
        strict, missing = data["measurement_findings"]
        self.assertEqual((strict["status"], missing["status"]), ("strict_reversal", "insufficient_evidence"))
        self.assertEqual(strict["recommended_parameter"], "rolling-coefficient")
        self.assertEqual([p["scenario_id"] for p in strict["points"]], ["a", "b", "d"])
        records = {case["case_id"]: case for case in data["cases"]}
        for point in strict["points"]:
            for role, case_id in point["case_ids"].items():
                source = records[case_id]
                self.assertEqual((source["scenario_id"], source["candidate_id"], source["row_index"]), (point["scenario_id"], role, 0))
                self.assertTrue((study / source["csv_path"]).is_file())
        page = render_road_load(data)
        self.assertEqual(page.count("优先补测滚阻系数"), 1)
        self.assertEqual(ParsedReport(page.encode()).attributes("p", "data-status"), ("strict_reversal", "insufficient_evidence"))

    def test_provenance_group_and_repeated_coefficient_cannot_substitute_for_controls(self):
        for change in ("reference", "group", "repeated"):
            with self.subTest(change=change):
                definition = sampled_definition([("a", 0.010, 1.225), ("b", 0.012, 1.225)])
                if change == "reference":
                    definition["scenarios"][1]["overrides"]["rolling-coefficient"]["reference"] = "other source"
                elif change == "group":
                    group = definition["comparison_groups"][0]
                    group["scenario_ids"] = ["a"]
                    definition["comparison_groups"].append(group | {"id": "other", "scenario_ids": ["b"]})
                else:
                    definition["scenarios"][1]["overrides"]["rolling-coefficient"]["value"] = 0.010
                data = road_load_summary(self.study(definition, forces=physical_forces))
                self.assertIn("mixed_inputs" if change == "reference" else "insufficient_evidence",
                              {f["status"] for f in data["measurement_findings"]})
                self.assertNotIn("优先补测", render_road_load(data))

    def test_apparent_display_ties_can_still_reverse(self):
        def close_forces(options) -> tuple[float, float]:
            delta = 1e-10 if float(options["rolling-coefficient"]) == 0.012 else -1e-10
            return (-19 + delta if float(options["mass-kg"]) == 1550 else -20,
                    -19 if float(options["drag-area-m2"]) == 0.62 else -20)

        definition = sampled_definition([("a", 0.010, 1.225), ("b", 0.012, 1.225)])
        data = road_load_summary(self.study(definition, forces=close_forces))
        self.assertEqual([f["status"] for f in data["measurement_findings"]], ["strict_reversal"])
        self.assertEqual(len({format(s["saving_W"], ".9g") for s in data["savings"]}), 1)
        self.assertIn('data-status="strict_reversal"', render_road_load(data))

    def test_conflicting_replicates_cannot_support_a_reversal(self):
        study = self.study(sampled_definition([("a", 0.010, 1.225), ("b", 0.010, 1.225), ("c", 0.012, 1.225)]), forces=physical_forces)
        case = next(c for c in inspect_study(study).cases if (c.candidate_id, c.scenario_id) == ("lighter", "b"))
        path = study / case.csv.path
        lines = path.read_text(encoding="utf-8").splitlines()
        header = next(i for i, line in enumerate(lines) if not line.startswith("#"))
        cells = lines[header + 1].split(",")
        cells[lines[header].split(",").index("rolling_x_N")] = "-1"
        lines[header + 1] = ",".join(cells)
        path.write_bytes(("\n".join(lines) + "\n").encode())
        refresh_manifest(path, json.loads((study / case.manifest.path).read_bytes()))
        data = road_load_summary(study)
        self.assertEqual({f["status"] for f in data["measurement_findings"]}, {"insufficient_evidence"})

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
