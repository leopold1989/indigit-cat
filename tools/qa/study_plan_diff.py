"""Offline compare of two longitudinal study definitions via strict load+plan.

Does not run solvers, launch natives, or recommend recompute. A matching
identity or empty physics delta does not authorize reuse of prior runs.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from tools.design_study.errors import ErrorCode, StudyError
from tools.design_study.record_io import MAX_METADATA_BYTES
from tools.qa.study_plan_effects import effective_physics_changes
from tools.qa.study_plan_fields import (
    classify_cases,
    classify_definition,
    side_summary,
    verdict_for,
)
from tools.qa.study_plan_input import load_side_snapshot

SCHEMA = "rd72-study-plan-diff-1"
NOTES = (
    "case_id change alone is not a physics input change",
    "label or reference text is metadata, not a mechanics formula change",
    "identical or serialization_only does not authorize reuse or recompute",
    "native program, build, index, and budget must still be checked separately",
    "independent_physics_change_count counts effective option deltas only",
    "two effective physics edits are multi_input_change even inside one bucket",
    "one parameter propagated across cases still counts once",
    "effective owner is the scenario override, else the candidate override, else baseline",
    "shadowed_definition_changes keep overridden definition edits visible and uncounted",
)


def _dump(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=True, sort_keys=True, allow_nan=False, indent=2)


def _print_bounded(payload: dict[str, Any]) -> None:
    text = _dump(payload)
    if len(text.encode("utf-8")) > MAX_METADATA_BYTES:
        raise StudyError(ErrorCode.BUDGET, "$stdout", "study_plan_diff exceeds bounded metadata output")
    print(text)


def _safe_name(path: Path) -> str:
    name = path.name
    return name if name and name not in {".", ".."} else "$input"


def _public_reason(reason: str, *paths: Path | None) -> str:
    if reason.startswith("unsupported value: "):
        return "unsupported value"
    text = reason
    for path in paths:
        if path is not None and str(path):
            text = text.replace(str(path), "$input")
    return text


def compare_paths(before_path: Path, after_path: Path) -> dict[str, Any]:
    before_sha, before_study, before_plan = load_side_snapshot(before_path)
    after_sha, after_study, after_plan = load_side_snapshot(after_path)
    definition = classify_definition(before_study, after_study)
    cases = classify_cases(
        before_plan, after_plan, before_study=before_study, after_study=after_study
    )
    independent, shadowed = effective_physics_changes(
        before_study, after_study, before_plan, after_plan
    )
    buckets = {
        "physics": bool(cases["option_contract_changes"]) or bool(cases["added"]) or bool(cases["removed"]),
        "provenance": bool(definition["provenance_changes"]),
        "metadata": bool(definition["metadata_changes"]),
        "analysis": bool(definition["analysis_changes"]),
    }
    same_bytes = before_sha == after_sha
    same_identity = before_study.study_identity == after_study.study_identity
    verdict = verdict_for(
        same_bytes, same_identity, buckets, independent_physics_count=len(independent)
    )
    unknown: list[str] = []
    if before_study.schema != after_study.schema:
        unknown.append("schema_mismatch_beyond_supported_longitudinal_compare")
    return {
        "schema": SCHEMA,
        "command_status": "ok",
        "verdict": verdict,
        "before": side_summary(before_sha, before_study, before_plan),
        "after": side_summary(after_sha, after_study, after_plan),
        "cases": {
            "added": cases["added"],
            "removed": cases["removed"],
            "common": cases["common"],
        },
        "option_contract_changes": cases["option_contract_changes"],
        "independent_physics_changes": independent,
        "independent_physics_change_count": len(independent),
        "shadowed_definition_changes": shadowed,
        "provenance_changes": definition["provenance_changes"],
        "metadata_changes": definition["metadata_changes"],
        "analysis_changes": definition["analysis_changes"],
        "change_buckets": buckets,
        "notes": list(NOTES),
        "unknown": unknown,
        "scientific_validation": "unvalidated",
    }


def _error_payload(error: StudyError, before: Path | None = None, after: Path | None = None) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "schema": SCHEMA,
        "command_status": "failed",
        "verdict": "incomparable",
        "error": {
            "code": error.code,
            "path": ("$input" if "/" in error.path or "\\" in error.path else error.path)
                    if error.path.startswith("$") else _safe_name(Path(error.path)),
            "reason": _public_reason(error.reason, before, after),
        },
        "notes": list(NOTES),
        "unknown": ["comparison_not_completed"],
        "scientific_validation": "unvalidated",
    }
    # Do not re-read oversized/drifting inputs for digests on the error path.
    for role, path in (("before", before), ("after", after)):
        if path is not None:
            payload[role] = {"file_sha256": None, "path": _safe_name(path)}
    return payload


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        if not (message.startswith("the following arguments are required:") or message.endswith("expected one argument")):
            message = "unrecognized or ambiguous arguments; use --help"
        raise StudyError(ErrorCode.INPUT, "$arguments", message)


def build_parser() -> argparse.ArgumentParser:
    parser = _Parser(
        prog="python -B -m tools.qa.study_plan_diff",
        description="Compare two study definitions with strict load+plan; no simulation.",
        allow_abbrev=False,
    )
    parser.add_argument("--before", required=True, type=Path, help="Earlier definition JSON")
    parser.add_argument("--after", required=True, type=Path, help="Later definition JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except StudyError as error:
        print(_dump(_error_payload(error)), file=sys.stderr)
        return 2
    except SystemExit as error:
        return 2 if error.code else 0
    before = args.before
    after = args.after
    try:
        if not before.is_file() or not after.is_file():
            missing = before if not before.is_file() else after
            raise StudyError(ErrorCode.IO, "$", f"definition file not found: {missing.name}")
        result = compare_paths(before, after)
        _print_bounded(result)
        return 0
    except StudyError as error:
        print(_dump(_error_payload(error, before, after)), file=sys.stderr)
        return 2
    except OSError:
        wrapped = StudyError(ErrorCode.IO, "$", "input read failed")
        print(_dump(_error_payload(wrapped, before, after)), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
