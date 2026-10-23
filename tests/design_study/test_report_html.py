import importlib.util
import hashlib
import json
import unittest
from urllib.parse import unquote

from tests.design_study.test_report_support import ParsedReport, ReportFixture


class ArtifactPrimitiveTests(unittest.TestCase):
    def test_source_anchor_activates_hit_target_primitive_outside_navigation(self) -> None:
        from tools.design_study.record_types import Artifact
        from tools.design_study.report_primitives import artifact_link
        parsed = ParsedReport(artifact_link(Artifact("中文 source.csv", 12, "a" * 64)).value.encode("utf-8"))
        self.assertEqual(parsed.attributes("a", "class"), ("artifact-link",))
        self.assertIn("中文 source.csv", parsed.content)
        self.assertEqual(parsed.attributes("a", "href"), ("./%E4%B8%AD%E6%96%87%20source.csv",))


class ReportHtmlTests(ReportFixture):
    def render(self):
        self.assertIsNotNone(importlib.util.find_spec("tools.design_study.report"), "offline HTML rendering missing")
        from tools.design_study.report import render_report
        from tools.design_study.report_snapshot import compose_report_snapshot
        snapshot = compose_report_snapshot(self.study)
        return snapshot, ParsedReport(render_report(snapshot))

    def test_native_metric_lineage_and_separate_statuses_are_visible(self) -> None:
        snapshot, parsed = self.render()
        content = " ".join(parsed.content)
        metric = next(item for item in snapshot.records.cases[0].metrics if item.name == "final_speed_mps")
        for value in (str(metric.value), metric.column, metric.csv_sha256, str(metric.row), metric.method,
                      metric.unit, metric.frame, snapshot.index_sha256, "not_checked", "unvalidated",
                      "not_independently_reviewed", "not_assessed"):
            self.assertIn(value, content)
        self.assertTrue(all(unquote(href[2:]) in self.hashes() for href in parsed.attributes("a", "href") if href.startswith("./")))
        self.assertTrue(parsed.attributes("table", "class"))

    def test_external_text_remains_inert_and_only_local_artifacts_linked(self) -> None:
        raw = json.loads((self.study / "definition.json").read_text())
        malicious = '<script>alert("中文")</script><img src=x onerror="alert(1)">'
        raw["title"] = malicious
        raw["candidates"][0]["label"] = malicious
        raw["baseline"]["mass-kg"]["reference"] = "https://evil.invalid/" + malicious
        self.synthetic_envelope(raw)
        _, parsed = self.render()
        self.assertIn(malicious, parsed.content)
        self.assertFalse({"script", "img", "iframe", "link", "base"}.intersection(tag for tag, _ in parsed.elements))
        self.assertFalse(any(name.startswith("on") for _, attrs in parsed.elements for name, _ in attrs))
        self.assertTrue(all(href.startswith(("#", "./")) for href in parsed.attributes("a", "href")))

    def test_missing_sources_and_absent_declarations_remain_explicit(self) -> None:
        raw = json.loads((self.study / "definition.json").read_text())
        raw.update(targets=[], objectives=[], comparison_groups=[])
        self.synthetic_envelope(raw)
        self.csv().rename(self.csv().with_suffix(".omitted"))
        _, parsed = self.render()
        content = " ".join(parsed.content)
        for state in ("missing", "unknown", "no_targets", "no_groups", "no_declarations", "not_assessed"):
            self.assertIn(state, content)

    def test_ev_engine_metrics_show_inapplicable_not_zero(self) -> None:
        self.study = self.unpack("extended_ev")
        _, parsed = self.render()
        content = " ".join(parsed.content)
        self.assertIn("final_engine_temperature_k", content)
        self.assertIn("inapplicable", content)

    def test_failed_and_inapplicable_required_targets_do_not_promote_science(self) -> None:
        raw = json.loads((self.study / "definition.json").read_text())
        scenarios = [item["id"] for item in raw["scenarios"]]
        raw["targets"] = [{"id": "impossible", "metric": "final_speed_mps", "unit": "m/s", "operator": ">=",
                           "threshold": 1000, "required": True, "scenario_ids": scenarios},
                          {"id": "engine", "metric": "final_engine_temperature_k", "unit": "K", "operator": "<=",
                           "threshold": 1000, "required": True, "scenario_ids": scenarios}]
        self.synthetic_envelope(raw)
        snapshot, parsed = self.render()
        self.assertEqual({target.status for case in snapshot.evaluation.cases for target in case.targets}, {"fail", "inapplicable"})
        self.assertIn("fail", parsed.content)
        self.assertIn("inapplicable", parsed.content)
        self.assertIn("infeasible", parsed.content)
        self.assertEqual((snapshot.statuses.scientific_validation, snapshot.statuses.numerical_reproduction), ("unvalidated", "not_checked"))

    def test_all_sensitivity_declarations_and_actual_baselines_are_rendered(self) -> None:
        raw = json.loads((self.study / "definition.json").read_text())
        declaration = {"id": "speed", "group_id": "mass", "parameter": "mass-kg", "metric": "final_speed_mps",
                       "baseline_level": "reference", "levels": ["reference", "low"],
                       "families": [{"id": "design", "candidates": {"reference": "base", "low": "light"}}]}
        raw["sensitivities"] = [declaration, declaration | {"id": "time", "metric": "final_time_s"}]
        self.synthetic_envelope(raw)
        snapshot, parsed = self.render()
        content = " ".join(parsed.content)
        self.assertIn("speed", content)
        self.assertIn("time", content)
        self.assertIn("-200.0 kg", content)
        for analysis in snapshot.sensitivities:
            for scenario in analysis.scenarios:
                self.assertIn(scenario.ranking.numerical_robustness, content)
                for response in scenario.responses:
                    self.assertIn(str(response.baseline.parameter_value), content)
                    self.assertIn(str(response.baseline.evidence.value), content)
                    self.assertIn(str(response.quotient), content)
                    self.assertIn(response.baseline.case_id, content)

    def test_accepted_partial_prefix_remains_partial_and_unknown(self) -> None:
        csv = self.csv()
        csv.write_text("\n".join(csv.read_text().splitlines()[:-1]) + "\n", encoding="utf-8")
        path = csv.with_name(csv.name + ".manifest.json")
        raw = json.loads(path.read_text())
        raw.update(csv_bytes=csv.stat().st_size, csv_sha256=hashlib.sha256(csv.read_bytes()).hexdigest())
        raw["execution_status"] = "partial (accepted-step boundary)"
        raw["options"].append(["--stop-after-steps", "2"])
        path.write_text(json.dumps(raw), encoding="utf-8")
        snapshot, parsed = self.render()
        self.assertEqual(snapshot.records.cases[0].status, "partial")
        self.assertIn("partial", parsed.content)
        self.assertIn("unknown", parsed.content)

    def test_artifact_links_encode_spaces_unicode_and_scheme_characters(self) -> None:
        from tools.design_study.report_primitives import artifact_link
        from tools.design_study.record_types import Artifact
        parsed = ParsedReport(artifact_link(Artifact('cases/中文 #?% " file.csv', 1, "a" * 64)).value.encode())
        href = parsed.attributes("a", "href")[0]
        self.assertEqual(href, './cases/%E4%B8%AD%E6%96%87%20%23%3F%25%20%22%20file.csv')

    def test_artifact_links_reject_traversal_absolute_and_remote_paths(self) -> None:
        from tools.design_study.errors import StudyError
        from tools.design_study.report_primitives import artifact_link
        from tools.design_study.record_types import Artifact
        for relative in ("../outside.csv", "/absolute.csv", "https://host/file", "Z:/file", "cases\\file"):
            with self.subTest(relative=relative), self.assertRaises(StudyError):
                artifact_link(Artifact(relative, 1, "a" * 64))
