"""Offline contract tests for longitudinal-road-load-brief-1 (RD72-G13 / G22).

Uses stdlib only. The checker below is the original required-key subset.
It is not a general JSON Schema engine: if/then receipt coupling is applied
by replay_list_errors, which reads that one schema rule. Cross-field identity
still needs a trusted reader.
"""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch

from tests.design_study.test_replay import REPRODUCED
from tests.design_study.test_road_load import create_study, fixture_definition, write_json
from tests.design_study.test_road_load_report import physical_forces, sampled_definition
from tools.design_study import replay
from tools.design_study.cli import main
from tools.design_study.integrity import inspect_study
from tools.design_study.result_types import ExecutionStatus, ProcessReceipt

REPO = Path(__file__).resolve().parents[2]
SCHEMA_PATH = REPO / "tools" / "qa" / "rd72" / "brief.schema.json"
AGENT_TOOL = REPO / "tools" / "qa" / "rd72" / "AGENT_TOOL.md"
SCHEMA_ID = "longitudinal-road-load-brief-1"
EVIDENCE_SHA = "4d628ddae8f9cdfcf809dfaae41c2313bb012ea3375ed122254d495ee22ec18f"
METRIC_STATES = ["available", "partial", "unknown", "inapplicable"]


def _load_schema() -> dict:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def _type_ok(value, declared) -> bool:
    mapping = {
        "object": dict,
        "array": list,
        "string": str,
        "boolean": bool,
        "integer": int,
        "number": (int, float),
        "null": type(None),
    }
    if isinstance(declared, list):
        return any(_type_ok(value, item) for item in declared)
    if declared == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if declared == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    return isinstance(value, mapping[declared])


def validate_against_schema(instance, schema: dict, *, defs: dict | None = None, path="$") -> list[str]:
    """Minimal subset: $ref, type, const, enum, required, properties, additionalProperties, pattern, oneOf."""
    errors: list[str] = []
    defs = defs if defs is not None else schema.get("$defs", {})

    if "$ref" in schema:
        ref = schema["$ref"]
        if not ref.startswith("#/$defs/"):
            return [f"{path}: unsupported $ref {ref}"]
        return validate_against_schema(instance, defs[ref.split("/")[-1]], defs=defs, path=path)

    if "oneOf" in schema:
        nested = [validate_against_schema(instance, option, defs=defs, path=path) for option in schema["oneOf"]]
        if any(not errs for errs in nested):
            return []
        return [f"{path}: no oneOf branch matched"] + [e for errs in nested for e in errs]

    if "const" in schema and instance != schema["const"]:
        errors.append(f"{path}: expected const {schema['const']!r}")
    if "enum" in schema and instance not in schema["enum"]:
        errors.append(f"{path}: value not in enum")
    if "type" in schema and not _type_ok(instance, schema["type"]):
        errors.append(f"{path}: type mismatch for {schema['type']}")
        return errors
    if "pattern" in schema and isinstance(instance, str):
        import re
        if not re.fullmatch(schema["pattern"], instance):
            errors.append(f"{path}: pattern mismatch")
    if schema.get("type") == "object" and isinstance(instance, dict):
        for key in schema.get("required", []):
            if key not in instance:
                errors.append(f"{path}: missing required {key}")
        props = schema.get("properties", {})
        add = schema.get("additionalProperties", True)
        for key, value in instance.items():
            if key in props:
                errors.extend(validate_against_schema(value, props[key], defs=defs, path=f"{path}.{key}"))
            elif add is False:
                errors.append(f"{path}: unexpected property {key}")
            elif isinstance(add, dict):
                errors.extend(validate_against_schema(value, add, defs=defs, path=f"{path}.{key}"))
        names = schema.get("propertyNames")
        if names:
            for key in instance:
                errors.extend(validate_against_schema(key, names, defs=defs, path=f"{path}.propertyName"))
    if schema.get("type") == "array" and isinstance(instance, list):
        item_schema = schema.get("items")
        if item_schema:
            for index, item in enumerate(instance):
                errors.extend(validate_against_schema(item, item_schema, defs=defs, path=f"{path}[{index}]"))
    return errors


def replay_list_errors(brief: dict, schema: dict) -> list[str]:
    """Apply only the schema's empty/non-empty receipt rule. Not a general validator."""
    replay = brief["replay"]
    errors = []
    for rule in schema["$defs"]["replay"]["allOf"]:
        limit = rule["if"]["properties"]["receipts"]
        count = len(replay["receipts"])
        triggered = ("maxItems" in limit and count <= limit["maxItems"]) or (
            "minItems" in limit and count >= limit["minItems"]
        )
        if not triggered:
            continue
        expected = rule["then"]["properties"]["status"]["const"]
        if replay["status"] != expected:
            errors.append(f"replay.status {replay['status']!r} does not match {count} receipts")
    return errors


class Rd72BriefContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.schema = _load_schema()
        if not SCHEMA_PATH.is_file():
            raise AssertionError(f"missing schema at {SCHEMA_PATH}")
        if not AGENT_TOOL.is_file():
            raise AssertionError(f"missing AGENT_TOOL at {AGENT_TOOL}")
        text = AGENT_TOOL.read_text(encoding="utf-8")
        if "--format brief" not in text or "exit" not in text.lower():
            raise AssertionError("AGENT_TOOL.md missing brief call / exit documentation")

    def study(self, definition=None, *, forces=None):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        return create_study(Path(temp.name), definition, forces=forces)

    def invoke_brief(self, study, expected_exit=0):
        def snapshot():
            return {path.relative_to(study): path.read_bytes() if path.is_file() else None for path in study.rglob("*")}

        before = snapshot()
        stdout, stderr = StringIO(), StringIO()
        with (
            patch("sys.argv", ["design-study", "road-load", "--study", str(study), "--format", "brief"]),
            patch("subprocess.Popen", side_effect=AssertionError("unexpected process launch")),
            redirect_stdout(stdout),
            redirect_stderr(stderr),
        ):
            status = main()
        self.assertEqual(snapshot(), before)
        self.assertEqual(status, expected_exit, stderr.getvalue())
        if expected_exit == 2:
            self.assertEqual(stdout.getvalue(), "")
            return json.loads(stderr.getvalue())["error"]
        self.assertEqual(stderr.getvalue(), "")
        return json.loads(stdout.getvalue())

    def replay_fixture(self, study, *, stop_after=None, interrupt=False, mismatch=False):
        cancel = Event()
        calls = 0
        solver = study.parent / "vehicle_cli.exe"
        solver.write_bytes(b"test lifecycle only")
        solver_hash = json.loads((study / "execution.json").read_bytes())["solver_sha256"]

        def fake_process(argv, directory, environment, budget, owned_root, **kwargs):
            nonlocal calls
            if interrupt:
                raise KeyboardInterrupt
            calls += 1
            if calls == stop_after:
                cancel.set()
            stdout = REPRODUCED
            if mismatch:
                stdout = stdout.replace("difference=0 ", "difference=0.5 (speed_x_m_s) ").replace(
                    "REPRODUCED", "MISMATCH"
                )
            (directory / "stdout.log").write_text(stdout, encoding="utf-8")
            (directory / "stderr.log").write_bytes(b"")
            state = ExecutionStatus.FAILED if mismatch else ExecutionStatus.COMPLETED
            return ProcessReceipt(
                argv,
                str(directory),
                environment,
                state,
                123,
                "2026-10-24T00:00:00+00:00",
                "2026-10-24T00:00:00+00:00",
                0.01,
                int(mismatch),
                True,
                "",
            )

        with (
            patch.object(replay, "file_sha256", return_value=solver_hash),
            patch.object(replay, "run_process", side_effect=fake_process),
            patch("subprocess.Popen", side_effect=AssertionError("unexpected native launch")),
        ):
            return replay.replay_study(study, solver, cancel=cancel)

    def assert_schema(self, brief: dict) -> None:
        errors = validate_against_schema(brief, self.schema)
        if not errors:
            errors = replay_list_errors(brief, self.schema)
        self.assertEqual(errors, [], errors)

    def assert_reader_refs(self, brief: dict) -> None:
        self.assertEqual(brief["schema"], SCHEMA_ID)
        self.assertEqual(brief["units"]["savings_W"], "W")
        for row in brief["comparisons"]:
            for case_id in row["case_ids"].values():
                if case_id is None:
                    continue
                self.assertIn(case_id, brief["case_evidence"])
                evidence = brief["case_evidence"][case_id]
                self.assertIsInstance(evidence["row_index"], int)
                relative = brief["scope"]["case_csv_path"].format(case_id=case_id)
                self.assertTrue(relative.startswith("cases/"))

    def test_complete_brief_matches_schema_and_docs(self):
        brief = self.invoke_brief(self.study())
        self.assert_schema(brief)
        self.assert_reader_refs(brief)
        self.assertEqual(brief["index_numerical_reproduction"], "not_checked")
        self.assertEqual(brief["replay"]["status"], "not_checked")
        self.assertEqual(brief["replay"]["receipts"], [])
        self.assertEqual(brief["scientific_validation"], "unvalidated")

    def test_incomplete_evidence_exit_one_still_schemas(self):
        study = self.study()
        missing = next(case for case in inspect_study(study).cases if case.candidate_id == "baseline")
        (study / missing.csv.path).unlink()
        brief = self.invoke_brief(study, 1)
        self.assert_schema(brief)
        self.assertFalse(brief["record_integrity_complete"])
        evidence = brief["case_evidence"][missing.case_id]
        self.assertEqual(evidence["record_status"], "missing")
        self.assertEqual(evidence["status"], "unknown")
        self.assertIsNone(evidence["row_index"])
        self.assertIsNone(evidence["csv_sha256"])
        row = next(item for item in brief["comparisons"] if item["scenario_id"] == missing.scenario_id)
        self.assertEqual(row["preferred"], "unknown")
        self.assertIn("unavailable_savings", row)
        self.assertNotIn("unavailable", {item["status"] for item in brief["case_evidence"].values()})

    def test_receipt_verified_coexists_with_static_not_checked(self):
        study = self.study()
        self.replay_fixture(study)
        brief = self.invoke_brief(study)
        self.assert_schema(brief)
        self.assertEqual(brief["replay"]["status"], "receipt_verified")
        self.assertEqual(brief["index_numerical_reproduction"], "not_checked")
        self.assertEqual(brief["scientific_validation"], "unvalidated")
        self.assertEqual(brief["replay"]["receipts"][0]["state"], "reproduced")
        judged = deepcopy(brief)
        judged["replay"]["receipts"][0]["state"] = "mismatch"
        self.assert_schema(judged)
        self.assertEqual(judged["index_numerical_reproduction"], "not_checked")

    def test_split_receipts_and_interrupt_budget(self):
        study = self.study()
        self.replay_fixture(study, stop_after=2)
        brief = self.invoke_brief(study)
        self.assert_schema(brief)
        self.assertEqual(brief["replay"]["invocations_consumed"], 2)
        self.assertEqual(brief["index_numerical_reproduction"], "not_checked")
        self.assertEqual(brief["replay"]["receipts"][0]["state"], "unknown")
        self.replay_fixture(study)
        brief = self.invoke_brief(study)
        self.assertEqual(len(brief["replay"]["receipts"]), 2)
        self.assertEqual(brief["scientific_validation"], "unvalidated")
        self.assert_schema(brief)

        study = self.study()
        with self.assertRaises(KeyboardInterrupt):
            self.replay_fixture(study, interrupt=True)
        brief = self.invoke_brief(study)
        self.assertEqual(brief["replay"]["status"], "not_checked")
        self.assertEqual(brief["replay"]["receipts"], [])
        self.assertTrue(brief["replay"]["lock_present"])
        self.assert_schema(brief)

    def test_corrupt_native_and_absent_study_are_exit_two(self):
        study = self.study()
        record = inspect_study(study).cases[0]
        csv = study / record.csv.path
        csv.write_bytes(csv.read_bytes() + b"\n")
        error = self.invoke_brief(study, 2)
        self.assertIn("CSV byte/hash mismatch", error["reason"])

        error = self.invoke_brief(study / "PRIVATE_MACHINE", 2)
        self.assertIn("Cannot read", error["reason"])

    def test_mutations_rejected_by_schema_or_reader(self):
        brief = self.invoke_brief(self.study())
        cases = [
            ("version", lambda b: b.__setitem__("schema", "longitudinal-road-load-brief-9")),
            ("unit", lambda b: b["units"].__setitem__("savings_W", "kW")),
            ("drop_required", lambda b: b.pop("comparisons")),
            ("broken_case_ref", lambda b: b["comparisons"][0]["case_ids"].__setitem__("baseline", "0" * 64)),
            ("bad_preferred", lambda b: b["comparisons"][0].__setitem__("preferred", "fuel")),
            ("unavailable_status", lambda b: next(iter(b["case_evidence"].values())).__setitem__("status", "unavailable")),
            ("science_validated", lambda b: b.__setitem__("scientific_validation", "validated")),
            ("index_reproduced", lambda b: b.__setitem__("index_numerical_reproduction", "reproduced")),
            ("empty_receipt_verified", lambda b: b["replay"].__setitem__("status", "receipt_verified")),
            ("merge_incomplete_receipt_story", lambda b: (
                b["replay"].__setitem__("status", "receipt_verified"),
                b.__setitem__("index_numerical_reproduction", "reproduced"),
                b["replay"].__setitem__("receipts", []),
            )),
        ]
        for name, mutate in cases:
            with self.subTest(name=name):
                clone = deepcopy(brief)
                mutate(clone)
                if name == "broken_case_ref":
                    self.assert_schema(clone)
                    with self.assertRaises(AssertionError):
                        self.assert_reader_refs(clone)
                elif name == "empty_receipt_verified":
                    self.assertEqual(clone["index_numerical_reproduction"], "not_checked")
                    self.assertEqual(validate_against_schema(clone, self.schema), [])
                    self.assertTrue(replay_list_errors(clone, self.schema))
                elif name == "merge_incomplete_receipt_story":
                    self.assertTrue(validate_against_schema(clone, self.schema))
                    self.assertTrue(replay_list_errors(clone, self.schema))
                else:
                    self.assertTrue(validate_against_schema(clone, self.schema))

    def test_mixed_controls_finding_stays_in_contract(self):
        points = [("air", 0.0101, 1.100), ("same", 0.0101, 1.225), ("low", 0.010, 1.225)]
        brief = self.invoke_brief(self.study(sampled_definition(points), forces=physical_forces))
        self.assert_schema(brief)
        statuses = {f["status"] for f in brief["measurement_findings"]}
        self.assertIn("mixed_inputs", statuses)

    def test_contract_sources_do_not_import_jsonschema(self):
        import ast

        tree = ast.parse(Path(__file__).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                self.assertTrue(all(alias.name.split(".")[0] != "jsonschema" for alias in node.names))
            if isinstance(node, ast.ImportFrom) and node.module:
                self.assertNotEqual(node.module.split(".")[0], "jsonschema")
        for path in (SCHEMA_PATH, AGENT_TOOL):
            self.assertNotRegex(path.read_text(encoding="utf-8"), r"(?m)^\s*(import|from)\s+jsonschema\b")

    def test_partial_execution_and_grade_use_real_metric_states(self):
        study = self.study()
        receipt = study / "execution.json"
        execution = json.loads(receipt.read_bytes())
        first = execution["cases"][0]["case_id"]
        execution["status"] = "failed"
        execution["cases"][0]["status"] = "failed"
        execution["cases"][0]["reason"] = "synthetic partial execution"
        write_json(receipt, execution)
        partial = self.invoke_brief(study, 1)
        self.assert_schema(partial)
        evidence = partial["case_evidence"][first]
        self.assertEqual((evidence["record_status"], evidence["status"]), ("partial", "partial"))
        self.assertIsNone(evidence["row_index"])
        self.assertEqual(len(evidence["csv_sha256"]), 64)
        self.assertEqual(len(evidence["manifest_sha256"]), 64)
        self.assertFalse(partial["record_integrity_complete"])
        self.assertEqual(partial["execution"]["status"], "failed")
        self.assertEqual(partial["scientific_validation"], "unvalidated")
        others = [item for case_id, item in partial["case_evidence"].items() if case_id != first]
        self.assertTrue(others)
        self.assertTrue(all(item["status"] == "available" for item in others))
        self.assertTrue(all(row["preferred"] == "unknown" for row in partial["comparisons"]))

        grade_definition = fixture_definition()
        grade_definition["baseline"]["road-grade"]["value"] = 0.05
        graded = self.invoke_brief(self.study(grade_definition), 1)
        self.assert_schema(graded)
        self.assertEqual(len(graded["case_evidence"]), 12)
        self.assertTrue(all(
            item["status"] == "inapplicable" and item["record_status"] == "complete" and item["row_index"] is None
            and len(item["csv_sha256"]) == 64 and len(item["manifest_sha256"]) == 64
            for item in graded["case_evidence"].values()
        ))
        self.assertTrue(graded["record_integrity_complete"])
        self.assertTrue(all(row["preferred"] == "unknown" for row in graded["comparisons"]))
        self.assertTrue(all(
            row["unavailable_savings"]["lighter"]["status"] == "inapplicable"
            and row["unavailable_savings"]["lower_drag"]["status"] == "inapplicable"
            for row in graded["comparisons"]
        ))
        self.assertNotIn("unavailable", {item["status"] for item in graded["case_evidence"].values()})

    def test_omitted_candidate_keeps_null_case_id(self):
        definition = fixture_definition()
        definition["candidates"] = [item for item in definition["candidates"] if item["id"] != "lighter"]
        definition["comparison_groups"][0]["candidate_ids"] = ["baseline", "lower_drag"]
        definition["comparison_groups"][0]["varied_parameters"] = ["drag-area-m2"]
        brief = self.invoke_brief(self.study(definition), 1)
        self.assert_schema(brief)
        self.assert_reader_refs(brief)
        self.assertEqual(len(brief["case_evidence"]), 8)
        row = brief["comparisons"][0]
        self.assertIsNone(row["case_ids"]["lighter"])
        self.assertEqual(row["preferred"], "unknown")
        self.assertEqual(row["unavailable_savings"]["lighter"]["status"], "unknown")
        self.assertIsInstance(row["unavailable_savings"]["lighter"]["reason"], str)

    def test_stdout_oserror_is_output_io_exit_one(self):
        study = self.study()

        class Boom(StringIO):
            def write(self, data):
                raise OSError(28, "No space left on device")

        stdout, stderr = Boom(), StringIO()
        before = {path.relative_to(study): path.read_bytes() if path.is_file() else None for path in study.rglob("*")}
        with (
            patch("sys.argv", ["design-study", "road-load", "--study", str(study), "--format", "brief"]),
            patch("subprocess.Popen", side_effect=AssertionError("unexpected process launch")),
            redirect_stdout(stdout),
            redirect_stderr(stderr),
        ):
            status = main()
        after = {path.relative_to(study): path.read_bytes() if path.is_file() else None for path in study.rglob("*")}
        self.assertEqual(after, before)
        self.assertEqual(status, 1)
        self.assertEqual(stdout.getvalue(), "")
        error = json.loads(stderr.getvalue())["error"]
        self.assertEqual((error["code"], error["path"]), ("output_io", "$stdout"))
        self.assertIn("No space left on device", error["reason"])
        self.assertNotIn(SCHEMA_ID, stderr.getvalue())

    def test_resource_budget_overrun_is_exit_two(self):
        study = self.study()
        with patch("tools.design_study.record_io.MAX_METADATA_BYTES", 64):
            error = self.invoke_brief(study, 2)
        self.assertEqual((error["code"], error["path"]), ("resource_budget", "$stdout"))
        self.assertIn("bounded metadata output", error["reason"])

    def test_error_table_separates_read_exit_one_from_write_failure(self):
        text = AGENT_TOOL.read_text(encoding="utf-8")
        self.assertIn("output_io", text)
        self.assertIn("resource_budget", text)
        self.assertIn("$stdout", text)
        self.assertIn("Complete read, not comparable", text)
        self.assertIn(EVIDENCE_SHA, text)
        self.assertIn("3.12.3", text)
        self.assertIn("3.12.6", text)
        self.assertIn("do not widen the frozen bound", text.lower())
        self.assertNotRegex(text, r"\b120\b")
        status_enum = self.schema["$defs"]["caseEvidence"]["properties"]["status"]["enum"]
        self.assertEqual(status_enum, METRIC_STATES)
        self.assertNotIn("unavailable", status_enum)
        self.assertEqual(self.schema["properties"]["scientific_validation"]["const"], "unvalidated")
        self.assertEqual(self.schema["properties"]["index_numerical_reproduction"]["const"], "not_checked")
        self.assertEqual(self.schema["properties"]["schema"]["const"], SCHEMA_ID)
        self.assertLessEqual(sum(1 for line in SCHEMA_PATH.read_text(encoding="utf-8").splitlines() if line.strip()), 250)
        self.assertLessEqual(sum(1 for line in text.splitlines() if line.strip()), 250)


if __name__ == "__main__":
    unittest.main()
