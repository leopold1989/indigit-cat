"""Offline RD72 Crr-interval classifier (CLI + analyze)."""

from __future__ import annotations

import argparse
import json
import sys
from fractions import Fraction
from pathlib import Path
from typing import Any

from tools.design_study.definition import load_definition
from tools.design_study.errors import StudyError
from tools.design_study.planning import make_plan
from tools.qa.rd72_interval_input import BoundInputError, pair_bounds
from tools.qa.rd72_interval_math import (
    G,
    G_SOURCE,
    REL_CROSS,
    REL_ILLEGAL,
    REL_STRICT,
    REL_TIE,
    REL_TOUCH,
    REL_UNKNOWN,
    bind_study,
    classify_interval,
    crr_critical,
    endpoint_payload,
    json_float,
    preferred,
    saving_drag,
    saving_mass,
    speed_label,
)

SCHEMA = "rd72-interval-1"
EXPECTED_STUDY_IDENTITY = (
    "d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933"
)
EXIT_OK = 0
EXIT_FAIL = 2


def _fail(path: str, reason: str, *, code: str = "invalid_input", study_identity: str | None = None) -> dict:
    payload = {
        "schema": SCHEMA,
        "command_status": "failed",
        "interval_relation": REL_ILLEGAL,
        "error": {"code": code, "path": path, "reason": reason},
        "diagnostics": [reason],
        "labels": ["assumed", "analytical", "unvalidated"],
        "scientific_validation": "unvalidated",
    }
    if study_identity is not None:
        payload["study_identity"] = study_identity
    return payload


def _input_alias(path: Path) -> str:
    name = path.name
    return name if name and name not in {".", ".."} else "$input"


def analyze(
    input_path: Path,
    crr_min: float | str | Fraction | None,
    crr_max: float | str | Fraction | None,
    *,
    expected_identity: str = EXPECTED_STUDY_IDENTITY,
) -> dict[str, Any]:
    diagnostics: list[str] = []
    try:
        definition = load_definition(input_path)
        bound = bind_study(definition, make_plan(definition))
    except StudyError as error:
        alias = _input_alias(Path(input_path))
        code = str(error.code)
        # Map IO/budget failures to stable reasons without host paths or errno text.
        if code in {"input_io", "io"} or "No such file" in error.reason or "Errno" in error.reason:
            return _fail("$input", f"definition missing_or_unreadable: {alias}", code="io")
        reason = error.reason
        for token in (str(Path(input_path).resolve()), str(input_path)):
            if token and token in reason:
                reason = reason.replace(token, alias)
        import re
        reason = re.sub(r"(?i)(?:[A-Za-z]:)?(?:[/\\][^\s\"']+)+", alias, reason)
        return _fail("$input", reason, code=code)
    except OSError as error:
        kind = "permission_denied" if getattr(error, "errno", None) in {13, 1} else "missing_or_unreadable"
        return _fail("$input", f"definition {kind}: {_input_alias(Path(input_path))}", code="io")
    except (ValueError, ZeroDivisionError):
        return _fail("$input", "invalid definition content", code="invalid_input")

    if bound["study_identity"] != expected_identity:
        return _fail(
            "$.study_identity",
            f"study_identity {bound['study_identity']} differs from expected pilot {expected_identity}",
            study_identity=bound["study_identity"],
        )
    try:
        lo, hi, lo_text, hi_text = pair_bounds(crr_min, crr_max)
    except BoundInputError as error:
        return _fail("--crr-min/--crr-max", str(error), study_identity=bound["study_identity"])
    if (lo is None) ^ (hi is None):
        return _fail(
            "--crr-min/--crr-max",
            "provide both --crr-min and --crr-max, or neither for conditional-only output",
            study_identity=bound["study_identity"],
        )
    if lo is not None and hi is not None and hi < lo:
        return _fail(
            "--crr-min/--crr-max",
            "reversed bounds: crr-max < crr-min",
            study_identity=bound["study_identity"],
        )
    declared_lo, declared_hi = bound["declared_lo"], bound["declared_hi"]
    if lo is not None and hi is not None and (lo < declared_lo or hi > declared_hi):
        return _fail(
            "--crr-min/--crr-max",
            f"Crr bounds [{lo_text}, {hi_text}] outside declared rolling-coefficient range "
            f"[{declared_lo}, {declared_hi}]",
            code="out_of_domain",
            study_identity=bound["study_identity"],
        )

    rho: Fraction = bound["rho"]
    speed_rows: list[dict[str, Any]] = []
    relations: list[str] = []
    remeasure: list[str] = []
    for speed in sorted(bound["speeds"]):
        scenario_ids = sorted(bound["speeds"][speed])
        label = speed_label(speed, scenario_ids)
        critical = crr_critical(speed, rho)
        relation = classify_interval(lo, hi, critical)
        relations.append(relation)
        in_declared = declared_lo <= critical <= declared_hi
        if not in_declared:
            diagnostics.append(
                f"{label}: critical Crr {format(float(critical), '.17g')} is outside "
                f"declared range [{float(declared_lo)}, {float(declared_hi)}] "
                "(math intersection only; do not write into research config)"
            )
        row: dict[str, Any] = {
            "speed_label": label,
            "speed_mps": json_float(speed),
            "speed_basis": "pilot_json_float_literal",
            "scenario_ids": scenario_ids,
            "crr_critical": json_float(critical),
            "crr_critical_text": format(float(critical), ".17g"),
            "crr_critical_in_declared_range": in_declared,
            "out_of_domain_math": not in_declared,
            "interval_relation": relation,
            "choice_below_critical": "lower_drag",
            "choice_at_critical": "tie",
            "choice_above_critical": "lighter",
        }
        if lo is None:
            row["conditional"] = {
                "if_crr_below_critical": "lower_drag",
                "if_crr_equals_critical": "tie",
                "if_crr_above_critical": "lighter",
                "note": "no user Crr interval; keep conditional judgment only",
            }
            row["endpoint_deltas_W"] = None
            row["stable_choice_in_interval"] = None
        else:
            assert hi is not None
            row["endpoint_deltas_W"] = {
                "at_crr_min": endpoint_payload(lo, speed, rho),
                "at_crr_max": endpoint_payload(hi, speed, rho),
            }
            row["endpoint_directions"] = {
                "min_vs_critical": "below" if lo < critical else ("above" if lo > critical else "at"),
                "max_vs_critical": "below" if hi < critical else ("above" if hi > critical else "at"),
            }
            if relation == REL_STRICT:
                row["stable_choice_in_interval"] = preferred(lo, speed, rho)
            elif relation == REL_TIE:
                row["stable_choice_in_interval"] = "tie"
            else:
                row["stable_choice_in_interval"] = None
            row["remeasure_priority"] = relation == REL_CROSS
            if relation == REL_CROSS:
                remeasure.append(label)
                row["remeasure_note"] = (
                    "interval crosses critical at this speed; a different observed "
                    "Crr in this interval may change lighter vs lower_drag"
                )
        speed_rows.append(row)

    overall = REL_UNKNOWN
    if lo is not None and hi is not None:
        if any(item == REL_CROSS for item in relations):
            overall = REL_CROSS
        elif any(item == REL_TOUCH for item in relations):
            overall = REL_TOUCH
        elif relations and all(item == REL_TIE for item in relations):
            overall = REL_TIE
        elif relations and all(item == REL_STRICT for item in relations):
            overall = REL_STRICT
        else:
            overall = "mixed"

    crr_interval = None
    if lo is not None and hi is not None:
        crr_interval = {
            "min": json_float(lo),
            "max": json_float(hi),
            "min_text": lo_text,
            "max_text": hi_text,
            "unit": "1",
            "note": (
                "user hypothesis only; not a distribution, measurement error, "
                "certification bound, or calibrated value"
            ),
        }

    return {
        "schema": SCHEMA,
        "command_status": "ok",
        "study_identity": bound["study_identity"],
        "study_id": bound["study_id"],
        "input": _input_alias(Path(input_path)),
        "case_count": bound["case_count"],
        "constants": {
            "g_m_s2": json_float(G),
            "g_source": G_SOURCE,
            "rho_kg_m3": json_float(rho),
            "rho_source": "pilot baseline air-density-kg-m3.value",
            "delta_mass_kg": json_float(bound["delta_mass"]),
            "delta_cda_m2": json_float(bound["delta_cda"]),
            "formula": {
                "saving_mass_W": "Crr * delta_m * g * v",
                "saving_drag_W": "0.5 * rho * delta_CdA * v^3",
                "crr_critical": "(0.5 * rho * delta_CdA * v^2) / (delta_m * g)",
                "drag_minus_mass_sign": (
                    "positive => lower_drag saves more unrounded power; "
                    "negative => lighter; zero => tie"
                ),
            },
        },
        "declared_crr_range": {
            "min": json_float(declared_lo),
            "max": json_float(declared_hi),
            "unit": "1",
            "source": "baseline.rolling-coefficient.range",
        },
        "crr_interval": crr_interval,
        "interval_relation": overall,
        "speeds": speed_rows,
        "remeasure_priority_speeds": remeasure,
        "diagnostics": diagnostics,
        "labels": ["assumed", "analytical", "unvalidated"],
        "scientific_validation": "unvalidated",
        "note": (
            "Exit code reflects command success only. Interval classification is an "
            "engineering conditional on assumed flat-road initial power savings; "
            "it is not a prediction of energy use and does not change scientific_validation."
        ),
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -B -m tools.qa.rd72_interval")
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--crr-min", default=None)
    parser.add_argument("--crr-max", default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as error:
        return EXIT_FAIL if error.code else EXIT_OK
    result = analyze(args.input, args.crr_min, args.crr_max)
    print(json.dumps(result, allow_nan=False, sort_keys=True), file=sys.stdout)
    return EXIT_OK if result.get("command_status") == "ok" else EXIT_FAIL


if __name__ == "__main__":
    raise SystemExit(main())
