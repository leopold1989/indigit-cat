import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


class RecordTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="study-records-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def study(self, name: str = "legacy") -> Path:
        fixture = json.loads((ROOT / "tests/design_study/fixtures" / ("native_" + name + ".json")).read_text(encoding="utf-8"))
        study = Path(tempfile.mkdtemp(prefix=name + "-", dir=self.root))
        for relative, content in fixture["files"].items():
            target = study / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content.encode("utf-8"))
        return study

    def inspect(self, study: Path):
        self.assertIsNotNone(importlib.util.find_spec("tools.design_study.integrity"), "record integrity implementation missing")
        from tools.design_study.integrity import inspect_study
        return inspect_study(study)

    def first_csv(self, study: Path) -> Path:
        execution = json.loads((study / "execution.json").read_text())
        return study / execution["cases"][0]["csv"]

    def refresh_manifest(self, csv: Path) -> None:
        path = csv.with_name(csv.name + ".manifest.json")
        raw = json.loads(path.read_text())
        raw["csv_bytes"] = csv.stat().st_size
        raw["csv_sha256"] = hashlib.sha256(csv.read_bytes()).hexdigest()
        path.write_text(json.dumps(raw), encoding="utf-8")

    def test_all_native_contracts_and_metrics_keep_columns_rows_and_units(self) -> None:
        for name in ("legacy", "extended_ice", "extended_ev"):
            with self.subTest(name=name):
                index = self.inspect(self.study(name))
                self.assertTrue(index.complete)
                self.assertEqual(len(index.cases), 4)
                for case in index.cases:
                    metrics = {metric.name: metric for metric in case.metrics}
                    self.assertTrue(all(metric.csv_sha256 == case.csv.sha256 for metric in case.metrics))
                    speed = metrics["final_speed_mps"]
                    self.assertEqual((speed.state, speed.unit, speed.row), ("available", "m/s", 3))
                    self.assertIn(speed.column, ("speed_x_m_s", "speed_t_m_s"))
                    self.assertEqual(speed.csv_sha256, case.csv.sha256)
                    self.assertEqual(speed.end_time_s, case.end_time_s)
                    engine = metrics["final_engine_temperature_k"]
                    self.assertEqual(engine.state, "available" if name == "extended_ice" else "inapplicable")
                    self.assertEqual(engine.value is None, name != "extended_ice")

    def test_csv_byte_tamper_is_invalid_not_a_default_metric(self) -> None:
        study = self.study()
        csv = self.first_csv(study)
        csv.write_bytes(csv.read_bytes() + b"\n")
        index = self.inspect(study)
        case = index.cases[0]
        self.assertFalse(index.complete)
        self.assertEqual(case.status, "invalid")
        self.assertTrue(all(m.value is None for m in case.metrics if m.state != "inapplicable"))

    def test_refreshed_hash_does_not_hide_missing_cells_or_short_endpoint(self) -> None:
        for defect in ("cell", "endpoint", "whitespace"):
            with self.subTest(defect=defect):
                study = self.study()
                csv = self.first_csv(study)
                lines = csv.read_text().splitlines()
                if defect == "endpoint":
                    lines.pop()
                else:
                    row = lines[-1].split(",")
                    row[2] = "" if defect == "cell" else " "
                    lines[-1] = ",".join(row)
                csv.write_text("\n".join(lines) + "\n", encoding="utf-8")
                self.refresh_manifest(csv)
                index = self.inspect(study)
                self.assertFalse(index.complete)
                self.assertEqual(index.cases[0].status, "invalid")
                study.rename(self.root / defect)

    def test_unknown_identity_duplicate_options_and_changed_defaults_reject(self) -> None:
        for defect in ("schema", "duplicate", "default"):
            with self.subTest(defect=defect):
                study = self.study("extended_ev")
                csv = self.first_csv(study)
                path = csv.with_name(csv.name + ".manifest.json")
                raw = json.loads(path.read_text())
                if defect == "schema":
                    raw["csv_schema"] = "future"
                elif defect == "duplicate":
                    raw["options"].append(raw["options"][0])
                else:
                    next(option for option in raw["options"] if option[0] == "--accessory")[1] = "1234"
                path.write_text(json.dumps(raw), encoding="utf-8")
                self.assertEqual(self.inspect(study).cases[0].status, "invalid")
                study.rename(self.root / defect)

    def test_ev_engine_zero_is_rejected_instead_of_marked_available(self) -> None:
        study = self.study("extended_ev")
        csv = self.first_csv(study)
        lines = csv.read_text().splitlines()
        header = next(line for line in lines if not line.startswith("#")).split(",")
        row = lines[-1].split(",")
        row[header.index("engine_K")] = "0"
        lines[-1] = ",".join(row)
        csv.write_text("\n".join(lines) + "\n", encoding="utf-8")
        self.refresh_manifest(csv)
        self.assertEqual(self.inspect(study).cases[0].status, "invalid")

    def test_execution_paths_must_stay_in_owned_relative_case_tree(self) -> None:
        study = self.study()
        path = study / "execution.json"
        raw = json.loads(path.read_text())
        raw["cases"][0]["csv"] = "../user.csv"
        path.write_text(json.dumps(raw), encoding="utf-8")
        self.assertIsNotNone(importlib.util.find_spec("tools.design_study.integrity"), "record integrity implementation missing")
        from tools.design_study.errors import StudyError
        with self.assertRaises(StudyError):
            self.inspect(study)

    def test_inspect_does_not_dereference_source_or_solver_paths(self) -> None:
        study = self.study()
        build_path = study / "build-receipt.json"
        build = json.loads(build_path.read_text())
        build["source_root"] = "Z:/missing original source"
        build["build_directory"] = "Z:/missing original build"
        data = json.dumps(build, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode()
        build_path.write_bytes(data)
        path = study / "execution.json"
        execution = json.loads(path.read_text())
        execution["build_receipt_sha256"] = hashlib.sha256(data).hexdigest()
        path.write_text(json.dumps(execution), encoding="utf-8")
        self.assertTrue(self.inspect(study).complete)

    def test_metadata_has_separate_bounded_limit_and_definition_keeps_256k(self) -> None:
        from tools.design_study.errors import StudyError
        from tools.design_study.record_io import MAX_METADATA_BYTES, document
        study = self.study()
        path = study / "execution.json"
        path.write_bytes(path.read_bytes() + b" " * 270000)
        self.assertGreater(path.stat().st_size, 262144)
        self.assertTrue(self.inspect(study).complete)
        path.write_bytes(b" " * (MAX_METADATA_BYTES + 1))
        with self.assertRaises(StudyError):
            document(study, "execution.json")
        definition = study / "definition.json"
        definition.write_bytes(definition.read_bytes() + b" " * 270000)
        with self.assertRaises(StudyError):
            self.inspect(study)

    def test_missing_and_accepted_partial_do_not_become_complete(self) -> None:
        study = self.study()
        csv = self.first_csv(study)
        lines = csv.read_text().splitlines()
        csv.write_text("\n".join(lines[:-1]) + "\n", encoding="utf-8")
        self.refresh_manifest(csv)
        manifest = csv.with_name(csv.name + ".manifest.json")
        raw = json.loads(manifest.read_text())
        raw["execution_status"] = "partial (accepted-step boundary)"
        raw["options"].append(["--stop-after-steps", "2"])
        manifest.write_text(json.dumps(raw), encoding="utf-8")
        index = self.inspect(study)
        self.assertFalse(index.complete)
        self.assertEqual(index.cases[0].status, "partial")
        self.assertTrue(all(m.state in {"partial", "inapplicable"} for m in index.cases[0].metrics))
        csv.unlink()
        index = self.inspect(study)
        self.assertEqual(index.cases[0].status, "missing")
        self.assertTrue(all(m.value is None for m in index.cases[0].metrics))

    def test_semantic_failure_retains_matching_bytehash(self) -> None:
        study = self.study()
        csv = self.first_csv(study)
        csv.write_text(csv.read_text().replace("mass_kg=1600", "mass_kg=1700"), encoding="utf-8")
        self.refresh_manifest(csv)
        case = self.inspect(study).cases[0]
        self.assertEqual(case.status, "invalid")
        self.assertTrue(case.hash_matches)
        self.assertFalse(case.semantic_matches)

    def test_sealing_is_explicit_immutable_and_rejects_stale_index(self) -> None:
        from tools.design_study.errors import StudyError
        from tools.design_study.integrity import seal_index
        study = self.study()
        index = self.inspect(study)
        self.assertFalse((study / "indexes").exists())
        output = seal_index(study, index)
        self.assertEqual(output, seal_index(study, index))
        output.write_bytes(b"different")
        with self.assertRaises(StudyError):
            seal_index(study, index)
        self.first_csv(study).write_bytes(b"changed")
        with self.assertRaises(StudyError):
            seal_index(study, index)

    def test_failed_execution_never_becomes_a_complete_study(self) -> None:
        study = self.study()
        path = study / "execution.json"
        raw = json.loads(path.read_text())
        raw["status"] = "failed"
        raw["cases"][0]["status"] = "failed"
        path.write_text(json.dumps(raw), encoding="utf-8")
        index = self.inspect(study)
        self.assertFalse(index.complete)
        self.assertEqual(index.execution_status, "failed")
        self.assertEqual(index.cases[0].status, "partial")

    def test_refreshed_hash_cannot_change_native_coordinate_frame(self) -> None:
        study = self.study()
        csv = self.first_csv(study)
        csv.write_text(csv.read_text().replace("# frame=world;", "# frame=body;"), encoding="utf-8")
        self.refresh_manifest(csv)
        self.assertEqual(self.inspect(study).cases[0].status, "invalid")


if __name__ == "__main__":
    unittest.main()
