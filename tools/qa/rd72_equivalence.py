"""Read-only, frozen-pilot analytical design equivalence CLI (stdlib only)."""

from __future__ import annotations

import json
from pathlib import Path
import re
import stat
import sys

from tools.design_study.cli import ArgumentParser
from tools.design_study.errors import ErrorCode, StudyError
from tools.design_study.parameters import OPTION_NAMES
from tools.qa.rd72_equivalence_calculation import calculate
from tools.qa.rd72_output import binary_interface, write_complete
from tools.qa.rd72_interval import EXPECTED_STUDY_IDENTITY
from tools.qa.rd72_interval_input import definition_diagnostic
from tools.qa.study_plan_input import load_side_snapshot

SCHEMA = "rd72-equivalence-1"
_FIELDS = frozenset(OPTION_NAMES) | frozenset({
    "schema", "study_id", "title", "model", "powertrain", "baseline", "candidates", "scenarios",
    "comparison_groups", "targets", "objectives", "limits", "sensitivities", "id", "label",
    "overrides", "value", "unit", "source", "reference", "range", "calibration_status",
    "candidate_ids", "scenario_ids", "varied_parameters", "metric", "operator", "threshold",
    "required", "direction", "max_cases", "max_invocations", "case_timeout_s", "total_timeout_s",
    "max_csv_bytes", "max_disk_bytes", "study_identity", "plan", "calculation",
    "delta_mass_kg", "delta_cda_m2", "lighter", "lower_drag",
})


def _failure(code, path, reason):
    return {"schema": SCHEMA, "command_status": "failed",
            "error": {"code": code, "path": path, "reason": reason},
            "labels": ["analytical", "assumed", "unvalidated"], "scientific_validation": "unvalidated"}


def _diagnostic(error):
    code, path, reason = definition_diagnostic(error)
    # Unknown keys, invalid UTF-8 and JSON decoder messages may contain arbitrary input.
    if any(token not in _FIELDS for token in re.findall(r"\.([A-Za-z0-9_-]+)", path)):
        path = "$input"
    if error.code == ErrorCode.JSON:
        reason = "invalid UTF-8 JSON definition"
    return _failure(code, path, reason)


def _check_path(path):
    # Reject UNC/device/ADS names before touching the filesystem; inspect before resolve.
    text = str(path)
    if text.startswith(("\\\\", "//")) or ":" in text[2:]:
        raise StudyError(ErrorCode.INPUT, "$input", "local regular definition file required")
    absolute = path.absolute()
    for item in (*reversed(absolute.parents), absolute):
        try:
            info = item.lstat()
        except OSError as error:
            raise StudyError(ErrorCode.IO, "$input", "cannot inspect definition path") from error
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
            raise StudyError(ErrorCode.INPUT, "$input", "links and reparse points are not supported")
    if not stat.S_ISREG(info.st_mode):
        raise StudyError(ErrorCode.INPUT, "$input", "local regular definition file required")


def analyze(input_path: Path) -> dict:
    try:
        path = Path(input_path)
        _check_path(path)
        digest, definition, plan = load_side_snapshot(path)
        if definition.study_identity != EXPECTED_STUDY_IDENTITY:
            return _failure("identity_mismatch", "$.study_identity", "definition differs from frozen RD72 pilot")
        result = calculate(definition, plan)
    except StudyError as error:
        return _diagnostic(error)
    except (ValueError, ZeroDivisionError, OverflowError):
        return _failure("invalid_input", "$input", "invalid or non-finite equivalence input")
    return result | {
        "schema": SCHEMA, "command_status": "ok", "input_sha256": digest,
        "labels": ["analytical", "assumed", "unvalidated"], "scientific_validation": "unvalidated",
        "native_invocations": 0,
        "scope": "initial flat positive-speed zero-wind coast; each variable changed separately",
        "limitations": ["equivalent points are analytical only and have not been solved",
                        "declared range membership does not establish vehicle or manufacturing feasibility",
                        "no combined modification, trajectory, fuel, battery or scientific validation claim"],
    }


def main(argv: list[str] | None = None) -> int:
    parser = ArgumentParser(prog="python -B -m tools.qa.rd72_equivalence", allow_abbrev=False)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--format", choices=("json", "html"), default="json")
    try:
        args = parser.parse_args(argv)
    except StudyError:
        result = _failure("invalid_input", "$arguments", "pass --input FILE and optional --format json|html")
    except SystemExit as error:
        return 2 if error.code else 0
    else:
        result = analyze(args.input)
        if args.format == "html" and result["command_status"] == "ok":
            from tools.qa.rd72_equivalence_report import render_html

            try:
                document = render_html(result)
            except (ArithmeticError, KeyError, TypeError, ValueError):
                result = _failure("invalid_input", "$report", "cannot render equivalence snapshot")
            else:
                payload = document.encode("utf-8")
                binary = binary_interface(sys.stdout)
                return 0 if binary is not None and write_complete(binary, payload) else 1
    text = json.dumps(result, sort_keys=True, ensure_ascii=True, allow_nan=False) + "\n"
    if not write_complete(sys.stdout, text):
        return 1
    return 0 if result["command_status"] == "ok" else 2


if __name__ == "__main__":
    raise SystemExit(main())
