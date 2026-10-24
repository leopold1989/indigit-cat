from dataclasses import fields as dataclass_fields
from pathlib import Path
from typing import assert_never

from .build_receipt import _hex
from .errors import ErrorCode, StudyError
from .execution_evidence import _environment
from .json_input import JsonObject, JsonValue, array, boolean, enum_value, fields, number, object_at, text
from .record_io import document, integer
from .result_types import ExecutionStatus, ProcessReceipt


def strings(raw: JsonValue, path: str) -> tuple[str, ...]:
    return tuple(text(value, path, 4096) for value in array(raw, path, 64))


def archived_binding(raw: JsonValue, path: str) -> None:
    record = fields(raw, ("path", "sha256"), path)
    text(record["path"], path + ".path", 4096)
    _hex(text(record["sha256"], path + ".sha256"), 64, path)


def diagnostic(raw: JsonValue, path: str) -> str:
    match raw:
        case str() as value:
            return value
        case float() | bool() | None | list() | dict():
            raise StudyError(ErrorCode.INPUT, path, "diagnostic text required")
        case unreachable:
            assert_never(unreachable)


def validate_process(raw: JsonValue, path: str, *, replay: bool = False) -> None:
    record = fields(raw, tuple(field.name for field in dataclass_fields(ProcessReceipt)), path)
    if not strings(record["argv"], path + ".argv"):
        raise StudyError(ErrorCode.INPUT, path, "nonempty historical argv required")
    for name in ("cwd", "started_at", "ended_at"):
        text(record[name], path + "." + name, 4096)
    environment = array(record["environment"], path + ".environment", 9)
    retained: list[JsonValue] = []
    temporary = 0
    for value in environment:
        pair = array(value, path + ".environment", 2)
        if replay and len(pair) == 2 and pair[0] == "TMPDIR":
            text(pair[1], path + ".TMPDIR", 4096)
            temporary += 1
        else:
            retained.append(value)
    if temporary > 1:
        raise StudyError(ErrorCode.INPUT, path, "duplicate replay TMPDIR")
    _environment(retained, path + ".environment")
    enum_value(record["status"], ExecutionStatus, path + ".status")
    boolean(record["reaped"], path + ".reaped")
    if record["pid"] is not None:
        integer(record["pid"], path + ".pid", 4294967295)
    if record["exit_code"] is not None:
        number(record["exit_code"], path + ".exit_code")
    if number(record["elapsed_s"], path + ".elapsed_s") < 0:
        raise StudyError(ErrorCode.INPUT, path, "nonnegative recorded duration required")
    diagnostic(record["reason"], path + ".reason")


def validate_archive(root: Path) -> None:
    build = fields(document(root, "build-receipt.json"),
                   ("schema", "source_root", "source_commit", "source_tree", "solver_sha256", "build_directory",
                    "commands", "tools", "artifacts", "invocation_record", "provenance"), "build")
    if build["schema"] != "vehicle-cli-build-receipt-1" or build["provenance"] != "operator_record_not_attestation":
        raise StudyError(ErrorCode.SCHEMA, "build", "known operator build receipt required; archived paths remain inert")
    for name in ("source_root", "build_directory"):
        text(build[name], "build." + name, 4096)
    for name, length in (("source_commit", 40), ("source_tree", 40), ("solver_sha256", 64)):
        _hex(text(build[name], "build." + name), length, "build." + name)
    archived_binding(build["invocation_record"], "build.invocation_record")
    for value in array(build["artifacts"], "build.artifacts"):
        archived_binding(value, "build.artifacts")
    phases: set[str] = set()
    for value in array(build["commands"], "build.commands", 2):
        command = fields(value, ("phase", "argv", "cwd", "result"), "build.commands")
        phase = text(command["phase"], "build.commands.phase")
        if phase not in {"configure", "build"} or phase in phases or not strings(command["argv"], "build.commands.argv"):
            raise StudyError(ErrorCode.INPUT, "build.commands", "unique configure/build historical invocations required")
        phases.add(phase)
        text(command["cwd"], "build.commands.cwd", 4096)
        archived_binding(command["result"], "build.commands.result")
    if phases != {"configure", "build"}:
        raise StudyError(ErrorCode.MISSING, "build.commands", "configure/build records required")
    names: set[str] = set()
    for value in array(build["tools"], "build.tools"):
        tool = fields(value, ("name", "version", "path", "sha256", "measurement"), "build.tools")
        name = text(tool["name"], "build.tools.name")
        if name in names or tool["measurement"] != "current_measurement":
            raise StudyError(ErrorCode.INPUT, "build.tools", "unique bounded current tool measurements required")
        names.add(name)
        text(tool["version"], "build.tools.version")
        archived_binding({key: tool[key] for key in ("path", "sha256")}, "build.tools")
    if not {"cmake", "ninja", "cxx"}.issubset(names):
        raise StudyError(ErrorCode.MISSING, "build.tools", "recorded tool identities missing")
    start = fields(document(root, "execution-start.json"),
                   ("schema", "study_identity", "started_at", "reservation", "environment", "solver", "solver_sha256",
                    "metadata_reserve_bytes", "max_log_bytes_per_invocation", "limits", "scientific_validation"), "execution-start")
    text(start["started_at"], "execution-start.started_at")
    integer(start["metadata_reserve_bytes"], "execution-start.metadata_reserve_bytes", 2147483648)
    if start["max_log_bytes_per_invocation"] != 1048576.0:
        raise StudyError(ErrorCode.BUDGET, "execution-start.max_log_bytes_per_invocation", "known bounded log limit required")
    execution: JsonObject = document(root, "execution.json")
    for case in array(execution["cases"], "execution.cases", 400):
        record = object_at(case, "execution.case")
        prefix = "cases/" + text(record["case_id"], "case_id")
        if document(root, prefix + "/execution.json") != record:
            raise StudyError(ErrorCode.INPUT, prefix, "per-case execution receipt differs from frozen execution")
        intent = fields(document(root, prefix + "/intent.json"), ("case_id", "argv", "cwd", "wall_s"), prefix + "/intent.json")
        process = record["process"]
        if process is not None:
            validate_process(process, "execution.case.process")
            receipt = object_at(process, "execution.case.process")
            if (intent["case_id"] != record["case_id"] or intent["argv"] != receipt["argv"] or
                    intent["cwd"] != receipt["cwd"] or not 0 < number(intent["wall_s"], prefix + ".wall_s") <=
                    number(object_at(start["reservation"], "reservation")["invocation_timeout_s"], "invocation_timeout_s")):
                raise StudyError(ErrorCode.INPUT, prefix, "native intent differs from process or bounded reservation")
