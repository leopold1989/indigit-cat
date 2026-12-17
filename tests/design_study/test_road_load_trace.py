"""Offline tests for tools.qa.road_load_trace (synthetic fixtures only)."""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import hashlib
import json
import subprocess
import sys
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
from tools.qa.road_load_trace import _public_reason, main, trace_pair


FIXTURES = Path(__file__).parent / "fixtures"


def write_json(path, value):
    path.write_bytes(json.dumps(value).encode("utf-8"))


def refresh_manifest(csv, manifest):
    manifest.update(csv_sha256=hashlib.sha256(csv.read_bytes()).hexdigest(), csv_bytes=csv.stat().st_size); write_json(csv.with_name("result.csv.manifest.json"), manifest)


def fixture_definition():
    definition = json.loads((FIXTURES / "four_cases.json").read_bytes()); baseline = definition["baseline"]; baseline["throttle"]["value"] = 0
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
    args = dict(zip(argv[1::2], argv[2::2], strict=True)); config = {name[2:]: value for name, value in args.items()}; speed = float(config["initial-speed"]); crr = float(config["rolling-coefficient"]); grade = float(config["road-grade"]) != 0; version = "assumed-1d-grade-v0.1" if grade else "assumed-1d-v0.1"; schema = "longitudinal-grade-demo-1" if grade else "longitudinal-demo-1"; header = columns(extended=False, grade=grade); rolling, aero = -20, -20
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
    axis = "t" if grade else "x"; speed_column = f"speed_{axis}_m_s"
    for time in (0, 0.01, 0.02, 0.025):
        row = {"time_s": time, speed_column: speed, f"rolling_{axis}_N": rolling if not time else -71,
               f"aero_{axis}_N": aero if not time else -97, "mechanical_W": 1234}
        lines.append(",".join(str(row.get(column, 0)) for column in header))
    csv = directory / "result.csv"; csv.write_bytes(("\n".join(lines) + "\n").encode("utf-8")); opts = {name: value for name, value in args.items() if name != "--output"}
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
    input_path = root / "definition-input.json"; write_json(input_path, fixture_definition() if definition is None else definition)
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
    csv = study / "cases" / case_id / "result.csv"; manifest = json.loads((study / "cases" / case_id / "result.csv.manifest.json").read_bytes()); lines = csv.read_text(encoding="utf-8").splitlines(); header = next(i for i, line in enumerate(lines) if not line.startswith("#")); cells = lines[header + 1].split(","); names = lines[header].split(",")
    if rolling is not None:
        cells[names.index("rolling_x_N")] = rolling
    if aero is not None:
        cells[names.index("aero_x_N")] = aero
    lines[header + 1] = ",".join(cells); csv.write_bytes(("\n".join(lines) + "\n").encode()); refresh_manifest(csv, manifest)


class RoadLoadTraceTests(unittest.TestCase):
    def test_relative_root_preserves_filename_units_and_failure_reason(self):
        reason = "result.csv: exact SI unit required: kg/m^3"
        self.assertEqual(_public_reason(reason, Path(".")), reason)
        self.assertEqual(_public_reason(reason, Path(Path.cwd().anchor)), reason)
        path = Path(".").resolve()
        for spelling in (str(path), repr(str(path))[1:-1], path.as_posix()):
            self.assertEqual(_public_reason(f"cannot read '{spelling}/result.csv'", Path(".")),
                             "cannot read '$study/result.csv'")

    def cli(self, study, scenario="s10-10", candidate="lighter"):
        return subprocess.run(
            [sys.executable, "-B", "-m", "tools.qa.road_load_trace", "--study", str(study),
             "--scenario-id", scenario, "--candidate-id", candidate],
            cwd=Path(__file__).resolve().parents[2], capture_output=True, text=True, encoding="utf-8", check=False,
        )

    def test_cli_missing_records_keep_references_without_private_root(self):
        for role in ("baseline", "lighter"):
            for filename in ("result.csv", "result.csv.manifest.json"):
                with self.subTest(role=role, filename=filename):
                    root = self.workspace() / "PRIVATE_TRACE_MARKER"
                    root.mkdir()
                    study = create_study(root)
                    record = self._record(study, role)
                    (study / "cases" / record.case_id / filename).unlink()
                    proc = self.cli(study)
                    self.assertEqual((proc.returncode, proc.stderr), (0, ""))
                    payload = json.loads(proc.stdout)
                    self.assertEqual(payload["data_status"], "missing_record" if filename == "result.csv" else "incomplete_evidence")
                    self.assertIsNone(payload["delta"]["saving_W"])
                    self.assertIn(filename, payload["reason"])
                    self.assertIn("Error 2]" if sys.platform == "win32" else "Errno 2]", payload["reason"])
                    self.assertNotIn("PRIVATE_TRACE_MARKER", proc.stdout + proc.stderr)
                    side = payload["baseline" if role == "baseline" else "candidate"]
                    self.assertEqual(side["csv_relative_id"], f"cases/{record.case_id}/result.csv")

    def test_cli_definition_diagnostics_and_private_values(self):
        study = create_study(self.workspace())
        definition_path = study / "definition.json"
        original = json.loads(definition_path.read_bytes())
        for marker in (r"C:\PRIVATE_TRACE_INPUT\model", "/private/PRIVATE_TRACE_INPUT/model"):
            definition_path.write_text(json.dumps(original | {"model": marker}), encoding="utf-8")
            proc = self.cli(study)
            self.assertEqual((proc.returncode, proc.stderr), (2, ""))
            payload = json.loads(proc.stdout)
            self.assertEqual(payload["error"]["code"], "invalid_input")
            self.assertEqual(payload["error"]["path"], "$.model")
            self.assertIn("unsupported value", payload["reason"])
            self.assertNotIn("PRIVATE_TRACE_INPUT", proc.stdout + proc.stderr)
        original["baseline"]["air-density-kg-m3"]["unit"] = "bad"
        definition_path.write_text(json.dumps(original), encoding="utf-8")
        payload = json.loads(self.cli(study).stdout)
        self.assertIn("kg/m^3", payload["reason"])
        self.assertIn("air-density-kg-m3.unit", payload["error"]["path"])
        del original["baseline"]["mass-kg"]
        definition_path.write_text(json.dumps(original), encoding="utf-8")
        payload = json.loads(self.cli(study).stdout)
        self.assertEqual(payload["error"]["code"], "missing_input")
        self.assertIn("mass-kg", payload["error"]["path"])

    def test_cli_unrecognized_arguments_do_not_echo_private_values(self):
        for marker in (r"C:\PRIVATE_ARGUMENT_MARKER\file", "/private/PRIVATE_ARGUMENT_MARKER/file"):
            proc = subprocess.run(
                [sys.executable, "-B", "-m", "tools.qa.road_load_trace", "--study", str(self.workspace()),
                 "--scenario-id", "s10-10", "--candidate-id", "lighter", "--unexpected", marker],
                cwd=Path(__file__).resolve().parents[2], capture_output=True, text=True, encoding="utf-8", check=False,
            )
            self.assertEqual(proc.returncode, 2)
            self.assertNotIn("PRIVATE_ARGUMENT_MARKER", proc.stdout + proc.stderr)

    def test_cli_extra_argument_cannot_masquerade_as_parser_error(self):
        proc = subprocess.run(
            [sys.executable, "-B", "-m", "tools.qa.road_load_trace", "--study", str(self.workspace()),
             "--scenario-id", "s10-10", "--candidate-id", "lighter", "PRIVATE_CLI_TEST_expected one argument"],
            cwd=Path(__file__).resolve().parents[2], capture_output=True, text=True, encoding="utf-8", check=False,
        )
        self.assertEqual((proc.returncode, proc.stdout), (2, ""))
        self.assertNotIn("PRIVATE_CLI_TEST", proc.stdout + proc.stderr)
        error = json.loads(proc.stderr)["error"]
        self.assertEqual((error["code"], error["path"]), ("invalid_input", "$arguments"))
        for option in ("--study", "--scenario-id", "--candidate-id"):
            self.assertIn(option, error["reason"])

    def workspace(self):
        temporary = TemporaryDirectory(); self.addCleanup(temporary.cleanup)
        return Path(temporary.name)

    def invoke(self, *args):
        stdout, stderr = StringIO(), StringIO()
        with (patch("sys.argv", ["road_load_trace", *args]),
              patch("subprocess.Popen", side_effect=AssertionError("unexpected process launch")),
              redirect_stdout(stdout), redirect_stderr(stderr)):
            status = main()
        return status, stdout.getvalue(), stderr.getvalue()

    def _record(self, study, candidate, scenario="s10-10"):
        return next(case for case in inspect_study(study).cases
                    if case.candidate_id == candidate and case.scenario_id == scenario)

    def _with(self, **baseline):
        definition = fixture_definition()
        for key, value in baseline.items():
            definition["baseline"][key]["value"] = value
        return create_study(self.workspace(), definition)

    def test_happy_path_pair_identity_units_delta_and_read_only(self):
        study = create_study(self.workspace()); before = {path.relative_to(study): path.read_bytes() for path in study.rglob("*") if path.is_file()}; summary = road_load_summary(study); status, raw, stderr = self.invoke("--study", str(study), "--scenario-id", "s10-10", "--candidate-id", "lighter"); self.assertEqual((status, stderr), (0, "")); payload = json.loads(raw); baseline, candidate = payload["baseline"], payload["candidate"]
        self.assertEqual((payload["schema"], payload["command_status"], payload["data_status"]),
                         ("rd72-road-load-trace-1", "ok", "available"))
        self.assertEqual((payload["study_identity"], payload["index_sha256"]), (summary["study_identity"], summary["index_sha256"])); self.assertEqual(payload["index_sha256"], hashlib.sha256(encoded_index(inspect_study(study))).hexdigest())
        self.assertEqual((baseline["candidate_id"], candidate["candidate_id"], baseline["scenario_id"], candidate["scenario_id"], baseline["row_index"]),
                         ("baseline", "lighter", "s10-10", "s10-10", 0))
        self.assertEqual(baseline["speed"], {"value": 10.0, "unit": "m/s"}); self.assertEqual((baseline["rolling_x_N"], baseline["aero_x_N"], baseline["power_W"], candidate["power_W"]), (-20.0, -20.0, 400.0, 380.0))
        self.assertEqual((payload["delta"]["saving_W"], payload["delta"]["definition"], payload["explanation"]["varied_parameter"]),
                         (20.0, "baseline_power_W_minus_candidate_power_W", "mass-kg"))
        self.assertIn("oppose", payload["explanation"]["sign"]); self.assertIn("flat-road", payload["explanation"]["domain"])
        self.assertEqual((baseline["csv_relative_id"], baseline["manifest_relative_id"]),
                         (f"cases/{baseline['case_id']}/result.csv", f"cases/{baseline['case_id']}/result.csv.manifest.json"))
        self.assertEqual(baseline["csv_sha256"], hashlib.sha256(before[Path(baseline["csv_relative_id"])]).hexdigest()); self.assertNotIn(str(study.resolve()), raw); self.assertNotIn("/tmp", raw); self.assertEqual({path.relative_to(study): path.read_bytes() for path in study.rglob("*") if path.is_file()}, before); json.dumps(payload, allow_nan=False)

    def test_reorder_preserves_verified_pair(self):
        original = trace_pair(create_study(self.workspace()), "s20-10", "lower_drag"); definition = fixture_definition(); definition["candidates"].reverse(); definition["scenarios"].reverse(); definition["comparison_groups"][0]["candidate_ids"].reverse(); definition["comparison_groups"][0]["scenario_ids"].reverse(); reordered = trace_pair(create_study(self.workspace(), definition), "s20-10", "lower_drag")
        self.assertEqual((original["data_status"], original["delta"]["saving_W"], original["explanation"]["varied_parameter"]),
                         (reordered["data_status"], reordered["delta"]["saving_W"], reordered["explanation"]["varied_parameter"]))
        self.assertEqual((original["baseline"]["case_id"], original["candidate"]["case_id"], original["baseline"]["power_W"], original["candidate"]["power_W"]),
                         (reordered["baseline"]["case_id"], reordered["candidate"]["case_id"], reordered["baseline"]["power_W"], reordered["candidate"]["power_W"]))

    def test_bad_force_sign_is_unavailable_not_available(self):
        study = create_study(self.workspace()); _force_row0(study, self._record(study, "lighter").case_id, rolling="20"); payload = trace_pair(study, "s10-10", "lighter"); self.assertEqual((payload["command_status"], payload["data_status"], payload["delta"]["saving_W"]), ("ok", "unavailable", None)); self.assertIn("oppose forward motion", payload["candidate"]["reason"])

    def test_true_zero_saving_remains_available(self):
        study = create_study(self.workspace()); _force_row0(study, self._record(study, "lighter").case_id, rolling="-20", aero="-20"); payload = trace_pair(study, "s10-10", "lighter"); self.assertEqual((payload["data_status"], payload["delta"]["saving_W"]), ("available", 0.0)); self.assertEqual(payload["baseline"]["power_W"], payload["candidate"]["power_W"])

    def test_tie_scenario_pair_is_traceable(self):
        study = create_study(self.workspace()); summary = road_load_summary(study); self.assertEqual(next(row["preferred"] for row in summary["comparisons"] if row["scenario_id"] == "s10-12"), "tie"); payload = trace_pair(study, "s10-12", "lighter"); peer = next(row for row in summary["savings"] if row["scenario_id"] == "s10-12" and row["candidate_id"] == "lower_drag"); self.assertEqual((payload["data_status"], payload["delta"]["saving_W"], peer["saving_W"]), ("available", 10.0, 10.0))

    def test_unknown_ids_undeclared_missing_grade_tamper_incomplete(self):
        study = create_study(self.workspace()); unknown = trace_pair(study, "missing-scenario", "lighter"); self.assertEqual((unknown["data_status"], unknown["command_status"]), ("unknown_id", "ok")); self.assertIn("missing-scenario", unknown["reason"]); self.assertIn("baseline", trace_pair(study, "s10-10", "baseline")["reason"]); definition = fixture_definition(); definition["comparison_groups"][0]["scenario_ids"].remove("s10-10"); undeclared = trace_pair(create_study(self.workspace(), definition), "s10-10", "lighter"); self.assertEqual((undeclared["data_status"], undeclared["delta"]["saving_W"]), ("undeclared_comparison", None)); missing_root = create_study(self.workspace()); (missing_root / self._record(missing_root, "baseline").csv.path).unlink(); self.assertEqual(trace_pair(missing_root, "s10-10", "lighter")["data_status"], "missing_record"); graded = trace_pair(self._with(**{"road-grade": 0.05}), "s10-10", "lighter"); self.assertEqual((graded["data_status"], graded["delta"]["saving_W"], graded["delta"]["status"]), ("non_zero_grade", None, "inapplicable"))

    def test_zero_grade_wind_throttle_brake_are_not_non_zero_grade(self):
        for field, value in (("wind", 1.0), ("throttle", 0.25), ("brake", 0.1)):
            with self.subTest(field=field):
                payload = trace_pair(self._with(**{"road-grade": 0, field: value}), "s10-10", "lighter"); self.assertEqual((payload["command_status"], payload["data_status"]), ("ok", "inapplicable")); self.assertIn(f"{field} is non-zero", payload["reason"]); self.assertNotIn("condition_unbound", payload["reason"]); self.assertIsNone(payload["delta"]["saving_W"] if payload["delta"] else None)
        zero_speed = fixture_definition()
        for scenario in zero_speed["scenarios"]:
            if scenario["id"] == "s10-10":
                scenario["overrides"]["initial-speed"]["value"] = 0
        payload = trace_pair(create_study(self.workspace(), zero_speed), "s10-10", "lighter"); self.assertEqual(payload["data_status"], "inapplicable"); self.assertIn("initial-speed is not positive", payload["reason"]); tampered = create_study(self.workspace()); csv = tampered / self._record(tampered, "lighter").csv.path; csv.write_bytes(csv.read_bytes() + b"\n"); self.assertEqual(trace_pair(tampered, "s10-10", "lighter")["data_status"], "tampered"); partial = create_study(self.workspace()); failed = self._record(partial, "baseline"); execution = json.loads((partial / "execution.json").read_bytes()); execution["status"] = "failed"
        target = next(row for row in execution["cases"] if row["case_id"] == failed.case_id)
        target["status"], target["reason"] = "failed", "synthetic partial execution"
        write_json(partial / "execution.json", execution)
        self.assertEqual(trace_pair(partial, "s10-10", "lighter")["data_status"], "incomplete_evidence")

    def test_cli_separates_command_exit_from_data_status_and_rejects_bad_study(self):
        study = create_study(self.workspace())
        status, raw, stderr = self.invoke("--study", str(study), "--scenario-id", "nope", "--candidate-id", "lighter")
        self.assertEqual((status, stderr, json.loads(raw)["data_status"]), (0, "", "unknown_id"))
        self.assertIn("nope", raw)
        root = self.workspace()
        status, raw, stderr = self.invoke("--study", str(root / "absent"), "--scenario-id", str(root.resolve()), "--candidate-id", "lighter")
        self.assertEqual((status, stderr, json.loads(raw)["command_status"]), (2, "", "failed"))
        self.assertNotIn(str(root.resolve()), raw)

    def test_summary_study_error_is_command_failure_without_absolute_leak(self):
        study = create_study(self.workspace())
        with patch("tools.qa.road_load_trace.road_load_summary",
                   side_effect=StudyError("invalid_input", str(study.resolve()), "record identity changed")):
            status, raw, stderr = self.invoke("--study", str(study), "--scenario-id", "s10-10", "--candidate-id", "lighter")
        payload = json.loads(raw)
        self.assertEqual((status, stderr, payload["command_status"], payload["data_status"]), (2, "", "failed", "tampered"))
        self.assertNotIn(str(study.resolve()), json.dumps(payload))

    def _frozen(self, summary, root):
        with patch("tools.qa.road_load_trace.road_load_summary", return_value=summary):
            return trace_pair(root, "s10-10", "lighter")

    def test_controlled_switch_binds_summary_and_rejects_bad_ids(self):
        flat, graded = self._with(), self._with(**{"road-grade": 0.05})
        wind, throttle = self._with(wind=1.0), self._with(throttle=0.25)
        flat_summary, grade_summary = road_load_summary(flat), road_load_summary(graded)
        wind_summary, throttle_summary = road_load_summary(wind), road_load_summary(throttle)
        saving = next(row["saving_W"] for row in flat_summary["savings"]
                      if row["scenario_id"] == "s10-10" and row["candidate_id"] == "lighter")
        available = self._frozen(flat_summary, graded)
        self.assertEqual((available["command_status"], available["data_status"], available["study_identity"]),
                         ("ok", "available", flat_summary["study_identity"]))
        self.assertEqual((available["delta"]["saving_W"], available["delta"]["status"]), (saving, "available"))
        self.assertNotIn("non_zero_grade", json.dumps({k: available[k] for k in ("data_status", "reason")}))
        for summary in (wind_summary, throttle_summary):
            payload = self._frozen(summary, graded)
            self.assertEqual((payload["data_status"], payload["study_identity"], payload["delta"]["saving_W"]),
                             ("inapplicable", summary["study_identity"], None))
            self.assertNotIn("checked road-grade is non-zero", payload["reason"])
            self.assertIn("condition_unbound", payload["reason"])
            self.assertNotEqual(payload["delta"]["status"], "available")
        self.assertEqual(trace_pair(graded, "s10-10", "lighter")["data_status"], "non_zero_grade")
        back = self._frozen(grade_summary, flat)
        self.assertEqual(back["study_identity"], grade_summary["study_identity"])
        self.assertNotEqual(back["data_status"], "available")
        self.assertIsNone(back["delta"]["saving_W"])
        self.assertNotEqual(back["delta"]["saving_W"], saving)
        def hook_index(root):
            summary = road_load_summary(root)
            summary["index_sha256"] = "0" * 64
            return summary
        with patch("tools.qa.road_load_trace.road_load_summary", side_effect=hook_index):
            unbound = trace_pair(graded, "s10-10", "lighter")
        self.assertNotEqual(unbound["data_status"], "non_zero_grade")
        self.assertIn("condition_unbound", unbound["reason"])
        self.assertIsNone(unbound["delta"]["saving_W"])
        def hook_case(root):
            summary = road_load_summary(root)
            for case in summary["cases"]:
                if case["candidate_id"] == "baseline" and case["scenario_id"] == "s10-10":
                    case["case_id"] = "0" * 64
            return summary
        with patch("tools.qa.road_load_trace.road_load_summary", side_effect=hook_case):
            moved = trace_pair(graded, "s10-10", "lighter")
        self.assertNotEqual(moved["data_status"], "non_zero_grade")
        self.assertIn("condition_unbound", moved["reason"])
        (flat / self._record(flat, "baseline").csv.path).unlink()
        self.assertEqual(self._frozen(road_load_summary(flat), graded)["data_status"], "missing_record")
        csv = wind / self._record(wind, "lighter").csv.path
        csv.write_bytes(csv.read_bytes() + b"\n")
        self.assertEqual(self._frozen(road_load_summary(wind), graded)["data_status"], "tampered")
        with (patch("tools.qa.road_load_trace.road_load_summary", return_value=wind_summary),
              patch("tools.qa.road_load_trace_conditions.load_definition",
                    side_effect=StudyError("invalid_input", "definition.json", "road-grade is non-zero on flat road"))):
            noisy = trace_pair(wind, "s10-10", "lighter")
        self.assertNotEqual(noisy["data_status"], "non_zero_grade")
        self.assertNotIn("road-grade is non-zero", json.dumps(noisy))
        self.assertIn("condition_unbound", noisy["reason"])
        with patch("tools.qa.road_load_trace_conditions.load_definition", side_effect=AssertionError("reread")):
            self.assertEqual(self._frozen(flat_summary, graded)["data_status"], "available")
        samples = (
            (str(graded.resolve()), "path_like"), ("C:\\Users\\Public\\study", "path_like"),
            ("../secret", "path_like"), ("z" * 65, "overlong"), ("bad id", "illegal"), ("s10.10", "illegal"),
        )
        for value, kind in samples:
            payload = trace_pair(graded, value, "lighter")
            self.assertNotIn(value, json.dumps(payload))
            self.assertEqual((payload["command_status"], payload["data_status"], payload["error"]["id_class"]["scenario_id"]),
                             ("failed", "unknown_id", kind))
        echoed = trace_pair(graded, "s10-10", str(graded.resolve()))
        self.assertNotIn(str(graded.resolve()), json.dumps(echoed))
        self.assertEqual(echoed["error"]["id_class"]["candidate_id"], "path_like")
        self.assertIn("missing-scenario", trace_pair(graded, "missing-scenario", "lighter")["reason"])


if __name__ == "__main__":
    unittest.main()
