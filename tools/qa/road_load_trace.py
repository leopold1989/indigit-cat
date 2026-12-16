"""Trace one candidate vs same-scenario baseline to two verified native records.

Pair evidence comes from tools.design_study.road_load.road_load_summary. A second
read is used only to split an undifferentiated inapplicable domain reason, and
only when it binds to that summary. Does not re-integrate, replay, open network
sockets, or launch subprocesses. Scientific validation remains archived.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from tools.design_study.errors import ErrorCode, StudyError
from tools.design_study.road_load import VARIANTS, road_load_summary
from tools.qa.road_load_trace_conditions import GENERIC_DOMAIN, bound_domain, rejected_ids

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
    text = str(path)
    candidate = Path(text)
    if candidate.is_absolute() or "\\" in text or (len(text) > 1 and text[1] == ":") or (text.startswith("$") and "/" in text):
        return "$study"
    return text


def _public_reason(reason: str | None, root: Path) -> str | None:
    if reason is None:
        return None
    # enum_value appends the rejected input verbatim; retain its diagnostic only.
    text = reason.partition("unsupported value: ")[0] + "unsupported value" if "unsupported value: " in reason else reason
    path = root.resolve()  # The checked reader resolves its root before file I/O.
    if path.parent == path:
        return text
    for value in (repr(str(path))[1:-1], str(path), path.as_posix()):
        text = text.replace(value, "$study")
    return text


def _relative_ids(case_id: str) -> dict[str, str]:
    prefix = f"cases/{case_id}/"
    return {"csv_relative_id": prefix + CSV_NAME, "manifest_relative_id": prefix + MANIFEST_NAME}


def _case_view(case: dict[str, Any] | None, root: Path) -> dict[str, Any] | None:
    if case is None:
        return None
    view = {
        "case_id": case["case_id"], "candidate_id": case["candidate_id"], "scenario_id": case["scenario_id"],
        "record_status": case["record_status"], "metric_status": case["status"], "reason": _public_reason(case["reason"], root),
        "row_index": case["row_index"],
        "speed": None if case["speed_mps"] is None else {"value": case["speed_mps"], "unit": "m/s"},
        "rolling_x_N": case["rolling_x_N"], "aero_x_N": case["aero_x_N"], "power_W": case["power_W"],
        "csv_sha256": case["csv_sha256"], "manifest_sha256": case["manifest_sha256"],
    }
    view["csv_relative_id"] = view["manifest_relative_id"] = None
    if case["case_id"]:
        view.update(_relative_ids(case["case_id"]))
    return view


def _request(scenario_id: object, candidate_id: object) -> tuple[dict[str, Any], dict[str, str]]:
    kinds = rejected_ids(scenario_id, candidate_id)
    return {
        "scenario_id": None if "scenario_id" in kinds else scenario_id,
        "candidate_id": None if "candidate_id" in kinds else candidate_id,
    }, kinds


def _failed(request, data_status, reason, error, identity=None, index_sha=None) -> dict[str, Any]:
    return {
        "schema": SCHEMA, "command_status": "failed", "data_status": data_status, "request": request,
        "study_identity": identity, "index_sha256": index_sha, "baseline": None, "candidate": None,
        "delta": None, "explanation": None, "reason": reason, "error": error,
    }


def _classify(candidate_id, scenario_id, baseline, candidate, saving, summary) -> tuple[str, str]:
    if candidate_id not in VARIANTS:
        return "unknown_id", f"candidate_id not a supported comparison variant: {candidate_id}"
    if scenario_id not in {case["scenario_id"] for case in summary["cases"]}:
        return "unknown_id", f"scenario_id not present in verified study cases: {scenario_id}"
    if baseline is None or candidate is None:
        return "unknown_id", "baseline or candidate case missing from road_load_summary"
    if saving is None:
        return "unknown_id", "no savings row for requested candidate/scenario"
    for case in (baseline, candidate):
        reason = case["reason"] or ""
        status = case["record_status"]
        if status == "invalid":
            return "tampered", f"{case['candidate_id']}: {reason}"
        if status == "missing":
            return "missing_record", f"{case['candidate_id']}: {reason}"
        if status == "partial" or case["status"] == "partial":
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


def _value_available(saving: dict[str, Any] | None) -> bool:
    return bool(saving) and saving.get("status") == "available" and saving.get("saving_W") is not None


def trace_pair(root: Path, scenario_id: str, candidate_id: str) -> dict[str, Any]:
    """Return one baseline/candidate pair from a verified road_load_summary."""
    request, kinds = _request(scenario_id, candidate_id)
    if kinds:
        return _failed(request, "unknown_id", "request_id_rejected", {
            "code": "invalid_input", "path": "$arguments", "reason": "request_id_rejected", "id_class": kinds,
        })
    try:
        summary = road_load_summary(root)
    except StudyError as error:
        status = "tampered" if "byte/hash" in error.reason or "identity changed" in error.reason else "unavailable"
        reason = _public_reason(error.reason, root)
        return _failed(request, status, reason, {
            "code": str(error.code), "path": _public_path(error.path), "reason": reason,
        })
    cases = {(case["candidate_id"], case["scenario_id"]): case for case in summary["cases"]}
    savings = {(row["candidate_id"], row["scenario_id"]): row for row in summary["savings"]}
    baseline, candidate = cases.get(("baseline", scenario_id)), cases.get((candidate_id, scenario_id))
    saving = savings.get((candidate_id, scenario_id))
    data_status, reason = _classify(candidate_id, scenario_id, baseline, candidate, saving, summary)
    if data_status == "inapplicable" and GENERIC_DOMAIN in reason and not _value_available(saving):
        proven = bound_domain(root, summary, candidate_id, scenario_id)
        if proven is None or (proven[0] == "non_zero_grade" and _value_available(saving)):
            reason = f"{reason}; condition_unbound"
        else:
            data_status, reason = proven
    if data_status == "non_zero_grade" and _value_available(saving):
        return _failed(
            request, "unavailable", "cross_read_contradiction",
            {"code": "invalid_input", "path": "$study", "reason": "cross_read_contradiction"},
            summary.get("study_identity"), summary.get("index_sha256"),
        )
    explanation = None
    if candidate_id in VARIANTS:
        explanation = {
            "sign": SIGN_EXPLANATION, "domain": DOMAIN_EXPLANATION, "varied_parameter": VARIANTS[candidate_id],
            "saving_reason": None if saving is None else _public_reason(saving.get("reason"), root),
        }
    delta = None
    if saving is not None:
        saving_w, status = saving.get("saving_W"), saving.get("status")
        if data_status == "non_zero_grade":
            saving_w = None
            status = "inapplicable" if status == "available" else status
        delta = {
            "baseline_case_id": saving.get("baseline_case_id"), "candidate_case_id": saving.get("case_id"),
            "saving_W": saving_w, "unit": "W", "status": status, "reason": _public_reason(saving.get("reason"), root),
            "definition": "baseline_power_W_minus_candidate_power_W",
        }
    return {
        "schema": SCHEMA, "command_status": "ok", "data_status": data_status, "request": request,
        "study_identity": summary["study_identity"], "index_sha256": summary["index_sha256"],
        "execution_status": summary["execution_status"], "record_integrity_complete": summary["record_integrity_complete"],
        "numerical_reproduction": summary["numerical_reproduction"], "scientific_validation": summary["scientific_validation"],
        "baseline": _case_view(baseline, root), "candidate": _case_view(candidate, root), "delta": delta,
        "explanation": explanation, "reason": _public_reason(reason, root),
    }


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        if not (message.startswith("the following arguments are required:") or message.endswith("expected one argument")):
            message = "unrecognized or ambiguous arguments; use --help"
        raise StudyError(ErrorCode.INPUT, "$arguments", message)


def build_parser() -> argparse.ArgumentParser:
    parser = _Parser(
        prog="python -B -m tools.qa.road_load_trace",
        description="Trace one candidate/scenario pair to baseline and candidate native records.",
    )
    parser.add_argument("--study", required=True, type=Path, help="Existing verified design-study directory")
    parser.add_argument("--scenario-id", required=True, help="Scenario ID as archived in the study")
    parser.add_argument("--candidate-id", required=True, help="Candidate ID to compare with baseline (lighter or lower_drag)")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except StudyError as error:
        payload = _failed({"scenario_id": None, "candidate_id": None}, "unavailable", error.reason, {
            "code": str(error.code), "path": error.path, "reason": error.reason,
        })
        print(json.dumps(payload, allow_nan=False, sort_keys=True), file=sys.stderr)
        return EXIT_USAGE
    except SystemExit as error:
        return EXIT_USAGE if error.code else EXIT_OK
    request, _kinds = _request(args.scenario_id, args.candidate_id)
    if not args.study.is_dir():
        payload = _failed(request, "unavailable", "study is not an existing directory", {
            "code": "input_io", "path": "$arguments", "reason": "study is not an existing directory",
        })
        print(json.dumps(payload, allow_nan=False, sort_keys=True), file=sys.stdout)
        return EXIT_USAGE
    result = trace_pair(args.study, args.scenario_id, args.candidate_id)
    print(json.dumps(result, allow_nan=False, sort_keys=True), file=sys.stdout)
    return EXIT_OK if result.get("command_status") == "ok" else EXIT_USAGE


if __name__ == "__main__":
    raise SystemExit(main())
