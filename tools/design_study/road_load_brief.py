"""Compact, portable view of checked road-load decisions and archived replay receipts."""

import json
import os
from pathlib import Path
import re
from typing import Callable

from .bundle_replay import ReplayArchive, validate_replay_archive
from .errors import ErrorCode, StudyError
from .paths import checked_path
from .record_types import MetricState, RecordStatus
from .road_load import VARIANTS, road_load_summary


def _diagnostic_path(root: Path, value: str) -> str:
    path = Path(value)
    if path.is_absolute():
        value = path.relative_to(root).as_posix() if path.is_relative_to(root) else "$study"
    if value in {"$", ".", ""} or ".." in value.split("/") or not re.fullmatch(r"[A-Za-z0-9$._/\[\]-]{1,240}", value):
        return "$study"
    return value


def _checked_inputs(root: Path) -> tuple[dict, ReplayArchive]:
    try:
        root = checked_path(root)
        summary = road_load_summary(root)
        for case in summary["cases"]:
            if case["record_status"] == RecordStatus.INVALID:
                reason = "Native case record failed validation; inspect the case CSV and manifest."
                if case["reason"].endswith("CSV byte/hash mismatch"):
                    reason = "CSV byte/hash mismatch; inspect the case CSV and manifest."
                raise StudyError(ErrorCode.INPUT, case["case_id"], reason)
        archive = validate_replay_archive(root)
    except OSError as error:
        location = _diagnostic_path(root, str(error.filename or "$study"))
        raise StudyError(ErrorCode.IO, location, "Cannot read archived study evidence; check the file and permissions.") from error
    except StudyError as error:
        location = _diagnostic_path(root, error.path)
        reason = error.reason
        if error.code == ErrorCode.IO:
            reason = "Cannot read archived study metadata; check the file and permissions."
        elif reason.startswith("unsupported value: "):
            reason = "Unsupported evidence value; check the indicated field."
        raise StudyError(error.code, location, reason) from error
    if (archive.study_identity, archive.index_sha256) != (summary["study_identity"], summary["index_sha256"]):
        raise StudyError(ErrorCode.INPUT, "replays", "Study or index identity changed between road-load and replay validation.")
    return summary, archive


def _case_evidence(case: dict) -> dict:
    evidence = {name: case[name] for name in ("record_status", "status", "row_index", "csv_sha256", "manifest_sha256")}
    if case["record_status"] == RecordStatus.MISSING:
        evidence["reason"] = "Case CSV is missing; check the archived execution and case directory."
    elif case["record_status"] == RecordStatus.PARTIAL:
        evidence["reason"] = "Case record is incomplete; check the execution, CSV and manifest."
    elif case["status"] != MetricState.AVAILABLE:
        evidence["reason"] = case["reason"]
    return evidence


def _comparisons(summary: dict, cases: dict) -> list[dict]:
    savings = {(row["scenario_id"], row["candidate_id"]): row for row in summary["savings"]}
    comparisons = []
    for row in sorted(summary["comparisons"], key=lambda row: row["scenario_id"]):
        scenario = row["scenario_id"]
        case_ids = {name: row[name + "_case_id"] for name in ("baseline", *VARIANTS)}
        values, unavailable = {}, {}
        for name in VARIANTS:
            saving = savings[scenario, name]
            values[name] = saving["saving_W"]
            if values[name] is None:
                blockers = {role: cases[case_ids[role]]["reason"] for role in ("baseline", name)
                            if case_ids[role] and "reason" in cases[case_ids[role]]}
                unavailable[name] = {"status": saving["status"], "reason": blockers or saving["reason"]}
        comparison = {key: row[key] for key in ("scenario_id", "initial_speed_mps", "rolling_coefficient", "preferred")}
        comparison.update(case_ids=case_ids, savings_W=values)
        if unavailable:
            comparison["unavailable_savings"] = unavailable
        comparisons.append(comparison)
    return comparisons


def _findings(summary: dict) -> list[dict]:
    findings = []
    for finding in summary["measurement_findings"]:
        points = finding["points"]
        entry = {key: value for key, value in finding.items() if key != "points"}
        entry["scenario_ids"] = [point["scenario_id"] for point in points]
        if any(point["preferred"] == "unknown" for point in points):
            entry["reason"] = "The linked comparisons list the unavailable savings and their reasons."
        findings.append(entry)
    return findings


def _replay_evidence(archive: ReplayArchive) -> dict:
    accounting = archive.accounting
    receipts = []
    for receipt in archive.receipts:
        receipts.append({
            "path": receipt.artifact.path, "sha256": receipt.artifact.sha256, "state": receipt.state,
            "sequences": receipt.sequences, "invocations_consumed_at_receipt": receipt.invocations_consumed,
        })
    return {
        "status": "receipt_verified" if receipts else "not_checked", "receipts": receipts,
        "invocations_consumed": accounting.consumed, "invocations_remaining": accounting.remaining,
        "lock_present": accounting.lock_present, "unreceipted_sequences": archive.unreceipted_sequences,
        "missing_result_sequences": archive.missing_result_sequences,
    }


def _brief_from_evidence(summary: dict, archive: ReplayArchive) -> dict:
    """Project internally checked inputs without performing any evidence reads."""
    cases = {case["case_id"]: _case_evidence(case) for case in summary["cases"]}
    return {
        "schema": "longitudinal-road-load-brief-1",
        "study_identity": archive.study_identity, "index_sha256": archive.index_sha256,
        "record_integrity_complete": summary["record_integrity_complete"],
        "execution": {"path": "execution.json", "sha256": archive.execution_sha256, "status": summary["execution_status"]},
        "scientific_validation": summary["scientific_validation"],
        "index_numerical_reproduction": summary["numerical_reproduction"],
        "units": {"savings_W": "W", "initial_speed_mps": "m/s", "rolling_coefficient": "1", "force": "N", "time": "s"},
        "scope": {
            "conditions": "Legacy model, positive initial speed, flat road, no wind, zero throttle and brake.",
            "comparison": "Same-scenario baseline minus variant initial resistance power at sampled conditions.",
            "varied_parameters": VARIANTS,
            "case_csv_path": "cases/{case_id}/result.csv", "case_manifest_path": "cases/{case_id}/result.csv.manifest.json",
            "csv_columns": ["time_s", "speed_x_m_s", "rolling_x_N", "aero_x_N"],
            "row_index": "Zero-based data row after the CSV header.",
        },
        "case_evidence": cases, "comparisons": _comparisons(summary, cases),
        "measurement_findings": _findings(summary), "replay": _replay_evidence(archive),
    }


def _brief_text(summary: dict, archive: ReplayArchive) -> str:
    return json.dumps(_brief_from_evidence(summary, archive), sort_keys=True, allow_nan=False, separators=(",", ":"))


def print_road_load_brief(root: Path, print_bounded: Callable[[str, str], None]) -> int:
    """Read both evidence sources before publishing one brief to bounded stdout."""
    summary, archive = _checked_inputs(Path(os.path.abspath(root)))
    print_bounded(_brief_text(summary, archive), "road-load")
    comparable = all(row["preferred"] != "unknown" for row in summary["comparisons"])
    return 0 if summary["record_integrity_complete"] and comparable else 1
