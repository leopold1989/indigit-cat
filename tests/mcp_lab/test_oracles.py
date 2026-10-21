import csv
import io
import json
import hashlib
import unittest
import copy

from test_runner import runtime
from support import workspace
from tools.mcp_lab.convergence import smooth_bundle
from tools.mcp_lab.contracts import canonical, parse
from tools.mcp_lab.errors import LabError
from tools.mcp_lab.files import seal, sha256
from tools.mcp_lab.fixtures import frozen_fixtures
from tools.mcp_lab.native_process import run_managed
from tools.mcp_lab.oracles import numeric_checks
from tools.mcp_lab.recording import read_recording
from tools.mcp_lab.runtime_store import job, release
from tools.mcp_lab.store_types import uid
from tools.mcp_lab.oracle_methods import method_hash, method_sources


def clone(record, directory):
    directory.mkdir()
    csv_path = directory / "trajectory.csv"
    seal(csv_path, record.path.read_bytes())
    manifest = json.loads(json.dumps(record.manifest))
    if record.dynamic_config is not None:
        seal(directory / "input.json", (record.path.parent / "input.json").read_bytes())
        manifest["dynamic_config_path"] = str((directory / "input.json").resolve())
        manifest["options"] = [["--model", "dynamic"], ["--dynamic-config", manifest["dynamic_config_path"]]]
    seal(directory / "trajectory.csv.manifest.json", canonical(manifest))
    return csv_path


def mutate_csv(path, field, transform, *, rehash=True):
    text = path.read_text(encoding="utf-8")
    comments = "".join(line + "\n" for line in text.splitlines() if line.startswith("#"))
    reader = csv.DictReader(line for line in text.splitlines() if not line.startswith("#"))
    rows = list(reader)
    previous = rows[0][field]
    rows[0][field] = transform(previous)
    if rows[0][field] == previous:
        raise AssertionError("mutation must change actual original value")
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, reader.fieldnames, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    path.write_text(comments + buffer.getvalue(), encoding="utf-8", newline="")
    if rehash:
        manifest_path = path.with_name(path.name + ".manifest.json")
        manifest = json.loads(manifest_path.read_bytes())
        manifest.update(csv_bytes=path.stat().st_size, csv_sha256=sha256(path))
        manifest_path.write_bytes(canonical(manifest))


class OracleTests(unittest.TestCase):
    def test_method_hash_binds_actual_convergence_implementation_and_references(self):
        sources = method_sources("convergence.smooth")
        self.assertIn("tools/mcp_lab/convergence.py", sources)
        from tools.mcp_lab.candidate import ROOT
        self.assertEqual(sources["tools/mcp_lab/convergence.py"], sha256(ROOT / "tools/mcp_lab/convergence.py"))
        self.assertIn("docs/ACCEPTANCE_CONDITIONS.md", sources)
        altered = dict(sources)
        altered["tools/mcp_lab/convergence.py"] = "0" * 64
        original = method_hash("convergence.smooth")
        changed = hashlib.sha256(canonical({"checkId": "convergence.smooth", "version": 1, "sources": altered})).hexdigest()
        self.assertNotEqual(original, changed)
        (workspace(self) / "method-hash.json").write_bytes(canonical({
            "checkId": "convergence.smooth", "version": 1, "methodHash": original, "sources": sources,
            "changedImplementationHash": changed, "implementationChangeDetected": original != changed}))

    def test_actual_frozen_fixtures_mutations_and_convergence(self):
        root, store, campaign_id, runner = runtime(self)
        fixtures = frozen_fixtures()
        recordings = {}
        for name, data in fixtures.items():
            with self.subTest(fixture=name):
                data.update(caseId=uid(), campaignId=campaign_id)
                submitted = store.submit(campaign_id, name, parse(canonical(data), "scenario-1"))
                self.assertEqual(runner.run_next(), "succeeded", name)
                current = job(store, submitted.job_id)
                path = root / "cases" / data["caseId"] / current["activeAttemptId"] / "trajectory.csv"
                record = read_recording(path, data)
                recordings[name] = record
                checks = numeric_checks(record, data)
                self.assertEqual([r for r in checks.values() if r["status"] == "failed"], [], name)
        self.assertEqual(recordings["D1"].rows[0]["shaft_W"], 11484)
        self.assertEqual(recordings["D2"].rows[0]["rear_port_W"], -9744)
        self.assertLessEqual(abs(recordings["W0-electric"].rows[0]["aero_x_N"] - 89.578125), 1e-10)
        self.assertGreater(recordings["W0-electric"].rows[-1]["work_J"], 0)
        self.assertLess(recordings["G0"].rows[-1]["potential_J"], 0)
        bundle = smooth_bundle([recordings["C0-" + name] for name in ("h", "h2", "h4")],
                               [fixtures["C0-" + name] for name in ("h", "h2", "h4")])
        (root / "convergence.json").write_bytes(canonical(bundle))
        self.assertEqual(bundle["check"]["status"], "pass", bundle)
        self.assertTrue(all(item["p"] is not None for item in bundle["quantities"].values()))
        with self.assertRaises(LabError) as grid_mismatch:
            smooth_bundle([recordings["L0-electric"]] * 3, [fixtures["C0-" + name] for name in ("h", "h2", "h4")])
        self.assertEqual(grid_mismatch.exception.code, "recording_failed")
        mismatched_inputs = [copy.deepcopy(fixtures["C0-" + name]) for name in ("h", "h2", "h4")]
        parameter = mismatched_inputs[0]["parameters"]["massKg"]
        parameter.update(value=1601, range=[1601, 1601])
        parameter["sensitivity"]["levels"] = [1601]
        with self.assertRaisesRegex(ValueError, "record input is not the corresponding frozen scenario") as input_mismatch:
            smooth_bundle([recordings["C0-" + name] for name in ("h", "h2", "h4")], mismatched_inputs)
        (root / "bundle-rejections.json").write_bytes(canonical([
            {"scenario": "L0 records supplied for C0 grids", "exception": "LabError",
             "code": grid_mismatch.exception.code, "message": grid_mismatch.exception.message, "rejected": True},
            {"scenario": "C0 actual grids but mass differs from sealed input", "exception": "ValueError",
             "message": str(input_mismatch.exception), "rejected": True}]))
        platform_records, platform_inputs = [], []
        for step in (.004, .002, .001):
            data = copy.deepcopy(fixtures["L0-electric"])
            data["caseId"] = uid()
            data["purpose"] = "Stationary closed synthetic fixture; true roundoff platform, never an order/pass claim"
            data["parameters"]["initialSpeedMps"].update(value=0, range=[0, 0])
            data["parameters"]["initialSpeedMps"]["sensitivity"]["levels"] = [0]
            data["parameters"]["stepS"].update(value=step, range=[step, step])
            data["parameters"]["stepS"]["sensitivity"]["levels"] = [step]
            submitted = store.submit(campaign_id, uid(), parse(canonical(data), "scenario-1"))
            self.assertEqual(runner.run_next(), "succeeded")
            current = job(store, submitted.job_id)
            path = root / "cases" / data["caseId"] / current["activeAttemptId"] / "trajectory.csv"
            platform_records.append(read_recording(path, data))
            platform_inputs.append(data)
        platform = smooth_bundle(platform_records, platform_inputs)
        self.assertEqual(platform["check"]["status"], "unvalidated")
        self.assertTrue(all(q["platform"] and q["p"] is None and q["richardson"] is None and q["gci"] is None
                            for q in platform["quantities"].values()))
        (root / "platform.json").write_bytes(canonical(platform))
        bindings = {}
        for name, records, inputs in (
            ("pass", [recordings["C0-" + key] for key in ("h", "h2", "h4")],
             [fixtures["C0-" + key] for key in ("h", "h2", "h4")]),
            ("platform", platform_records, platform_inputs)):
            bindings[name] = []
            for record, data in zip(records, inputs, strict=True):
                sealed = json.loads((record.path.parent / "record.json").read_bytes())
                bindings[name].append({"caseId": data["caseId"], "inputHash": sealed["inputHash"],
                    "actualScenarioHash": hashlib.sha256(canonical(data)).hexdigest(),
                    "binaryHash": sealed["binaryHash"], "candidateId": sealed["candidateId"],
                    "manifestStepS": record.manifest["step_s"], "scenarioStepS": data["parameters"]["stepS"]["value"],
                    "csvPath": str(record.path), "csvSha256": sha256(record.path),
                    "manifestSha256": sha256(record.path.with_name(record.path.name + ".manifest.json"))})
        (root / "bundle-bindings.json").write_bytes(canonical(bindings))
        self.assertEqual(numeric_checks(recordings["D1"], fixtures["D1"])["convergence.smooth"]["status"], "not_applicable")
        mutations = [("W0-electric", "aero_x_N", lambda v: str(-float(v)), "aero.direction"),
                     ("E0", "rear_drive_Nm", lambda v: str(float(v) + 1), "axle.identity"),
                     ("D1", "remaining_fuel_kg", lambda v: str(float(v) - .0001), "dynamic.inventory"),
                     ("D2", "rear_port_W", lambda _: "0", "dynamic.ports")]
        evidence = []
        for index, (name, field, transform, check_id) in enumerate(mutations):
            path = clone(recordings[name], root / ("mutation" + str(index)))
            mutate_csv(path, field, transform)
            mutated = read_recording(path, fixtures[name])
            failure = numeric_checks(mutated, fixtures[name])[check_id]
            self.assertEqual(failure["status"], "failed", failure)
            native = run_managed([str(runner.candidate.cli), "--replay", str(path) + ".manifest.json"], path.parent,
                                 "native-replay", lambda _: None, lambda: None)
            self.assertNotEqual(native["nativeExitCode"], 0)
            evidence.append({"fixture": name, "field": field, "oracle": failure, "nativeReplayExit": native["nativeExitCode"]})
        for index, (name, field) in enumerate((("D1", "front_transmission_Nm"), ("D2", "fuel_rate_kg_s"), ("D2", "consumed_fuel_kg"))):
            path = clone(recordings[name], root / ("exact" + str(index)))
            mutate_csv(path, field, lambda _: "1e-12")
            mutated = read_recording(path, fixtures[name])
            check_id = "dynamic.ports" if field == "front_transmission_Nm" else "dynamic.inventory"
            failure = numeric_checks(mutated, fixtures[name])[check_id]
            self.assertEqual(failure["status"], "failed", failure)
            self.assertEqual(failure["threshold"], 0)
            evidence.append({"fixture": name, "field": field, "mutatedValue": 1e-12, "oracle": failure})
        for index, (name, field, transform, rehash) in enumerate((
            ("W0-electric", "aero_x_N", lambda v: str(-float(v)), False),
            ("E0", "engine_K", lambda _: "0", True),
            ("D1", "time_s", lambda _: ".001", True))):
            path = clone(recordings[name], root / ("integrity" + str(index)))
            mutate_csv(path, field, transform, rehash=rehash)
            with self.assertRaises(LabError):
                read_recording(path, fixtures[name])
        path = clone(recordings["D1"], root / "positive")
        positive = run_managed([str(runner.candidate.cli), "--replay", str(path) + ".manifest.json"], path.parent,
                              "native-replay", lambda _: None, lambda: None)
        self.assertEqual(positive["nativeExitCode"], 0)
        (root / "mutation-results.json").write_bytes(canonical(evidence))
        release(store, runner.lease)

    def test_actual_extended_roof_altitude_configuration(self):
        root, store, campaign_id, runner = runtime(self)
        data = frozen_fixtures()["E0"]
        directory = root / "frozen-aero"
        directory.mkdir()
        argv = [str(runner.candidate.cli), "--model", "extended", "--powertrain", "electric", "--mass-kg", "1600",
            "--initial-speed", "8", "--duration", "1", "--step-s", ".002", "--throttle", ".2", "--accessory", "0",
            "--roof-drag-area-m2", ".4", "--altitude", "1200", "--output", str(directory / "trajectory.csv")]
        receipt = run_managed(argv, directory, "solve", lambda _: None, lambda: None)
        self.assertEqual(receipt["nativeExitCode"], 0)
        recording = read_recording(directory / "trajectory.csv", data)
        replay = run_managed([str(runner.candidate.cli), "--replay", str(recording.path) + ".manifest.json"],
            directory, "replay", lambda _: None, lambda: None)
        self.assertEqual(replay["nativeExitCode"], 0)
        check = numeric_checks(recording, data)["aero.direction"]
        self.assertEqual(check["status"], "pass", check)
        (directory / "aero-check.json").write_bytes(canonical(check))
        release(store, runner.lease)


if __name__ == "__main__":
    unittest.main()
