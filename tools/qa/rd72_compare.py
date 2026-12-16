"""Offline RD72 analytical vs native road-load comparison (engineering check only).

Reads a verified study via tools.design_study.road_load.road_load_summary and two
UTF-8 CSVs from --reference-dir. Prints one stable JSON document to stdout.
Does not write files, launch solvers, or replay. Scientific status remains
unvalidated; exit code describes command success, not science pass/fail.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any

from tools.design_study.errors import StudyError
from tools.design_study.road_load import road_load_summary

REFERENCE_NAME = "reference.csv"
SAVINGS_NAME = "savings.csv"
REFERENCE_HEADER = [
    "candidate_id",
    "scenario_id",
    "speed_mps",
    "rolling_x_N",
    "aero_x_N",
    "power_W",
]
SAVINGS_HEADER = ["candidate_id", "scenario_id", "saving_W"]
CASE_FIELDS = ("speed_mps", "rolling_x_N", "aero_x_N", "power_W")

# Known #114 fixed bytes (informational; mismatch is diagnosed, not auto-corrected).
KNOWN_REFERENCE_SHA256 = "6f2d77945e77061666067b7cb300a26e96735904df2acd134adbd76d588bae21"
KNOWN_SAVINGS_SHA256 = "b3d326eb8a560e0b9398a8a59dbd019c38ed85518509a9349c076f74e3467048"
EXPECTED_STUDY_IDENTITY = "d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933"

EXIT_OK = 0
EXIT_USAGE = 2


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _finite(value: float) -> bool:
    return math.isfinite(value)


def _parse_float(text: str, path: str, field: str, diagnostics: list[str]) -> float | None:
    try:
        value = float(text)
    except ValueError:
        diagnostics.append(f"{path}:{field}: not a float: {text!r}")
        return None
    if not _finite(value):
        diagnostics.append(f"{path}:{field}: non-finite value: {text!r}")
        return None
    return value


def _load_table(
    path: Path,
    expected_header: list[str],
    value_fields: tuple[str, ...],
    diagnostics: list[str],
) -> list[dict[str, Any]]:
    if not path.is_file():
        diagnostics.append(f"missing file: {path.name}")
        return []
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        header = list(reader.fieldnames or [])
        if header != expected_header:
            diagnostics.append(
                f"{path.name}: header mismatch: got {header!r}, expected {expected_header!r}"
            )
            return []
        rows: list[dict[str, Any]] = []
        seen: set[tuple[str, str]] = set()
        for index, raw in enumerate(reader, start=2):
            candidate_id = (raw.get("candidate_id") or "").strip()
            scenario_id = (raw.get("scenario_id") or "").strip()
            key = (candidate_id, scenario_id)
            if not candidate_id or not scenario_id:
                diagnostics.append(f"{path.name}:line {index}: missing candidate_id or scenario_id")
                continue
            if key in seen:
                diagnostics.append(f"{path.name}: duplicate row for {candidate_id}/{scenario_id}")
                continue
            seen.add(key)
            entry: dict[str, Any] = {
                "candidate_id": candidate_id,
                "scenario_id": scenario_id,
                "line": index,
            }
            ok = True
            for field in value_fields:
                parsed = _parse_float(raw.get(field, ""), path.name, field, diagnostics)
                if parsed is None:
                    ok = False
                else:
                    entry[field] = parsed
            if ok:
                rows.append(entry)
        return rows


def _preferred(light: float | None, drag: float | None) -> tuple[str, str]:
    if light is None or drag is None:
        return "unknown", "missing comparable unrounded savings"
    if light > drag:
        return "lighter", "lighter has greater unrounded initial road-load power savings"
    if light < drag:
        return "lower_drag", "lower_drag has greater unrounded initial road-load power savings"
    return "tie", "equal unrounded savings"


def _max_abs_detail(
    rows: list[dict[str, Any]], field: str
) -> dict[str, Any]:
    best: dict[str, Any] | None = None
    for row in rows:
        delta = row.get("delta")
        if delta is None or field not in delta:
            continue
        abs_delta = abs(delta[field])
        candidate = {
            "field": field,
            "abs_delta": abs_delta,
            "candidate_id": row["candidate_id"],
            "scenario_id": row["scenario_id"],
            "case_id": row.get("case_id"),
            "native": row.get("native", {}).get(field),
            "analytical": row.get("analytical", {}).get(field),
            "signed_delta": delta[field],
        }
        if best is None or abs_delta > best["abs_delta"]:
            best = candidate
    return best or {
        "field": field,
        "abs_delta": None,
        "candidate_id": None,
        "scenario_id": None,
        "case_id": None,
        "native": None,
        "analytical": None,
        "signed_delta": None,
        "reason": "no matched finite pairs",
    }


def compare(study: Path, reference_dir: Path) -> dict[str, Any]:
    diagnostics: list[str] = []
    reference_path = reference_dir / REFERENCE_NAME
    savings_path = reference_dir / SAVINGS_NAME
    reference_sha = _sha256(reference_path) if reference_path.is_file() else None
    savings_sha = _sha256(savings_path) if savings_path.is_file() else None
    if reference_sha and reference_sha != KNOWN_REFERENCE_SHA256:
        diagnostics.append(
            f"reference.csv sha256 {reference_sha} differs from #114 fixed {KNOWN_REFERENCE_SHA256}"
        )
    if savings_sha and savings_sha != KNOWN_SAVINGS_SHA256:
        diagnostics.append(
            f"savings.csv sha256 {savings_sha} differs from #114 fixed {KNOWN_SAVINGS_SHA256}"
        )

    analytical_cases = {
        (row["candidate_id"], row["scenario_id"]): row
        for row in _load_table(reference_path, REFERENCE_HEADER, CASE_FIELDS, diagnostics)
    }
    analytical_savings = {
        (row["candidate_id"], row["scenario_id"]): row
        for row in _load_table(savings_path, SAVINGS_HEADER, ("saving_W",), diagnostics)
    }

    try:
        summary = road_load_summary(study)
    except StudyError as error:
        return {
            "schema": "rd72-compare-1",
            "command_status": "failed",
            "data_status": "unavailable",
            "error": {"code": error.code, "path": error.path, "reason": error.reason},
            "diagnostics": diagnostics + [str(error)],
            "reference": {
                "directory": str(reference_dir),
                "reference_sha256": reference_sha,
                "savings_sha256": savings_sha,
            },
        }

    identity = summary["study_identity"]
    if identity != EXPECTED_STUDY_IDENTITY:
        diagnostics.append(
            f"study_identity {identity} differs from expected pilot {EXPECTED_STUDY_IDENTITY}"
        )

    native_cases = {(row["candidate_id"], row["scenario_id"]): row for row in summary["cases"]}
    native_savings = {(row["candidate_id"], row["scenario_id"]): row for row in summary["savings"]}

    case_rows: list[dict[str, Any]] = []
    all_keys = sorted(set(analytical_cases) | set(native_cases))
    matched_cases = 0
    for key in all_keys:
        candidate_id, scenario_id = key
        analytical = analytical_cases.get(key)
        native = native_cases.get(key)
        row: dict[str, Any] = {
            "candidate_id": candidate_id,
            "scenario_id": scenario_id,
            "case_id": native.get("case_id") if native else None,
            "csv_sha256": native.get("csv_sha256") if native else None,
            "manifest_sha256": native.get("manifest_sha256") if native else None,
            "native_status": native.get("status") if native else "missing",
            "native_reason": native.get("reason") if native else "absent from road_load_summary",
        }
        if analytical is None:
            diagnostics.append(f"reference missing case {candidate_id}/{scenario_id}")
            row["match"] = "missing_analytical"
            case_rows.append(row)
            continue
        if native is None or native.get("status") != "available":
            row["match"] = "missing_native"
            row["analytical"] = {field: analytical[field] for field in CASE_FIELDS}
            case_rows.append(row)
            continue
        native_vals = {field: native[field] for field in CASE_FIELDS}
        analytical_vals = {field: analytical[field] for field in CASE_FIELDS}
        if any(native_vals[field] is None or not _finite(float(native_vals[field])) for field in CASE_FIELDS):
            diagnostics.append(f"native non-finite or null for {candidate_id}/{scenario_id}")
            row["match"] = "native_non_finite"
            case_rows.append(row)
            continue
        delta = {
            field: float(native_vals[field]) - float(analytical_vals[field]) for field in CASE_FIELDS
        }
        row.update(
            {
                "match": "compared",
                "native": native_vals,
                "analytical": analytical_vals,
                "delta": delta,  # native - analytical, same SI units per field
                "units": {
                    "speed_mps": "m/s",
                    "rolling_x_N": "N",
                    "aero_x_N": "N",
                    "power_W": "W",
                },
            }
        )
        matched_cases += 1
        case_rows.append(row)

    savings_rows: list[dict[str, Any]] = []
    savings_keys = sorted(set(analytical_savings) | set(native_savings))
    matched_savings = 0
    analytical_by_scenario: dict[str, dict[str, float | None]] = {}
    native_by_scenario: dict[str, dict[str, float | None]] = {}
    for key in savings_keys:
        candidate_id, scenario_id = key
        analytical = analytical_savings.get(key)
        native = native_savings.get(key)
        row = {
            "candidate_id": candidate_id,
            "scenario_id": scenario_id,
            "case_id": native.get("case_id") if native else None,
            "native_status": native.get("status") if native else "missing",
            "native_reason": native.get("reason") if native else "absent from road_load_summary",
        }
        analytical_by_scenario.setdefault(scenario_id, {})
        native_by_scenario.setdefault(scenario_id, {})
        if analytical is None:
            diagnostics.append(f"savings missing {candidate_id}/{scenario_id}")
            row["match"] = "missing_analytical"
            savings_rows.append(row)
            continue
        analytical_by_scenario[scenario_id][candidate_id] = analytical["saving_W"]
        if native is None or native.get("saving_W") is None or native.get("status") != "available":
            row["match"] = "missing_native"
            row["analytical_saving_W"] = analytical["saving_W"]
            native_by_scenario[scenario_id][candidate_id] = None
            savings_rows.append(row)
            continue
        native_saving = float(native["saving_W"])
        analytical_saving = float(analytical["saving_W"])
        native_by_scenario[scenario_id][candidate_id] = native_saving
        row.update(
            {
                "match": "compared",
                "native_saving_W": native_saving,
                "analytical_saving_W": analytical_saving,
                "delta_W": native_saving - analytical_saving,
                "unit": "W",
            }
        )
        matched_savings += 1
        savings_rows.append(row)

    ranking_rows: list[dict[str, Any]] = []
    for scenario_id in sorted(set(analytical_by_scenario) | set(native_by_scenario) | {
        row["scenario_id"] for row in summary["comparisons"]
    }):
        a_light = analytical_by_scenario.get(scenario_id, {}).get("lighter")
        a_drag = analytical_by_scenario.get(scenario_id, {}).get("lower_drag")
        n_light = native_by_scenario.get(scenario_id, {}).get("lighter")
        n_drag = native_by_scenario.get(scenario_id, {}).get("lower_drag")
        a_pref, a_reason = _preferred(a_light, a_drag)
        n_pref, n_reason = _preferred(n_light, n_drag)
        native_comparison = next(
            (row for row in summary["comparisons"] if row["scenario_id"] == scenario_id),
            None,
        )
        if a_pref == "unknown" or n_pref == "unknown":
            agreement = "insufficient_evidence"
        elif a_pref == n_pref:
            agreement = "agree" if a_pref != "tie" else "tie"
        else:
            agreement = "disagree"
        # Display-rounded tie trap: 1 W rounding may hide a real order.
        display_tie = False
        if a_light is not None and a_drag is not None and a_pref != "tie":
            display_tie = round(a_light) == round(a_drag)
        ranking_rows.append(
            {
                "scenario_id": scenario_id,
                "analytical_preferred": a_pref,
                "analytical_reason": a_reason,
                "analytical_lighter_W": a_light,
                "analytical_lower_drag_W": a_drag,
                "native_preferred": n_pref,
                "native_reason": n_reason,
                "native_lighter_W": n_light,
                "native_lower_drag_W": n_drag,
                "summary_preferred": native_comparison["preferred"] if native_comparison else None,
                "agreement": agreement,
                "display_rounding_tie_1W": display_tie,
            }
        )

    if matched_cases == 12 and matched_savings == 8 and not any(
        row["agreement"] == "disagree" for row in ranking_rows
    ) and not diagnostics:
        data_status = "complete_match_candidates"
    elif matched_cases or matched_savings:
        data_status = "partial_or_mismatch"
    else:
        data_status = "no_pairs"

    # Per-field max abs delta keeps units separate (never merge N with W).
    max_abs = {field: _max_abs_detail(case_rows, field) for field in CASE_FIELDS}
    savings_max = None
    for row in savings_rows:
        if row.get("delta_W") is None:
            continue
        abs_delta = abs(row["delta_W"])
        candidate = {
            "field": "saving_W",
            "abs_delta": abs_delta,
            "candidate_id": row["candidate_id"],
            "scenario_id": row["scenario_id"],
            "case_id": row.get("case_id"),
            "native": row.get("native_saving_W"),
            "analytical": row.get("analytical_saving_W"),
            "signed_delta": row["delta_W"],
            "unit": "W",
        }
        if savings_max is None or abs_delta > savings_max["abs_delta"]:
            savings_max = candidate

    return {
        "schema": "rd72-compare-1",
        "command_status": "ok",
        "data_status": data_status,
        "note": (
            "Exit code reflects command success only. data_status and per-field "
            "deltas are engineering checks; scientific_validation stays unvalidated. "
            "No science pass threshold is applied to ordinary float noise."
        ),
        "study": {
            "path": str(study),
            "study_identity": identity,
            "index_sha256": summary["index_sha256"],
            "execution_status": summary["execution_status"],
            "record_integrity_complete": summary["record_integrity_complete"],
            "numerical_reproduction": summary["numerical_reproduction"],
            "scientific_validation": summary["scientific_validation"],
        },
        "reference": {
            "directory": str(reference_dir),
            "reference_sha256": reference_sha,
            "savings_sha256": savings_sha,
            "known_reference_sha256": KNOWN_REFERENCE_SHA256,
            "known_savings_sha256": KNOWN_SAVINGS_SHA256,
            "reference_bytes_match_known": reference_sha == KNOWN_REFERENCE_SHA256,
            "savings_bytes_match_known": savings_sha == KNOWN_SAVINGS_SHA256,
        },
        "counts": {
            "analytical_cases": len(analytical_cases),
            "native_cases": len(native_cases),
            "matched_cases": matched_cases,
            "analytical_savings": len(analytical_savings),
            "native_savings": len(native_savings),
            "matched_savings": matched_savings,
        },
        "cases": case_rows,
        "savings": savings_rows,
        "rankings": ranking_rows,
        "max_abs_delta_by_field": max_abs,
        "max_abs_delta_saving_W": savings_max,
        "diagnostics": diagnostics,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -B -m tools.qa.rd72_compare",
        description="Compare native road_load_summary values to analytical RD72 CSVs.",
    )
    parser.add_argument("--study", required=True, type=Path, help="Existing design-study output directory")
    parser.add_argument(
        "--reference-dir",
        required=True,
        type=Path,
        help="Directory containing reference.csv and savings.csv (raw bytes)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as error:
        code = error.code
        return EXIT_USAGE if code else EXIT_OK

    study = args.study.resolve()
    reference_dir = args.reference_dir.resolve()
    if not study.is_dir():
        print(json.dumps({
            "schema": "rd72-compare-1",
            "command_status": "failed",
            "data_status": "unavailable",
            "diagnostics": [f"study is not a directory: {study}"],
        }, allow_nan=False, sort_keys=True), file=sys.stdout)
        return EXIT_USAGE
    if not reference_dir.is_dir():
        print(json.dumps({
            "schema": "rd72-compare-1",
            "command_status": "failed",
            "data_status": "unavailable",
            "diagnostics": [f"reference-dir is not a directory: {reference_dir}"],
        }, allow_nan=False, sort_keys=True), file=sys.stdout)
        return EXIT_USAGE

    result = compare(study, reference_dir)
    print(json.dumps(result, allow_nan=False, sort_keys=True), file=sys.stdout)
    return EXIT_OK if result.get("command_status") == "ok" else EXIT_USAGE


if __name__ == "__main__":
    raise SystemExit(main())
