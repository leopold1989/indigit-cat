"""Compare verified native road-load records against RD72 analytical CSVs offline.

Exit 0 reports comparison data, including diagnostics. Exit 2 reports a command error.
Read qualification, ranking agreement and numerical differences separately.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from tools.design_study.errors import ErrorCode, StudyError
from tools.design_study.road_load import road_load_summary

from .rd72_reference import load_table


CASE_UNITS = {"speed_mps": "m/s", "rolling_x_N": "N", "aero_x_N": "N", "power_W": "W"}
CASE_FIELDS = tuple(CASE_UNITS)
SAVING_UNIT = {"saving_W": "W"}
KNOWN_REFERENCE_SHA256 = "6f2d77945e77061666067b7cb300a26e96735904df2acd134adbd76d588bae21"
KNOWN_SAVINGS_SHA256 = "b3d326eb8a560e0b9398a8a59dbd019c38ed85518509a9349c076f74e3467048"
EXPECTED_STUDY_IDENTITY = "d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933"
SCHEMA = "rd72-compare-1"
EXIT_OK = 0
EXIT_USAGE = 2


def _by_key(rows):
    return {(row["candidate_id"], row["scenario_id"]): row for row in rows}


def _pairs(native_rows, table, units, index_sha256):
    rows = []
    for key in sorted(native_rows.keys() | table.rows.keys()):
        native = native_rows.get(key, {})
        analytical = table.rows.get(key, {})
        status = native.get("status", "missing")
        native_values = {
            field: value for field in units
            if status == "available" and (value := native.get(field)) is not None and math.isfinite(value)
        }
        analytical_values = {field: analytical[field] for field in units if field in analytical}
        signed = {field: native_values[field] - analytical_values[field]
                  for field in native_values.keys() & analytical_values.keys()}
        delta = {field: value for field, value in signed.items() if math.isfinite(value)}
        if not analytical:
            match = "missing_analytical"
        elif status != "available":
            match = "missing_native"
        elif len(native_values) != len(units):
            match = "native_non_finite"
        elif len(delta) != len(units):
            match = "non_finite_delta"
        else:
            match = "compared"
        rows.append({
            "candidate_id": key[0], "scenario_id": key[1], "case_id": native.get("case_id"),
            "native_status": status, "native_reason": native.get("reason"),
            "match": match, "units": units, "native": native_values, "analytical": analytical_values,
            "delta": delta, "non_finite_delta_fields": sorted(signed.keys() - delta.keys()),
            "index_sha256": index_sha256, "reference_sha256": table.sha256,
            "analytical_line": analytical.get("line"),
        })
    return rows


def _native_trace(row):
    return {field: row.get(field) for field in ("case_id", "native_row_index", "csv_sha256", "manifest_sha256")}


def _trace_pairs(cases, savings, native_cases):
    by_key = _by_key(cases)
    for key, row in by_key.items():
        source = native_cases.get(key, {})
        row.update(native_row_index=source.get("row_index"), **{
            field: source.get(field) for field in ("csv_sha256", "manifest_sha256")
        })
    for row in savings:
        scenario = row["scenario_id"]
        baseline = by_key.get(("baseline", scenario), {})
        candidate = by_key.get((row["candidate_id"], scenario), {})
        row.update(
            baseline_case_id=baseline.get("case_id"),
            native_baseline=_native_trace(baseline), native_candidate=_native_trace(candidate),
            reference_cases_sha256=baseline.get("reference_sha256"),
            analytical_baseline_case_line=baseline.get("analytical_line"),
            analytical_candidate_case_line=candidate.get("analytical_line"),
            unit="W", native_saving_W=row["native"].get("saving_W"),
            analytical_saving_W=row["analytical"].get("saving_W"), delta_W=row["delta"].get("saving_W"),
        )


def _preferred(light, drag):
    if light is None or drag is None:
        return "unknown", "missing comparable unrounded savings"
    if light == drag:
        return "tie", "equal unrounded savings"
    preferred = "lighter" if light > drag else "lower_drag"
    return preferred, f"{preferred} has greater unrounded initial road-load power savings"


def _rankings(savings, native_rankings, index, reference_sha):
    pairs = _by_key(savings)
    scenarios = sorted({scenario for _, scenario in pairs} | native_rankings.keys())
    for scenario in scenarios:
        light = pairs.get(("lighter", scenario), {})
        drag = pairs.get(("lower_drag", scenario), {})
        a_light, a_drag = (row.get("analytical_saving_W") for row in (light, drag))
        n_light, n_drag = (row.get("native_saving_W") for row in (light, drag))
        analytical, a_reason = _preferred(a_light, a_drag)
        native, n_reason = _preferred(n_light, n_drag)
        if "unknown" in (analytical, native):
            agreement = "insufficient_evidence"
        elif analytical != native:
            agreement = "disagree"
        else:
            agreement = "tie" if analytical == "tie" else "agree"
        summary = native_rankings.get(scenario, {})
        yield {
            "scenario_id": scenario, "reference_sha256": reference_sha, "index_sha256": index,
            "analytical_preferred": analytical, "analytical_reason": a_reason,
            "analytical_lighter_W": a_light, "analytical_lower_drag_W": a_drag,
            "analytical_lighter_line": light.get("analytical_line"), "analytical_lower_drag_line": drag.get("analytical_line"),
            "native_preferred": native, "native_reason": n_reason, "native_lighter_W": n_light, "native_lower_drag_W": n_drag,
            "baseline_case_id": summary.get("baseline_case_id"), "lighter_case_id": light.get("case_id"),
            "lower_drag_case_id": drag.get("case_id"), "summary_preferred": summary.get("preferred"),
            "agreement": agreement,
            "display_rounding_tie_1W": analytical not in {"unknown", "tie"} and round(a_light) == round(a_drag),
        }


def _max_abs_detail(rows, field, unit, qualification):
    paired = [row for row in rows if field in row["delta"]]
    if not paired:
        return None
    best = max(paired, key=lambda row: abs(row["delta"][field]))
    delta = best["delta"][field]
    return {name: best[name] for name in (
        "candidate_id", "scenario_id", "case_id", "analytical_line", "index_sha256", "reference_sha256"
    )} | {
        "field": field, "unit": unit, "qualification": qualification, "abs_delta": abs(delta),
        "signed_delta": delta, "native": best["native"][field], "analytical": best["analytical"][field],
    }


def _case_max(rows, field, unit, qualification):
    return _max_abs_detail(rows, field, unit, qualification) or {
        "field": field, "unit": unit, "qualification": qualification, "abs_delta": None,
        "candidate_id": None, "scenario_id": None, "case_id": None, "native": None,
        "analytical": None, "signed_delta": None, "reason": "no matched finite pairs",
    }


def _failure(error, diagnostics=(), **details):
    return {
        "schema": SCHEMA, "command_status": "failed", "data_status": "unavailable", "value_status": "unavailable",
        "qualification": {"status": "diagnostic_only", "reasons": ["command_failed"]},
        "error": {"code": error.code, "path": error.path, "reason": error.reason},
        "diagnostics": [*diagnostics, str(error)], **details,
    }


def _directory(path):
    try:
        return path.resolve(strict=True) if path.is_dir() else None
    except (OSError, ValueError):
        return None


def compare(study: Path, reference_dir: Path) -> dict:
    study_path, reference_path = _directory(study), _directory(reference_dir)
    for label, path, resolved in (("study", study, study_path), ("reference-dir", reference_dir, reference_path)):
        if resolved is None:
            return _failure(StudyError(ErrorCode.IO, label, f"not a readable directory: {path}"))
    reference = load_table(reference_path / "reference.csv", CASE_FIELDS)
    savings = load_table(reference_path / "savings.csv", tuple(SAVING_UNIT))
    issues = reference.issues + savings.issues
    diagnostics = [f"{i['file']}:{i['line'] or '-'}: {i['reason']}" for i in issues]
    reference_ok = reference.sha256 == KNOWN_REFERENCE_SHA256
    savings_ok = savings.sha256 == KNOWN_SAVINGS_SHA256
    sources = {
        "directory": str(reference_path), "reference_sha256": reference.sha256, "savings_sha256": savings.sha256,
        "known_reference_sha256": KNOWN_REFERENCE_SHA256, "known_savings_sha256": KNOWN_SAVINGS_SHA256,
        "reference_bytes_match_known": reference_ok, "savings_bytes_match_known": savings_ok, "issues": issues,
    }
    try:
        summary = road_load_summary(study_path)
    except StudyError as error:
        return _failure(error, diagnostics, reference=sources)
    except (OSError, UnicodeError):
        return _failure(StudyError(ErrorCode.IO, str(study_path), "unable to read study records"),
                        diagnostics, reference=sources)

    index = summary["index_sha256"]
    native_cases, native_savings = _by_key(summary["cases"]), _by_key(summary["savings"])
    cases = _pairs(native_cases, reference, CASE_UNITS, index)
    saving_rows = _pairs(native_savings, savings, SAVING_UNIT, index)
    _trace_pairs(cases, saving_rows, native_cases)
    native_rankings = {row["scenario_id"]: row for row in summary["comparisons"]}
    rankings = list(_rankings(saving_rows, native_rankings, index, savings.sha256))
    all_rows = cases + saving_rows
    matched_cases = sum(row["match"] == "compared" for row in cases)
    matched_savings = sum(row["match"] == "compared" for row in saving_rows)
    pairs_complete = len(cases) == matched_cases == 12 and len(saving_rows) == matched_savings == 8
    rankings_complete = len(rankings) == 4 and all(r["agreement"] != "insufficient_evidence" for r in rankings)
    checks = {
        "study_identity_mismatch": summary["study_identity"] == EXPECTED_STUDY_IDENTITY,
        "reference_sha256_mismatch": reference_ok, "savings_sha256_mismatch": savings_ok,
        "invalid_reference_rows": not issues,
        "incomplete_study_records": summary["record_integrity_complete"] and summary["execution_status"] == "completed",
        "incomplete_pairs": pairs_complete, "incomplete_rankings": rankings_complete,
    }
    reasons = [reason for reason, passed in checks.items() if not passed]
    diagnostics.extend(reasons)
    status = "diagnostic_only" if reasons else "qualified"
    for row in all_rows + rankings:
        row["qualification"] = status
    for row in all_rows:
        if row["match"] != "compared":
            diagnostics.append(f"{row['candidate_id']}/{row['scenario_id']}: {row['match']}")
    for ranking in rankings:
        if reasons and ranking["agreement"] != "insufficient_evidence":
            ranking["diagnostic_agreement"], ranking["agreement"] = ranking["agreement"], "diagnostic_only"
    values = [value for row in all_rows for value in row["delta"].values()]
    value_status = ("different" if any(values) else "equal" if pairs_complete else
                    "incomplete" if values else "unavailable")
    data_status = ("complete_match_candidates" if status == "qualified" and value_status == "equal"
                   else "partial_or_mismatch" if values else "no_pairs")
    return {
        "schema": SCHEMA, "command_status": "ok", "data_status": data_status, "value_status": value_status,
        "qualification": {"status": status, "reasons": reasons},
        "note": "Exit 0 means a report was produced. Deltas use native minus analytical without a tolerance.",
        "study": {"path": str(study_path), **{field: summary[field] for field in (
            "study_identity", "index_sha256", "execution_status", "record_integrity_complete",
            "numerical_reproduction", "scientific_validation",
        )}},
        "reference": sources, "cases": cases, "savings": saving_rows, "rankings": rankings,
        "counts": {
            "analytical_cases": len(reference.rows), "native_cases": len(native_cases), "matched_cases": matched_cases,
            "analytical_savings": len(savings.rows), "native_savings": len(native_savings), "matched_savings": matched_savings,
        },
        "max_abs_delta_by_field": {field: _case_max(cases, field, unit, status)
                                   for field, unit in CASE_UNITS.items()},
        "max_abs_delta_saving_W": _max_abs_detail(saving_rows, "saving_W", "W", status),
        "diagnostics": diagnostics,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Compare verified native and analytical RD72 road loads.")
    parser.add_argument("--study", required=True, type=Path, help="Existing design-study output directory")
    parser.add_argument("--reference-dir", required=True, type=Path, help="Directory with raw reference.csv and savings.csv")
    return parser


def main(argv: list[str] | None = None) -> int:
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as error:
        return EXIT_USAGE if error.code else EXIT_OK
    result = compare(args.study, args.reference_dir)
    print(json.dumps(result, allow_nan=False, sort_keys=True))
    return EXIT_OK if result["command_status"] == "ok" else EXIT_USAGE


if __name__ == "__main__":
    raise SystemExit(main())
