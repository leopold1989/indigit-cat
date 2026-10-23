from dataclasses import asdict, dataclass, fields as dataclass_fields
import json
from pathlib import Path, PureWindowsPath
from typing import assert_never

from .build_receipt import _hex
from .definition import load_definition
from .errors import ErrorCode, StudyError
from .execution import ENVIRONMENT_KEYS, _argv, reserve_budget
from .json_input import JsonObject, JsonValue, array, boolean, canonical, enum_value, fields, number, text
from .planning import make_plan
from .record_io import MAX_METADATA_BYTES, artifact, document, integer, local_path
from .record_types import Artifact
from .result_types import CaseExecution, ExecutionReceipt, ExecutionStatus, ProcessReceipt
from .schema import StudyCase, StudyDefinition, StudyPlan


@dataclass(frozen=True, slots=True)
class CaseEvidence:
    status: ExecutionStatus
    csv: str
    manifest: str
    reason: str
    started: bool


@dataclass(frozen=True, slots=True)
class ExecutionEvidence:
    definition: StudyDefinition
    plan: StudyPlan
    definition_file: Artifact
    plan_file: Artifact
    execution_file: Artifact
    build_file: Artifact
    start_file: Artifact
    status: ExecutionStatus
    solver_sha256: str
    cases: tuple[CaseEvidence, ...]


def _same(received: JsonValue, expected: JsonValue, path: str) -> None:
    normalized = json.loads(json.dumps(expected), parse_int=float, parse_float=float)
    if canonical(received) != canonical(normalized):
        raise StudyError(ErrorCode.INPUT, path, "frozen evidence differs from reconstructed plan")


def _environment(raw: JsonValue, path: str) -> tuple[tuple[str, str], ...]:
    result: list[tuple[str, str]] = []
    for value in array(raw, path, len(ENVIRONMENT_KEYS)):
        pair = array(value, path, 2)
        if len(pair) != 2:
            raise StudyError(ErrorCode.INPUT, path, "environment pair required")
        key, content = (text(item, path, 4096) for item in pair)
        if key not in ENVIRONMENT_KEYS or key in dict(result):
            raise StudyError(ErrorCode.INPUT, path, "unknown/duplicate recorded environment field")
        result.append((key, content))
    return tuple(result)


def _case(root: Path, raw: JsonValue, planned: StudyCase, plan: StudyPlan, solver: str, environment: JsonObject) -> CaseEvidence:
    path = "execution.cases." + planned.case_id
    record = fields(raw, tuple(field.name for field in dataclass_fields(CaseExecution)), path)
    if record["case_id"] != planned.case_id:
        raise StudyError(ErrorCode.INPUT, path, "case identity/order mismatch")
    status = enum_value(record["status"], ExecutionStatus, path + ".status")
    reason = record["reason"]
    match reason:
        case str():
            pass
        case float() | bool() | None | list() | dict():
            raise StudyError(ErrorCode.INPUT, path + ".reason", "diagnostic string required")
        case unreachable:
            assert_never(unreachable)
    paths: dict[str, str] = {}
    for key, filename in (("csv", "result.csv"), ("manifest", "result.csv.manifest.json"),
                          ("stdout", "stdout.log"), ("stderr", "stderr.log")):
        relative = text(record[key], path + "." + key, 4096)
        local_path(root, relative)
        if relative != "cases/" + planned.case_id + "/" + filename:
            raise StudyError(ErrorCode.INPUT, path + "." + key, "planned case-local artifact path required")
        paths[key] = relative
    started = False
    if record["process"] is not None:
        process = fields(record["process"], tuple(field.name for field in dataclass_fields(ProcessReceipt)), path + ".process")
        args = tuple(text(arg, path + ".argv", 4096) for arg in array(process["argv"], path + ".argv", 64))
        if args != _argv(Path(solver), plan, planned):
            raise StudyError(ErrorCode.INPUT, path + ".argv", "recorded native argv differs from planned invocation")
        cwd = PureWindowsPath(text(process["cwd"], path + ".cwd", 4096))
        if cwd.name != planned.case_id or cwd.parent.name != "cases":
            raise StudyError(ErrorCode.INPUT, path + ".cwd", "recorded case directory identity differs")
        if dict(_environment(process["environment"], path + ".environment")) != environment:
            raise StudyError(ErrorCode.INPUT, path, "process environment differs from frozen execution start")
        process_status = enum_value(process["status"], ExecutionStatus, path + ".process.status")
        reaped = boolean(process["reaped"], path + ".process.reaped")
        if process["pid"] is not None:
            started = True
            if integer(process["pid"], path + ".pid", 4294967295) == 0:
                raise StudyError(ErrorCode.INPUT, path, "positive started-process PID required")
        if process["exit_code"] is not None:
            number(process["exit_code"], path + ".exit_code")
        if number(process["elapsed_s"], path + ".elapsed_s") < 0:
            raise StudyError(ErrorCode.INPUT, path, "nonnegative process wall time required")
        if status == ExecutionStatus.COMPLETED and (process_status != ExecutionStatus.COMPLETED or
                                                   process["exit_code"] != 0.0 or not reaped or process["pid"] is None):
            raise StudyError(ErrorCode.INPUT, path, "completed case lacks successful reaped native process")
    elif status == ExecutionStatus.COMPLETED:
        raise StudyError(ErrorCode.MISSING, path, "completed case has no process receipt")
    return CaseEvidence(status, paths["csv"], paths["manifest"], reason, started)


def load_evidence(root: Path) -> ExecutionEvidence:
    from .cli import plan_document

    names = ("definition.json", "plan.json", "execution.json", "build-receipt.json", "execution-start.json")
    files = tuple(artifact(root, name, MAX_METADATA_BYTES) for name in names)
    definition = load_definition(local_path(root, "definition.json"))
    plan = make_plan(definition)
    _same(document(root, "plan.json"), json.loads(plan_document(plan)), "plan.json")
    execution = fields(document(root, "execution.json"), tuple(field.name for field in dataclass_fields(ExecutionReceipt)), "execution")
    start = document(root, "execution-start.json")
    build = document(root, "build-receipt.json")
    if execution["schema"] != "longitudinal-design-execution-1" or start.get("schema") != "longitudinal-execution-start-1":
        raise StudyError(ErrorCode.SCHEMA, "execution.schema", "unsupported execution schema")
    if execution["study_identity"] != definition.study_identity or start.get("study_identity") != definition.study_identity:
        raise StudyError(ErrorCode.INPUT, "execution.study_identity", "definition/execution identity mismatch")
    if execution["build_receipt_sha256"] != files[3].sha256:
        raise StudyError(ErrorCode.INPUT, "execution.build_receipt_sha256", "archived build receipt bytes differ")
    for key, length in (("solver_sha256", 64), ("source_commit", 40), ("source_tree", 40)):
        value = _hex(text(execution[key], "execution." + key), length, "execution." + key)
        if build.get(key) != value:
            raise StudyError(ErrorCode.INPUT, "execution." + key, "archived build identity differs")
    if start.get("solver_sha256") != execution["solver_sha256"] or start.get("solver") != execution["solver"]:
        raise StudyError(ErrorCode.INPUT, "execution.solver", "solver identity differs from execution start")
    reservation = reserve_budget(plan)
    _same(execution["reservation"], asdict(reservation), "execution.reservation")
    _same(start.get("reservation"), asdict(reservation), "execution-start.reservation")
    _same(start.get("limits"), asdict(plan.limits), "execution-start.limits")
    if (integer(execution["replay_invocations_remaining"], "execution.replay_invocations_remaining", 400) != len(plan.cases)
            or number(execution["replay_wall_s_remaining"], "execution.replay_wall_s_remaining") != reservation.replay_wall_s):
        raise StudyError(ErrorCode.BUDGET, "execution", "frozen replay reservation differs")
    for record in (execution, start):
        if record.get("scientific_validation") != "unvalidated":
            raise StudyError(ErrorCode.INPUT, "execution.scientific_validation", "unsupported scientific claim")
    state = enum_value(execution["status"], ExecutionStatus, "execution.status")
    environment = object_at_environment(start.get("environment"))
    raw_cases = array(execution["cases"], "execution.cases", 400)
    if len(raw_cases) != len(plan.cases):
        raise StudyError(ErrorCode.INPUT, "execution.cases", "case count mismatch")
    cases = tuple(_case(root, raw, case, plan, text(execution["solver"], "execution.solver", 4096), environment)
                  for raw, case in zip(raw_cases, plan.cases, strict=True))
    if len(cases) != len(plan.cases) or (state == ExecutionStatus.COMPLETED and any(case.status != state for case in cases)):
        raise StudyError(ErrorCode.INPUT, "execution.cases", "case count/state mismatch")
    if integer(execution["invocations_started"], "execution.invocations_started", len(plan.cases)) != sum(case.started for case in cases):
        raise StudyError(ErrorCode.INPUT, "execution.invocations_started", "started-process count differs from case receipts")
    for file in files:
        if artifact(root, file.path, MAX_METADATA_BYTES) != file:
            raise StudyError(ErrorCode.INPUT, file.path, "source bytes changed during inspection")
    return ExecutionEvidence(definition, plan, files[0], files[1], files[2], files[3], files[4], state,
                             text(execution["solver_sha256"], "execution.solver_sha256"), cases)


def object_at_environment(raw: JsonValue) -> JsonObject:
    from .json_input import object_at

    record = object_at(raw, "execution-start.environment")
    for key, value in record.items():
        if key not in ENVIRONMENT_KEYS:
            raise StudyError(ErrorCode.INPUT, "execution-start.environment", "unknown environment key")
        text(value, "execution-start.environment." + key, 4096)
    return record
