import io
import math
from pathlib import Path
import re
import sys
from typing import Final

from .errors import ErrorCode, StudyError
from .json_input import JsonObject, array, boolean, fields, number, parse_json, text
from .native_contracts import DP54, ELECTRIC_EMPTY, EXTENDED_DEFAULTS, columns
from .record_io import MAX_MANIFEST_BYTES, artifact_bytes, integer
from .record_types import Artifact, NativeRecording
from .schema import StudyCase, StudyPlan

MANIFEST_FIELDS: Final = ("manifest_schema", "entry_point", "model", "csv_schema", "model_version", "options", "events",
                          "step_s", "integrator", "seed", "solver_threads", "parameter_provenance", "csv_file", "csv_bytes",
                          "csv_sha256", "execution_status", "scientific_validation", "replayable", "replay_note")
NUMERIC: Final = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?\Z")


def numeric_cell(value: str, path: str) -> float:
    if NUMERIC.fullmatch(value) is None:
        raise StudyError(ErrorCode.INPUT, path, "finite numeric cell without whitespace required")
    numeric = float(value)
    if not math.isfinite(numeric):
        raise StudyError(ErrorCode.INPUT, path, "finite numeric cell required")
    return numeric


def manifest_options(manifest: JsonObject, plan: StudyPlan, case: StudyCase) -> int | None:
    options: dict[str, str] = {}
    for index, entry in enumerate(array(manifest["options"], "manifest.options", 128)):
        pair = array(entry, f"manifest.options[{index}]", 2)
        if len(pair) != 2:
            raise StudyError(ErrorCode.INPUT, "manifest.options", "option pair required")
        name, value = (text(item, "manifest.options") for item in pair)
        if name in options:
            raise StudyError(ErrorCode.DUPLICATE, "manifest.options." + name, "duplicate option name")
        options[name] = value
    expected = {"--" + name: value for name, value in case.options}
    if expected["--road-grade"] == 0:
        del expected["--road-grade"]
    strings = {"--model": plan.model.value, "--powertrain": plan.powertrain.value}
    if plan.model == "extended":
        expected.update({"--" + name: value for name, value in EXTENDED_DEFAULTS})
        expected["--front-drive-torque-fraction"] = 0.0 if plan.powertrain == "electric" else 0.35
        strings["--road"] = "dry"
    stop = None
    if manifest["execution_status"] == "partial (accepted-step boundary)":
        stop = integer(float(numeric_cell(options.get("--stop-after-steps", ""), "manifest.stop")),
                       "manifest.stop", case.expected_rows - 2)
        expected["--stop-after-steps"] = float(stop)
    if set(options) != set(expected) | set(strings):
        raise StudyError(ErrorCode.INPUT, "manifest.options", "options differ from planned inputs and pinned native defaults")
    for name, value in expected.items():
        if numeric_cell(options[name], "manifest.options." + name) != value:
            raise StudyError(ErrorCode.INPUT, "manifest.options." + name, "effective numeric option differs")
    for name, value in strings.items():
        if options[name] != value:
            raise StudyError(ErrorCode.INPUT, "manifest.options." + name, "effective option differs")
    return stop


def read_native(root: Path, plan: StudyPlan, case: StudyCase, csv_relative: str, manifest_relative: str) -> NativeRecording:
    """Read and validate one local CSV and manifest. Callers cannot pass a snapshot or skip checks."""
    csv_info, csv_data = artifact_bytes(root, csv_relative, plan.limits.max_csv_bytes)
    manifest_info, manifest_data = artifact_bytes(root, manifest_relative, MAX_MANIFEST_BYTES)
    return _native_from_bytes(plan, case, csv_relative, manifest_relative, csv_info, csv_data, manifest_info, manifest_data)


def _native_from_bytes(plan: StudyPlan, case: StudyCase, csv_relative: str, manifest_relative: str,
                       csv_info: Artifact, csv_data: bytes, manifest_info: Artifact, manifest_data: bytes) -> NativeRecording:
    manifest = fields(parse_json(manifest_data, max_bytes=MAX_MANIFEST_BYTES, allow_empty_strings=True),
                      MANIFEST_FIELDS, manifest_relative)
    del manifest_data
    identities = {"manifest_schema": case.contract.manifest_schema, "model": plan.model.value,
                  "model_version": case.contract.model_version, "csv_schema": case.contract.csv_schema,
                  "integrator": DP54 if plan.model == "extended" else "implicit-midpoint", "seed": "none",
                  "parameter_provenance": "assumed", "scientific_validation": "unvalidated", "entry_point": "cli"}
    for key, expected in identities.items():
        if manifest[key] != expected:
            raise StudyError(ErrorCode.SCHEMA, manifest_relative + "." + key, "unsupported or mixed native identity")
    if (number(manifest["solver_threads"], "manifest.solver_threads") != 1.0
            or number(manifest["step_s"], "manifest.step_s") != dict(case.options)["step-s"]):
        raise StudyError(ErrorCode.INPUT, manifest_relative, "solver/thread/grid metadata mismatch")
    if array(manifest["events"], "manifest.events", 0) or not boolean(manifest["replayable"], "manifest.replayable"):
        raise StudyError(ErrorCode.INPUT, manifest_relative, "replayable frozen CLI record without events required")
    if manifest["execution_status"] not in {"completed", "partial (accepted-step boundary)"}:
        raise StudyError(ErrorCode.INPUT, "manifest.execution_status", "unknown native execution state")
    if manifest["csv_file"] != Path(csv_relative).name:
        raise StudyError(ErrorCode.INPUT, "manifest.csv_file", "manifest must refer to the local CSV filename")
    if (integer(manifest["csv_bytes"], "manifest.csv_bytes", plan.limits.max_csv_bytes) != csv_info.size_bytes
            or manifest["csv_sha256"] != csv_info.sha256):
        raise StudyError(ErrorCode.INPUT, manifest_relative, "CSV byte/hash mismatch")
    stop = manifest_options(manifest, plan, case)
    config = dict(case.options)
    extended, grade = plan.model == "extended", config["road-grade"] != 0
    expected_columns = columns(extended, grade)
    rows: list[tuple[float | None, ...]] = []
    headers: list[str] = []
    have_columns = False
    with io.TextIOWrapper(io.BytesIO(csv_data), encoding="utf-8", newline="") as stream:
        del csv_data
        # A valid line has at most 65536 UTF-8 bytes, hence no more characters.
        for line_number, line in enumerate(iter(lambda: stream.readline(65537), ""), 1):
            if len(line.encode("utf-8")) > 65536:
                raise StudyError(ErrorCode.BUDGET, csv_relative, "native CSV line limit exceeded")
            line = line.removesuffix("\n").removesuffix("\r")
            if not have_columns and line.startswith("#"):
                headers.append(line)
                continue
            cells = line.split(",")
            if not have_columns:
                if tuple(cells) != expected_columns:
                    raise StudyError(ErrorCode.SCHEMA, csv_relative, "native ordered CSV columns differ")
                have_columns = True
                continue
            if len(cells) != len(expected_columns) or len(rows) >= case.expected_rows:
                raise StudyError(ErrorCode.INPUT, csv_relative, "CSV row/column count differs")
            row: list[float | None] = []
            for column, value in zip(expected_columns, cells, strict=True):
                if extended and column in ELECTRIC_EMPTY and plan.powertrain == "electric":
                    if value != "":
                        raise StudyError(ErrorCode.INPUT, csv_relative + "." + column, "EV native engine field must be empty")
                    row.append(None)
                else:
                    row.append(numeric_cell(value, f"{csv_relative}:{line_number}:{column}"))
            rows.append(tuple(row))
    if not headers or headers[0] != f"# schema={case.contract.csv_schema}; model={case.contract.model_version}; validation=unvalidated":
        raise StudyError(ErrorCode.SCHEMA, csv_relative, "CSV identity preamble mismatch")
    from .csv_headers import validate_headers
    validate_headers(headers, plan, case)
    expected_rows = case.expected_rows if stop is None else stop + 1
    if not have_columns or len(rows) != expected_rows or rows[0][0] != 0:
        raise StudyError(ErrorCode.INPUT, csv_relative, "incomplete row count/endpoint/initialization")
    rounding = 8 * (case.expected_rows - 1) * sys.float_info.epsilon * max(1.0, config["duration"])
    previous = -1.0
    for index, row in enumerate(rows):
        current = row[0]
        assert current is not None
        if abs(current - min(index * config["step-s"], config["duration"])) > rounding or current <= previous:
            raise StudyError(ErrorCode.INPUT, csv_relative, "time grid differs from frozen public grid")
        previous = current
    return NativeRecording(csv_info, manifest_info, expected_columns, tuple(rows), stop is not None)
