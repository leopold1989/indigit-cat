"""Offline tests for tools.qa.road_load_trace (synthetic fixtures only)."""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import hashlib
import json
from io import StringIO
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
from tools.qa.road_load_trace import main, trace_pair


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


def synthetic_process(argv, directory, environment, budget, owned_root, **kwargs):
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


def create_study(root, definition=None):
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
          patch("tools.design_study.execution.run_process", side_effect=synthetic_process),
          patch("subprocess.Popen", side_effect=AssertionError("unexpected native launch"))):
        execution = run_study(input_path, root / "not-a-solver", study, root / "mock-receipt")
    if execution.status != "completed":
        raise AssertionError(execution.status)
    return study


def _force_row0(study: Path, case_id: str, *, rolling: str | None = None, aero: str | None = None):
    csv = study / "cases" / case_id / "result.csv"
    manifest = json.loads((study / "cases" / case_id / "result.csv.manifest.json").read_bytes())
    lines = csv.read_text(encoding="utf-8").splitlines()
    header = next(i for i, line in enumerate(lines) if not line.startswith("#"))
    cells = lines[header + 1].split(",")
    names = lines[header].split(",")
    if rolling is not None:
        cells[names.index("rolling_x_N")] = rolling
    if aero is not None:
        cells[names.index("aero_x_N")] = aero
    lines[header + 1] = ",".join(cells)
    csv.write_bytes(("\n".join(lines) + "\n").encode())
    refresh_manifest(csv, manifest)


class RoadLoadTraceTests(unittest.TestCase):
    def workspace(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        return Path(temporary.name)

    def invoke(self, *args):
        stdout, stderr = StringIO(), StringIO()
        with (patch("sys.argv", ["road_load_trace", *args]),
              patch("subprocess.Popen", side_effect=AssertionError("unexpected process launch")),
              redirect_stdout(stdout), redirect_stderr(stderr)):
            status = main()
        return status, stdout.getvalue(), stderr.getvalue()

    def test_happy_path_pair_identity_units_delta_and_read_only(self):
        study = create_study(self.workspace())
        before = {path.relative_to(study): path.read_bytes() for path in study.rglob("*") if path.is_file()}
        summary = road_load_summary(study)
        status, raw, stderr = self.invoke(
            "--study", str(study), "--scenario-id", "s10-10", "--candidate-id", "lighter")
        self.assertEqual((status, stderr), (0, ""))
        payload = json.loads(raw)
        self.assertEqual(payload["schema"], "rd72-road-load-trace-1")
        self.assertEqual(payload["command_status"], "ok")
        self.assertEqual(payload["data_status"], "available")
        self.assertEqual(payload["study_identity"], summary["study_identity"])
        self.assertEqual(payload["index_sha256"], summary["index_sha256"])
        self.assertEqual(payload["index_sha256"], hashlib.sha256(encoded_index(inspect_study(study))).hexdigest())
        baseline, candidate = payload["baseline"], payload["candidate"]
        self.assertEqual(baseline["candidate_id"], "baseline")
        self.assertEqual(candidate["candidate_id"], "lighter")
        self.assertEqual(baseline["scenario_id"], "s10-10")
        self.assertEqual(candidate["scenario_id"], "s10-10")
        self.assertEqual(baseline["row_index"], 0)
        self.assertEqual(baseline["speed"], {"value": 10.0, "unit": "m/s"})
        self.assertEqual((baseline["rolling_x_N"], baseline["aero_x_N"], baseline["power_W"]), (-20.0, -20.0, 400.0))
        self.assertEqual(candidate["power_W"], 380.0)
        self.assertEqual(payload["delta"]["saving_W"], 20.0)
        self.assertEqual(payload["delta"]["definition"], "baseline_power_W_minus_candidate_power_W")
        self.assertEqual(payload["explanation"]["varied_parameter"], "mass-kg")
        self.assertIn("oppose", payload["explanation"]["sign"])
        self.assertIn("flat-road", payload["explanation"]["domain"])
        self.assertEqual(baseline["csv_relative_id"], f"cases/{baseline['case_id']}/result.csv")
        self.assertEqual(
            baseline["manifest_relative_id"],
            f"cases/{baseline['case_id']}/result.csv.manifest.json",
        )
        self.assertEqual(baseline["csv_sha256"], hashlib.sha256(before[Path(baseline["csv_relative_id"])]).hexdigest())
        self.assertNotIn(str(study.resolve()), raw)
        self.assertNotIn("/tmp", raw)
        self.assertEqual({path.relative_to(study): path.read_bytes() for path in study.rglob("*") if path.is_file()}, before)
        json.dumps(payload, allow_nan=False)

    def test_reorder_preserves_verified_pair(self):
        original = trace_pair(create_study(self.workspace()), "s20-10", "lower_drag")
        definition = fixture_definition()
        definition["candidates"].reverse()
        definition["scenarios"].reverse()
        definition["comparison_groups"][0]["candidate_ids"].reverse()
        definition["comparison_groups"][0]["scenario_ids"].reverse()
        reordered = trace_pair(create_study(self.workspace(), definition), "s20-10", "lower_drag")
        self.assertEqual(original["data_status"], reordered["data_status"])
        self.assertEqual(original["delta"]["saving_W"], reordered["delta"]["saving_W"])
        self.assertEqual(original["baseline"]["case_id"], reordered["baseline"]["case_id"])
        self.assertEqual(original["candidate"]["case_id"], reordered["candidate"]["case_id"])
        self.assertEqual(original["baseline"]["power_W"], reordered["baseline"]["power_W"])
        self.assertEqual(original["candidate"]["power_W"], reordered["candidate"]["power_W"])
        self.assertEqual(original["explanation"]["varied_parameter"], reordered["explanation"]["varied_parameter"])

    def test_bad_force_sign_is_unavailable_not_available(self):
        study = create_study(self.workspace())
        lighter = next(case for case in inspect_study(study).cases
                       if case.candidate_id == "lighter" and case.scenario_id == "s10-10")
        _force_row0(study, lighter.case_id, rolling="20")
        payload = trace_pair(study, "s10-10", "lighter")
        self.assertEqual(payload["command_status"], "ok")
        self.assertEqual(payload["data_status"], "unavailable")
        self.assertIsNone(payload["delta"]["saving_W"])
        self.assertIn("oppose forward motion", payload["candidate"]["reason"])

    def test_true_zero_saving_remains_available(self):
        study = create_study(self.workspace())
        lighter = next(case for case in inspect_study(study).cases
                       if case.candidate_id == "lighter" and case.scenario_id == "s10-10")
        _force_row0(study, lighter.case_id, rolling="-20", aero="-20")
        payload = trace_pair(study, "s10-10", "lighter")
        self.assertEqual(payload["data_status"], "available")
        self.assertEqual(payload["delta"]["saving_W"], 0.0)
        self.assertEqual(payload["baseline"]["power_W"], payload["candidate"]["power_W"])

    def test_tie_scenario_pair_is_traceable(self):
        study = create_study(self.workspace())
        summary = road_load_summary(study)
        self.assertEqual(next(row["preferred"] for row in summary["comparisons"] if row["scenario_id"] == "s10-12"), "tie")
        payload = trace_pair(study, "s10-12", "lighter")
        self.assertEqual(payload["data_status"], "available")
        self.assertEqual(payload["delta"]["saving_W"], 10.0)
        peer = next(row for row in summary["savings"]
                    if row["scenario_id"] == "s10-12" and row["candidate_id"] == "lower_drag")
        self.assertEqual(payload["delta"]["saving_W"], peer["saving_W"])

    def test_unknown_ids_undeclared_missing_grade_tamper_incomplete(self):
        study = create_study(self.workspace())
        unknown = trace_pair(study, "missing-scenario", "lighter")
        self.assertEqual(unknown["data_status"], "unknown_id")
        self.assertEqual(unknown["command_status"], "ok")
        bad_candidate = trace_pair(study, "s10-10", "baseline")
        self.assertEqual(bad_candidate["data_status"], "unknown_id")

        definition = fixture_definition()
        definition["comparison_groups"][0]["scenario_ids"].remove("s10-10")
        undeclared = trace_pair(create_study(self.workspace(), definition), "s10-10", "lighter")
        self.assertEqual(undeclared["data_status"], "undeclared_comparison")
        self.assertIsNone(undeclared["delta"]["saving_W"])

        missing_root = create_study(self.workspace())
        baseline = next(case for case in inspect_study(missing_root).cases
                        if case.candidate_id == "baseline" and case.scenario_id == "s10-10")
        (missing_root / baseline.csv.path).unlink()
        missing = trace_pair(missing_root, "s10-10", "lighter")
        self.assertEqual(missing["data_status"], "missing_record")

        grade = fixture_definition()
        grade["baseline"]["road-grade"]["value"] = 0.05
        graded = trace_pair(create_study(self.workspace(), grade), "s10-10", "lighter")
        self.assertEqual(graded["data_status"], "non_zero_grade")

    def test_zero_grade_wind_throttle_brake_are_not_non_zero_grade(self):
        for field, value in (("wind", 1.0), ("throttle", 0.25), ("brake", 0.1)):
            with self.subTest(field=field):
                definition = fixture_definition()
                definition["baseline"]["road-grade"]["value"] = 0
                definition["baseline"][field]["value"] = value
                payload = trace_pair(create_study(self.workspace(), definition), "s10-10", "lighter")
                self.assertEqual(payload["command_status"], "ok")
                self.assertEqual(payload["data_status"], "inapplicable")
                self.assertNotEqual(payload["data_status"], "non_zero_grade")
                self.assertIn(field, payload["reason"])
                self.assertIsNone(payload["delta"]["saving_W"] if payload["delta"] else None)

        zero_speed = fixture_definition()
        zero_speed["scenarios"][0]["overrides"]["initial-speed"]["value"] = 0
        # Keep scenario id s10-10 if present; otherwise first scenario.
        for scenario in zero_speed["scenarios"]:
            if scenario["id"] == "s10-10":
                scenario["overrides"]["initial-speed"]["value"] = 0
        payload = trace_pair(create_study(self.workspace(), zero_speed), "s10-10", "lighter")
        self.assertEqual(payload["data_status"], "inapplicable")
        self.assertNotEqual(payload["data_status"], "non_zero_grade")

        tampered = create_study(self.workspace())
        record = next(case for case in inspect_study(tampered).cases
                      if case.candidate_id == "lighter" and case.scenario_id == "s10-10")
        csv = tampered / record.csv.path
        csv.write_bytes(csv.read_bytes() + b"\n")
        dirty = trace_pair(tampered, "s10-10", "lighter")
        self.assertEqual(dirty["data_status"], "tampered")

        partial = create_study(self.workspace())
        failed = next(case for case in inspect_study(partial).cases
                      if case.candidate_id == "baseline" and case.scenario_id == "s10-10")
        receipt = partial / "execution.json"
        execution = json.loads(receipt.read_bytes())
        execution["status"] = "failed"
        target = next(row for row in execution["cases"] if row["case_id"] == failed.case_id)
        target["status"] = "failed"
        target["reason"] = "synthetic partial execution"
        write_json(receipt, execution)
        incomplete = trace_pair(partial, "s10-10", "lighter")
        self.assertEqual(incomplete["data_status"], "incomplete_evidence")

    def test_cli_separates_command_exit_from_data_status_and_rejects_bad_study(self):
        study = create_study(self.workspace())
        status, raw, stderr = self.invoke(
            "--study", str(study), "--scenario-id", "nope", "--candidate-id", "lighter")
        self.assertEqual((status, stderr), (0, ""))
        self.assertEqual(json.loads(raw)["data_status"], "unknown_id")
        status, raw, stderr = self.invoke(
            "--study", str(self.workspace() / "absent"), "--scenario-id", "s10-10", "--candidate-id", "lighter")
        self.assertEqual(status, 2)
        self.assertEqual(json.loads(raw)["command_status"], "failed")
        self.assertNotIn(str(self.workspace().resolve()), raw)

    def test_summary_study_error_is_command_failure_without_absolute_leak(self):
        study = create_study(self.workspace())
        with patch("tools.qa.road_load_trace.road_load_summary",
                   side_effect=StudyError("invalid_input", str(study.resolve()), "record identity changed")):
            status, raw, stderr = self.invoke(
                "--study", str(study), "--scenario-id", "s10-10", "--candidate-id", "lighter")
        self.assertEqual((status, stderr), (2, ""))
        payload = json.loads(raw)
        self.assertEqual(payload["command_status"], "failed")
        self.assertEqual(payload["data_status"], "tampered")
        self.assertNotIn(str(study.resolve()), json.dumps(payload))

    def test_ab_switch_does_not_splice_grade_onto_available_summary(self):
        flat = create_study(self.workspace())
        summary_a = road_load_summary(flat)
        self.assertEqual(
            next(row for row in summary_a["savings"] if row["candidate_id"] == "lighter" and row["scenario_id"] == "s10-10")["status"],
            "available",
        )
        grade = fixture_definition()
        grade["baseline"]["road-grade"]["value"] = 0.05
        graded = create_study(self.workspace(), grade)
        calls = {"n": 0}

        def summary_hook(root):
            calls["n"] += 1
            if calls["n"] == 1:
                return summary_a
            return road_load_summary(root)

        with patch("tools.qa.road_load_trace.road_load_summary", side_effect=summary_hook):
            payload = trace_pair(graded, "s10-10", "lighter")
        self.assertEqual(payload["command_status"], "ok")
        self.assertEqual(payload["study_identity"], summary_a["study_identity"])
        self.assertEqual(payload["data_status"], "available")
        self.assertNotEqual(payload["data_status"], "non_zero_grade")
        self.assertIsNotNone(payload["delta"]["saving_W"])

        # Path-like illegal ids stay constrained — no absolute path echo.
        dirty = trace_pair(flat, str(flat.resolve() / "s10-10"), "lighter")
        blob = json.dumps(dirty)
        self.assertEqual(dirty["data_status"], "unknown_id")
        self.assertNotIn(str(flat.resolve()), blob)
        self.assertIn("<scenario:len=", dirty["request"]["scenario_id"])


if __name__ == "__main__":
    unittest.main()
