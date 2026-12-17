"""Offline contract for longitudinal-road-load-brief-1 (RD72-G13).

The checker in this module is a stdlib subset of JSON Schema draft 2020-12.
It implements only the keywords named in brief.schema.json under
x-rd72.stdlib_validator.implemented_keywords. jsonschema is not imported
and is not run. Keywords listed as not_implemented_here are unchecked.

Cross-field chains (case id to CSV row, scenario to baseline plus two
candidates, receipt file to replay budget) are read_brief(). A schema-valid
document can still be contradictory evidence. Unknown schema versions stop
before a preferred candidate is reported.
"""

from __future__ import annotations

import ast
from collections import Counter
import codecs
import csv
import errno
import hashlib
import json
import locale
import os
import re
import stat
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from dataclasses import dataclass, replace
from io import StringIO
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch

from tests.design_study.test_replay import REPRODUCED
from tests.design_study.test_road_load import create_study, fixture_definition
from tests.design_study.test_road_load_report import physical_forces, sampled_definition
from tools.design_study import replay
from tools.design_study.bundle_replay import validate_replay_archive
from tools.design_study.cli import main
from tools.design_study.definition import load_definition
from tools.design_study.errors import StudyError
from tools.design_study.integrity import inspect_study
from tools.design_study.record_io import encoded_index
from tools.design_study.result_types import ExecutionStatus, ProcessReceipt
from tools.design_study.road_load import road_load_summary

REPO = Path(__file__).resolve().parents[2]
SCHEMA_PATH = REPO / "tools" / "qa" / "rd72" / "brief.schema.json"
AGENT_TOOL = REPO / "tools" / "qa" / "rd72" / "AGENT_TOOL.md"
SCHEMA_ID = "longitudinal-road-load-brief-1"
SOURCE_COMMIT = "35e6a8530534ecdb0b90705a1e19c706d95425a4"
ROLES = ("baseline", "lighter", "lower_drag")
UNITS = {
    "savings_W": "W",
    "initial_speed_mps": "m/s",
    "rolling_coefficient": "1",
    "force": "N",
    "time": "s",
}

DOC_KEYS = frozenset({
    "$comment", "$defs", "$id", "$schema", "description", "title", "x-rd72",
})
VALID_KEYS = frozenset({
    "$ref", "additionalProperties", "allOf", "anyOf", "const", "else", "enum",
    "if", "items", "maxItems", "minItems", "minLength", "minProperties", "minimum",
    "not", "oneOf", "pattern", "properties", "propertyNames", "required", "then", "type",
})


def _number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _type_ok(value, declared) -> bool:
    if isinstance(declared, list):
        return any(_type_ok(value, item) for item in declared)
    if declared == "object":
        return isinstance(value, dict)
    if declared == "array":
        return isinstance(value, list)
    if declared == "string":
        return isinstance(value, str)
    if declared == "boolean":
        return isinstance(value, bool)
    if declared == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if declared == "number":
        return _number(value)
    if declared == "null":
        return value is None
    return False


def validate_against_schema(instance, schema: dict, *, defs: dict | None = None, path: str = "$") -> list[str]:
    """Return structural errors. Empty means this subset accepts the instance."""
    if defs is None:
        defs = schema.get("$defs", {})
    unknown = set(schema) - DOC_KEYS - VALID_KEYS
    if unknown:
        return [f"{path}: unimplemented keyword {sorted(unknown)}"]
    if "$ref" in schema:
        ref = schema["$ref"]
        prefix = "#/$defs/"
        if not ref.startswith(prefix) or "/" in ref[len(prefix):]:
            return [f"{path}: unsupported $ref {ref}"]
        name = ref[len(prefix):]
        if name not in defs:
            return [f"{path}: unknown $def {name}"]
        errors = validate_against_schema(instance, defs[name], defs=defs, path=path)
        siblings = {key: value for key, value in schema.items() if key != "$ref"}
        if siblings:
            errors.extend(validate_against_schema(instance, siblings, defs=defs, path=path))
        return errors

    errors: list[str] = []
    if "const" in schema and instance != schema["const"]:
        errors.append(f"{path}: const {schema['const']!r}")
    if "enum" in schema and instance not in schema["enum"]:
        errors.append(f"{path}: enum")
    if "type" in schema and not _type_ok(instance, schema["type"]):
        errors.append(f"{path}: type {schema['type']!r}")
        return errors
    if "pattern" in schema and isinstance(instance, str):
        import re
        if re.fullmatch(schema["pattern"], instance) is None:
            errors.append(f"{path}: pattern")
    if "minLength" in schema and isinstance(instance, str) and len(instance) < schema["minLength"]:
        errors.append(f"{path}: minLength")
    if "minimum" in schema and _number(instance) and instance < schema["minimum"]:
        errors.append(f"{path}: minimum")
    if isinstance(instance, list):
        if "minItems" in schema and len(instance) < schema["minItems"]:
            errors.append(f"{path}: minItems")
        if "maxItems" in schema and len(instance) > schema["maxItems"]:
            errors.append(f"{path}: maxItems")
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for index, item in enumerate(instance):
                errors.extend(validate_against_schema(item, item_schema, defs=defs, path=f"{path}[{index}]"))
    if isinstance(instance, dict):
        if "minProperties" in schema and len(instance) < schema["minProperties"]:
            errors.append(f"{path}: minProperties")
        for key in schema.get("required", []):
            if key not in instance:
                errors.append(f"{path}: missing {key}")
        properties = schema.get("properties", {})
        additional = schema.get("additionalProperties", True)
        for key, value in instance.items():
            if key in properties:
                errors.extend(validate_against_schema(value, properties[key], defs=defs, path=f"{path}.{key}"))
            elif additional is False:
                errors.append(f"{path}: unexpected {key}")
            elif isinstance(additional, dict):
                errors.extend(validate_against_schema(value, additional, defs=defs, path=f"{path}.{key}"))
        name_schema = schema.get("propertyNames")
        if isinstance(name_schema, dict):
            for key in instance:
                errors.extend(validate_against_schema(key, name_schema, defs=defs, path=f"{path}.propertyName"))
    if "allOf" in schema:
        for index, branch in enumerate(schema["allOf"]):
            errors.extend(validate_against_schema(instance, branch, defs=defs, path=f"{path}.allOf[{index}]"))
    if "anyOf" in schema:
        branches = [validate_against_schema(instance, branch, defs=defs, path=path) for branch in schema["anyOf"]]
        if not any(not branch for branch in branches):
            errors.append(f"{path}: anyOf")
    if "oneOf" in schema:
        branches = [validate_against_schema(instance, branch, defs=defs, path=path) for branch in schema["oneOf"]]
        if sum(not branch for branch in branches) != 1:
            errors.append(f"{path}: oneOf matched {sum(not branch for branch in branches)}")
    if "not" in schema and not validate_against_schema(instance, schema["not"], defs=defs, path=path):
        errors.append(f"{path}: not")
    if "if" in schema:
        matched = not validate_against_schema(instance, schema["if"], defs=defs, path=path)
        branch = schema.get("then" if matched else "else")
        if branch is not None:
            errors.extend(validate_against_schema(instance, branch, defs=defs, path=path))
    return errors


def _audit_schema(schema, path: str = "$") -> None:
    if not isinstance(schema, dict):
        return
    unknown = set(schema) - DOC_KEYS - VALID_KEYS
    if unknown:
        raise AssertionError(f"{path} uses keywords this stdlib checker does not implement: {sorted(unknown)}")
    for key, value in schema.items():
        if key in {"properties", "$defs"} and isinstance(value, dict):
            for name, child in value.items():
                _audit_schema(child, f"{path}.{key}.{name}")
        elif key in {"items", "additionalProperties", "propertyNames", "not", "if", "then", "else"} and isinstance(value, dict):
            _audit_schema(value, f"{path}.{key}")
        elif key in {"allOf", "anyOf", "oneOf"} and isinstance(value, list):
            for index, child in enumerate(value):
                _audit_schema(child, f"{path}.{key}[{index}]")


def _data_table(payload: bytes) -> tuple[list[str], list[dict[str, str]]]:
    header: list[str] | None = None
    rows: list[dict[str, str]] = []
    for line in payload.decode("utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        cells = next(csv.reader([line]))
        if header is None:
            header = cells
        else:
            if len(cells) != len(header):
                raise ValueError("CSV row width")
            rows.append(dict(zip(header, cells)))
    if header is None:
        raise ValueError("CSV header")
    return header, rows


@dataclass(frozen=True)
class Verdict:
    action: str
    reasons: tuple[str, ...]
    full_replay_success: bool
    scenario_preferences: tuple[tuple[str, str], ...] | None


def full_replay_blockers(brief: dict) -> tuple[str, ...]:
    """Why this brief does not authorize a full replay success claim."""
    replay = brief["replay"]
    receipts = replay["receipts"]
    blockers: list[str] = []
    if brief["index_numerical_reproduction"] != "reproduced":
        blockers.append("index-not-reproduced")
    if brief["scientific_validation"] != "validated":
        blockers.append("not-scientifically-validated")
    if replay["status"] != "receipt_verified":
        blockers.append("replay-not-checked")
    if len(receipts) != 1 or receipts[0]["state"] != "reproduced":
        blockers.append("not-one-reproduced-receipt")
    if replay["unreceipted_sequences"] or replay["missing_result_sequences"]:
        blockers.append("open-slots")
    return tuple(blockers)


def _stop(reason: str) -> Verdict:
    return Verdict("stop", (reason,), False, None)


def read_brief(brief: dict, study: Path | None = None) -> Verdict:
    """Check structure before internal references and optional study binding.

    An unknown version or a non-constant unit returns before any preferred
    value is copied out. full_replay_success is false for every document this
    producer can emit: the static index stays not_checked.
    """
    if not isinstance(brief, dict) or brief.get("schema") != SCHEMA_ID:
        return _stop("unknown-version")
    if brief.get("units") != UNITS:
        return _stop("unit-mismatch")
    if validate_against_schema(brief, json.loads(SCHEMA_PATH.read_bytes())):
        return _stop("schema-invalid")
    reasons: list[str] = []
    if brief.get("index_numerical_reproduction") != "not_checked":
        reasons.append("index-not-not_checked")
    if brief.get("scientific_validation") != "unvalidated":
        reasons.append("science-not-unvalidated")

    comparisons = brief.get("comparisons")
    evidence = brief.get("case_evidence")
    findings = brief.get("measurement_findings")
    replay_body = brief.get("replay")
    if not isinstance(comparisons, list) or not isinstance(evidence, dict) or not isinstance(replay_body, dict):
        reasons.append("missing-structure")
        return Verdict("stop", tuple(reasons), False, None)
    scenario_ids = []
    for row in comparisons:
        if not isinstance(row, dict):
            reasons.append("missing-structure")
            continue
        scenario_ids.append(row.get("scenario_id"))
        case_ids = row.get("case_ids")
        if not isinstance(case_ids, dict):
            reasons.append("broken-case-ref")
            continue
        resolved = []
        for role in ROLES:
            case_id = case_ids.get(role)
            if case_id is not None and case_id not in evidence:
                reasons.append("broken-case-ref")
            resolved.append(case_id)
        present = [case_id for case_id in resolved if case_id is not None]
        if len(present) != len(set(present)):
            reasons.append("duplicate-role-case")
        savings = row.get("savings_W")
        if isinstance(savings, dict) and _number(savings.get("lighter")) and _number(savings.get("lower_drag")):
            lighter, drag = savings["lighter"], savings["lower_drag"]
            expected = "lighter" if lighter > drag else "lower_drag" if lighter < drag else "tie"
            if row.get("preferred") != expected:
                reasons.append("preferred-direction")
    if len(scenario_ids) != len(set(scenario_ids)):
        reasons.append("duplicate-scenario")
    known_scenarios = set(scenario_ids)
    if isinstance(findings, list):
        for finding in findings:
            if isinstance(finding, dict) and not set(finding.get("scenario_ids", [])).issubset(known_scenarios):
                reasons.append("finding-scenario")

    receipts = replay_body.get("receipts")
    if not isinstance(receipts, list):
        reasons.append("missing-structure")
        receipts = []
    covered: list[int] = []
    consumed = replay_body.get("invocations_consumed")
    for receipt in receipts:
        if not isinstance(receipt, dict):
            reasons.append("missing-structure")
            continue
        sequences = receipt.get("sequences")
        consumed_at = receipt.get("invocations_consumed_at_receipt")
        if not isinstance(sequences, list) or isinstance(consumed_at, bool) or not isinstance(consumed_at, int):
            reasons.append("replay-sequence")
            continue
        if (any(second != first + 1 for first, second in zip(sequences, sequences[1:])) or
                (not sequences and consumed_at != 0)):
            reasons.append("replay-sequence")
        if sequences and (sequences[-1] != consumed_at or sequences[0] != consumed_at - len(sequences) + 1):
            reasons.append("replay-sequence")
        if isinstance(consumed, int) and not isinstance(consumed, bool) and consumed_at > consumed:
            reasons.append("replay-sequence")
        name = receipt.get("sha256")
        path = receipt.get("path")
        if isinstance(name, str) and path != f"replays/receipt-{name}.json":
            reasons.append("receipt-name")
        covered.extend(sequences if isinstance(sequences, list) else [])
    if len(covered) != len(set(covered)):
        reasons.append("replay-overlap")
    unreceipted = replay_body.get("unreceipted_sequences")
    missing = replay_body.get("missing_result_sequences")
    if isinstance(consumed, int) and not isinstance(consumed, bool) and isinstance(unreceipted, list) and isinstance(missing, list):
        covered_set, unreceipted_set = set(covered), set(unreceipted)
        actual = covered_set | unreceipted_set
        if (covered_set & unreceipted_set or len(actual) != consumed or
                any(sequence < 1 or sequence > consumed for sequence in actual) or
                any(sequence < 1 or sequence > consumed for sequence in missing)):
            reasons.append("replay-coverage")

    if study is not None and not reasons:
        reasons.extend(_bind_study(brief, study, comparisons, evidence, receipts))
    if reasons:
        return Verdict("stop", tuple(dict.fromkeys(reasons)), False, None)
    preferences = tuple((row["scenario_id"], row["preferred"]) for row in comparisons)
    return Verdict("use", (), False, preferences)


def _bind_study(brief, study: Path, comparisons, evidence, receipts) -> list[str]:
    reasons: list[str] = []
    try:
        archive = validate_replay_archive(study)
        index = inspect_study(study)
        summary = road_load_summary(study)
    except (StudyError, OSError):
        return ["archive-invalid"]
    if (brief["study_identity"] != archive.study_identity or
            index.study_identity != archive.study_identity):
        reasons.append("execution-identity")
    if (brief["index_sha256"] != archive.index_sha256 or
            hashlib.sha256(encoded_index(index)).hexdigest() != archive.index_sha256 or
            summary["index_sha256"] != archive.index_sha256):
        reasons.append("index-hash")
    if brief["record_integrity_complete"] != index.complete:
        reasons.append("record-completeness")
    finding_fields = ("status", "recommended_parameter", "initial_speed_mps", "comparison_group_id")
    expected_findings = Counter(
        (tuple(finding[key] for key in finding_fields), tuple(finding["differing_inputs"]),
         tuple(point["scenario_id"] for point in finding["points"]))
        for finding in summary["measurement_findings"])
    reported_findings = Counter(
        (tuple(finding[key] for key in finding_fields), tuple(finding["differing_inputs"]), tuple(finding["scenario_ids"]))
        for finding in brief["measurement_findings"])
    # Diagnostics may be reworded; every structured decision and its multiplicity must bind.
    if reported_findings != expected_findings:
        reasons.append("findings-semantics")
    records = {case.case_id: case for case in index.cases}
    metric_cases = {case["case_id"]: case for case in summary["cases"]}
    for case_id, case in evidence.items():
        record = records.get(case_id)
        if record is None:
            reasons.append("plan-case")
            continue
        csv_hash = record.csv.sha256 if record.csv and record.hash_matches else None
        manifest_hash = record.manifest.sha256 if record.manifest and record.semantic_matches else None
        if (case["record_status"], case["csv_sha256"], case["manifest_sha256"]) != (
                record.status, csv_hash, manifest_hash):
            reasons.append("case-record")
        expected = metric_cases[case_id]
        if (case["status"], case["row_index"]) != (expected["status"], expected["row_index"]):
            reasons.append("case-metric")
    plan = json.loads((study / "plan.json").read_bytes())
    execution = json.loads((study / "execution.json").read_bytes())
    definition = json.loads((study / "definition.json").read_bytes())
    if brief["study_identity"] != plan["study_identity"] or brief["study_identity"] != execution["study_identity"]:
        reasons.append("execution-identity")
    if hashlib.sha256((study / "execution.json").read_bytes()).hexdigest() != brief["execution"]["sha256"]:
        reasons.append("execution-hash")
    if execution["status"] != brief["execution"]["status"]:
        reasons.append("execution-identity")
    budget = execution["reservation"]["replay_invocations"]
    replay_body = brief["replay"]
    if (replay_body["invocations_consumed"], replay_body["invocations_remaining"],
            replay_body["lock_present"], tuple(replay_body["unreceipted_sequences"]),
            tuple(replay_body["missing_result_sequences"])) != (
                archive.accounting.consumed, archive.accounting.remaining, archive.accounting.lock_present,
                archive.unreceipted_sequences, archive.missing_result_sequences):
        reasons.append("replay-accounting")
    if replay_body["invocations_consumed"] + replay_body["invocations_remaining"] != budget:
        reasons.append("execution-budget")
    if (study / "replays" / "lock").is_dir() != replay_body["lock_present"]:
        reasons.append("lock")
    declared = {item["id"] for item in definition["scenarios"]}
    if {row["scenario_id"] for row in comparisons} != declared:
        reasons.append("scenario-set")
    by_role = {(case["candidate_id"], case["scenario_id"]): case["case_id"] for case in plan["cases"]}
    if set(evidence) != set(by_role.values()):
        reasons.append("plan-case")
    scope = brief["scope"]
    verified_rows = {row["scenario_id"]: row for row in summary["comparisons"]}
    verified_savings = {(row["scenario_id"], row["candidate_id"]): row["saving_W"] for row in summary["savings"]}
    for row in comparisons:
        expected = verified_rows.get(row["scenario_id"])
        if expected is None:
            reasons.append("scenario-set")
            continue
        if any(row[key] != expected[key] for key in ("initial_speed_mps", "rolling_coefficient")):
            reasons.append("scenario-controls")
        powers = {}
        for role in ROLES:
            case_id = by_role.get((role, row["scenario_id"]))
            if row["case_ids"][role] != case_id:
                reasons.append("plan-case")
                continue
            if case_id is None:
                affected = ("lighter", "lower_drag") if role == "baseline" else (role,)
                if any(row["savings_W"][name] is not None for name in affected):
                    reasons.append("missing-role-savings")
                continue
            case = evidence[case_id]
            relative_csv = scope["case_csv_path"].format(case_id=case_id)
            relative_manifest = scope["case_manifest_path"].format(case_id=case_id)
            if isinstance(case["csv_sha256"], str):
                blob = (study / relative_csv).read_bytes()
                if hashlib.sha256(blob).hexdigest() != case["csv_sha256"]:
                    reasons.append("case-csv-hash")
                elif isinstance(case["row_index"], int):
                    header, table = _data_table(blob)
                    if case["row_index"] >= len(table) or any(column not in header for column in scope["csv_columns"]):
                        reasons.append("csv-row")
                    else:
                        sampled = table[case["row_index"]]
                        if case["row_index"] != 0 or float(sampled["time_s"]) != 0:
                            reasons.append("noninitial-sample")
                        if row["initial_speed_mps"] is not None and float(sampled["speed_x_m_s"]) != row["initial_speed_mps"]:
                            reasons.append("csv-speed")
                        powers[role] = -(float(sampled["rolling_x_N"]) + float(sampled["aero_x_N"])) * float(sampled["speed_x_m_s"])
            elif case["status"] == "available":
                reasons.append("case-csv-hash")
            if isinstance(case["manifest_sha256"], str):
                digest = hashlib.sha256((study / relative_manifest).read_bytes()).hexdigest()
                if digest != case["manifest_sha256"]:
                    reasons.append("case-manifest-hash")
        for role in ("lighter", "lower_drag"):
            saving = row["savings_W"][role]
            if saving != verified_savings[row["scenario_id"], role]:
                reasons.append("savings-semantics")
            if not _number(saving):
                continue
            if execution["status"] != "completed" or "baseline" not in powers or role not in powers:
                reasons.append("unavailable-savings")
            elif powers["baseline"] - powers[role] != saving:
                reasons.append("savings-vs-row")
    disk = sorted(path.relative_to(study).as_posix() for path in (study / "replays").glob("receipt-*.json")) if (study / "replays").is_dir() else []
    listed = sorted(receipt["path"] for receipt in receipts)
    if disk != listed:
        reasons.append("receipt-set")
    for receipt in receipts:
        file_path = study / receipt["path"]
        if not file_path.is_file():
            reasons.append("receipt-bytes")
            continue
        file_bytes = file_path.read_bytes()
        if hashlib.sha256(file_bytes).hexdigest() != receipt["sha256"]:
            reasons.append("receipt-bytes")
            continue
        payload = json.loads(file_bytes)
        sequences = [attempt["sequence"] for attempt in payload["attempts"]]
        if payload["state"] != receipt["state"] or sequences != receipt["sequences"]:
            reasons.append("receipt-file-fields")
        if payload["invocations_consumed"] != receipt["invocations_consumed_at_receipt"]:
            reasons.append("receipt-file-fields")
        if payload["study_identity"] != brief["study_identity"]:
            reasons.append("receipt-file-fields")
    return reasons


def _command(study: Path, *, unbuffered: bool = False) -> list[str]:
    command = [sys.executable]
    if unbuffered:
        command.append("-u")
    command.extend(["-B", "-m", "tools.design_study", "road-load", "--study", str(study), "--format", "brief"])
    return command


def _environment() -> dict[str, str]:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(REPO)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def run_brief(study: Path, *, unbuffered: bool = False, stdout=subprocess.PIPE) -> subprocess.CompletedProcess:
    return subprocess.run(
        _command(study, unbuffered=unbuffered),
        cwd=REPO,
        env=_environment(),
        stdout=stdout,
        stderr=subprocess.PIPE,
        check=False,
    )


def run_module(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-B", "-m", "tools.design_study", *args],
        cwd=REPO,
        env=_environment(),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )


def _snapshot(study: Path) -> dict[str, bytes]:
    return {path.relative_to(study).as_posix(): path.read_bytes() for path in study.rglob("*") if path.is_file()}


def _platform_newline() -> bytes:
    ending = os.linesep.encode("ascii")
    if ending not in (b"\n", b"\r\n"):
        raise AssertionError(f"unsupported newline {os.linesep!r}")
    return ending


def _prefix_records(blob: bytes, count: int) -> tuple[list[bytes], bytes]:
    """Split exact host text records. Do not strip, translate, or accept another newline."""
    ending = _platform_newline()
    records = []
    rest = blob
    for _ in range(count):
        index = rest.find(ending)
        if index < 0:
            raise AssertionError("missing platform newline")
        body = rest[:index]
        if b"\n" in body or b"\r" in body:
            raise AssertionError("newline inside record")
        records.append(body)
        rest = rest[index + len(ending):]
    return records, rest


def _output_io_body(reason: str) -> bytes:
    payload = {"error": {"code": "output_io", "path": "$stdout", "reason": reason}}
    return json.dumps(payload, sort_keys=True).encode("ascii")


# Windows redirected text uses CRLF. This is not os.linesep and not a Linux rule.
_WINDOWS_CLOSED_PIPE_NEWLINE = b"\r\n"


def _windows_closed_pipe_record(*, encoding: str, errno_text: str, main_returned: int | None) -> bytes:
    """Exact stderr image for the Windows buffered closed pipe.

    The caller supplies the encoding name and the errno 22 text. Nothing is
    read from a captured diagnostic, the host locale, or os.linesep.
    """
    if not encoding or any(char in encoding for char in "\r\n'\"\\"):
        raise AssertionError("encoding must be one plain token")
    if not errno_text or any(char in errno_text for char in "\r\n"):
        raise AssertionError("errno text must be one line")
    reason = f"[Errno 22] {errno_text}"
    lines = [
        json.dumps(
            {"error": {"code": "output_io", "path": "$stdout", "reason": reason}},
            ensure_ascii=True,
            sort_keys=True,
        )
    ]
    if main_returned is not None:
        lines.append(json.dumps({"main_returned": main_returned}, ensure_ascii=True))
    lines.append(
        "Exception ignored in: <_io.TextIOWrapper name='<stdout>' mode='w' encoding='%s'>"
        % encoding
    )
    lines.append("OSError: [Errno 22] %s" % errno_text)
    encoded = [line.encode("ascii") for line in lines]
    return _WINDOWS_CLOSED_PIPE_NEWLINE.join(encoded) + _WINDOWS_CLOSED_PIPE_NEWLINE


def _windows_child_environment(*, utf8: bool) -> dict[str, str]:
    """Default Windows stdio, or UTF-8 on this child only. Not used elsewhere."""
    if sys.platform != "win32":
        raise AssertionError("Windows child environment is not a cross-platform rule")
    env = _environment()
    env.pop("PYTHONIOENCODING", None)
    env.pop("PYTHONUTF8", None)
    if utf8:
        env["PYTHONIOENCODING"] = "utf-8"
    return env


def _stdio_encoding_name(token: str) -> str:
    """Canonical name CPython stores on stdio. Not an alias list and not stderr.

    codecs.lookup is the stdlib registry. cp936 and gbk are one codec; the
    wrapper label is only the registry name.
    """
    if not token or any(char in token for char in "\r\n'\"\\"):
        raise AssertionError("encoding must be one plain token")
    try:
        name = codecs.lookup(token).name
    except LookupError as exc:
        raise AssertionError("encoding is not known to this interpreter") from exc
    if not name or any(char in name for char in "\r\n'\"\\"):
        raise AssertionError("encoding must be one plain token")
    return name


def _windows_stdio_encoding(env: dict[str, str]) -> str:
    """Name CPython stores on a redirected TextIOWrapper. Not sliced from stderr."""
    if sys.platform != "win32":
        raise AssertionError("Windows stdio encoding is not a cross-platform rule")
    token = env.get("PYTHONIOENCODING", "").split(":", 1)[0]
    if not token:
        token = "utf-8" if env.get("PYTHONUTF8") == "1" else locale.getencoding()
    return _stdio_encoding_name(token)


def _windows_errno_22_text() -> str:
    """Full errno 22 text from this Windows interpreter, not a slice of stderr."""
    if sys.platform != "win32":
        raise AssertionError("Windows errno text is not a cross-platform rule")
    text = os.strerror(22)
    if not text or any(char in text for char in "\r\n"):
        raise AssertionError("errno 22 text is not one line")
    return text


def _close_forces(options):
    """Synthetic near-tie used by test_road_load_brief to reach strict_reversal."""
    delta = 1e-10 if float(options["rolling-coefficient"]) == 0.012 else -1e-10
    rolling = -19 + delta if float(options["mass-kg"]) == 1550 else -20
    aero = -19 if float(options["drag-area-m2"]) == 0.62 else -20
    return rolling, aero


class Rd72BriefContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        _audit_schema(cls.schema)
        documented = cls.schema["x-rd72"]["stdlib_validator"]
        if documented["implemented_keywords"] != sorted(VALID_KEYS):
            raise AssertionError("schema keyword list drifted from the stdlib checker")
        if set(documented["ignored_documentation_keywords"]) != DOC_KEYS:
            raise AssertionError("documentation keyword list drifted")
        if documented["package_not_used"] != "jsonschema" or documented["third_party"] != "none":
            raise AssertionError("schema must keep the no-third-party limitation")
        text = AGENT_TOOL.read_text(encoding="utf-8")
        for phrase in (
            "python -B -m tools.design_study road-load --study <existing-study-dir> --format brief",
            SOURCE_COMMIT,
            "buffered flush",
            "f0c44ebf768fd9c2560b4e0b59c9c8907edec80d",
            "output_io",
            "resource_budget",
            "not_checked",
            "receipt_verified",
        ):
            if phrase not in text:
                raise AssertionError(f"AGENT_TOOL.md missing {phrase}")

    def workspace(self) -> Path:
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        return Path(temporary.name)

    def study(self, definition=None, *, forces=None) -> Path:
        return create_study(self.workspace(), definition, forces=forces)

    def replay_fixture(self, study: Path, *, stop_after=None, interrupt: bool = False, mismatch: bool = False):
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
                stdout = stdout.replace("difference=0 ", "difference=0.5 (speed_x_m_s) ").replace("REPRODUCED", "MISMATCH")
            (directory / "stdout.log").write_text(stdout, encoding="utf-8")
            (directory / "stderr.log").write_bytes(b"")
            state = ExecutionStatus.FAILED if mismatch else ExecutionStatus.COMPLETED
            return ProcessReceipt(
                argv, str(directory), environment, state, 123,
                "2026-10-24T00:00:00+00:00", "2026-10-24T00:00:00+00:00",
                0.01, int(mismatch), True, "",
            )

        with (
            patch.object(replay, "file_sha256", return_value=solver_hash),
            patch.object(replay, "run_process", side_effect=fake_process),
            patch("subprocess.Popen", side_effect=AssertionError("unexpected native launch")),
        ):
            return replay.replay_study(study, solver, cancel=cancel)

    def assert_live(self, study: Path, expected_exit: int):
        before = _snapshot(study)
        first = run_brief(study)
        self.assertEqual(first.returncode, expected_exit, first.stderr)
        self.assertEqual(_snapshot(study), before)
        self.assertNotIn(str(study).encode(), first.stdout + first.stderr)
        self.assertFalse((b"argv" in first.stdout) or (b'"environment"' in first.stdout))
        if expected_exit == 2:
            self.assertEqual(first.stdout, b"")
            self.assertTrue(first.stderr.isascii())
            self.assertEqual(first.stderr.count(b"\n"), 1)
            payload = json.loads(first.stderr.decode("ascii"))
            records, rest = _prefix_records(first.stderr, 1)
            self.assertEqual(rest, b"")
            self.assertEqual(json.loads(records[0].decode("ascii")), payload)
            self.assertEqual(set(payload), {"error"})
            self.assertEqual(set(payload["error"]), {"code", "path", "reason"})
            return payload["error"]
        self.assertEqual(first.stderr, b"")
        self.assertTrue(first.stdout.isascii())
        self.assertEqual(first.stdout.count(b"\n"), 1)
        records, rest = _prefix_records(first.stdout, 1)
        self.assertEqual(rest, b"")
        second = run_brief(study)
        self.assertEqual(second.stdout, first.stdout)
        brief = json.loads(first.stdout.decode("ascii"))
        self.assertEqual(json.loads(records[0].decode("ascii")), brief)
        self.assertEqual(validate_against_schema(brief, self.schema), [])
        verdict = read_brief(brief, study)
        self.assertEqual(verdict.action, "use", verdict.reasons)
        self.assertFalse(verdict.full_replay_success)
        self.assertEqual(
            verdict.scenario_preferences,
            tuple((row["scenario_id"], row["preferred"]) for row in brief["comparisons"]),
        )
        return brief

    def test_checker_covers_only_the_documented_keyword_subset(self) -> None:
        tree = ast.parse(Path(__file__).read_text(encoding="utf-8"))
        modules = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules.extend(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                modules.append(node.module.split(".")[0])
        self.assertNotIn("jsonschema", modules)
        self.assertIn("no third-party", Path(__file__).read_text(encoding="utf-8").lower())
        self.assertEqual(self.schema["properties"]["schema"]["const"], SCHEMA_ID)
        self.assertIn("trusted_reader_must_verify", self.schema["x-rd72"])
        self.assertIn("case_to_csv_row", self.schema["x-rd72"]["reference_chains"])
        self.assertIn("scenario_to_baseline_and_two_candidates", self.schema["x-rd72"]["reference_chains"])
        self.assertIn("receipt_to_budget", self.schema["x-rd72"]["reference_chains"])

    def test_complete_no_receipt_brief_matches_plan_index_and_csv_rows(self) -> None:
        study = self.study()
        brief = self.assert_live(study, 0)
        self.assertEqual(brief["schema"], SCHEMA_ID)
        self.assertEqual(brief["units"], UNITS)
        self.assertEqual(brief["scientific_validation"], "unvalidated")
        self.assertEqual(brief["index_numerical_reproduction"], "not_checked")
        self.assertEqual(brief["replay"]["status"], "not_checked")
        self.assertEqual(brief["replay"]["receipts"], [])
        self.assertFalse(brief["replay"]["lock_present"])
        self.assertEqual(brief["study_identity"], load_definition(study / "definition.json").study_identity)
        self.assertEqual(brief["index_sha256"], hashlib.sha256(encoded_index(inspect_study(study))).hexdigest())
        self.assertTrue(brief["record_integrity_complete"])
        self.assertEqual((len(brief["case_evidence"]), len(brief["comparisons"])), (12, 4))
        self.assertTrue(all(row["preferred"] != "unknown" for row in brief["comparisons"]))
        self.assertIn("index-not-reproduced", full_replay_blockers(brief))
        self.assertIn("replay-not-checked", full_replay_blockers(brief))
        self.assertTrue(any(ord(char) > 127 for finding in brief["measurement_findings"] for char in finding["reason"]))
        self.assertFalse((study / "replays").exists())

    def test_missing_partial_inapplicable_and_undeclared_are_exit_one(self) -> None:
        missing_study = self.study()
        missing = next(case for case in inspect_study(missing_study).cases if case.candidate_id == "baseline")
        (missing_study / missing.csv.path).unlink()
        missing_brief = self.assert_live(missing_study, 1)
        self.assertFalse(missing_brief["record_integrity_complete"])
        missing_row = next(row for row in missing_brief["comparisons"] if row["scenario_id"] == missing.scenario_id)
        self.assertEqual(missing_row["preferred"], "unknown")
        self.assertIsInstance(missing_row["unavailable_savings"]["lighter"]["reason"], dict)
        self.assertEqual(missing_brief["case_evidence"][missing.case_id]["record_status"], "missing")
        self.assertEqual(missing_brief["case_evidence"][missing.case_id]["status"], "unknown")
        self.assertIsNone(missing_brief["case_evidence"][missing.case_id]["row_index"])

        partial_study = self.study()
        partial = next(case for case in inspect_study(partial_study).cases if case.candidate_id == "lighter")
        (partial_study / partial.manifest.path).unlink()
        partial_brief = self.assert_live(partial_study, 1)
        partial_case = partial_brief["case_evidence"][partial.case_id]
        self.assertEqual((partial_case["record_status"], partial_case["status"]), ("partial", "partial"))
        self.assertIn("reason", partial_case)
        self.assertIsNone(partial_case["csv_sha256"])

        definition = fixture_definition()
        definition["scenarios"][0]["overrides"]["road-grade"] = definition["baseline"]["road-grade"] | {"value": 0.01}
        grade = self.assert_live(self.study(definition), 1)
        inapplicable = [case for case in grade["case_evidence"].values() if case["status"] == "inapplicable"]
        self.assertTrue(inapplicable)
        self.assertEqual(inapplicable[0]["record_status"], "complete")
        self.assertIsNone(inapplicable[0]["row_index"])
        self.assertEqual(len(inapplicable[0]["csv_sha256"]), 64)
        self.assertIn("reason", inapplicable[0])

        undeclared = fixture_definition()
        undeclared["comparison_groups"][0]["scenario_ids"].remove("s10-10")
        undeclared_brief = self.assert_live(self.study(undeclared), 1)
        self.assertTrue(undeclared_brief["record_integrity_complete"])
        row = next(item for item in undeclared_brief["comparisons"] if item["scenario_id"] == "s10-10")
        self.assertEqual(row["preferred"], "unknown")
        self.assertIsInstance(row["unavailable_savings"]["lower_drag"]["reason"], str)
        self.assertEqual(row["unavailable_savings"]["lower_drag"]["status"], "inapplicable")
        self.assertIn("unknown", {preferred for _, preferred in read_brief(undeclared_brief, None).scenario_preferences})

    def test_reproduced_receipt_coexists_with_static_not_checked(self) -> None:
        study = self.study()
        self.replay_fixture(study)
        brief = self.assert_live(study, 0)
        receipt, = brief["replay"]["receipts"]
        self.assertEqual(brief["replay"]["status"], "receipt_verified")
        self.assertEqual(brief["index_numerical_reproduction"], "not_checked")
        self.assertEqual(brief["scientific_validation"], "unvalidated")
        self.assertEqual(receipt["state"], "reproduced")
        self.assertEqual(receipt["sequences"], list(range(1, 13)))
        self.assertEqual((brief["replay"]["invocations_consumed"], brief["replay"]["invocations_remaining"]), (12, 0))
        blockers = full_replay_blockers(brief)
        self.assertIn("index-not-reproduced", blockers)
        self.assertNotIn("not-one-reproduced-receipt", blockers)
        self.assertIn("not-scientifically-validated", blockers)

    def test_missing_planned_roles_preserve_nulls_and_unknown_preferences(self) -> None:
        for absent in ROLES:
            with self.subTest(absent=absent):
                definition = fixture_definition()
                definition["candidates"] = [item for item in definition["candidates"] if item["id"] != absent]
                group = definition["comparison_groups"][0]
                group["candidate_ids"].remove(absent)
                if absent != "baseline":
                    group["varied_parameters"].remove({"lighter": "mass-kg", "lower_drag": "drag-area-m2"}[absent])
                study = self.study(definition)
                brief = self.assert_live(study, 1)
                self.assertTrue(brief["record_integrity_complete"])
                self.assertEqual(brief["execution"]["status"], "completed")
                self.assertEqual(len(brief["case_evidence"]), 8)
                for row in brief["comparisons"]:
                    self.assertIsNone(row["case_ids"][absent])
                    self.assertEqual(row["preferred"], "unknown")
                    affected = ("lighter", "lower_drag") if absent == "baseline" else (absent,)
                    for role in affected:
                        self.assertIsNone(row["savings_W"][role])
                        self.assertEqual(row["unavailable_savings"][role]["status"], "unknown")
                forged = deepcopy(brief)
                forged["comparisons"][0]["case_ids"][absent] = next(iter(brief["case_evidence"]))
                self.assertEqual(read_brief(forged, study).action, "stop")
                forged = deepcopy(brief)
                row = forged["comparisons"][0]
                row.update(savings_W={"lighter": 1, "lower_drag": 1}, preferred="tie")
                row.pop("unavailable_savings")
                self.assertEqual(validate_against_schema(forged, self.schema), [])
                self.assertIn("missing-role-savings", read_brief(forged, study).reasons)

    def test_partial_execution_and_all_graded_cases_keep_distinct_states(self) -> None:
        study = self.study()
        execution_path = study / "execution.json"
        execution = json.loads(execution_path.read_bytes())
        first = execution["cases"][0]["case_id"]
        execution["status"] = execution["cases"][0]["status"] = "failed"
        execution["cases"][0]["reason"] = "synthetic partial execution"
        execution_path.write_bytes(json.dumps(execution).encode("utf-8"))
        partial = self.assert_live(study, 1)
        case = partial["case_evidence"][first]
        self.assertEqual((case["record_status"], case["status"]), ("partial", "partial"))
        self.assertIsNone(case["row_index"])
        self.assertEqual((len(case["csv_sha256"]), len(case["manifest_sha256"])), (64, 64))
        self.assertEqual(partial["execution"]["status"], "failed")
        self.assertFalse(partial["record_integrity_complete"])
        self.assertTrue(all(item["status"] == "available" for key, item in partial["case_evidence"].items() if key != first))
        self.assertTrue(all(row["preferred"] == "unknown" for row in partial["comparisons"]))
        forged = deepcopy(partial)
        forged["record_integrity_complete"] = True
        forged["execution"]["status"] = "completed"
        verdict = read_brief(forged, study)
        self.assertIn("record-completeness", verdict.reasons)
        self.assertIn("execution-identity", verdict.reasons)
        forged = deepcopy(partial)
        row = forged["comparisons"][-1]
        row.update(savings_W={"lighter": 1, "lower_drag": 1}, preferred="tie")
        row.pop("unavailable_savings")
        self.assertEqual(validate_against_schema(forged, self.schema), [])
        self.assertIn("unavailable-savings", read_brief(forged, study).reasons)

        definition = fixture_definition()
        definition["baseline"]["road-grade"]["value"] = 0.05
        graded = self.assert_live(self.study(definition), 1)
        self.assertTrue(graded["record_integrity_complete"])
        self.assertEqual(graded["execution"]["status"], "completed")
        self.assertEqual(len(graded["case_evidence"]), 12)
        for case in graded["case_evidence"].values():
            self.assertEqual((case["record_status"], case["status"]), ("complete", "inapplicable"))
            self.assertIsNone(case["row_index"])
            self.assertEqual((len(case["csv_sha256"]), len(case["manifest_sha256"])), (64, 64))
        self.assertTrue(all(row["preferred"] == "unknown" for row in graded["comparisons"]))

    def test_bound_reader_rejects_forged_index_and_archive_changes(self) -> None:
        study = self.study()
        self.replay_fixture(study, stop_after=2)
        self.replay_fixture(study)
        brief = self.assert_live(study, 0)
        forged = deepcopy(brief)
        forged["index_sha256"] = "0" * 64
        self.assertEqual(validate_against_schema(forged, self.schema), [])
        self.assertEqual(read_brief(forged).action, "use")
        verdict = read_brief(forged, study)
        self.assertEqual(verdict.action, "stop")
        self.assertIn("index-hash", verdict.reasons)
        self.assertIsNone(verdict.scenario_preferences)

        forged = deepcopy(brief)
        forged["record_integrity_complete"] = False
        self.assertIn("record-completeness", read_brief(forged, study).reasons)
        forged = deepcopy(brief)
        forged["replay"]["lock_present"] = True
        self.assertIn("replay-accounting", read_brief(forged, study).reasons)
        forged = deepcopy(brief)
        forged["case_evidence"][next(iter(forged["case_evidence"]))]["csv_sha256"] = "0" * 64
        self.assertEqual(validate_against_schema(forged, self.schema), [])
        self.assertIn("case-record", read_brief(forged, study).reasons)

        receipt = study / brief["replay"]["receipts"][0]["path"]
        receipt.write_bytes(receipt.read_bytes() + b"\n")
        self.assertEqual(read_brief(brief, study).reasons, ("archive-invalid",))

    def test_mismatch_receipt_stays_verified_without_full_success(self) -> None:
        study = self.study()
        self.replay_fixture(study, mismatch=True)
        brief = self.assert_live(study, 0)
        self.assertEqual(brief["replay"]["status"], "receipt_verified")
        self.assertEqual(brief["replay"]["receipts"][0]["state"], "mismatch")
        self.assertEqual(brief["index_numerical_reproduction"], "not_checked")
        self.assertIn("not-one-reproduced-receipt", full_replay_blockers(brief))

    def test_split_batches_are_not_one_reproduced_receipt(self) -> None:
        study = self.study()
        self.replay_fixture(study, stop_after=2)
        stopped = self.assert_live(study, 0)
        self.assertEqual(stopped["replay"]["status"], "receipt_verified")
        self.assertEqual(stopped["replay"]["receipts"][0]["state"], "unknown")
        self.assertEqual(stopped["replay"]["receipts"][0]["sequences"], [1, 2])
        self.assertEqual((stopped["replay"]["invocations_consumed"], stopped["replay"]["invocations_remaining"]), (2, 10))
        self.replay_fixture(study)
        brief = self.assert_live(study, 0)
        self.assertEqual(len(brief["replay"]["receipts"]), 2)
        self.assertEqual({receipt["state"] for receipt in brief["replay"]["receipts"]}, {"unknown"})
        self.assertEqual(
            {tuple(receipt["sequences"]) for receipt in brief["replay"]["receipts"]},
            {(1, 2), tuple(range(3, 13))},
        )
        self.assertEqual(validate_against_schema(brief, self.schema), [])
        self.assertIn("not-one-reproduced-receipt", full_replay_blockers(brief))
        self.assertEqual(brief["index_numerical_reproduction"], "not_checked")

    def test_interrupt_consumes_a_slot_and_publishes_no_receipt(self) -> None:
        study = self.study()
        with self.assertRaises(KeyboardInterrupt):
            self.replay_fixture(study, interrupt=True)
        brief = self.assert_live(study, 0)
        replay_body = brief["replay"]
        self.assertEqual(replay_body["status"], "not_checked")
        self.assertEqual(replay_body["receipts"], [])
        self.assertEqual((replay_body["invocations_consumed"], replay_body["invocations_remaining"]), (1, 11))
        self.assertTrue(replay_body["lock_present"])
        self.assertEqual(replay_body["unreceipted_sequences"], [1])
        self.assertEqual(replay_body["missing_result_sequences"], [1])
        self.assertIn("open-slots", full_replay_blockers(brief))

    def test_corrupt_csv_and_receipts_exit_two_with_empty_stdout(self) -> None:
        study = self.study()
        record = inspect_study(study).cases[0]
        csv_path = study / record.csv.path
        csv_path.write_bytes(csv_path.read_bytes() + b"\n")
        error = self.assert_live(study, 2)
        self.assertEqual(error["code"], "invalid_input")
        self.assertEqual(error["path"], record.case_id)
        self.assertEqual(error["reason"], "CSV byte/hash mismatch; inspect the case CSV and manifest.")
        self.assertNotIn(str(study), error["path"] + error["reason"])

        hashed = self.study()
        self.replay_fixture(hashed, stop_after=1)
        receipt = next((hashed / "replays").glob("receipt-*.json"))
        receipt.write_bytes(receipt.read_bytes() + b"\n")
        error = self.assert_live(hashed, 2)
        self.assertEqual(error["reason"], "immutable replay receipt filename/hash mismatch")
        self.assertTrue(error["path"].startswith("replays/receipt-"))

        identity = self.study()
        self.replay_fixture(identity, stop_after=1)
        receipt = next((identity / "replays").glob("receipt-*.json"))
        payload = json.loads(receipt.read_bytes())
        payload["study_identity"] = "0" * 64
        data = json.dumps(payload).encode()
        receipt.with_name(f"receipt-{hashlib.sha256(data).hexdigest()}.json").write_bytes(data)
        receipt.unlink()
        error = self.assert_live(identity, 2)
        self.assertEqual(error["reason"], "untrusted replay receipt identity or claim")
        self.assertEqual(error["code"], "invalid_input")

    def test_absent_empty_and_file_studies_are_read_errors(self) -> None:
        study = self.study()
        for label, target in (
            ("missing", study / "NO_SUCH"),
            ("empty", self.workspace() / "empty"),
            ("file", study / "definition.json"),
        ):
            with self.subTest(label=label):
                if label == "empty":
                    target.mkdir()
                error = self.assert_live(target, 2)
                self.assertEqual(error["code"], "input_io")
                self.assertEqual(error["path"], "definition.json")
                self.assertIn("Cannot read", error["reason"])
                self.assertNotIn(str(target), json.dumps(error))

    def test_argument_errors_are_json_on_stderr(self) -> None:
        samples = (
            (["road-load", "--format", "brief"], "the following arguments are required: --study"),
            (["road-load", "--study", "unused", "--format", "xml"], "invalid choice: 'xml'"),
            (["road-load", "--study", "unused", "--format", "brief", "--extra"], "unrecognized arguments: --extra"),
        )
        for args, reason in samples:
            with self.subTest(args=args):
                proc = run_module(args)
                self.assertEqual(proc.returncode, 2)
                self.assertEqual(proc.stdout, b"")
                self.assertNotIn(b"usage:", proc.stderr)
                payload = json.loads(proc.stderr.decode("ascii"))
                records, rest = _prefix_records(proc.stderr, 1)
                self.assertEqual(rest, b"")
                self.assertEqual(json.loads(records[0].decode("ascii")), payload)
                self.assertEqual(payload["error"]["code"], "invalid_input")
                self.assertEqual(payload["error"]["path"], "$arguments")
                self.assertIn(reason, payload["error"]["reason"])

    def _stdio_identity(self) -> tuple:
        return tuple((os.fstat(fd).st_dev, os.fstat(fd).st_ino) for fd in (1, 2))

    def _assert_isolated(self, before: tuple) -> None:
        self.assertEqual(self._stdio_identity(), before)

    def _one_output_io(self, stderr: bytes, *, reason: str | None) -> dict:
        records, rest = _prefix_records(stderr, 1)
        self.assertEqual(rest, b"")
        self.assertEqual(stderr.count(b"output_io"), 1)
        if reason is None:
            payload = json.loads(records[0].decode("ascii"))
            self.assertEqual(payload["error"]["code"], "output_io")
            self.assertEqual(payload["error"]["path"], "$stdout")
            self.assertTrue(payload["error"]["reason"])
            self.assertNotIn("\n", payload["error"]["reason"])
            self.assertNotIn("\r", payload["error"]["reason"])
        else:
            self.assertEqual(records[0], _output_io_body(reason))
            payload = json.loads(records[0].decode("ascii"))
        self.assertNotIn(b"longitudinal-road-load-brief-1", stderr)
        return payload

    def test_buffered_flush_failure_is_not_a_delivered_brief(self) -> None:
        # Proactive flush inside main() raises the tagged write. Finalization may
        # append cleanup and change the process exit; that text is not a second fault.
        study = self.study()
        before = self._stdio_identity()
        proc = self.failing_stdout(study, buffered=True)
        self._assert_isolated(before)
        self.assertNotEqual(proc.returncode, 0)
        self.assertEqual(proc.stdout, b"")
        records, rest = _prefix_records(proc.stderr, 2)
        self.assertEqual(records[0], _output_io_body("rd72-write-failure"))
        self.assertEqual(records[1], b'{"main_returned": 1}')
        self.assertEqual(proc.stderr.count(b"output_io"), 1)
        self.assertNotIn(b"output_io", rest)
        self.assertNotIn(b"longitudinal-road-load-brief-1", proc.stdout + proc.stderr)
        with self.assertRaises(json.JSONDecodeError):
            json.loads(proc.stdout)

    def test_flush_after_main_returns_keeps_stdout_prefix_unconsumed(self) -> None:
        study = self.study()
        delivered = run_brief(study)
        self.assertEqual(delivered.returncode, 0)
        self.assertEqual(delivered.stderr, b"")
        ending = _platform_newline()
        self.assertTrue(delivered.stdout.endswith(ending))
        body = delivered.stdout[:-len(ending)]
        self.assertNotIn(b"\n", body)
        self.assertNotIn(b"\r", body)
        logical = len(body) + len(b"\n")
        self.assertGreater(logical, 1)
        before = self._stdio_identity()
        proc = self.late_flush_stdout(study)
        self._assert_isolated(before)
        self.assertNotEqual(proc.returncode, 0)
        self.assertEqual(proc.stdout, b"")
        self.assertNotEqual(proc.stdout, delivered.stdout)
        records, rest = _prefix_records(proc.stderr, 2)
        self.assertEqual(records[0], b'{"main_returned": 0}')
        self.assertEqual(records[1], json.dumps({"held_prefix_bytes": logical}).encode("ascii"))
        self.assertNotIn(b"output_io", proc.stderr)
        self.assertIn(b"rd72-write-failure", rest)
        self.assertNotIn(b"longitudinal-road-load-brief-1", proc.stderr)
        with self.assertRaises(json.JSONDecodeError):
            json.loads(proc.stdout)

    def test_crlf_and_crcrlf_are_not_platform_output_records(self) -> None:
        # StringIO keeps the logical LF written by print. Subprocess text uses the
        # host newline. Explicit foreign byte sequences are not that record.
        memory = StringIO()
        print("x", file=memory)
        self.assertEqual(memory.getvalue(), "x\n")
        self.assertIsInstance(memory.getvalue(), str)
        body = _output_io_body("rd72-write-failure")
        ending = _platform_newline()
        exact = body + ending
        records, rest = _prefix_records(exact, 1)
        self.assertEqual((records, rest), ([body], b""))
        foreign = [body + item for item in (b"\n", b"\r\n", b"\r\r\n") if body + item != exact]
        self.assertEqual(len(foreign), 2)
        for item in foreign:
            collapsed = item.replace(b"\r\r\n", b"\n").replace(b"\r\n", b"\n")
            self.assertEqual(collapsed, body + b"\n")
            with self.assertRaises(AssertionError):
                _prefix_records(item, 1)

    def _require_one_record(self, blob: bytes) -> bytes:
        records, rest = _prefix_records(blob, 1)
        self.assertEqual(rest, b"")
        return records[0]

    def test_live_records_reject_foreign_missing_mixed_and_suffix_bytes(self) -> None:
        # Real host records stay exact. Simulated CRLF, a missing newline, mixed
        # newlines, a second document, and a suffix are not accepted, even where
        # json.loads succeeds. Schema and the trusted reader still run.
        ending = _platform_newline()
        study = self.study()
        normal = run_brief(study)
        self.assertEqual((normal.returncode, normal.stderr), (0, b""))
        normal_body = self._require_one_record(normal.stdout)
        brief = json.loads(normal_body.decode("ascii"))
        self.assertEqual(validate_against_schema(brief, self.schema), [])
        self.assertEqual(read_brief(brief, study).action, "use")
        self.assertTrue(brief["record_integrity_complete"])
        self.assertTrue(all(row["preferred"] != "unknown" for row in brief["comparisons"]))

        unknown_study = self.study()
        missing = next(case for case in inspect_study(unknown_study).cases if case.candidate_id == "baseline")
        (unknown_study / missing.csv.path).unlink()
        unknown = run_brief(unknown_study)
        self.assertEqual((unknown.returncode, unknown.stderr), (1, b""))
        unknown_body = self._require_one_record(unknown.stdout)
        unknown_brief = json.loads(unknown_body.decode("ascii"))
        self.assertEqual(validate_against_schema(unknown_brief, self.schema), [])
        self.assertEqual(read_brief(unknown_brief, unknown_study).action, "use")
        self.assertFalse(unknown_brief["record_integrity_complete"])
        self.assertIn("unknown", {row["preferred"] for row in unknown_brief["comparisons"]})

        rejected = run_brief(self.workspace() / "absent-study")
        self.assertEqual(rejected.returncode, 2)
        self.assertEqual(rejected.stdout, b"")
        error_body = self._require_one_record(rejected.stderr)
        self.assertEqual(json.loads(error_body.decode("ascii"))["error"]["code"], "input_io")

        exact = normal_body + ending
        self.assertEqual(json.loads(normal_body), json.loads(exact + b" "))
        for label, blob in (
            ("missing-newline", normal_body),
            ("suffix-space", exact + b" "),
            ("two-documents", exact + exact),
            ("interior-newline", normal_body[:1] + b"\n" + normal_body[1:] + ending),
            ("cr-before-ending", normal_body + b"\r" + ending),
        ):
            with self.subTest(label=label):
                with self.assertRaises(AssertionError):
                    self._require_one_record(blob)
        foreign = [normal_body + item for item in (b"\n", b"\r\n", b"\r\r\n") if normal_body + item != exact]
        self.assertGreaterEqual(len(foreign), 2)
        for item in foreign:
            with self.subTest(foreign=item[-4:]):
                self.assertEqual(json.loads(item), brief)
                with self.assertRaises(AssertionError):
                    self._require_one_record(item)

        early = self.failing_stdout(study, buffered=True)
        self.assertNotEqual(early.returncode, 0)
        self.assertEqual(early.stdout, b"")
        early_records, early_rest = _prefix_records(early.stderr, 2)
        self.assertEqual(early_records[0], _output_io_body("rd72-write-failure"))
        self.assertEqual(early_records[1], b'{"main_returned": 1}')
        self.assertEqual(early.stderr.count(b"output_io"), 1)
        self.assertNotIn(b"output_io", early_rest)
        with self.assertRaises(json.JSONDecodeError):
            json.loads(early.stdout)
        late = self.late_flush_stdout(study)
        self.assertNotEqual(late.returncode, 0)
        self.assertEqual(late.stdout, b"")
        late_records, late_rest = _prefix_records(late.stderr, 2)
        self.assertEqual(late_records[0], b'{"main_returned": 0}')
        self.assertNotIn(b"output_io", late.stderr)
        self.assertIn(b"rd72-write-failure", late_rest)
        with self.assertRaises(json.JSONDecodeError):
            json.loads(late.stdout)

    def failing_stdout(self, study: Path, *, buffered: bool) -> subprocess.CompletedProcess:
        # write() raises. The explicit flush inside main() observes a buffered sink immediately.
        script = '''
import io, json, sys
from tools.design_study.cli import main
class FailingRaw(io.RawIOBase):
    def writable(self):
        return True
    def write(self, data):
        raise OSError("rd72-write-failure")
raw = FailingRaw()
buffered = sys.argv.pop(1) == "buffered"
sink = io.BufferedWriter(raw, buffer_size=1024 * 1024) if buffered else raw
sys.stdout = io.TextIOWrapper(sink, encoding="utf-8", write_through=not buffered)
status = main()
if buffered:
    print(json.dumps({"main_returned": status}), file=sys.stderr, flush=True)
sys.exit(status)
'''
        return subprocess.run(
            [sys.executable, "-B", "-c", script, "buffered" if buffered else "unbuffered", *_command(study)[4:]],
            cwd=REPO, env=_environment(), stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
        )

    def late_flush_stdout(self, study: Path) -> subprocess.CompletedProcess:
        # The first flush succeeds and keeps the brief private. The next flush is a real write failure.
        script = '''
import io, json, sys
from tools.design_study.cli import main
class FailingRaw(io.RawIOBase):
    def writable(self):
        return True
    def write(self, data):
        raise OSError("rd72-write-failure")
class HoldThenFail:
    def __init__(self):
        self.parts = []
        self.flushes = 0
    def writable(self):
        return True
    def write(self, data):
        if not isinstance(data, str):
            raise TypeError("expected text")
        self.parts.append(data)
        return len(data)
    def flush(self):
        self.flushes += 1
        if self.flushes > 1:
            FailingRaw().write(b"shutdown")
sink = HoldThenFail()
sys.stdout = sink
status = main()
held = "".join(sink.parts).encode("utf-8")
print(json.dumps({"main_returned": status}), file=sys.stderr, flush=True)
print(json.dumps({"held_prefix_bytes": len(held)}), file=sys.stderr, flush=True)
sys.exit(status)
'''
        return subprocess.run(
            [sys.executable, "-B", "-c", script, *_command(study)[4:]],
            cwd=REPO, env=_environment(), stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
        )

    def test_synchronous_stdout_failure_is_output_io_exit_one(self) -> None:
        study = self.study()
        before = self._stdio_identity()
        proc = self.failing_stdout(study, buffered=False)
        self._assert_isolated(before)
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(proc.stdout, b"")
        self._one_output_io(proc.stderr, reason="rd72-write-failure")
        with self.assertRaises(json.JSONDecodeError):
            json.loads(proc.stdout)

    def _closed_stdout_pipe(
        self, study: Path, *, unbuffered: bool, env: dict[str, str] | None = None,
    ) -> subprocess.CompletedProcess:
        read_end, write_end = os.pipe()
        os.close(read_end)
        try:
            return subprocess.run(
                _command(study, unbuffered=unbuffered),
                cwd=REPO,
                env=_environment() if env is None else env,
                stdout=write_end,
                stderr=subprocess.PIPE,
                check=False,
            )
        finally:
            os.close(write_end)

    def test_unbuffered_closed_stdout_pipe_is_output_io_exit_one(self) -> None:
        study = self.study()
        before = self._stdio_identity()
        proc = self._closed_stdout_pipe(study, unbuffered=True)
        self._assert_isolated(before)
        self.assertEqual(proc.returncode, 1)
        self.assertIsNone(proc.stdout)
        self._one_output_io(proc.stderr, reason=None)

    def test_buffered_closed_stdout_pipe_is_output_io_exit_one(self) -> None:
        study = self.study()
        before = self._stdio_identity()
        if sys.platform != "win32":
            proc = self._closed_stdout_pipe(study, unbuffered=False)
            self._assert_isolated(before)
            self.assertIsNone(proc.stdout)
            # Linux CPython 3.12: the flush inside main() is the final status.
            self.assertEqual(proc.returncode, 1)
            self._one_output_io(proc.stderr, reason=None)
            return
        # Windows CPython 3.12: main() returns 1, then finalization flushes the
        # same buffer and sys.exit changes the process status to 120.
        # stdout was closed before start, so None is not a measured empty buffer.
        default_env = _windows_child_environment(utf8=False)
        errno_text = _windows_errno_22_text()
        encoding = _windows_stdio_encoding(default_env)
        proc = self._closed_stdout_pipe(study, unbuffered=False, env=default_env)
        self._assert_isolated(before)
        self._assert_windows_buffered_closed_pipe(
            proc, encoding=encoding, errno_text=errno_text, main_returned=None,
        )
        before = self._stdio_identity()
        observed = self._observe_buffered_closed_pipe(study, env=default_env)
        self._assert_isolated(before)
        self._assert_windows_buffered_closed_pipe(
            observed, encoding=encoding, errno_text=errno_text, main_returned=1,
        )
        utf8_env = _windows_child_environment(utf8=True)
        before = self._stdio_identity()
        utf8_proc = self._closed_stdout_pipe(study, unbuffered=False, env=utf8_env)
        self._assert_isolated(before)
        self.assertIsNone(utf8_proc.stdout)
        self._assert_windows_buffered_closed_pipe(
            utf8_proc,
            encoding=_windows_stdio_encoding(utf8_env),
            errno_text=errno_text,
            main_returned=None,
        )

    def _assert_windows_closed_pipe_bytes(
        self, stderr: bytes, *, encoding: str, errno_text: str, main_returned: int | None,
    ) -> None:
        expected = _windows_closed_pipe_record(
            encoding=encoding, errno_text=errno_text, main_returned=main_returned,
        )
        self.assertEqual(stderr, expected)

    def _assert_windows_buffered_closed_pipe(
        self, proc: subprocess.CompletedProcess, *, encoding: str, errno_text: str, main_returned: int | None,
    ) -> None:
        self.assertEqual(sys.platform, "win32")
        self.assertEqual(proc.returncode, 120)
        self.assertIsNone(proc.stdout)
        if main_returned is not None:
            self.assertEqual(main_returned, 1)
        self._assert_windows_closed_pipe_bytes(
            proc.stderr, encoding=encoding, errno_text=errno_text, main_returned=main_returned,
        )

    def test_windows_closed_pipe_record_rejects_contaminated_bytes(self) -> None:
        # Published Windows images. They are not this host's locale or linesep.
        errno_text = "Invalid argument"
        reason = '[Errno 22] Invalid argument'
        error = (
            '{"error": {"code": "output_io", "path": "$stdout", "reason": "%s"}}' % reason
        ).encode("ascii")
        marker = b'{"main_returned": 1}'
        final_gbk = b"Exception ignored in: <_io.TextIOWrapper name='<stdout>' mode='w' encoding='gbk'>"
        final_utf8 = b"Exception ignored in: <_io.TextIOWrapper name='<stdout>' mode='w' encoding='utf-8'>"
        oserror = b"OSError: [Errno 22] Invalid argument"
        crlf = b"\r\n"

        def joined(*parts: bytes) -> bytes:
            return crlf.join(parts) + crlf

        gbk_plain = joined(error, final_gbk, oserror)
        gbk_marked = joined(error, marker, final_gbk, oserror)
        utf8_plain = joined(error, final_utf8, oserror)
        utf8_marked = joined(error, marker, final_utf8, oserror)
        accepted = (
            ("gbk-plain", gbk_plain, "gbk", None),
            ("gbk-marked", gbk_marked, "gbk", 1),
            ("utf8-plain", utf8_plain, "utf-8", None),
            ("utf8-marked", utf8_marked, "utf-8", 1),
        )
        for label, blob, encoding, main_returned in accepted:
            with self.subTest(label=label):
                self._assert_windows_closed_pipe_bytes(
                    blob, encoding=encoding, errno_text=errno_text, main_returned=main_returned,
                )
                self.assertNotEqual(blob.replace(crlf, b"\n"), blob)
                self.assertNotEqual(blob.replace(crlf, b"\r\r\n"), blob)

        def other_error(text: str) -> bytes:
            return json.dumps(
                {"error": {"code": "output_io", "path": "$stdout", "reason": text}},
                ensure_ascii=True,
                sort_keys=True,
            ).encode("ascii")

        rejected = {
            "cleanup-mixed-lf-crlf": error + crlf + final_gbk + b"\n" + oserror + crlf,
            "cleanup-crcrlf": error + crlf + final_gbk + b"\r\r\n" + oserror + crlf,
            "all-lf": gbk_plain.replace(crlf, b"\n"),
            "bytes-before-cleanup": gbk_plain.replace(b"Exception ignored", b"\x00Exception ignored", 1),
            "diagnostic-prefix": gbk_plain.replace(
                b"Exception ignored", b"diagnostic-prefix\r\nException ignored", 1,
            ),
            "prefix-before-record": b"Fatal Python error: sink\r\n" + gbk_plain,
            "arbitrary-errno-22": joined(
                other_error("[Errno 22] The parameter is incorrect"),
                final_gbk,
                b"OSError: [Errno 22] The parameter is incorrect",
            ),
            "extra-reason-text": joined(
                other_error("[Errno 22] Invalid argument extra"),
                final_gbk,
                oserror,
            ),
            "extra-outer-field": joined(
                json.dumps(
                    {
                        "error": {
                            "code": "output_io",
                            "path": "$stdout",
                            "reason": reason,
                        },
                        "extra": 1,
                    },
                    ensure_ascii=True,
                    sort_keys=True,
                ).encode("ascii"),
                final_gbk,
                oserror,
            ),
            "extra-inner-field": joined(
                json.dumps(
                    {
                        "error": {
                            "code": "output_io",
                            "extra": 1,
                            "path": "$stdout",
                            "reason": reason,
                        },
                    },
                    ensure_ascii=True,
                    sort_keys=True,
                ).encode("ascii"),
                final_gbk,
                oserror,
            ),
            "bytes-before-marker": gbk_marked.replace(marker, b"xx" + marker, 1),
            "line-after-marker": gbk_marked.replace(
                marker + crlf, marker + crlf + b"diagnostic-prefix" + crlf, 1,
            ),
            "marked-checked-as-plain": gbk_marked,
            "plain-checked-as-marked": gbk_plain,
            "utf8-image-as-gbk": utf8_plain,
        }
        for label, blob in rejected.items():
            with self.subTest(label=label):
                self.assertIn(b"[Errno 22]", blob)
                main_returned = 1 if label in {
                    "bytes-before-marker",
                    "line-after-marker",
                    "plain-checked-as-marked",
                } else None
                encoding = "gbk"
                with self.assertRaises(AssertionError):
                    self._assert_windows_closed_pipe_bytes(
                        blob, encoding=encoding, errno_text=errno_text, main_returned=main_returned,
                    )

    def test_encoding_alias_is_not_the_closed_pipe_label(self) -> None:
        # cp936 and gbk are one codec. The diagnostic keeps only the registry name.
        # The child is a normal pipe, not the closed-pipe failure, and this process
        # does not change locale or its own stdio.
        self.assertEqual(_stdio_encoding_name("cp936"), "gbk")
        self.assertNotEqual("cp936", "gbk")
        self.assertEqual(_stdio_encoding_name("utf-8"), "utf-8")
        env = _environment()
        for key in ("PYTHONIOENCODING", "PYTHONUTF8", "PYTHONUNBUFFERED"):
            env.pop(key, None)
        env["PYTHONIOENCODING"] = "cp936"
        observed = subprocess.run(
            [
                sys.executable,
                "-B",
                "-c",
                "import sys\n"
                "sys.stdout.write(sys.stdout.encoding + '\\n' + sys.stderr.encoding)\n",
            ],
            cwd=REPO,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        self.assertEqual(observed.returncode, 0)
        self.assertEqual(observed.stderr, b"")
        name = _stdio_encoding_name("cp936")
        self.assertEqual(observed.stdout, (name + os.linesep + name).encode("ascii"))
        errno_text = "Invalid argument"
        canonical = _windows_closed_pipe_record(
            encoding=name, errno_text=errno_text, main_returned=None,
        )
        alias = _windows_closed_pipe_record(
            encoding="cp936", errno_text=errno_text, main_returned=None,
        )
        utf8_alias = _windows_closed_pipe_record(
            encoding="utf8", errno_text=errno_text, main_returned=None,
        )
        self.assertNotEqual(alias, canonical)
        self.assertIn(b"encoding='gbk'", canonical)
        self.assertIn(b"encoding='cp936'", alias)
        self.assertNotIn(b"encoding='cp936'", canonical)
        self._assert_windows_closed_pipe_bytes(
            canonical, encoding=name, errno_text=errno_text, main_returned=None,
        )
        with self.assertRaises(AssertionError):
            self._assert_windows_closed_pipe_bytes(
                alias, encoding=name, errno_text=errno_text, main_returned=None,
            )
        with self.assertRaises(AssertionError):
            self._assert_windows_closed_pipe_bytes(
                utf8_alias,
                encoding=_stdio_encoding_name("utf-8"),
                errno_text=errno_text,
                main_returned=None,
            )

    def _observe_buffered_closed_pipe(
        self, study: Path, *, env: dict[str, str] | None = None,
    ) -> subprocess.CompletedProcess:
        # Same closed pipe as the -m command. The label records main()'s return.
        # sys.stdout is the pipe. No hook is installed and no borrowed stream is closed.
        script = (
            "import json, sys\n"
            "from tools.design_study.cli import main\n"
            "status = main()\n"
            "print(json.dumps({'main_returned': status}), file=sys.stderr, flush=True)\n"
            "sys.exit(status)\n"
        )
        read_end, write_end = os.pipe()
        os.close(read_end)
        try:
            return subprocess.run(
                [sys.executable, "-B", "-c", script, *_command(study)[4:]],
                cwd=REPO,
                env=_environment() if env is None else env,
                stdout=write_end,
                stderr=subprocess.PIPE,
                check=False,
            )
        finally:
            os.close(write_end)

    def test_dev_full_is_output_io_when_the_character_device_exists(self) -> None:
        device = Path("/dev/full")
        if not device.exists() or not stat.S_ISCHR(device.stat().st_mode):
            self.skipTest("/dev/full character device is not present; Windows checks this separately")
        study = self.study()
        before = self._stdio_identity()
        sink = os.open(device, os.O_WRONLY)
        try:
            proc = subprocess.run(
                _command(study),
                cwd=REPO,
                env=_environment(),
                stdout=sink,
                stderr=subprocess.PIPE,
                check=False,
            )
        finally:
            os.close(sink)
        self._assert_isolated(before)
        self.assertEqual(proc.returncode, 1)
        self.assertIsNone(proc.stdout)
        reason = str(OSError(errno.ENOSPC, os.strerror(errno.ENOSPC)))
        self._one_output_io(proc.stderr, reason=reason)

    def test_stdout_budget_exits_two_before_any_brief_byte(self) -> None:
        study = self.study()
        stdout, stderr = StringIO(), StringIO()
        with (
            patch("sys.argv", ["design-study", "road-load", "--study", str(study), "--format", "brief"]),
            patch("tools.design_study.record_io.MAX_METADATA_BYTES", 100),
            redirect_stdout(stdout),
            redirect_stderr(stderr),
        ):
            status = main()
        self.assertEqual(status, 2)
        self.assertEqual(stdout.getvalue(), "")
        payload = json.loads(stderr.getvalue())
        self.assertEqual(payload["error"]["code"], "resource_budget")
        self.assertEqual(payload["error"]["path"], "$stdout")
        self.assertEqual(payload["error"]["reason"], "road-load exceeds bounded metadata output")

    def test_index_disagreement_between_summary_and_archive_exits_two(self) -> None:
        study = self.study()
        stale = replace(validate_replay_archive(study), index_sha256="0" * 64)
        stdout, stderr = StringIO(), StringIO()
        with (
            patch("sys.argv", ["design-study", "road-load", "--study", str(study), "--format", "brief"]),
            patch("tools.design_study.road_load_brief.validate_replay_archive", return_value=stale),
            redirect_stdout(stdout),
            redirect_stderr(stderr),
        ):
            status = main()
        self.assertEqual((status, stdout.getvalue()), (2, ""))
        self.assertIn("identity changed", json.loads(stderr.getvalue())["error"]["reason"])

    def test_schema_layer_rejects_version_units_required_fields_and_conditions(self) -> None:
        brief = self.assert_live(self.study(), 0)
        reversal = self.assert_live(
            self.study(sampled_definition([("high", 0.012, 1.225), ("low", 0.010, 1.225)]), forces=_close_forces),
            0,
        )
        self.assertEqual(
            {(finding["status"], finding["recommended_parameter"]) for finding in reversal["measurement_findings"]},
            {("strict_reversal", "rolling-coefficient")},
        )

        def rejected(name, mutate, source=brief) -> None:
            clone = deepcopy(source)
            mutate(clone)
            self.assertTrue(validate_against_schema(clone, self.schema), name)

        mutations = {
            "version": lambda body: body.__setitem__("schema", "longitudinal-road-load-brief-9"),
            "unit-watt": lambda body: body["units"].__setitem__("savings_W", "kW"),
            "unit-dimensionless": lambda body: body["units"].__setitem__("rolling_coefficient", "dimensionless"),
            "unit-speed": lambda body: body["units"].__setitem__("initial_speed_mps", "km/h"),
            "extra-field": lambda body: body.__setitem__("note", "extra"),
            "preferred-fuel": lambda body: body["comparisons"][0].__setitem__("preferred", "fuel"),
            "verified-without-receipts": lambda body: (
                body["replay"].__setitem__("receipts", []),
                body["replay"].__setitem__("status", "receipt_verified"),
            ),
            "available-without-row": lambda body: body["case_evidence"][next(iter(body["case_evidence"]))].__setitem__("row_index", None),
            "index-rewritten": lambda body: body.__setitem__("index_numerical_reproduction", "reproduced"),
            "science-rewritten": lambda body: body.__setitem__("scientific_validation", "validated"),
        }
        for name, mutate in mutations.items():
            with self.subTest(name=name):
                rejected(name, mutate)
        for key in self.schema["required"]:
            with self.subTest(required=key):
                rejected(key, lambda body, key=key: body.pop(key))
        with self.subTest(name="reversal-parameter-cleared"):
            rejected(
                "reversal",
                lambda body: body["measurement_findings"][0].__setitem__("recommended_parameter", None),
                reversal,
            )
        direction = self.assert_live(self.study(), 0)
        direction["measurement_findings"] = [
            finding | {"recommended_parameter": "rolling-coefficient"}
            for finding in direction["measurement_findings"]
            if finding["status"] != "strict_reversal"
        ]
        self.assertTrue(direction["measurement_findings"])
        self.assertTrue(validate_against_schema(direction, self.schema))

    def test_reader_layer_rejects_broken_refs_direction_and_merged_receipts(self) -> None:
        study = self.study()
        self.replay_fixture(study, stop_after=2)
        self.replay_fixture(study)
        brief = self.assert_live(study, 0)
        self.assertEqual(validate_against_schema(brief, self.schema), [])

        broken = deepcopy(brief)
        broken["comparisons"][0]["case_ids"]["baseline"] = "0" * 64
        self.assertEqual(validate_against_schema(broken, self.schema), [])
        broken_verdict = read_brief(broken, study)
        self.assertEqual(broken_verdict.action, "stop")
        self.assertIn("broken-case-ref", broken_verdict.reasons)
        self.assertIsNone(broken_verdict.scenario_preferences)

        flipped = deepcopy(brief)
        row = next(item for item in flipped["comparisons"] if item["savings_W"]["lighter"] != item["savings_W"]["lower_drag"])
        row["preferred"] = "lower_drag" if row["preferred"] == "lighter" else "lighter"
        self.assertEqual(validate_against_schema(flipped, self.schema), [])
        self.assertIn("preferred-direction", read_brief(flipped, study).reasons)

        overlap = deepcopy(brief)
        for receipt in overlap["replay"]["receipts"]:
            receipt["sequences"] = [1, 2]
            receipt["invocations_consumed_at_receipt"] = 2
        self.assertEqual(validate_against_schema(overlap, self.schema), [])
        self.assertIn("replay-overlap", read_brief(overlap).reasons)

        merged = deepcopy(brief)
        digest = "ab" * 32
        merged["replay"]["receipts"] = [{
            "path": f"replays/receipt-{digest}.json",
            "sha256": digest,
            "state": "reproduced",
            "sequences": list(range(1, 13)),
            "invocations_consumed_at_receipt": 12,
        }]
        self.assertEqual(validate_against_schema(merged, self.schema), [])
        merged_verdict = read_brief(merged, study)
        self.assertEqual(merged_verdict.action, "stop")
        self.assertIn("receipt-set", merged_verdict.reasons)
        self.assertIn("index-not-reproduced", full_replay_blockers(merged))
        self.assertNotIn("not-one-reproduced-receipt", full_replay_blockers(merged))

        budget = deepcopy(brief)
        budget["replay"]["invocations_remaining"] += 1
        self.assertEqual(validate_against_schema(budget, self.schema), [])
        self.assertIn("execution-budget", read_brief(budget, study).reasons)

        orphan = deepcopy(brief)
        orphan["measurement_findings"][0]["scenario_ids"] = ["not-a-scenario"]
        self.assertEqual(validate_against_schema(orphan, self.schema), [])
        self.assertIn("finding-scenario", read_brief(orphan).reasons)

    def test_unknown_version_and_units_stop_before_preferences(self) -> None:
        brief = self.assert_live(self.study(), 0)
        renamed = deepcopy(brief)
        renamed["schema"] = "longitudinal-road-load-brief-9"
        self.assertTrue(validate_against_schema(renamed, self.schema))
        verdict = read_brief(renamed, None)
        self.assertEqual(verdict.action, "stop")
        self.assertEqual(verdict.reasons, ("unknown-version",))
        self.assertIsNone(verdict.scenario_preferences)
        self.assertFalse(verdict.full_replay_success)
        scaled = deepcopy(brief)
        scaled["units"]["savings_W"] = "kW"
        unit_verdict = read_brief(scaled, None)
        self.assertEqual(unit_verdict.reasons, ("unit-mismatch",))
        self.assertIsNone(unit_verdict.scenario_preferences)

    def test_noninitial_samples_and_wrong_controls_do_not_support_a_decision(self) -> None:
        study = self.study()
        brief = self.assert_live(study, 0)
        before = _snapshot(study)
        for clear_speed in (False, True):
            with self.subTest(clear_speed=clear_speed):
                forged = deepcopy(brief)
                row = forged["comparisons"][0]
                powers = {}
                for role, case_id in row["case_ids"].items():
                    sample = _data_table((study / forged["scope"]["case_csv_path"].format(case_id=case_id)).read_bytes())[1][1]
                    self.assertGreater(float(sample["time_s"]), 0)
                    powers[role] = -(float(sample["rolling_x_N"]) + float(sample["aero_x_N"])) * float(sample["speed_x_m_s"])
                    forged["case_evidence"][case_id]["row_index"] = 1
                row["savings_W"] = {role: powers["baseline"] - powers[role] for role in ("lighter", "lower_drag")}
                light, drag = row["savings_W"].values()
                row["preferred"] = "lighter" if light > drag else "lower_drag" if light < drag else "tie"
                if clear_speed:
                    row["initial_speed_mps"] = None
                self.assertEqual(forged["index_sha256"], brief["index_sha256"])
                self.assertEqual(validate_against_schema(forged, self.schema), [])
                verdict = read_brief(forged, study)
                self.assertEqual(verdict.action, "stop")
                self.assertIn("case-metric", verdict.reasons)
                self.assertIn("noninitial-sample", verdict.reasons)
                self.assertIsNone(verdict.scenario_preferences)
        for key in ("initial_speed_mps", "rolling_coefficient"):
            for value in (None, brief["comparisons"][0][key] + 0.001):
                with self.subTest(key=key, value=value):
                    forged = deepcopy(brief)
                    forged["comparisons"][0][key] = value
                    self.assertEqual(validate_against_schema(forged, self.schema), [])
                    self.assertIn("scenario-controls", read_brief(forged, study).reasons)
        summary = road_load_summary(study)
        forged = deepcopy(brief)
        row = forged["comparisons"][0]
        row["savings_W"]["lighter"] += 1
        light, drag = row["savings_W"].values()
        row["preferred"] = "lighter" if light > drag else "lower_drag" if light < drag else "tie"
        saving = next(item for item in summary["savings"] if item["scenario_id"] == row["scenario_id"] and item["candidate_id"] == "lighter")
        saving["saving_W"] = row["savings_W"]["lighter"]
        with patch(f"{__name__}.road_load_summary", return_value=summary):
            self.assertIn("savings-vs-row", read_brief(forged, study).reasons)
        self.assertEqual(_snapshot(study), before)

    def test_ineligible_samples_with_correct_hashes_remain_unavailable(self) -> None:
        definition = fixture_definition()
        definition["baseline"]["wind"]["value"] = 2
        study = self.study(definition)
        brief = self.assert_live(study, 1)
        forged = deepcopy(brief)
        for case in forged["case_evidence"].values():
            self.assertEqual(case["record_status"], "complete")
            case.update(status="available", row_index=0)
        for row in forged["comparisons"]:
            powers = {}
            for role, case_id in row["case_ids"].items():
                sample = _data_table((study / forged["scope"]["case_csv_path"].format(case_id=case_id)).read_bytes())[1][0]
                powers[role] = -(float(sample["rolling_x_N"]) + float(sample["aero_x_N"])) * float(sample["speed_x_m_s"])
            row["savings_W"] = {role: powers["baseline"] - powers[role] for role in ("lighter", "lower_drag")}
            light, drag = row["savings_W"].values()
            row["preferred"] = "lighter" if light > drag else "lower_drag" if light < drag else "tie"
            row.pop("unavailable_savings")
        self.assertEqual(validate_against_schema(forged, self.schema), [])
        verdict = read_brief(forged, study)
        self.assertEqual(verdict.action, "stop")
        self.assertIn("case-metric", verdict.reasons)
        self.assertIn("savings-semantics", verdict.reasons)

    def test_missing_keys_stop_before_archive_access(self) -> None:
        brief = self.assert_live(self.study(), 0)
        for container, key in (((), "comparisons"), (("scope",), "csv_columns"),
                               (("case_evidence", next(iter(brief["case_evidence"]))), "row_index"),
                               (("comparisons", 0), "initial_speed_mps"),
                               (("comparisons", 0, "case_ids"), "baseline")):
            forged = deepcopy(brief)
            target = forged
            for part in container:
                target = target[part]
            target.pop(key)
            with patch(f"{__name__}.validate_replay_archive", side_effect=AssertionError("invalid brief reached archive")):
                self.assertEqual(read_brief(forged, Path("unused")).reasons, ("schema-invalid",))

    def test_consistent_crlf_records_keep_the_initial_decisions(self) -> None:
        study = self.study()
        original = self.assert_live(study, 0)
        for case in inspect_study(study).cases:
            csv_path = study / case.csv.path
            csv_path.write_bytes(csv_path.read_bytes().replace(b"\n", b"\r\n"))
            manifest_path = study / case.manifest.path
            manifest = json.loads(manifest_path.read_bytes())
            manifest.update(csv_sha256=hashlib.sha256(csv_path.read_bytes()).hexdigest(), csv_bytes=csv_path.stat().st_size)
            manifest_path.write_bytes(json.dumps(manifest).encode("utf-8"))
        converted = self.assert_live(study, 0)
        self.assertNotEqual(converted["index_sha256"], original["index_sha256"])
        self.assertEqual(converted["comparisons"], original["comparisons"])

    def test_large_replay_counters_do_not_expand_ranges(self) -> None:
        brief = self.assert_live(self.study(), 0)
        huge = 10 ** 1000
        for variant in ("wide-receipt", "huge-count", "sparse-unreceipted", "out-of-range-missing"):
            with self.subTest(variant=variant):
                forged = deepcopy(brief)
                replay_body = forged["replay"]
                if variant == "out-of-range-missing":
                    replay_body["missing_result_sequences"] = [huge]
                else:
                    replay_body["invocations_consumed"] = huge
                    if variant == "sparse-unreceipted":
                        replay_body["unreceipted_sequences"] = [1, huge]
                    elif variant == "wide-receipt":
                        digest = "ab" * 32
                        replay_body.update(status="receipt_verified", receipts=[{
                            "path": f"replays/receipt-{digest}.json", "sha256": digest, "state": "unknown",
                            "sequences": [1, huge], "invocations_consumed_at_receipt": huge,
                        }])
                self.assertEqual(validate_against_schema(forged, self.schema), [])
                with patch(f"{__name__}.range", create=True, side_effect=AssertionError("counter-driven allocation")):
                    verdict = read_brief(forged)
                self.assertEqual(verdict.action, "stop")
                self.assertIn("replay-coverage", verdict.reasons)
                self.assertIsNone(verdict.scenario_preferences)

    def test_findings_bind_decisions_controls_scenarios_and_multiplicity(self) -> None:
        definition = fixture_definition()
        first_speed = definition["scenarios"][0]["overrides"]["initial-speed"]["value"]

        def forces(options):
            return _close_forces(options) if float(options["initial-speed"]) == first_speed else physical_forces(options)

        study = self.study(definition, forces=forces)
        brief = self.assert_live(study, 0)
        self.assertEqual(len(brief["measurement_findings"]), 2)
        self.assertEqual({finding["status"] for finding in brief["measurement_findings"]}, {"strict_reversal", "same_direction"})
        for variant in ("wrong-decision", "absent", "omit-one", "duplicate", "swap-scenarios",
                        "wrong-speed", "wrong-group", "wrong-differing-inputs"):
            with self.subTest(variant=variant):
                forged = deepcopy(brief)
                findings = forged["measurement_findings"]
                if variant == "wrong-decision":
                    for key in ("status", "recommended_parameter", "reason"):
                        findings[0][key], findings[1][key] = findings[1][key], findings[0][key]
                elif variant == "absent":
                    forged["measurement_findings"] = []
                elif variant == "omit-one":
                    findings.pop()
                elif variant == "duplicate":
                    findings[0] = deepcopy(findings[1])
                elif variant == "swap-scenarios":
                    findings[0]["scenario_ids"], findings[1]["scenario_ids"] = findings[1]["scenario_ids"], findings[0]["scenario_ids"]
                elif variant == "wrong-speed":
                    findings[0]["initial_speed_mps"] += 1
                elif variant == "wrong-group":
                    findings[0]["comparison_group_id"] = "other"
                else:
                    findings[0]["differing_inputs"] = ["baseline.wind"]
                self.assertEqual(validate_against_schema(forged, self.schema), [])
                verdict = read_brief(forged, study)
                self.assertEqual(verdict.action, "stop")
                self.assertIn("findings-semantics", verdict.reasons)
                self.assertIsNone(verdict.scenario_preferences)
        reworded = deepcopy(brief)
        reworded["measurement_findings"].reverse()
        for finding in reworded["measurement_findings"]:
            finding["reason"] = "Updated explanation; the structured claim is unchanged."
        self.assertEqual(read_brief(reworded, study).action, "use")

    def test_mixed_controls_keep_null_recommendation(self) -> None:
        points = [("air", 0.0101, 1.100), ("same", 0.0101, 1.225), ("low", 0.010, 1.225)]
        brief = self.assert_live(self.study(sampled_definition(points), forces=physical_forces), 0)
        findings = {finding["status"]: finding for finding in brief["measurement_findings"]}
        self.assertEqual(set(findings), {"mixed_inputs", "same_direction", "insufficient_evidence"})
        self.assertTrue(all(finding["recommended_parameter"] is None for finding in findings.values()))
        self.assertTrue(findings["mixed_inputs"]["differing_inputs"])


if __name__ == "__main__":
    unittest.main()
