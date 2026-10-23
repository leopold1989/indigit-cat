"""Check local operator build evidence as data; never execute recorded build commands."""

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from typing import Final, assert_never

from .errors import ErrorCode, StudyError
from .json_input import JsonObject, JsonValue, array, canonical, fields, number, object_at, read_json, text

NATIVE_PATHS: Final = ("src", "include", "adapters", "CMakeLists.txt", "cmake", "CMakePresets.json")


@dataclass(frozen=True, slots=True)
class BuildIdentity:
    solver_sha256: str
    receipt_sha256: str
    source_commit: str
    source_tree: str
    canonical_receipt: str


@dataclass(frozen=True, slots=True)
class OriginalInvocation:
    argv: tuple[str, ...]
    result: Path
    result_sha256: str | None


def file_sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _hex(value: str, length: int, path: str) -> str:
    if re.fullmatch("[0-9a-f]{" + str(length) + "}", value) is None:
        raise StudyError(ErrorCode.INPUT, path, "lowercase hexadecimal identity required")
    return value


def _artifact(raw: JsonValue, path: str) -> Path:
    record = fields(raw, ("path", "sha256"), path)
    location = Path(text(record["path"], path + ".path", 4096))
    expected = _hex(text(record["sha256"], path + ".sha256"), 64, path)
    if (not location.is_absolute() or not location.is_file() or location.stat().st_size > 67108864
            or file_sha256(location) != expected):
        raise StudyError(ErrorCode.INPUT, path, "absolute existing artifact with matching SHA256 required")
    return location.resolve()


def _git(root: Path, *arguments: str) -> str:
    executable = shutil.which("git")
    if executable is None:
        raise StudyError(ErrorCode.MISSING, "$build.source", "verified Git tool is required for source checks")
    environment = {key: value for key, value in os.environ.items() if not key.upper().startswith("GIT_")}
    try:
        result = subprocess.run([executable, "--no-optional-locks", "-C", str(root), *arguments],
                                env=environment, stdin=subprocess.DEVNULL, capture_output=True, timeout=10, check=False)
    except subprocess.TimeoutExpired as error:
        raise StudyError(ErrorCode.INPUT, "$build.source", "local source check timed out") from error
    if result.returncode or len(result.stdout) > 4096:
        raise StudyError(ErrorCode.INPUT, "$build.source", "local native source does not match build source identity")
    return result.stdout.decode("utf-8", errors="strict").strip()


def _unique(items: list[tuple[str, JsonValue]]) -> JsonObject:
    result: JsonObject = {}
    for key, value in items:
        if key in result:
            raise StudyError(ErrorCode.DUPLICATE, "$.commands.result." + key, "duplicate result key")
        result[key] = value
    return result


def _build_result(path: Path) -> None:
    with path.open("rb") as stream:
        data = stream.read(262145)
    if len(data) > 262144:
        raise StudyError(ErrorCode.BUDGET, "$.commands.result", "build result exceeds 256 KiB")
    try:
        raw: JsonValue = json.loads(data, object_pairs_hook=_unique, parse_int=float,
                                    parse_float=float, parse_constant=float)
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as error:
        raise StudyError(ErrorCode.JSON, "$.commands.result", str(error)) from error
    result = fields(raw, ("exitCode", "stdout", "stderr", "timedOut"), "$.commands.result")
    if number(result["exitCode"], "$.commands.result.exitCode") != 0 or result["timedOut"] is not False:
        raise StudyError(ErrorCode.INPUT, "$.commands.result", "successful actual build/configure record required")
    for field in ("stdout", "stderr"):
        match result[field]:
            case str():
                continue
            case float() | bool() | None | list() | dict():
                raise StudyError(ErrorCode.INPUT, "$.commands.result." + field, "string required")
            case unreachable:
                assert_never(unreachable)


def _load_build_receipt(path: Path, solver: Path) -> BuildIdentity:
    raw = read_json(path)
    record = fields(raw, ("schema", "source_root", "source_commit", "source_tree", "solver_sha256",
                          "build_directory", "commands", "tools", "artifacts", "invocation_record", "provenance"), "$")
    if text(record["schema"], "$.schema") != "vehicle-cli-build-receipt-1":
        raise StudyError(ErrorCode.SCHEMA, "$.schema", "unsupported build receipt schema")
    if text(record["provenance"], "$.provenance") != "operator_record_not_attestation":
        raise StudyError(ErrorCode.INPUT, "$.provenance", "operator provenance must be explicit")
    root = Path(text(record["source_root"], "$.source_root", 4096)).resolve()
    if Path(_git(root, "rev-parse", "--show-toplevel")).resolve() != root:
        raise StudyError(ErrorCode.INPUT, "$.source_root", "explicit source root must be an actual Git working-tree root")
    commit = _hex(text(record["source_commit"], "$.source_commit"), 40, "$.source_commit")
    tree = _hex(text(record["source_tree"], "$.source_tree"), 40, "$.source_tree")
    if _git(root, "rev-parse", commit + "^{tree}") != tree:
        raise StudyError(ErrorCode.INPUT, "$.source_tree", "commit/tree mismatch in actual Git objects")
    _git(root, "diff", "--no-ext-diff", "--no-textconv", "--quiet", commit, "--", *NATIVE_PATHS)
    if _git(root, "ls-files", "--others", "--exclude-standard", "--", *NATIVE_PATHS):
        raise StudyError(ErrorCode.INPUT, "$build.source", "untracked native build inputs are not receipted")
    expected = _hex(text(record["solver_sha256"], "$.solver_sha256"), 64, "$.solver_sha256")
    if solver.name.lower() not in {"vehicle_cli", "vehicle_cli.exe"} or not solver.is_file():
        raise StudyError(ErrorCode.INPUT, "$arguments.--solver", "explicit trusted native vehicle_cli file required")
    if file_sha256(solver) != expected:
        raise StudyError(ErrorCode.INPUT, "$.solver_sha256", "solver SHA256 differs from build receipt")
    build = Path(text(record["build_directory"], "$.build_directory", 4096)).resolve()
    if not build.is_relative_to(root):
        raise StudyError(ErrorCode.INPUT, "$.build_directory", "original build must belong to the explicit source root")
    artifacts = {_artifact(item, f"$.artifacts[{i}]") for i, item in enumerate(array(record["artifacts"], "$.artifacts"))}
    original_solver = build / solver.name
    if not {build / "CMakeCache.txt", build / "build.ninja", original_solver}.issubset(artifacts):
        raise StudyError(ErrorCode.MISSING, "$.artifacts", "original solver, CMakeCache.txt and build.ninja evidence required")
    if file_sha256(original_solver) != expected:
        raise StudyError(ErrorCode.INPUT, "$.solver_sha256", "original build binary differs from explicit solver identity")
    cache = (build / "CMakeCache.txt").read_text(encoding="utf-8")
    if "CMAKE_HOME_DIRECTORY:INTERNAL=" + root.as_posix() not in cache:
        raise StudyError(ErrorCode.INPUT, "$.build_directory", "CMakeCache source directory mismatch")
    names: set[str] = set()
    for i, item in enumerate(array(record["tools"], "$.tools")):
        tool = fields(item, ("name", "version", "path", "sha256", "measurement"), f"$.tools[{i}]")
        name = text(tool["name"], "$.tools.name")
        if name in names:
            raise StudyError(ErrorCode.INPUT, "$.tools", "duplicate tool name")
        names.add(name)
        text(tool["version"], "$.tools.version")
        if text(tool["measurement"], "$.tools.measurement") != "current_measurement":
            raise StudyError(ErrorCode.INPUT, "$.tools.measurement", "tool hashes are measured now, not historically attested")
        _artifact({"path": tool["path"], "sha256": tool["sha256"]}, f"$.tools[{i}]")
    if not {"cmake", "ninja", "cxx"}.issubset(names):
        raise StudyError(ErrorCode.MISSING, "$.tools", "cmake, ninja and cxx identities required")
    invocation_path = _artifact(record["invocation_record"], "$.invocation_record")
    invocations = object_at(read_json(invocation_path), "$.invocation_record")
    if invocations.get("source_commit") != commit or invocations.get("source_tree") != tree:
        raise StudyError(ErrorCode.INPUT, "$.invocation_record", "original invocation source identity mismatch")
    actual: dict[str, OriginalInvocation] = {}
    for entry in array(invocations.get("resolved_argv"), "$.invocation_record.resolved_argv"):
        call = object_at(entry, "$.invocation_record.resolved_argv")
        phase = text(call.get("phase"), "$.invocation_record.phase")
        if phase in actual:
            raise StudyError(ErrorCode.INPUT, "$.invocation_record", "duplicate original phase")
        result_reference = Path(text(call.get("result"), "$.invocation_record.result", 4096))
        original_result = (invocation_path.parent / result_reference).resolve()
        if result_reference.anchor or not original_result.is_relative_to(invocation_path.parent):
            raise StudyError(ErrorCode.INPUT, "$.invocation_record.result", "relative result within invocation record directory required")
        result_hash = (_hex(text(call["result_sha256"], "$.invocation_record.result_sha256"), 64,
                            "$.invocation_record.result_sha256") if "result_sha256" in call else None)
        actual[phase] = OriginalInvocation(tuple(text(arg, "$.invocation_record.argv", 4096)
                                                 for arg in array(call.get("argv"), "$.invocation_record.argv", 64)),
                                           original_result, result_hash)
    phases: set[str] = set()
    for i, item in enumerate(array(record["commands"], "$.commands")):
        command = fields(item, ("phase", "argv", "cwd", "result"), f"$.commands[{i}]")
        phase = text(command["phase"], "$.commands.phase")
        if phase in phases or phase not in {"configure", "build"}:
            raise StudyError(ErrorCode.INPUT, "$.commands.phase", "one configure and one build required")
        phases.add(phase)
        argv = tuple(text(arg, "$.commands.argv", 4096) for arg in array(command["argv"], "$.commands.argv", 64))
        if not argv or Path(text(command["cwd"], "$.commands.cwd", 4096)).resolve() != root:
            raise StudyError(ErrorCode.INPUT, "$.commands", "nonempty recorded argv and matching source cwd required")
        invocation = actual.get(phase)
        if invocation is None or invocation.argv != argv:
            raise StudyError(ErrorCode.INPUT, "$.commands.argv", "argv differs from hashed original invocation record")
        result_path = _artifact(command["result"], "$.commands.result")
        if result_path != invocation.result:
            raise StudyError(ErrorCode.INPUT, "$.commands.result", "result location differs from original phase association")
        if invocation.result_sha256 is not None and file_sha256(result_path) != invocation.result_sha256:
            raise StudyError(ErrorCode.INPUT, "$.commands.result", "result SHA256 differs from original phase association")
        _build_result(result_path)
    if phases != {"configure", "build"}:
        raise StudyError(ErrorCode.MISSING, "$.commands", "configure and build records required")
    normalized = canonical(raw)
    return BuildIdentity(expected, hashlib.sha256(normalized.encode("utf-8")).hexdigest(), commit, tree, normalized)


def load_build_receipt(path: Path, solver: Path) -> BuildIdentity:
    try:
        return _load_build_receipt(path, solver)
    except StudyError as error:
        if error.code == ErrorCode.IO:
            raise StudyError(error.code, str(path), error.reason) from error
        raise
    except OSError as error:
        raise StudyError(ErrorCode.IO, error.filename or str(path), str(error)) from error
