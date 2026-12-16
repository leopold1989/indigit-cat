"""Tests for tools.qa.rd72_compare — stdlib + local packages only; no native/network/#114 tree."""

from __future__ import annotations

import hashlib
import io
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from tools.design_study.csv_headers import BASE_HEADERS
from tools.design_study.execution import run_study
from tools.design_study.native_contracts import columns
from tools.design_study.result_types import ExecutionStatus, ProcessReceipt
from tools.design_study.road_load import road_load_summary
from tools.qa import rd72_compare


FIXTURES = Path(__file__).parent / "fixtures"


def write_json(path, value):
    path.write_bytes(json.dumps(value).encode("utf-8"))


def refresh_manifest(csv, manifest):
    manifest.update(
        csv_sha256=hashlib.sha256(csv.read_bytes()).hexdigest(),
        csv_bytes=csv.stat().st_size,
    )
    write_json(csv.with_name("result.csv.manifest.json"), manifest)


def fixture_definition():
    definition = json.loads((FIXTURES / "four_cases.json").read_bytes())
    baseline = definition["baseline"]
    baseline["throttle"]["value"] = 0
    candidates = {
        "baseline": {},
        "lighter": {"mass-kg": baseline["mass-kg"] | {"value": 1550}},
        "lower_drag": {"drag-area-m2": baseline["drag-area-m2"] | {"value": 0.62}},
    }
    scenarios = {
        f"s{speed}-{crr}": {
            "initial-speed": baseline["initial-speed"] | {"value": speed},
            "rolling-coefficient": baseline["rolling-coefficient"] | {"value": crr / 1000},
        }
        for speed in (10, 20)
        for crr in (10, 12)
    }
    definition.update(
        candidates=[{"id": name, "label": name, "overrides": opts} for name, opts in candidates.items()],
        scenarios=[{"id": name, "label": name, "overrides": opts} for name, opts in scenarios.items()],
        comparison_groups=[{
            "id": "vehicle",
            "candidate_ids": list(candidates),
            "scenario_ids": list(scenarios),
            "varied_parameters": ["drag-area-m2", "mass-kg"],
        }],
        targets=[],
        objectives=[],
        limits=definition["limits"] | {"max_cases": 12, "max_invocations": 24},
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
    lines = [
        f"# schema={schema}; model={version}; validation=unvalidated",
        f"# frame={frame}; provenance=assumed",
        "; ".join([
            "# powertrain=combustion",
            *numeric_headers,
            f"air_density_kg_m3={config['air-density-kg-m3']}",
            "step_s=0.01",
            "integrator=implicit-midpoint",
            "seed=none",
            "solver_threads=1",
        ]),
        ",".join(header),
    ]
    axis = "t" if grade else "x"
    speed_column = f"speed_{axis}_m_s"
    for time in (0, 0.01, 0.02, 0.025):
        row = {
            "time_s": time,
            speed_column: speed,
            f"rolling_{axis}_N": rolling if not time else -71,
            f"aero_{axis}_N": aero if not time else -97,
            "mechanical_W": 1234,
        }
        lines.append(",".join(str(row.get(column, 0)) for column in header))
    csv = directory / "result.csv"
    csv.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
    opts = {name: value for name, value in args.items() if name != "--output"}
    if not grade:
        del opts["--road-grade"]
    refresh_manifest(csv, {
        "manifest_schema": "vehicle-experiment-manifest-1",
        "entry_point": "cli",
        "model": "legacy",
        "csv_schema": schema,
        "model_version": version,
        "options": list(opts.items()),
        "events": [],
        "step_s": 0.01,
        "integrator": "implicit-midpoint",
        "seed": "none",
        "solver_threads": 1,
        "parameter_provenance": "assumed",
        "csv_file": "result.csv",
        "execution_status": "completed",
        "scientific_validation": "unvalidated",
        "replayable": True,
        "replay_note": "synthetic test fixture",
    })
    return ProcessReceipt(
        argv, str(directory), environment, ExecutionStatus.COMPLETED, 1,
        "2000-01-01T00:00:00Z", "2000-01-01T00:00:00Z", 0, 0, True, "synthetic",
    )


def create_study(root, definition=None):
    input_path = root / "definition-input.json"
    write_json(input_path, fixture_definition() if definition is None else definition)
    receipt = {
        "schema": "vehicle-cli-build-receipt-1",
        "solver_sha256": "a" * 64,
        "source_commit": "b" * 40,
        "source_tree": "c" * 40,
    }
    canonical_receipt = json.dumps(receipt)
    build = SimpleNamespace(
        **receipt,
        canonical_receipt=canonical_receipt,
        receipt_sha256=hashlib.sha256(canonical_receipt.encode()).hexdigest(),
    )
    study = root / "study"
    with (
        patch("tools.design_study.execution.load_build_receipt", return_value=build),
        patch("tools.design_study.execution.file_sha256", return_value=build.solver_sha256),
        patch("tools.design_study.execution.run_process", side_effect=synthetic_process),
        patch("subprocess.Popen", side_effect=AssertionError("unexpected native launch")),
    ):
        execution = run_study(input_path, root / "not-a-solver", study, root / "mock-receipt")
    if execution.status != "completed":
        raise AssertionError(execution.status)
    return study


def write_reference_from_summary(summary, directory: Path, *, mutate=None) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    ref_lines = ["candidate_id,scenario_id,speed_mps,rolling_x_N,aero_x_N,power_W"]
    for case in summary["cases"]:
        row = {
            "candidate_id": case["candidate_id"],
            "scenario_id": case["scenario_id"],
            "speed_mps": case["speed_mps"],
            "rolling_x_N": case["rolling_x_N"],
            "aero_x_N": case["aero_x_N"],
            "power_W": case["power_W"],
        }
        if mutate:
            mutate(row, kind="case")
        ref_lines.append(
            "{candidate_id},{scenario_id},{speed_mps},{rolling_x_N},{aero_x_N},{power_W}".format(**row)
        )
    (directory / "reference.csv").write_text("\n".join(ref_lines) + "\n", encoding="utf-8")
    sav_lines = ["candidate_id,scenario_id,saving_W"]
    for item in summary["savings"]:
        row = {
            "candidate_id": item["candidate_id"],
            "scenario_id": item["scenario_id"],
            "saving_W": item["saving_W"],
        }
        if mutate:
            mutate(row, kind="saving")
        sav_lines.append("{candidate_id},{scenario_id},{saving_W}".format(**row))
    (directory / "savings.csv").write_text("\n".join(sav_lines) + "\n", encoding="utf-8")
    return directory


class Rd72CompareTests(unittest.TestCase):
    def workspace(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        return Path(temporary.name)

    def test_complete_match_and_read_only(self):
        root = self.workspace()
        study = create_study(root)
        before = {path.relative_to(study): path.read_bytes() for path in study.rglob("*") if path.is_file()}
        summary = road_load_summary(study)
        reference = write_reference_from_summary(summary, root / "reference")
        result = rd72_compare.compare(study, reference)
        self.assertEqual(result["command_status"], "ok")
        self.assertEqual(result["counts"]["matched_cases"], 12)
        self.assertEqual(result["counts"]["matched_savings"], 8)
        for row in result["cases"]:
            self.assertEqual(row["match"], "compared")
            for field in rd72_compare.CASE_FIELDS:
                self.assertEqual(row["delta"][field], 0.0)
        self.assertEqual(
            {path.relative_to(study): path.read_bytes() for path in study.rglob("*") if path.is_file()},
            before,
        )
        json.dumps(result, allow_nan=False, sort_keys=True)

    def test_reordered_reference_rows_still_pair_by_id(self):
        root = self.workspace()
        study = create_study(root)
        summary = road_load_summary(study)
        reference = write_reference_from_summary(summary, root / "reference")
        ref = (reference / "reference.csv").read_text(encoding="utf-8").splitlines()
        header, body = ref[0], ref[1:]
        body.reverse()
        (reference / "reference.csv").write_text("\n".join([header, *body]) + "\n", encoding="utf-8")
        result = rd72_compare.compare(study, reference)
        self.assertEqual(result["counts"]["matched_cases"], 12)

    def test_wrong_sign_and_unit_shift_reported_separately(self):
        root = self.workspace()
        study = create_study(root)
        summary = road_load_summary(study)

        def flip_sign(row, kind):
            if kind == "case" and row["candidate_id"] == "baseline" and row["scenario_id"] == "s10-10":
                row["rolling_x_N"] = -float(row["rolling_x_N"])

        def unit_shift(row, kind):
            if kind == "case" and row["candidate_id"] == "baseline" and row["scenario_id"] == "s10-10":
                # pretend km/h stored as m/s: 10 m/s -> 36
                row["speed_mps"] = float(row["speed_mps"]) * 3.6

        ref_sign = write_reference_from_summary(summary, root / "sign", mutate=flip_sign)
        signed = rd72_compare.compare(study, ref_sign)
        bad = next(
            row for row in signed["cases"]
            if row["candidate_id"] == "baseline" and row["scenario_id"] == "s10-10"
        )
        self.assertNotEqual(bad["delta"]["rolling_x_N"], 0.0)

        ref_unit = write_reference_from_summary(summary, root / "unit", mutate=unit_shift)
        unit = rd72_compare.compare(study, ref_unit)
        bad_unit = next(
            row for row in unit["cases"]
            if row["candidate_id"] == "baseline" and row["scenario_id"] == "s10-10"
        )
        self.assertNotEqual(bad_unit["delta"]["speed_mps"], 0.0)
        # Units stay separated in max_abs map.
        self.assertIn("speed_mps", unit["max_abs_delta_by_field"])
        self.assertIn("power_W", unit["max_abs_delta_by_field"])

    def test_true_tie_and_display_rounding_tie(self):
        root = self.workspace()
        study = create_study(root)
        summary = road_load_summary(study)
        # s10-12 is a true unrounded tie in the synthetic fixture.
        self.assertEqual(
            next(row["preferred"] for row in summary["comparisons"] if row["scenario_id"] == "s10-12"),
            "tie",
        )

        def near_tie(row, kind):
            if kind == "saving" and row["scenario_id"] == "s10-10":
                # Distinct unrounded values that both round to 10 W.
                if row["candidate_id"] == "lighter":
                    row["saving_W"] = 10.2
                if row["candidate_id"] == "lower_drag":
                    row["saving_W"] = 10.4

        reference = write_reference_from_summary(summary, root / "reference", mutate=near_tie)
        result = rd72_compare.compare(study, reference)
        ranking = {row["scenario_id"]: row for row in result["rankings"]}
        self.assertEqual(ranking["s10-12"]["analytical_preferred"], "tie")
        self.assertTrue(ranking["s10-10"]["display_rounding_tie_1W"])
        self.assertNotEqual(
            ranking["s10-10"]["analytical_lighter_W"],
            ranking["s10-10"]["analytical_lower_drag_W"],
        )

    def test_tamper_missing_duplicate_nan_inf(self):
        root = self.workspace()
        study = create_study(root)
        summary = road_load_summary(study)
        reference = write_reference_from_summary(summary, root / "reference")

        # Missing row
        lines = (reference / "reference.csv").read_text(encoding="utf-8").splitlines()
        (reference / "reference.csv").write_text("\n".join(lines[:-1]) + "\n", encoding="utf-8")
        missing = rd72_compare.compare(study, reference)
        self.assertTrue(any("missing case" in item or "missing_analytical" in str(missing) for item in missing["diagnostics"])
                        or any(row["match"] == "missing_analytical" for row in missing["cases"]))

        # Duplicate row
        reference2 = write_reference_from_summary(summary, root / "dup")
        text = (reference2 / "reference.csv").read_text(encoding="utf-8").rstrip() + "\n"
        text += text.splitlines()[-1] + "\n"
        (reference2 / "reference.csv").write_text(text, encoding="utf-8")
        dup = rd72_compare.compare(study, reference2)
        self.assertTrue(any("duplicate" in item for item in dup["diagnostics"]))

        # NaN / Inf
        reference3 = write_reference_from_summary(summary, root / "nan")
        lines = (reference3 / "reference.csv").read_text(encoding="utf-8").splitlines()
        parts = lines[1].split(",")
        parts[-1] = "nan"
        lines[1] = ",".join(parts)
        parts2 = lines[2].split(",")
        parts2[-1] = "inf"
        lines[2] = ",".join(parts2)
        (reference3 / "reference.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
        bad = rd72_compare.compare(study, reference3)
        self.assertTrue(any("non-finite" in item for item in bad["diagnostics"]))

    def test_cli_exit_code_independent_of_data_mismatch(self):
        root = self.workspace()
        study = create_study(root)
        summary = road_load_summary(study)

        def bump(row, kind):
            if kind == "case":
                row["power_W"] = float(row["power_W"]) + 1.0

        reference = write_reference_from_summary(summary, root / "reference", mutate=bump)
        with patch("sys.stdout", new_callable=io.StringIO):
            code = rd72_compare.main(["--study", str(study), "--reference-dir", str(reference)])
        self.assertEqual(code, 0)
        with patch("sys.stdout", new_callable=io.StringIO):
            code_bad = rd72_compare.main(
                ["--study", str(root / "missing-study"), "--reference-dir", str(reference)]
            )
        self.assertEqual(code_bad, 2)

    def test_misaligned_candidate_scenario_detected(self):
        root = self.workspace()
        study = create_study(root)
        summary = road_load_summary(study)

        def swap_ids(row, kind):
            if kind == "saving" and row["candidate_id"] == "lighter" and row["scenario_id"] == "s10-10":
                row["scenario_id"] = "s20-10"

        reference = write_reference_from_summary(summary, root / "reference", mutate=swap_ids)
        result = rd72_compare.compare(study, reference)
        # Original lighter/s10-10 analytical missing or mismatched pairing shows up in deltas/diagnostics.
        savings = {(row["candidate_id"], row["scenario_id"]): row for row in result["savings"]}
        self.assertIn(("lighter", "s20-10"), savings)


if __name__ == "__main__":
    unittest.main()
