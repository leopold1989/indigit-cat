"""Trace one candidate vs same-scenario baseline to two verified native records.

Reads only through tools.design_study.road_load.road_load_summary. Does not
re-integrate, replay, open network sockets, or launch subprocesses. Exit code
reports command success; data_status reports whether the requested pair is
qualified evidence. Scientific validation remains whatever the study archived.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from tools.design_study.errors import StudyError
from tools.design_study.road_load import VARIANTS, road_load_summary
from tools.qa.road_load_trace_conditions import condition_status

SCHEMA = "rd72-road-load-trace-1"
CSV_NAME = "result.csv"
MANIFEST_NAME = "result.csv.manifest.json"

EXIT_OK = 0
EXIT_USAGE = 2

SIGN_EXPLANATION = (
    "CSV forces are signed in world +X; rolling_x_N and aero_x_N must oppose "
    "forward motion (non-positive). Initial road-load power is "
    "P = -(rolling_x_N + aero_x_N) * speed_mps (W). Delta is baseline power "
    "minus candidate power (positive means the candidate lowers resistance power)."
)
DOMAIN_EXPLANATION = (
    "Applies only to legacy flat-road initial samples with positive speed, "
    "zero road-grade, zero wind, and zero throttle/brake at row 0."
)


def _public_path(path: str) -> str:
    """Drop absolute host paths from machine-readable diagnostics."""
    text = str(path)
    candidate = Path(text)
    if candidate.is_absolute() or "\\" in text or (len(text) > 1 and text[1] == ":"):
        return candidate.name or "$path"
    return text


def _relative_ids(case_id: str) -> dict[str, str]:
    """Archive-relative artifact IDs from a verified case_id (never user path text)."""
    prefix = f"cases/{case_id}/"
    return {
        "csv_relative_id": prefix + CSV_NAME,
        "manifest_relative_id": prefix + MANIFEST_NAME,
    }


def _case_view(case: dict[str, Any] | None) -> dict[str, Any] | None:
    if case is None:
        return None
    view = {
        "case_id": case["case_id"],
        "candidate_id": case["candidate_id"],
        "scenario_id": case["scenario_id"],
        "record_status": case["record_status"],
        "metric_status": case["status"],
        "reason": case["reason"],
        "row_index": case["row_index"],
        "speed": None if case["speed_mps"] is None else {"value": case["speed_mps"], "unit": "m/s"},
        "rolling_x_N": case["rolling_x_N"],
        "aero_x_N": case["aero_x_N"],
        "power_W": case["power_W"],
        "csv_sha256": case["csv_sha256"],
        "manifest_sha256": case["manifest_sha256"],
    }
    if case["case_id"]:
        view.update(_relative_ids(case["case_id"]))
    else:
        view["csv_relative_id"] = None
        view["manifest_relative_id"] = None
    return view


def _safe_id(value: str, *, kind: str) -> str:
    """Machine-readable id diagnostic without echoing path-like or huge strings."""
    text = str(value)
    if len(text) > 64 or "/" in text or "\\" in text or (len(text) > 1 and text[1] == ":"):
        return f"<{kind}:len={len(text)}>"
    return text


def _classify(
    candidate_id: str,
    scenario_id: str,
    baseline: dict[str, Any] | None,
    candidate: dict[str, Any] | None,
    saving: dict[str, Any] | None,
    summary: dict[str, Any],
) -> tuple[str, str]:
    if candidate_id not in VARIANTS:
        return "unknown_id", f"candidate_id not a supported comparison variant: {_safe_id(candidate_id, kind='candidate')}"
    known_scenarios = {case["scenario_id"] for case in summary["cases"]}
    if scenario_id not in known_scenarios:
        return "unknown_id", f"scenario_id not present in verified study cases: {_safe_id(scenario_id, kind='scenario')}"
    if baseline is None or candidate is None:
        return "unknown_id", "baseline or candidate case missing from road_load_summary"
    if saving is None:
        return "unknown_id", "no savings row for requested candidate/scenario"

    for case in (baseline, candidate):
        record_status = case["record_status"]
        reason = case["reason"] or ""
        if record_status == "invalid":
            return "tampered", f"{case['candidate_id']}: {reason}"
        if record_status == "missing":
            return "missing_record", f"{case['candidate_id']}: {reason}"
        if record_status == "partial" or case["status"] == "partial":
            return "incomplete_evidence", f"{case['candidate_id']}: {reason}"

    saving_reason = saving.get("reason") or ""
    if "no declared same-scenario comparison" in saving_reason:
        return "undeclared_comparison", saving_reason
    if saving.get("status") == "partial" or not summary["record_integrity_complete"]:
        return "incomplete_evidence", saving_reason or "record integrity incomplete"
    if saving.get("status") == "available" and saving.get("saving_W") is not None:
        return "available", saving_reason
    if saving.get("status") == "inapplicable":
        return "inapplicable", saving_reason or "pair is inapplicable for initial road-load"
    return "unavailable", saving_reason or "pair is not available for trace"


def trace_pair(root: Path, scenario_id: str, candidate_id: str) -> dict[str, Any]:
    """Return one baseline/candidate pair from a verified road_load_summary."""
    request = {
        "scenario_id": _safe_id(scenario_id, kind="scenario"),
        "candidate_id": _safe_id(candidate_id, kind="candidate"),
    }
    try:
        summary = road_load_summary(root)
    except StudyError as error:
        data_status = "tampered" if "byte/hash" in error.reason or "identity changed" in error.reason else "unavailable"
        return {
            "schema": SCHEMA,
            "command_status": "failed",
            "data_status": data_status,
            "request": request,
            "study_identity": None,
            "index_sha256": None,
            "baseline": None,
            "candidate": None,
            "delta": None,
            "explanation": None,
            "reason": error.reason,
            "error": {"code": str(error.code), "path": _public_path(error.path), "reason": error.reason},
        }

    cases = {(case["candidate_id"], case["scenario_id"]): case for case in summary["cases"]}
    savings = {(row["candidate_id"], row["scenario_id"]): row for row in summary["savings"]}
    baseline = cases.get(("baseline", scenario_id))
    candidate = cases.get((candidate_id, scenario_id))
    saving = savings.get((candidate_id, scenario_id))
    # Classify from the inspected summary first — do not mask available/tampered/
    # missing with a second definition read.
    data_status, reason = _classify(candidate_id, scenario_id, baseline, candidate, saving, summary)
    if data_status in {"inapplicable", "unavailable"}:
        proven = condition_status(
            root,
            candidate_id,
            scenario_id,
            expected_identity=summary.get("study_identity"),
            expected_index_sha256=summary.get("index_sha256"),
        )
        if proven is not None:
            # Identity mismatch / switch → keep summary facts; never splice B reasons.
            if proven[0] == "unavailable" and "identity" in proven[1]:
                data_status, reason = proven
            else:
                data_status, reason = proven

    explanation = None
    delta = None
    if candidate_id in VARIANTS:
        explanation = {
            "sign": SIGN_EXPLANATION,
            "domain": DOMAIN_EXPLANATION,
            "varied_parameter": VARIANTS[candidate_id],
            "saving_reason": None if saving is None else saving.get("reason"),
        }
    if saving is not None:
        # Never publish available watts alongside an inapplicable/grade status.
        publish_saving = data_status == "available" or (
            data_status not in {"non_zero_grade", "inapplicable"} and saving.get("status") == "available"
        )
        if data_status in {"non_zero_grade", "inapplicable"}:
            delta = {
                "baseline_case_id": saving.get("baseline_case_id"),
                "candidate_case_id": saving.get("case_id"),
                "saving_W": None,
                "unit": "W",
                "status": "inapplicable" if data_status == "non_zero_grade" else saving.get("status"),
                "reason": reason,
                "definition": "baseline_power_W_minus_candidate_power_W",
            }
        else:
            delta = {
                "baseline_case_id": saving.get("baseline_case_id"),
                "candidate_case_id": saving.get("case_id"),
                "saving_W": saving.get("saving_W") if publish_saving else None,
                "unit": "W",
                "status": saving.get("status"),
                "reason": saving.get("reason"),
                "definition": "baseline_power_W_minus_candidate_power_W",
            }

    return {
        "schema": SCHEMA,
        "command_status": "ok",
        "data_status": data_status,
        "request": request,
        "study_identity": summary["study_identity"],
        "index_sha256": summary["index_sha256"],
        "execution_status": summary["execution_status"],
        "record_integrity_complete": summary["record_integrity_complete"],
        "numerical_reproduction": summary["numerical_reproduction"],
        "scientific_validation": summary["scientific_validation"],
        "baseline": _case_view(baseline),
        "candidate": _case_view(candidate),
        "delta": delta,
        "explanation": explanation,
        "reason": reason,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -B -m tools.qa.road_load_trace",
        description="Trace one candidate/scenario pair to baseline and candidate native records.",
    )
    parser.add_argument("--study", required=True, type=Path, help="Existing verified design-study directory")
    parser.add_argument("--scenario-id", required=True, help="Scenario ID as archived in the study")
    parser.add_argument(
        "--candidate-id",
        required=True,
        help="Candidate ID to compare with baseline (lighter or lower_drag)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as error:
        code = error.code
        return EXIT_USAGE if code else EXIT_OK

    study = args.study
    if not study.is_dir():
        payload = {
            "schema": SCHEMA,
            "command_status": "failed",
            "data_status": "unavailable",
            "request": {"scenario_id": args.scenario_id, "candidate_id": args.candidate_id},
            "reason": "study is not an existing directory",
            "error": {"code": "input_io", "path": "$arguments", "reason": "study is not an existing directory"},
        }
        print(json.dumps(payload, allow_nan=False, sort_keys=True), file=sys.stdout)
        return EXIT_USAGE

    result = trace_pair(study, args.scenario_id, args.candidate_id)
    print(json.dumps(result, allow_nan=False, sort_keys=True), file=sys.stdout)
    return EXIT_OK if result.get("command_status") == "ok" else EXIT_USAGE


if __name__ == "__main__":
    raise SystemExit(main())
