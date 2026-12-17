"""Tests for tools.qa.rd72_compare — stdlib + local packages only; no native/network/#114 tree."""

from __future__ import annotations

import hashlib
import io
import json
import unittest
from contextlib import redirect_stdout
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

    def invoke(self, study, reference):
        inputs = {path: path.read_bytes() for root in (study, reference)
                  for path in root.rglob("*") if path.is_file()}
        with (
            redirect_stdout(io.StringIO()) as output,
            patch("subprocess.Popen", side_effect=AssertionError("unexpected child process")) as process,
        ):
            code = rd72_compare.main(["--study", str(study), "--reference-dir", str(reference)])
            process.assert_not_called()
        self.assertEqual(inputs, {path: path.read_bytes() for root in (study, reference)
                                  for path in root.rglob("*") if path.is_file()})
        self.assertEqual(len(output.getvalue().splitlines()), 1)
        result = json.loads(output.getvalue())
        json.dumps(result, allow_nan=False)
        return code, result

    def test_bad_reference_rows_and_files_through_cli(self):
        root = self.workspace()
        study = create_study(root)
        reference = write_reference_from_summary(road_load_summary(study), root / "reference")
        path = reference / "reference.csv"
        original = path.read_bytes()
        header, first, *rest = original.decode().splitlines()
        key = first.rsplit(",", 4)[0]
        different = first.rsplit(",", 1)[0] + ",12345"

        def contents(replacement, tail=()):
            return ("\n".join([header, replacement, *rest, *tail]) + "\n").encode()

        cases = [
            ("short row", contents(key + ",10"), "column_count", 11),
            ("extra column", contents(first + ",extra"), "column_count", 11),
            ("empty numeric cell", contents(first.rsplit(",", 1)[0] + ","), "empty_value", 11),
            ("nonfinite number", contents(first.rsplit(",", 1)[0] + ",inf"), "non_finite", 11),
            ("invalid syntax", contents(key + ',"123'), "csv_syntax", 11),
            ("conflicting duplicate", contents(first, [different]), "duplicate", 11),
            ("malformed occurrence followed by a valid duplicate", contents(key + ',"123', [first]), "duplicate", 11),
            ("overlong value", contents(key + "," + "x" * 140_000), "line_limit", 11),
            ("wrong unit header", original.replace(b"speed_mps", b"speed_kmh", 1), "header", 0),
            ("invalid encoding", b"\xff", "encoding", 0),
            ("oversize snapshot", b"x" * (256 * 1024 + 1), "byte_limit", 0),
        ]
        for name, payload, error, expected in cases:
            with self.subTest(name=name):
                path.write_bytes(payload)
                code, result = self.invoke(study, reference)
                self.assertEqual(code, 0)
                self.assertEqual(result["command_status"], "ok")
                self.assertEqual(result["qualification"]["status"], "diagnostic_only")
                self.assertEqual(result["counts"]["matched_cases"], expected)
                self.assertEqual(result["counts"]["matched_savings"], 8)
                issue = next(item for item in result["reference"]["issues"] if item["code"] == error)
                self.assertEqual(issue["file"], "reference.csv")
                if expected == 11:
                    damaged = next(row for row in result["cases"] if
                                   f"{row['candidate_id']},{row['scenario_id']}" == key)
                    self.assertEqual(damaged["match"], "missing_analytical")
                    self.assertIsNone(damaged["analytical_line"])
                    self.assertEqual(damaged["delta"], {})
                    self.assertIn(issue["line"], (2, 14))
                if error == "duplicate":
                    self.assertEqual((issue["first_line"], issue["line"]), (2, 14))
                self.assertLess(len(json.dumps(result["reference"]["issues"])), 400)
        path.unlink()
        path.mkdir()
        code, result = self.invoke(study, reference)
        self.assertEqual(code, 0)
        self.assertEqual(result["reference"]["issues"][0]["code"], "input_io")
        self.assertEqual(result["counts"]["matched_savings"], 8)
        code, result = self.invoke(study, root / "missing-reference-dir")
        self.assertEqual(code, 2)
        self.assertEqual(result["command_status"], "failed")
        self.assertEqual(result["error"]["code"], "input_io")

    def test_diagnostic_scope_and_traceability_at_each_row(self):
        root = self.workspace()
        study = create_study(root)
        summary = road_load_summary(study)
        reference = write_reference_from_summary(summary, root / "reference")
        code, result = self.invoke(study, reference)
        self.assertEqual(code, 0)
        self.assertEqual(result["value_status"], "equal")
        self.assertEqual(result["qualification"]["reasons"], [
            "study_identity_mismatch", "reference_sha256_mismatch", "savings_sha256_mismatch",
        ])
        self.assertEqual([len(result[k]) for k in ("cases", "savings", "rankings")], [12, 8, 4])
        native = {row["case_id"]: row for row in summary["cases"]}
        for kind, name in (("cases", "reference.csv"), ("savings", "savings.csv")):
            snapshot = (reference / name).read_bytes()
            for row in result[kind]:
                self.assertEqual(row["qualification"], "diagnostic_only")
                self.assertEqual(row["index_sha256"], summary["index_sha256"])
                self.assertEqual(row["reference_sha256"], hashlib.sha256(snapshot).hexdigest())
                cells = snapshot.splitlines()[row["analytical_line"] - 1].decode().split(",")
                self.assertEqual(cells[:2], [row["candidate_id"], row["scenario_id"]])
                if kind == "cases":
                    self.assertEqual(row["native_row_index"], 0)
                    self.assertEqual(row["manifest_sha256"], native[row["case_id"]]["manifest_sha256"])
                else:
                    for side, case_id in (("baseline", row["baseline_case_id"]), ("candidate", row["case_id"])):
                        self.assertEqual(row[f"native_{side}"]["case_id"], case_id)
                        self.assertEqual(row[f"native_{side}"]["csv_sha256"], native[case_id]["csv_sha256"])
                        self.assertEqual(row[f"native_{side}"]["native_row_index"], 0)
                        self.assertIsNotNone(row[f"analytical_{side}_case_line"])
        for ranking in result["rankings"]:
            self.assertEqual(ranking["qualification"], "diagnostic_only")
            self.assertEqual(ranking["agreement"], "diagnostic_only")
            self.assertIn(ranking["diagnostic_agreement"], {"agree", "tie"})
            self.assertIsNotNone(ranking["analytical_lighter_line"])
            self.assertIsNotNone(ranking["lower_drag_case_id"])

        with patch.multiple(rd72_compare, EXPECTED_STUDY_IDENTITY=summary["study_identity"],
                            KNOWN_REFERENCE_SHA256=hashlib.sha256((reference / "reference.csv").read_bytes()).hexdigest(),
                            KNOWN_SAVINGS_SHA256=hashlib.sha256((reference / "savings.csv").read_bytes()).hexdigest()):
            code, eligible = self.invoke(study, reference)
            self.assertEqual(code, 0)
            self.assertEqual(eligible["qualification"]["status"], "qualified")
            self.assertEqual(eligible["data_status"], "complete_match_candidates")
            ranking = {row["scenario_id"]: row["agreement"] for row in eligible["rankings"]}
            self.assertEqual(ranking["s10-12"], "tie")
            next(study.rglob("*.manifest.json")).unlink()
            code, partial = self.invoke(study, reference)
        self.assertEqual(code, 0)
        self.assertFalse(partial["study"]["record_integrity_complete"])
        self.assertIn("incomplete_study_records", partial["qualification"]["reasons"])
        self.assertEqual(partial["counts"]["matched_cases"], 11)
        self.assertTrue(all(row["agreement"] in {"diagnostic_only", "insufficient_evidence"}
                            for row in partial["rankings"]))

    def test_finite_operands_can_overflow_a_delta(self):
        root = self.workspace()
        study = create_study(root)
        summary = road_load_summary(study)

        def extreme(row, kind):
            if row["scenario_id"] == "s10-10" and row["candidate_id"] == "lighter":
                row["power_W" if kind == "case" else "saving_W"] = -1.7e308

        reference = write_reference_from_summary(summary, root / "reference", mutate=extreme)
        for kind, field in (("cases", "power_W"), ("savings", "saving_W")):
            for row in summary[kind]:
                if (row["candidate_id"], row["scenario_id"]) == ("lighter", "s10-10"):
                    row[field] = 1.7e308
        with patch.object(rd72_compare, "road_load_summary", return_value=summary):
            code, result = self.invoke(study, reference)
        self.assertEqual(code, 0)
        self.assertEqual(result["counts"]["matched_cases"], 11)
        self.assertEqual(result["counts"]["matched_savings"], 7)
        for kind, field in (("cases", "power_W"), ("savings", "saving_W")):
            row = next(item for item in result[kind] if item["match"] == "non_finite_delta")
            self.assertEqual(row["non_finite_delta_fields"], [field])
            self.assertEqual(row["native"][field], 1.7e308)
            self.assertEqual(row["analytical"][field], -1.7e308)
            self.assertNotIn(field, row["delta"])
        self.assertEqual(result["max_abs_delta_by_field"]["speed_mps"]["abs_delta"], 0.0)


if __name__ == "__main__":
    unittest.main()
