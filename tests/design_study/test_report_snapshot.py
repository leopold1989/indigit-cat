from dataclasses import FrozenInstanceError
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools.design_study.cli import plan_document
from tools.design_study.definition import load_definition
from tools.design_study.errors import ErrorCode, StudyError
from tools.design_study.planning import make_plan
from tools.design_study.record_io import encoded_index

ROOT = Path(__file__).resolve().parents[2]


class ReportSnapshotTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="report-snapshot-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.study = self.unpack("legacy")

    def unpack(self, name: str) -> Path:
        fixture = json.loads((ROOT / "tests/design_study/fixtures" / ("native_" + name + ".json")).read_text(encoding="utf-8"))
        study = Path(tempfile.mkdtemp(prefix=name, dir=self.root))
        for relative, content in fixture["files"].items():
            path = study / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content.encode())
        return study

    def module(self):
        self.assertIsNotNone(importlib.util.find_spec("tools.design_study.report_snapshot"), "verified snapshot composition missing")
        from tools.design_study import report_snapshot
        return report_snapshot

    def csv(self, study: Path) -> Path:
        raw = json.loads((study / "execution.json").read_text())
        return study / raw["cases"][0]["csv"]

    def synthetic_definition_envelope(self, raw) -> None:
        path = self.study / "definition.json"
        path.write_text(json.dumps(raw), encoding="utf-8")
        definition = load_definition(path)
        (self.study / "plan.json").write_text(plan_document(make_plan(definition)), encoding="utf-8")
        for name in ("execution.json", "execution-start.json"):
            path = self.study / name
            record = json.loads(path.read_text())
            record["study_identity"] = definition.study_identity
            path.write_text(json.dumps(record), encoding="utf-8")

    def refresh_manifest(self, csv: Path) -> None:
        path = csv.with_name(csv.name + ".manifest.json")
        raw = json.loads(path.read_text())
        raw.update(csv_bytes=csv.stat().st_size, csv_sha256=hashlib.sha256(csv.read_bytes()).hexdigest())
        path.write_text(json.dumps(raw), encoding="utf-8")

    def test_complete_native_archive_sections_share_metric_objects_and_bindings(self) -> None:
        result = self.module().compose_report_snapshot(self.study)
        self.assertEqual(result.schema, "longitudinal-design-report-snapshot-1")
        self.assertEqual(result.index_sha256, hashlib.sha256(encoded_index(result.records)).hexdigest())
        self.assertEqual(result.evaluation.index_sha256, result.index_sha256)
        self.assertEqual(result.comparison.index_sha256, result.index_sha256)
        self.assertEqual(result.definition.study_identity, result.records.study_identity)
        case = result.records.cases[0]
        speed = next(metric for metric in case.metrics if metric.name == "final_speed_mps")
        self.assertIs(result.evaluation.cases[0].targets[0].evidence, speed)
        entry = next(entry for section in result.comparison.comparisons for entry in section.entries if entry.case_id == case.case_id)
        self.assertIs(entry.objective_evidence[0], speed)
        self.assertEqual((speed.row, speed.column, speed.unit), (3, "speed_x_m_s", "m/s"))
        self.assertEqual((result.statuses.execution, result.statuses.integrity, result.statuses.numerical_reproduction,
                          result.statuses.scientific_validation, result.statuses.independent_review, result.statuses.commercial),
                         ("completed", "complete", "not_checked", "unvalidated", "not_independently_reviewed", "not_assessed"))
        with self.assertRaises(FrozenInstanceError):
            result.statuses.commercial = "approved"

    def test_absent_declarations_are_explicit_and_not_feasible_by_default(self) -> None:
        self.module()
        raw = json.loads((self.study / "definition.json").read_text())
        raw.update(targets=[], objectives=[], comparison_groups=[])
        self.synthetic_definition_envelope(raw)
        result = self.module().compose_report_snapshot(self.study)
        self.assertEqual((result.evaluation.declaration_status, result.comparison.status, result.sensitivity_status),
                         ("no_targets", "no_groups", "no_declarations"))
        self.assertEqual(result.sensitivities, ())
        self.assertTrue(all(not case.feasibility.feasible for case in result.evaluation.cases))

    def test_every_declared_sensitivity_uses_the_same_native_metric_set(self) -> None:
        self.module()
        raw = json.loads((self.study / "definition.json").read_text())
        declaration = {"id": "speed", "group_id": "mass", "parameter": "mass-kg", "metric": "final_speed_mps",
                       "baseline_level": "reference", "levels": ["reference", "low"],
                       "families": [{"id": "design", "candidates": {"reference": "base", "low": "light"}}]}
        raw["sensitivities"] = [declaration, declaration | {"id": "time", "metric": "final_time_s"}]
        self.synthetic_definition_envelope(raw)
        result = self.module().compose_report_snapshot(self.study)
        self.assertEqual([item.declaration.id for item in result.sensitivities], ["speed", "time"])
        self.assertEqual(result.sensitivity_status, "undetermined")
        for analysis in result.sensitivities:
            for scenario in analysis.scenarios:
                for sample in scenario.samples:
                    case = next(case for case in result.records.cases if case.case_id == sample.case_id)
                    self.assertIs(sample.evidence, next(metric for metric in case.metrics if metric.name == analysis.declaration.metric))
                self.assertEqual(scenario.responses[0].delta_input, -200)
                self.assertIsNotNone(scenario.responses[0].quotient)

    def test_missing_and_failed_records_stay_explicit_without_promoting_targets(self) -> None:
        module = self.module()
        self.csv(self.study).rename(self.csv(self.study).with_suffix(".omitted"))
        result = module.compose_report_snapshot(self.study)
        self.assertEqual((result.records.cases[0].status, result.statuses.integrity), ("missing", "incomplete"))
        self.assertEqual(result.evaluation.cases[0].targets[0].status, "unknown")
        self.assertFalse(result.evaluation.cases[0].feasibility.feasible)
        study = self.unpack("legacy")
        path = study / "execution.json"
        raw = json.loads(path.read_text())
        raw["status"] = raw["cases"][0]["status"] = "failed"
        path.write_text(json.dumps(raw), encoding="utf-8")
        failed = module.compose_report_snapshot(study)
        self.assertEqual((failed.statuses.execution, failed.statuses.integrity), ("failed", "incomplete"))
        self.assertEqual(failed.evaluation.cases[0].targets[0].status, "unknown")

    def test_accepted_partial_prefix_is_described_but_not_front_input(self) -> None:
        module = self.module()
        csv = self.csv(self.study)
        csv.write_text("\n".join(csv.read_text().splitlines()[:-1]) + "\n", encoding="utf-8")
        self.refresh_manifest(csv)
        path = csv.with_name(csv.name + ".manifest.json")
        raw = json.loads(path.read_text())
        raw["execution_status"] = "partial (accepted-step boundary)"
        raw["options"].append(["--stop-after-steps", "2"])
        path.write_text(json.dumps(raw), encoding="utf-8")
        result = module.compose_report_snapshot(self.study)
        self.assertEqual(result.records.cases[0].status, "partial")
        self.assertEqual(result.evaluation.cases[0].targets[0].status, "unknown")
        self.assertTrue(all(result.records.cases[0].case_id not in section.frontier for section in result.comparison.comparisons))

    def test_hash_tamper_unknown_schema_and_refreshed_hash_semantic_tamper_reject(self) -> None:
        module = self.module()
        for defect in ("hash", "schema", "semantics", "execution_schema"):
            with self.subTest(defect=defect):
                study = self.unpack("legacy")
                csv = self.csv(study)
                if defect == "hash":
                    csv.write_bytes(csv.read_bytes() + b"\n")
                elif defect == "semantics":
                    csv.write_text(csv.read_text().replace("mass_kg=1600", "mass_kg=1700"), encoding="utf-8")
                    self.refresh_manifest(csv)
                else:
                    path = study / "execution.json" if defect == "execution_schema" else csv.with_name(csv.name + ".manifest.json")
                    raw = json.loads(path.read_text())
                    raw["schema" if defect == "execution_schema" else "csv_schema"] = "future"
                    path.write_text(json.dumps(raw), encoding="utf-8")
                with self.assertRaises(StudyError):
                    module.compose_report_snapshot(study)

    def test_source_changes_after_section_computation_reject_not_mix_snapshots(self) -> None:
        module = self.module()
        for source in ("csv", "manifest", "execution.json", "definition.json", "build-receipt.json"):
            study = self.unpack("legacy")
            evaluate = module.evaluate_case
            changed = False
            def evaluate_then_change(case, targets):
                nonlocal changed
                result = evaluate(case, targets)
                if not changed:
                    changed = True
                    path = self.csv(study) if source == "csv" else study / source
                    if source == "manifest":
                        csv = self.csv(study)
                        path = csv.with_name(csv.name + ".manifest.json")
                    if source == "csv":
                        path.rename(path.with_suffix(".omitted"))
                    else:
                        path.write_bytes(path.read_bytes() + b" ")
                return result
            with patch.object(module, "evaluate_case", side_effect=evaluate_then_change), self.assertRaises(StudyError) as raised:
                module.compose_report_snapshot(study)
            self.assertIn("changed", raised.exception.reason)

    def test_cached_sections_ignored_and_archive_unchanged(self) -> None:
        module = self.module()
        (self.study / "indexes").mkdir()
        (self.study / "indexes/edited.json").write_text('{"schema":"future","feasible":false,"metrics":[0]}', encoding="utf-8")
        before = {str(path.relative_to(self.study)): hashlib.sha256(path.read_bytes()).hexdigest() for path in self.study.rglob("*") if path.is_file()}
        result = module.compose_report_snapshot(self.study)
        self.assertTrue(all(case.feasibility.feasible for case in result.evaluation.cases))
        self.assertEqual(before, {str(path.relative_to(self.study)): hashlib.sha256(path.read_bytes()).hexdigest() for path in self.study.rglob("*") if path.is_file()})

    def test_opaque_external_provenance_stays_text_and_never_requires_original_paths(self) -> None:
        module = self.module()
        path = self.study / "build-receipt.json"
        raw = json.loads(path.read_text())
        opaque = 'https://example.invalid/<script>"not executable"</script>'
        raw["source_root"], raw["build_directory"] = opaque, "Z:/nonexistent build"
        path.write_text(json.dumps(raw), encoding="utf-8")
        execution_path = self.study / "execution.json"
        execution = json.loads(execution_path.read_text())
        execution["build_receipt_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        execution_path.write_text(json.dumps(execution), encoding="utf-8")
        result = module.compose_report_snapshot(self.study)
        self.assertEqual(result.provenance.source_root, opaque)
        self.assertEqual(result.provenance.build_directory, "Z:/nonexistent build")

    def test_ev_capability_remains_inapplicable_and_snapshot_size_is_bounded(self) -> None:
        module = self.module()
        result = module.compose_report_snapshot(self.unpack("extended_ev"))
        self.assertTrue(all(next(metric for metric in case.metrics if metric.name == "final_engine_temperature_k").state == "inapplicable"
                            for case in result.records.cases))
        with patch.object(module, "MAX_SNAPSHOT_BYTES", 128), self.assertRaises(StudyError) as raised:
            module.compose_report_snapshot(self.study)
        self.assertEqual(raised.exception.code, ErrorCode.BUDGET)


if __name__ == "__main__":
    unittest.main()
