"""RD72-G11 control/decision invariants for road-load measurement findings.

Skimmed coverage (do not pad duplicates):
- Multiple same-speed points, density-as-source conflict, conflicting remeasures,
  missing CSV beside a complete cohort, and reference provenance: covered in
  tests/design_study/test_road_load_report.py.
- Definition/index reorder by ID and undeclared scenario savings: covered in
  tests/design_study/test_road_load.py.
- Tie + reversal + mixed in one CLI snapshot: covered in
  tests/design_study/test_rd72_handoff.py (different scenario ids/forces here).

This module adds only engineering combinations that those suites do not equate:
split partial comparison groups, an unrelated second group beside a valid cohort,
label-only renames, a mid-coefficient tie between two strict swaps, and
case-id/row locatability on those findings. Synthetic fixtures only.
"""

from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tests.design_study.test_road_load import create_study
from tests.design_study.test_road_load_report import physical_forces, sampled_definition
from tools.design_study.road_load import road_load_summary
from tools.design_study.road_load_report import render_road_load


ROLES = ("baseline", "lighter", "lower_drag")
VARIED = ["drag-area-m2", "mass-kg"]


def sandwich_forces(options) -> tuple[float, float]:
    """Distinct from handoff fixture_forces: mid CRR ties; lo/hi swap strictly."""
    crr = float(options["rolling-coefficient"])
    rolling, aero = -20.0, -20.0
    if float(options["mass-kg"]) == 1550:
        rolling = -20.0 + {0.010: 0.5, 0.011: 1.0, 0.012: 1.5}[crr]
    if float(options["drag-area-m2"]) == 0.62:
        aero = -19.0
    return rolling, aero


def finding_shape(findings):
    return [
        (
            row["status"],
            row["comparison_group_id"],
            row["recommended_parameter"],
            tuple((point["scenario_id"], point["preferred"]) for point in row["points"]),
        )
        for row in findings
    ]


def assert_points_locatable(test: unittest.TestCase, study: Path, summary: dict, finding: dict) -> None:
    records = {case["case_id"]: case for case in summary["cases"]}
    for point in finding["points"]:
        for role, case_id in point["case_ids"].items():
            test.assertIsNotNone(case_id)
            source = records[case_id]
            test.assertEqual(
                (source["scenario_id"], source["candidate_id"], source["row_index"]),
                (point["scenario_id"], role, 0),
            )
            test.assertTrue((study / source["csv_path"]).is_file())


class RoadLoadInvariantTests(unittest.TestCase):
    def workspace(self) -> Path:
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        return Path(temporary.name)

    def study(self, definition, *, forces=physical_forces):
        return create_study(self.workspace(), definition, forces=forces)

    def test_split_partial_groups_rank_but_lack_shared_baseline_declaration(self):
        """Savings can rank via separate mass/drag groups; findings must not claim a joint control."""
        definition = sampled_definition([("a", 0.010, 1.225), ("b", 0.012, 1.225)])
        definition["comparison_groups"] = [
            {
                "id": "mass_only",
                "candidate_ids": ["baseline", "lighter"],
                "scenario_ids": ["a", "b"],
                "varied_parameters": ["mass-kg"],
            },
            {
                "id": "drag_only",
                "candidate_ids": ["baseline", "lower_drag"],
                "scenario_ids": ["a", "b"],
                "varied_parameters": ["drag-area-m2"],
            },
        ]
        study = self.study(definition)
        before = {path.relative_to(study): path.read_bytes() for path in study.rglob("*") if path.is_file()}
        summary = road_load_summary(study)
        self.assertEqual(
            {row["scenario_id"]: row["preferred"] for row in summary["comparisons"]},
            {"a": "lower_drag", "b": "lighter"},
        )
        self.assertTrue(all(row["saving_W"] is not None for row in summary["savings"]))
        self.assertEqual({row["status"] for row in summary["measurement_findings"]}, {"insufficient_evidence"})
        self.assertTrue(
            all("缺少同时声明两项基准对照的比较组" in row["reason"] for row in summary["measurement_findings"])
        )
        self.assertTrue(all(row["recommended_parameter"] is None for row in summary["measurement_findings"]))
        self.assertTrue(all(row["comparison_group_id"] is None for row in summary["measurement_findings"]))
        self.assertEqual({path.relative_to(study): path.read_bytes() for path in study.rglob("*") if path.is_file()}, before)

    def test_unrelated_comparison_group_does_not_erase_primary_reversal(self):
        """A second same-speed cohort at another density must not drop or fake the primary reversal."""
        definition = sampled_definition(
            [("a", 0.010, 1.225), ("b", 0.012, 1.225), ("n0", 0.010, 1.100), ("n1", 0.012, 1.100)]
        )
        definition["comparison_groups"] = [
            {"id": "primary", "candidate_ids": list(ROLES), "scenario_ids": ["a", "b"], "varied_parameters": VARIED},
            {"id": "noise", "candidate_ids": list(ROLES), "scenario_ids": ["n0", "n1"], "varied_parameters": VARIED},
        ]
        definition["limits"] = definition["limits"] | {"max_cases": 24, "max_invocations": 48}
        study = self.study(definition)
        before = {path.relative_to(study): path.read_bytes() for path in study.rglob("*") if path.is_file()}
        summary = road_load_summary(study)
        by_group = {row["comparison_group_id"]: row for row in summary["measurement_findings"]}
        self.assertEqual(set(by_group), {"primary", "noise"})
        primary = by_group["primary"]
        self.assertEqual(primary["status"], "strict_reversal")
        self.assertEqual(primary["recommended_parameter"], "rolling-coefficient")
        self.assertEqual(
            [(point["scenario_id"], point["preferred"]) for point in primary["points"]],
            [("a", "lower_drag"), ("b", "lighter")],
        )
        noise = by_group["noise"]
        self.assertEqual(noise["status"], "same_direction")
        self.assertIsNone(noise["recommended_parameter"])
        self.assertNotIn("a", {point["scenario_id"] for point in noise["points"]})
        assert_points_locatable(self, study, summary, primary)
        page = render_road_load(summary)
        self.assertEqual(page.count("优先补测滚阻系数"), 1)
        self.assertEqual({path.relative_to(study): path.read_bytes() for path in study.rglob("*") if path.is_file()}, before)

        reordered = sampled_definition(
            [("b", 0.012, 1.225), ("n1", 0.012, 1.100), ("a", 0.010, 1.225), ("n0", 0.010, 1.100)]
        )
        reordered["comparison_groups"] = [
            {"id": "noise", "candidate_ids": list(reversed(ROLES)), "scenario_ids": ["n1", "n0"], "varied_parameters": list(reversed(VARIED))},
            {"id": "primary", "candidate_ids": list(reversed(ROLES)), "scenario_ids": ["b", "a"], "varied_parameters": list(reversed(VARIED))},
        ]
        reordered["candidates"].reverse()
        reordered["limits"] = reordered["limits"] | {"max_cases": 24, "max_invocations": 48}
        shuffled = road_load_summary(self.study(reordered))
        self.assertEqual(finding_shape(summary["measurement_findings"]), finding_shape(shuffled["measurement_findings"]))
        self.assertEqual(
            {row["scenario_id"]: row["preferred"] for row in summary["comparisons"]},
            {row["scenario_id"]: row["preferred"] for row in shuffled["comparisons"]},
        )

    def test_label_only_renames_preserve_choices_and_findings(self):
        """Human labels are display-only; IDs alone must keep the same control classification."""
        plain = sampled_definition([("a", 0.010, 1.225), ("b", 0.012, 1.225)])
        renamed = sampled_definition([("a", 0.010, 1.225), ("b", 0.012, 1.225)])
        for candidate in renamed["candidates"]:
            candidate["label"] = f"display-{candidate['id']}-中文"
        for scenario in renamed["scenarios"]:
            scenario["label"] = f"工况-{scenario['id']}"
        first = road_load_summary(self.study(plain))
        second = road_load_summary(self.study(renamed))
        self.assertEqual(
            {row["scenario_id"]: row["preferred"] for row in first["comparisons"]},
            {row["scenario_id"]: row["preferred"] for row in second["comparisons"]},
        )
        self.assertEqual(finding_shape(first["measurement_findings"]), finding_shape(second["measurement_findings"]))
        self.assertEqual([row["status"] for row in first["measurement_findings"]], ["strict_reversal"])

    def test_tie_between_two_strict_swaps_keeps_reversal_and_boundary(self):
        """A mid-CRR tie must not erase the strict swap across the flanking coefficients."""
        definition = sampled_definition([("lo", 0.010, 1.225), ("mid", 0.011, 1.225), ("hi", 0.012, 1.225)])
        study = self.study(definition, forces=sandwich_forces)
        before = {path.relative_to(study): path.read_bytes() for path in study.rglob("*") if path.is_file()}
        summary = road_load_summary(study)
        self.assertEqual(
            {row["scenario_id"]: row["preferred"] for row in summary["comparisons"]},
            {"lo": "lower_drag", "mid": "tie", "hi": "lighter"},
        )
        by_status = {row["status"]: row for row in summary["measurement_findings"]}
        self.assertEqual(set(by_status), {"strict_reversal", "tie_boundary"})
        reversal = by_status["strict_reversal"]
        self.assertEqual(reversal["recommended_parameter"], "rolling-coefficient")
        self.assertEqual(
            [(point["scenario_id"], point["preferred"]) for point in reversal["points"]],
            [("hi", "lighter"), ("lo", "lower_drag")],
        )
        boundary = by_status["tie_boundary"]
        self.assertIsNone(boundary["recommended_parameter"])
        self.assertEqual(
            {(point["scenario_id"], point["preferred"]) for point in boundary["points"]},
            {("lo", "lower_drag"), ("mid", "tie"), ("hi", "lighter")},
        )
        assert_points_locatable(self, study, summary, reversal)
        self.assertEqual(render_road_load(summary).count("优先补测滚阻系数"), 1)
        self.assertEqual({path.relative_to(study): path.read_bytes() for path in study.rglob("*") if path.is_file()}, before)


if __name__ == "__main__":
    unittest.main()
