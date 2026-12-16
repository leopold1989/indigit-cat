"""Readonly multi-record screen for calibration/holdout observation reuse (#172 interfaces only)."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any

from tools.qa.rd72_measurement_check import diagnose
from tools.qa.rd72_measurement_fields import MAX_RECORD_BYTES
from tools.qa.rd72_measurement_input import MeasurementInputError, parse_record_bytes, read_bounded_file

MAX_RECORDS = 8
MAX_TOTAL_BYTES = MAX_RECORD_BYTES * MAX_RECORDS
SCHEMA = "rd72-measurement-split-1"
CROSS = frozenset({("calibration", "holdout"), ("holdout", "calibration")})


def _emit(payload: dict) -> None:
    text = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    try:
        text.encode(sys.stdout.encoding or "utf-8")
    except UnicodeEncodeError:
        text = json.dumps(payload, ensure_ascii=True, sort_keys=True)
    print(text)


def _fail(error: str, code: int) -> int:
    _emit({"ok": False, "error": error, "pilot_write_approved": False})
    return code


def _norm(value: Any) -> Any:
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, list):
        return [_norm(v) for v in value]
    return value


def _token(text: str | None) -> str | None:
    if text is None:
        return None
    if not isinstance(text, str) or not text.strip():
        return None
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _obs_key(record: dict) -> tuple | None:
    qty, unit = record.get("observed_quantity"), record.get("observed_unit")
    speed, sunit = record.get("test_speed"), record.get("test_speed_unit")
    if qty is None or unit is None or speed is None or sunit is None:
        return None
    return (
        _norm(qty),
        unit,
        _norm(speed),
        sunit,
        _norm(record.get("vertical_force_per_tire")),
        record.get("vertical_force_unit"),
        _norm(record.get("inflation_pressure")),
        record.get("inflation_pressure_unit"),
        record.get("surface_or_drum"),
        record.get("test_type"),
        record.get("source_category"),
    )


def _load(path: Path, index: int) -> dict:
    data, nbytes = read_bounded_file(path)
    record = parse_record_bytes(data)
    report = diagnose(record)
    rid = record.get("record_id")
    rid_ok = isinstance(rid, str) and bool(rid.strip())
    src = record.get("source_locator")
    src_ok = isinstance(src, str) and bool(src.strip())
    return {
        "index": index,
        "bytes_read": nbytes,
        "sha256": hashlib.sha256(data).hexdigest(),
        "intended_use": record.get("intended_use"),
        "single_verdict": report["verdict"],
        "record_id_present": rid_ok,
        "source_locator_present": src_ok,
        "record_id_token": _token(rid) if rid_ok else None,
        "source_token": _token(src) if src_ok else None,
        "tire_token": _token(record.get("tire_identity")),
        "obs_key": _obs_key(record),
        "unit_clear": record.get("observed_unit") is not None and record.get("test_speed_unit") is not None,
        "condition_clear": record.get("test_speed") is not None and record.get("surface_or_drum") is not None,
    }


def screen(entries: list[dict]) -> dict:
    findings: list[dict] = []
    next_checks = [
        "Human review only; never auto-write into pilot or vehicle tables",
        "Different record_id alone does not prove independent observations",
        "Same tire identity or same scalar alone is not reuse",
        "Scientific validation remains unvalidated; pilot_write_approved=false",
    ]

    by_sha: dict[str, list[int]] = {}
    by_id: dict[str, list[int]] = {}
    for e in entries:
        by_sha.setdefault(e["sha256"], []).append(e["index"])
        if e["record_id_token"]:
            by_id.setdefault(e["record_id_token"], []).append(e["index"])

    for sha, idxs in by_sha.items():
        if len(idxs) > 1:
            findings.append({
                "code": "identical_raw_bytes",
                "confidence": "definite",
                "indices": idxs,
                "reason": "same original byte digest across inputs",
            })

    for token, idxs in by_id.items():
        if len(idxs) < 2:
            continue
        uses = {entries[i - 1]["intended_use"] for i in idxs}
        if uses & {"calibration"} and uses & {"holdout"}:
            findings.append({
                "code": "record_id_reuse_calibration_holdout",
                "confidence": "definite",
                "indices": idxs,
                "reason": "same record_id used for both calibration and holdout",
            })
        elif len(idxs) > 1:
            findings.append({
                "code": "within_batch_duplicate_record_id",
                "confidence": "definite",
                "indices": idxs,
                "reason": "duplicate record_id within the submitted batch",
            })

    for i, a in enumerate(entries):
        for b in entries[i + 1 :]:
            pair = (a["intended_use"], b["intended_use"])
            cross = pair in CROSS
            if a["source_token"] and a["source_token"] == b["source_token"]:
                findings.append({
                    "code": "same_source_locator",
                    "confidence": "possible",
                    "indices": [a["index"], b["index"]],
                    "reason": (
                        "same source locator token; may be distinct trials from one origin"
                        if cross else
                        "same source locator token within batch"
                    ),
                })
            if (
                cross
                and a["obs_key"] is not None
                and a["obs_key"] == b["obs_key"]
                and a["tire_token"]
                and a["tire_token"] == b["tire_token"]
            ):
                findings.append({
                    "code": "highly_similar_observation_cross_use",
                    "confidence": "high",
                    "indices": [a["index"], b["index"]],
                    "reason": "calibration/holdout share tire and observation+condition fingerprint",
                })
            elif cross and a["obs_key"] is not None and a["obs_key"] == b["obs_key"]:
                findings.append({
                    "code": "same_observation_values_cross_use",
                    "confidence": "possible",
                    "indices": [a["index"], b["index"]],
                    "reason": "same observation values/conditions across uses; tire/source may still differ",
                })

    for e in entries:
        if not e["record_id_present"]:
            findings.append({
                "code": "missing_record_id",
                "confidence": "blocking_gap",
                "indices": [e["index"]],
                "reason": "record identity absent; cannot prove independence",
            })
        if not e["source_locator_present"]:
            findings.append({
                "code": "missing_source_locator",
                "confidence": "blocking_gap",
                "indices": [e["index"]],
                "reason": "source locator absent; origin reuse cannot be ruled out",
            })
        if not e["unit_clear"] or not e["condition_clear"]:
            findings.append({
                "code": "unclear_units_or_conditions",
                "confidence": "blocking_gap",
                "indices": [e["index"]],
                "reason": "units or test conditions incomplete for reuse comparison",
            })
        if e["intended_use"] not in {"calibration", "holdout", "engineering_review", "archive_only"}:
            findings.append({
                "code": "missing_or_unknown_intended_use",
                "confidence": "blocking_gap",
                "indices": [e["index"]],
                "reason": "intended_use missing or outside known enumeration",
            })

    definite = [f for f in findings if f["confidence"] == "definite"]
    high = [f for f in findings if f["confidence"] == "high"]
    if definite or high:
        verdict = "reuse_or_conflict_for_review"
    elif findings:
        verdict = "insufficient_to_claim_independence"
    else:
        verdict = "no_definite_reuse_detected"
        next_checks.append("No definite reuse flag; still not scientific validation or independence proof")

    records_out = [{
        "index": e["index"],
        "sha256": e["sha256"],
        "bytes_read": e["bytes_read"],
        "intended_use": e["intended_use"],
        "single_verdict": e["single_verdict"],
        "record_id_present": e["record_id_present"],
        "source_locator_present": e["source_locator_present"],
    } for e in entries]

    return {
        "schema": SCHEMA,
        "ok": True,
        "pilot_write_approved": False,
        "scientific_validation": "unvalidated",
        "verdict": verdict,
        "record_count": len(entries),
        "records": records_out,
        "findings": findings,
        "next_checks": next_checks,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="RD72 calibration/holdout reuse screen (readonly)")
    parser.add_argument("--record", action="append", dest="records", required=True)
    args = parser.parse_args(argv)
    paths = [Path(p) for p in args.records]
    if len(paths) > MAX_RECORDS:
        return _fail("too_many_records", 1)
    if len(paths) < 2:
        return _fail("need_at_least_two_records", 1)
    entries: list[dict] = []
    total = 0
    try:
        for i, path in enumerate(paths, start=1):
            entry = _load(path, i)
            total += entry["bytes_read"]
            if total > MAX_TOTAL_BYTES:
                return _fail("total_byte_budget_exceeded", 1)
            entries.append(entry)
    except MeasurementInputError as error:
        code = 2 if str(error) == "cannot_read_input" else 1
        return _fail(str(error), code)
    report = screen(entries)
    _emit(report)
    if report["verdict"] == "reuse_or_conflict_for_review":
        return 1
    if report["verdict"] == "insufficient_to_claim_independence":
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
