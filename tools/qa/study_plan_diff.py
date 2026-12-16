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
from tools.design_study.schema import StudyDefinition, StudyPlan
from tools.qa.study_plan_fields import (
    classify_cases,
    classify_definition,
    independent_physics_changes,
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
    "independent_change_count is not the number of true change buckets",
    "one definition parameter counts once no matter how many cases it reaches",
)


def _dump(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=True, sort_keys=True, allow_nan=False, indent=2)


def _print_bounded(payload: dict[str, Any]) -> None:
    text = _dump(payload)
    if len(text.encode("utf-8")) > MAX_METADATA_BYTES:
        raise StudyError(ErrorCode.BUDGET, "$stdout", "study_plan_diff exceeds bounded metadata output")
    print(text)


def _public_path(path: str) -> str:
    if path.startswith("$") and "/" not in path and "\\" not in path:
        return path
    return "$"


def _public_reason(reason: str) -> str:
    if "/" in reason or "\\" in reason or "Traceback" in reason or len(reason) > 400:
        return "definition file could not be read"
    return reason


def _membership(before: StudyDefinition, after: StudyDefinition) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    pairs = (
        ("candidate", [item.id for item in before.candidates], [item.id for item in after.candidates]),
        ("scenario", [item.id for item in before.scenarios], [item.id for item in after.scenarios]),
    )
    for scope, left_ids, right_ids in pairs:
        added = sorted(set(right_ids) - set(left_ids))
        removed = sorted(set(left_ids) - set(right_ids))
        for action, names in (("added", added), ("removed", removed)):
            for name in names:
                rows.append({
                    "category": "physics", "kind": "membership", "action": action, "scope": scope, "id": name,
                })
    return rows


def independent_changes(
    before_study: StudyDefinition,
    after_study: StudyDefinition,
    before_plan: StudyPlan,
    after_plan: StudyPlan,
    definition: dict[str, list],
    physics: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Inputs that decide controlled vs multi. Buckets are not this list."""
    changes: list[dict[str, Any]] = []
    for item in physics:
        changes.append({
            "category": "physics", "kind": "parameter",
            "scope": item["scope"], "owner_id": item["owner_id"], "parameter": item["parameter"],
        })
    if before_plan.model != after_plan.model or before_plan.powertrain != after_plan.powertrain:
        changes.append({"category": "physics", "kind": "model_powertrain"})
    changes.extend(_membership(before_study, after_study))
    seen: set[tuple] = set()
    for row in definition["provenance_changes"]:
        key = (row["scope"], row.get("owner_id"), row["parameter"])
        if key in seen:
            continue
        seen.add(key)
        changes.append({
            "category": "provenance", "kind": "parameter",
            "scope": row["scope"], "owner_id": row.get("owner_id"), "parameter": row["parameter"],
        })
    if definition["metadata_changes"]:
        changes.append({"category": "metadata", "kind": "annotation"})
    for row in definition["analysis_changes"]:
        changes.append({"category": "analysis", "kind": row["field"]})
    return changes


def compare_loaded(
    before: tuple[str, StudyDefinition, StudyPlan],
    after: tuple[str, StudyDefinition, StudyPlan],
) -> dict[str, Any]:
    before_sha, before_study, before_plan = before
    after_sha, after_study, after_plan = after
    definition = classify_definition(before_study, after_study)
    cases = classify_cases(before_plan, after_plan, before_study=before_study, after_study=after_study)
    physics = independent_physics_changes(before_study, after_study, before_plan, after_plan)
    independent = independent_changes(before_study, after_study, before_plan, after_plan, definition, physics)
    buckets = {
        "physics": bool(cases["option_contract_changes"]) or bool(cases["added"]) or bool(cases["removed"]),
        "provenance": bool(definition["provenance_changes"]),
        "metadata": bool(definition["metadata_changes"]),
        "analysis": bool(definition["analysis_changes"]),
    }
    same_bytes = before_sha == after_sha
    same_identity = before_study.study_identity == after_study.study_identity
    verdict = verdict_for(same_bytes, same_identity, len(independent))
    unknown: list[str] = []
    if before_study.schema != after_study.schema:
        unknown.append("schema_mismatch_beyond_supported_longitudinal_compare")
    return {
        "schema": SCHEMA,
        "command_status": "ok",
        "verdict": verdict,
        "before": side_summary(before_sha, before_study, before_plan),
        "after": side_summary(after_sha, after_study, after_plan),
        "cases": {"added": cases["added"], "removed": cases["removed"], "common": cases["common"]},
        "option_contract_changes": cases["option_contract_changes"],
        "independent_physics_changes": physics,
        "independent_physics_change_count": len(physics),
        "independent_changes": independent,
        "independent_change_count": len(independent),
        "provenance_changes": definition["provenance_changes"],
        "metadata_changes": definition["metadata_changes"],
        "analysis_changes": definition["analysis_changes"],
        "change_buckets": buckets,
        "notes": list(NOTES),
        "unknown": unknown,
        "scientific_validation": "unvalidated",
    }


def compare_paths(before_path: Path, after_path: Path) -> dict[str, Any]:
    return compare_loaded(load_side_snapshot(before_path), load_side_snapshot(after_path))


def _error_payload(error: StudyError, loaded: dict[str, tuple]) -> dict[str, Any]:
    def sha(role: str) -> str | None:
        item = loaded.get(role)
        if item is None:
            return None
        digest = item[0]
        return digest if isinstance(digest, str) else None

    return {
        "schema": SCHEMA,
        "command_status": "failed",
        "verdict": "incomparable",
        "error": {"code": error.code, "path": _public_path(error.path), "reason": _public_reason(error.reason)},
        "before": {"file_sha256": sha("before")},
        "after": {"file_sha256": sha("after")},
        "notes": list(NOTES),
        "unknown": ["comparison_not_completed"],
        "scientific_validation": "unvalidated",
    }


def _capture(path: Path, role: str, loaded: dict[str, tuple]) -> None:
    try:
        loaded[role] = load_side_snapshot(path)
    except StudyError as error:
        digest = getattr(error, "snapshot_sha256", None)
        if isinstance(digest, str):
            loaded[role] = (digest, None, None)
        raise


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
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
    except SystemExit as error:
        return 2 if error.code else 0
    before, after = args.before, args.after
    loaded: dict[str, tuple] = {}
    try:
        if not before.is_file() or not after.is_file():
            missing = before if not before.is_file() else after
            raise StudyError(ErrorCode.IO, "$", "definition file not found: " + missing.name)
        _capture(before, "before", loaded)
        _capture(after, "after", loaded)
        _print_bounded(compare_loaded(loaded["before"], loaded["after"]))
        return 0
    except StudyError as error:
        print(_dump(_error_payload(error, loaded)), file=sys.stderr)
        return 2
    except Exception:
        failure = StudyError(ErrorCode.IO, "$", "definition file could not be read")
        print(_dump(_error_payload(failure, loaded)), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
