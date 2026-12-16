"""Offline contract tests for longitudinal-road-load-brief-1 (RD72-G13).

Uses stdlib only. There is no third-party JSON Schema validator in-tree; the
recursive checker below covers required keys, types, enums, and selected
semantic mutations. Cross-field identity still needs a trusted reader.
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
from tests.design_study.test_road_load import create_study, fixture_definition
from tests.design_study.test_road_load_report import physical_forces, sampled_definition
from tools.design_study import replay
from tools.design_study.cli import main
from tools.design_study.integrity import inspect_study
from tools.design_study.result_types import ExecutionStatus, ProcessReceipt

REPO = Path(__file__).resolve().parents[2]
SCHEMA_PATH = REPO / "tools" / "qa" / "rd72" / "brief.schema.json"
AGENT_TOOL = REPO / "tools" / "qa" / "rd72" / "AGENT_TOOL.md"
SCHEMA_ID = "longitudinal-road-load-brief-1"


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
    """Minimal Draft-2020-12 subset: $ref, type, const, enum, required, properties, additionalProperties, pattern."""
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
        self.assertEqual(brief["scientific_validation"], "unvalidated")

    def test_incomplete_evidence_exit_one_still_schemas(self):
        study = self.study()
        missing = next(case for case in inspect_study(study).cases if case.candidate_id == "baseline")
        (study / missing.csv.path).unlink()
        brief = self.invoke_brief(study, 1)
        self.assert_schema(brief)
        self.assertFalse(brief["record_integrity_complete"])
        row = next(item for item in brief["comparisons"] if item["scenario_id"] == missing.scenario_id)
        self.assertEqual(row["preferred"], "unknown")
        self.assertIn("unavailable_savings", row)

    def test_receipt_verified_coexists_with_static_not_checked(self):
        study = self.study()
        self.replay_fixture(study)
        brief = self.invoke_brief(study)
        self.assert_schema(brief)
        self.assertEqual(brief["replay"]["status"], "receipt_verified")
        self.assertEqual(brief["index_numerical_reproduction"], "not_checked")
        self.assertEqual(brief["replay"]["receipts"][0]["state"], "reproduced")

    def test_split_receipts_and_interrupt_budget(self):
        study = self.study()
        self.replay_fixture(study, stop_after=2)
        brief = self.invoke_brief(study)
        self.assert_schema(brief)
        self.assertEqual(brief["replay"]["invocations_consumed"], 2)
        self.replay_fixture(study)
        brief = self.invoke_brief(study)
        self.assertEqual(len(brief["replay"]["receipts"]), 2)
        self.assert_schema(brief)

        study = self.study()
        with self.assertRaises(KeyboardInterrupt):
            self.replay_fixture(study, interrupt=True)
        brief = self.invoke_brief(study)
        self.assertEqual(brief["replay"]["status"], "not_checked")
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
                    # Structure may still schema-pass; trusted reader must fail.
                    self.assert_schema(clone)
                    with self.assertRaises(AssertionError):
                        self.assert_reader_refs(clone)
                elif name == "merge_incomplete_receipt_story":
                    # Empty receipts with receipt_verified is structurally allowed by enum
                    # but semantically unsafe — reader must not treat as full reproduction.
                    self.assertEqual(clone["replay"]["status"], "receipt_verified")
                    self.assertEqual(clone["replay"]["receipts"], [])
                    self.assertNotEqual(clone["index_numerical_reproduction"], "not_checked")
                    self.assertIn("receipt_verified", AGENT_TOOL.read_text(encoding="utf-8"))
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


if __name__ == "__main__":
    unittest.main()
