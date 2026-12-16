from dataclasses import replace
from functools import partial
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools.design_study.csv_headers import BASE_HEADERS
from tools.design_study.errors import StudyError
from tools.design_study.execution import run_study
from tools.design_study.integrity import inspect_study
from tools.design_study.native_contracts import columns
from tools.design_study.record_io import encoded_index
from tools.design_study.result_types import ExecutionStatus, ProcessReceipt
from tools.design_study.road_load import road_load_summary


FIXTURES = Path(__file__).parent / "fixtures"


def write_json(path, value):
    path.write_bytes(json.dumps(value).encode("utf-8"))


def refresh_manifest(csv, manifest):
    manifest.update(csv_sha256=hashlib.sha256(csv.read_bytes()).hexdigest(), csv_bytes=csv.stat().st_size)
    write_json(csv.with_name("result.csv.manifest.json"), manifest)


def fixture_definition():
    definition = json.loads((FIXTURES / "four_cases.json").read_bytes())
    baseline = definition["baseline"]
    baseline["throttle"]["value"] = 0
    candidates = {"baseline": {}, "lighter": {"mass-kg": baseline["mass-kg"] | {"value": 1550}},
                  "lower_drag": {"drag-area-m2": baseline["drag-area-m2"] | {"value": 0.62}}}
    scenarios = {f"s{speed}-{crr}": {
        "initial-speed": baseline["initial-speed"] | {"value": speed},
        "rolling-coefficient": baseline["rolling-coefficient"] | {"value": crr / 1000},
    } for speed in (10, 20) for crr in (10, 12)}
    definition.update(
        candidates=[{"id": name, "label": name, "overrides": opts} for name, opts in candidates.items()],
        scenarios=[{"id": name, "label": name, "overrides": opts} for name, opts in scenarios.items()],
        comparison_groups=[{"id": "vehicle", "candidate_ids": list(candidates), "scenario_ids": list(scenarios),
                            "varied_parameters": ["drag-area-m2", "mass-kg"]}],
        targets=[], objectives=[], limits=definition["limits"] | {"max_cases": 12, "max_invocations": 24},
    )
    return definition


def synthetic_process(argv, directory, environment, budget, owned_root, *, forces=None, **kwargs):
    args = dict(zip(argv[1::2], argv[2::2], strict=True))
    config = {name[2:]: value for name, value in args.items()}
    speed = float(config["initial-speed"])
    crr = float(config["rolling-coefficient"])
    grade = float(config["road-grade"]) != 0
    version = "assumed-1d-grade-v0.1" if grade else "assumed-1d-v0.1"
    schema = "longitudinal-grade-demo-1" if grade else "longitudinal-demo-1"
    header = columns(extended=False, grade=grade)
    rolling, aero = -20, -20
    if float(config["mass-kg"]) == 1550:
        rolling = -19.0000002 if speed == 20 else -19 if crr == 0.012 else -18
    if float(config["drag-area-m2"]) == 0.62:
        aero = -19
    if forces is not None:
        rolling, aero = forces(config)
    numeric_headers = [f"{key}={config[name]}" for key, name in BASE_HEADERS]
    if grade:
        numeric_headers.append(f"road_grade={config['road-grade']}")
    frame = "road_tangent_and_normal" if grade else "world"
    lines = [f"# schema={schema}; model={version}; validation=unvalidated", f"# frame={frame}; provenance=assumed",
             "; ".join(["# powertrain=combustion", *numeric_headers,
                        f"air_density_kg_m3={config['air-density-kg-m3']}", "step_s=0.01",
                        "integrator=implicit-midpoint", "seed=none", "solver_threads=1"]), ",".join(header)]
    axis = "t" if grade else "x"
    speed_column = f"speed_{axis}_m_s"
    for time in (0, 0.01, 0.02, 0.025):
        row = {"time_s": time, speed_column: speed, f"rolling_{axis}_N": rolling if not time else -71,
               f"aero_{axis}_N": aero if not time else -97, "mechanical_W": 1234}
        lines.append(",".join(str(row.get(column, 0)) for column in header))
    csv = directory / "result.csv"
    csv.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
    opts = {name: value for name, value in args.items() if name != "--output"}
    if not grade:
        del opts["--road-grade"]
    refresh_manifest(csv, {
        "manifest_schema": "vehicle-experiment-manifest-1", "entry_point": "cli", "model": "legacy",
        "csv_schema": schema, "model_version": version, "options": list(opts.items()), "events": [], "step_s": 0.01,
        "integrator": "implicit-midpoint", "seed": "none", "solver_threads": 1, "parameter_provenance": "assumed",
        "csv_file": "result.csv", "execution_status": "completed", "scientific_validation": "unvalidated",
        "replayable": True, "replay_note": "synthetic test fixture",
    })
    return ProcessReceipt(argv, str(directory), environment, ExecutionStatus.COMPLETED, 1,
                          "2000-01-01T00:00:00Z", "2000-01-01T00:00:00Z", 0, 0, True, "synthetic")


def create_study(root, definition=None, *, forces=None):
    input_path = root / "definition-input.json"
    write_json(input_path, fixture_definition() if definition is None else definition)
    receipt = {"schema": "vehicle-cli-build-receipt-1", "solver_sha256": "a" * 64,
               "source_commit": "b" * 40, "source_tree": "c" * 40}
    canonical_receipt = json.dumps(receipt)
    build = SimpleNamespace(**receipt, canonical_receipt=canonical_receipt,
                            receipt_sha256=hashlib.sha256(canonical_receipt.encode()).hexdigest())
    study = root / "study"
    with (patch("tools.design_study.execution.load_build_receipt", return_value=build),
          patch("tools.design_study.execution.file_sha256", return_value=build.solver_sha256),
          patch("tools.design_study.execution.run_process", side_effect=partial(synthetic_process, forces=forces)),
          patch("subprocess.Popen", side_effect=AssertionError("unexpected native launch"))):
        execution = run_study(input_path, root / "not-a-solver", study, root / "mock-receipt")
    if execution.status != "completed":
        raise AssertionError(execution.status)
    return study


class RoadLoadTests(unittest.TestCase):
    def workspace(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        return Path(temporary.name)

    def test_full_fixture_preserves_raw_values_identity_ties_and_read_only_output(self):
        study = create_study(self.workspace())
        before = {path.relative_to(study): path.read_bytes() for path in study.rglob("*") if path.is_file()}
        summary = road_load_summary(study)
        self.assertEqual(summary["index_sha256"], hashlib.sha256(encoded_index(inspect_study(study))).hexdigest())
        self.assertEqual((len(summary["cases"]), len(summary["savings"]), len(summary["comparisons"])), (12, 8, 4))
        self.assertTrue(summary["record_integrity_complete"])
        self.assertEqual((summary["numerical_reproduction"], summary["scientific_validation"]), ("not_checked", "unvalidated"))
        cases = {(case["candidate_id"], case["scenario_id"]): case for case in summary["cases"]}
        baseline = cases["baseline", "s10-10"]
        self.assertEqual((baseline["row_index"], baseline["rolling_x_N"], baseline["aero_x_N"], baseline["power_W"]), (0, -20, -20, 400))
        self.assertEqual(baseline["csv_sha256"], hashlib.sha256(before[Path("cases", baseline["case_id"], "result.csv")]).hexdigest())
        self.assertEqual(baseline["manifest_sha256"], hashlib.sha256(before[Path("cases", baseline["case_id"], "result.csv.manifest.json")]).hexdigest())
        self.assertEqual({row["scenario_id"]: row["preferred"] for row in summary["comparisons"]},
                         {"s10-10": "lighter", "s10-12": "tie", "s20-10": "lower_drag", "s20-12": "lower_drag"})
        savings = {(row["candidate_id"], row["scenario_id"]): row["saving_W"] for row in summary["savings"]}
        self.assertEqual(round(savings["lighter", "s20-10"], 3), round(savings["lower_drag", "s20-10"], 3))
        self.assertLess(savings["lighter", "s20-10"], savings["lower_drag", "s20-10"])
        self.assertEqual({path.relative_to(study): path.read_bytes() for path in study.rglob("*") if path.is_file()}, before)
        json.dumps(summary, allow_nan=False)

    def test_case_order_is_associated_by_id_and_duplicate_id_rejected(self):
        study = create_study(self.workspace())
        summary, index = road_load_summary(study), inspect_study(study)
        with patch("tools.design_study.road_load.inspect_study", return_value=replace(index, cases=index.cases[::-1])):
            shuffled = road_load_summary(study)
        self.assertEqual(shuffled["measurement_findings"], summary["measurement_findings"])
        self.assertEqual([shuffled[key] for key in ("cases", "savings", "comparisons")],
                         [summary[key] for key in ("cases", "savings", "comparisons")])
        for cases in (index.cases[:-1] + (index.cases[0],), index.cases[:-1]):
            with patch("tools.design_study.road_load.inspect_study", return_value=replace(index, cases=cases)):
                with self.assertRaisesRegex(StudyError, "missing, duplicate or incorrect inspected case ID"):
                    road_load_summary(study)

    def test_reordered_candidates_scenarios_and_groups_preserve_each_comparison(self):
        original = road_load_summary(create_study(self.workspace()))
        definition = fixture_definition()
        definition["candidates"].reverse()
        definition["scenarios"].reverse()
        definition["comparison_groups"][0]["candidate_ids"].reverse()
        definition["comparison_groups"][0]["scenario_ids"].reverse()
        reordered = road_load_summary(create_study(self.workspace(), definition))
        def by_id(row):
            return row["scenario_id"], row.get("candidate_id")

        for key in ("cases", "savings", "comparisons"):
            self.assertEqual(sorted(original[key], key=by_id), sorted(reordered[key], key=by_id))
        self.assertEqual(original["measurement_findings"], reordered["measurement_findings"])

    def test_rejects_changed_identity_between_read_and_summary(self):
        study = create_study(self.workspace())
        index = inspect_study(study)
        changed = replace(index, complete=False)
        with patch("tools.design_study.road_load.inspect_study", side_effect=(index, changed)):
            with self.assertRaisesRegex(StudyError, "record identity changed"):
                road_load_summary(study)

    def test_unavailable_or_corrupt_case_yields_no_scenario_winner(self):
        defects = (
            ("start", "time_s", "0.001", "initialization"),
            ("speed", "speed_x_m_s", "11", "planned initial speed"),
            ("nonfinite", "rolling_x_N", "1e999", "finite numeric"),
            ("sign", "rolling_x_N", "20", "oppose forward motion"),
            ("drive", "drive_x_N", "3", "drive and brake forces"),
            ("column", None, None, "ordered CSV columns"),
            ("hash", None, None, "byte/hash mismatch"),
            ("missing", None, None, "result.csv"),
        )
        for defect, column, value, reason in defects:
            with self.subTest(defect=defect):
                study = create_study(self.workspace())
                record = inspect_study(study).cases[0]
                csv = study / record.csv.path
                if defect == "missing":
                    csv.unlink()
                elif defect == "hash":
                    csv.write_bytes(csv.read_bytes() + b"\n")
                else:
                    manifest = json.loads((study / record.manifest.path).read_bytes())
                    lines = csv.read_text(encoding="utf-8").splitlines()
                    header = next(i for i, line in enumerate(lines) if not line.startswith("#"))
                    if defect == "column":
                        lines[header] = lines[header].replace(",rolling_x_N", "")
                    else:
                        cells = lines[header + 1].split(",")
                        cells[lines[header].split(",").index(column)] = value
                        lines[header + 1] = ",".join(cells)
                    csv.write_bytes(("\n".join(lines) + "\n").encode())
                    refresh_manifest(csv, manifest)
                summary = road_load_summary(study)
                self.assertIsNone(summary["cases"][0]["power_W"])
                if defect in ("hash", "missing"):
                    self.assertEqual(summary["cases"][0]["record_status"], "invalid" if defect == "hash" else "missing")
                self.assertIn(reason, summary["cases"][0]["reason"])
                self.assertEqual(summary["comparisons"][0]["preferred"], "unknown")

    def test_execution_mismatch_and_partial_execution(self):
        for defect in ("wrong_id", "duplicate_id", "partial"):
            with self.subTest(defect=defect):
                study = create_study(self.workspace())
                receipt = study / "execution.json"
                execution = json.loads(receipt.read_bytes())
                case = execution["cases"][0]
                if defect == "partial":
                    execution["status"] = case["status"] = "failed"
                    case["reason"] = "synthetic partial execution"
                    write_json(receipt, execution)
                    summary = road_load_summary(study)
                    self.assertFalse(summary["record_integrity_complete"])
                    self.assertEqual(summary["cases"][0]["status"], "partial")
                    self.assertTrue(all(row["preferred"] == "unknown" for row in summary["comparisons"]))
                else:
                    case["case_id"] = "d" * 64 if defect == "wrong_id" else execution["cases"][1]["case_id"]
                    write_json(receipt, execution)
                    with self.assertRaisesRegex(StudyError, "case identity/order mismatch"):
                        road_load_summary(study)

    def test_nonflat_extended_and_multi_parameter_inputs_are_inapplicable(self):
        grade = fixture_definition()
        grade["baseline"]["road-grade"]["value"] = 0.05
        summary = road_load_summary(create_study(self.workspace(), grade))
        self.assertTrue(all(case["status"] == "inapplicable" and "flat road" in case["reason"] for case in summary["cases"]))
        self.assertTrue(all(row["preferred"] == "unknown" for row in summary["comparisons"]))

        extended = self.workspace()
        data = json.loads((FIXTURES / "native_extended_ice.json").read_bytes())
        for name, content in data["files"].items():
            path = extended / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content.encode())
        summary = road_load_summary(extended)
        self.assertTrue(all(case["status"] == "inapplicable" and "requires legacy" in case["reason"] for case in summary["cases"]))

        combined = fixture_definition()
        combined["candidates"][1]["overrides"]["drag-area-m2"] = combined["baseline"]["drag-area-m2"] | {"value": 0.61}
        summary = road_load_summary(create_study(self.workspace(), combined))
        self.assertTrue(all(row["status"] == "inapplicable" for row in summary["savings"] if row["candidate_id"] == "lighter"))
        self.assertTrue(all(row["preferred"] == "unknown" for row in summary["comparisons"]))

    def test_undeclared_scenario_does_not_produce_comparable_savings(self):
        definition = fixture_definition()
        definition["comparison_groups"][0]["scenario_ids"].remove("s10-10")
        summary = road_load_summary(create_study(self.workspace(), definition))
        excluded = [row for row in summary["savings"] if row["scenario_id"] == "s10-10"]
        self.assertEqual(len(excluded), 2)
        self.assertTrue(all(row["status"] == "inapplicable" and row["saving_W"] is None for row in excluded))
        self.assertEqual(summary["comparisons"][0]["preferred"], "unknown")
