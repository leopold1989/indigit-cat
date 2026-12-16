"""Offline RD72 Crr-interval classifier for flat-road power-savings choice.

Binds #111 pilot definitions through tools.design_study loaders, derives the
critical rolling coefficient where Δm=50 kg and Δ(CdA)=0.03 m² save equal
initial road-load power (same closed form as G4 MEASUREMENT), and classifies a
user-supplied Crr hypothesis interval. Prints one stable finite JSON document
to stdout. Does not launch solvers, run external commands, or write files.
Scientific status remains unvalidated.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from fractions import Fraction
from pathlib import Path
from typing import Any

from tools.design_study.definition import load_definition
from tools.design_study.errors import ErrorCode, StudyError
from tools.design_study.planning import make_plan
from tools.design_study.schema import StudyDefinition, StudyPlan

SCHEMA = "rd72-interval-1"
EXPECTED_STUDY_IDENTITY = (
    "d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933"
)
G = Fraction("9.80665")
G_SOURCE = "fixed standard gravity 9.80665 m/s^2 (same as G1/G4 analytical)"
EXPECTED_DELTA_MASS = Fraction(50)
EXPECTED_DELTA_CDA = Fraction("0.03")

# Interval relation labels (exact strings required by RD72-G6).
REL_STRICT = "strictly one side"
REL_TOUCH = "touches boundary"
REL_TIE = "only tie"
REL_CROSS = "crosses"
REL_UNKNOWN = "unknown"
REL_ILLEGAL = "illegal"

EXIT_OK = 0
EXIT_FAIL = 2


def _finite(value: float) -> bool:
    return math.isfinite(value)


def _as_fraction(value: float | Fraction | str) -> Fraction:
    if isinstance(value, Fraction):
        return value
    return Fraction(str(value))


def _json_float(value: Fraction | float) -> float:
    number = float(value)
    if not _finite(number):
        raise ValueError(f"non-finite float payload: {value!r}")
    return number


def _param_map(parameters) -> dict[str, Any]:
    return {item.name: item for item in parameters}


def _require_value(parameters, name: str, path: str) -> Fraction:
    item = _param_map(parameters).get(name)
    if item is None or item.value is None:
        raise StudyError(ErrorCode.MISSING, path, f"missing {name}")
    if not _finite(float(item.value)):
        raise StudyError(ErrorCode.INPUT, path, f"non-finite {name}")
    return _as_fraction(item.value)


def saving_mass(crr: Fraction, speed: Fraction, delta_mass: Fraction = EXPECTED_DELTA_MASS) -> Fraction:
    """ΔP_m = Crr · Δm · g · v  (W)."""
    return crr * delta_mass * G * speed


def saving_drag(
    speed: Fraction,
    rho: Fraction,
    delta_cda: Fraction = EXPECTED_DELTA_CDA,
) -> Fraction:
    """ΔP_A = ½ · ρ · Δ(CdA) · v³  (W)."""
    return Fraction(1, 2) * rho * delta_cda * (speed ** 3)


def crr_critical(
    speed: Fraction,
    rho: Fraction,
    delta_mass: Fraction = EXPECTED_DELTA_MASS,
    delta_cda: Fraction = EXPECTED_DELTA_CDA,
) -> Fraction:
    """Crr* where mass and drag savings are exactly equal."""
    if speed <= 0:
        raise ZeroDivisionError("critical Crr undefined for non-positive speed")
    if delta_mass == 0 or G == 0:
        raise ZeroDivisionError("critical Crr undefined for zero mass delta or g")
    return (Fraction(1, 2) * rho * delta_cda * (speed * speed)) / (delta_mass * G)


def preferred(crr: Fraction, speed: Fraction, rho: Fraction) -> str:
    mass = saving_mass(crr, speed)
    drag = saving_drag(speed, rho)
    if mass > drag:
        return "lighter"
    if mass < drag:
        return "lower_drag"
    return "tie"


def classify_interval(lo: Fraction | None, hi: Fraction | None, critical: Fraction) -> str:
    """Classify closed [lo, hi] relative to critical without display rounding."""
    if lo is None and hi is None:
        return REL_UNKNOWN
    if lo is None or hi is None:
        return REL_ILLEGAL
    if hi < lo:
        return REL_ILLEGAL
    if lo == hi == critical:
        return REL_TIE
    if hi < critical or lo > critical:
        return REL_STRICT
    if lo < critical < hi:
        return REL_CROSS
    # Exactly one endpoint equals critical; the rest stays on one side.
    if lo == critical or hi == critical:
        return REL_TOUCH
    return REL_ILLEGAL


def _speed_label(speed: Fraction, scenario_ids: list[str]) -> str:
    for scenario_id in scenario_ids:
        if scenario_id.startswith("v") and "_" in scenario_id:
            return scenario_id.split("_", 1)[0]
    # Fall back to km/h tag from exact m/s literal when ids are synthetic.
    kmh = speed * Fraction(18, 5)
    if kmh == int(kmh):
        return f"v{int(kmh)}"
    return f"v{format(float(speed), '.17g')}mps"


def _endpoint_payload(crr: Fraction, speed: Fraction, rho: Fraction) -> dict[str, Any]:
    mass = saving_mass(crr, speed)
    drag = saving_drag(speed, rho)
    # Positive drag_minus_mass_W means lower_drag saves more (same sign as G4 Δ).
    delta = drag - mass
    return {
        "crr": _json_float(crr),
        "saving_mass_W": _json_float(mass),
        "saving_drag_W": _json_float(drag),
        "drag_minus_mass_W": _json_float(delta),
        "preferred": preferred(crr, speed, rho),
        "units": {"power": "W", "crr": "1"},
    }


def bind_study(definition: StudyDefinition, plan: StudyPlan) -> dict[str, Any]:
    """Extract flat-road comparison constants from a loaded definition/plan."""
    if definition.study_identity != plan.study_identity:
        raise StudyError(
            ErrorCode.INPUT,
            "$.study_identity",
            "definition and plan study_identity differ",
        )
    baseline = _param_map(definition.baseline)
    rho = _require_value(definition.baseline, "air-density-kg-m3", "$.baseline.air-density-kg-m3")
    mass_base = _require_value(definition.baseline, "mass-kg", "$.baseline.mass-kg")
    cda_base = _require_value(definition.baseline, "drag-area-m2", "$.baseline.drag-area-m2")
    grade = _require_value(definition.baseline, "road-grade", "$.baseline.road-grade")
    wind = _require_value(definition.baseline, "wind", "$.baseline.wind")
    if grade != 0:
        raise StudyError(ErrorCode.DOMAIN, "$.baseline.road-grade", "G6 limited to flat road (grade=0)")
    if wind != 0:
        raise StudyError(ErrorCode.DOMAIN, "$.baseline.wind", "G6 limited to zero wind")

    rolling = baseline.get("rolling-coefficient")
    if rolling is None or rolling.range is None:
        raise StudyError(ErrorCode.MISSING, "$.baseline.rolling-coefficient.range", "declared Crr range missing")
    declared_lo = _as_fraction(rolling.range[0])
    declared_hi = _as_fraction(rolling.range[1])
    if declared_hi < declared_lo:
        raise StudyError(ErrorCode.INPUT, "$.baseline.rolling-coefficient.range", "declared Crr range reversed")

    by_id = {candidate.id: candidate for candidate in definition.candidates}
    if "lighter" not in by_id or "lower_drag" not in by_id:
        raise StudyError(ErrorCode.MISSING, "$.candidates", "expected lighter and lower_drag candidates")
    mass_light = _require_value(by_id["lighter"].overrides, "mass-kg", "$.candidates.lighter.mass-kg")
    cda_drag = _require_value(by_id["lower_drag"].overrides, "drag-area-m2", "$.candidates.lower_drag.drag-area-m2")
    delta_mass = mass_base - mass_light
    delta_cda = cda_base - cda_drag
    if delta_mass != EXPECTED_DELTA_MASS or delta_cda != EXPECTED_DELTA_CDA:
        raise StudyError(
            ErrorCode.INPUT,
            "$.candidates",
            f"expected Δm={EXPECTED_DELTA_MASS} kg and Δ(CdA)={EXPECTED_DELTA_CDA} m^2, "
            f"got Δm={delta_mass} Δ(CdA)={delta_cda}",
        )

    speeds: dict[Fraction, list[str]] = {}
    for scenario in definition.scenarios:
        options = _param_map(scenario.overrides)
        if "initial-speed" not in options or options["initial-speed"].value is None:
            raise StudyError(ErrorCode.MISSING, f"$.scenarios.{scenario.id}.initial-speed", "missing speed")
        speed = _as_fraction(options["initial-speed"].value)
        if speed <= 0:
            raise StudyError(ErrorCode.DOMAIN, f"$.scenarios.{scenario.id}.initial-speed", "need positive initial speed")
        # Scenario-level grade/wind overrides must stay in-domain when present.
        if "road-grade" in options and options["road-grade"].value is not None:
            if _as_fraction(options["road-grade"].value) != 0:
                raise StudyError(ErrorCode.DOMAIN, f"$.scenarios.{scenario.id}.road-grade", "G6 limited to flat road")
        if "wind" in options and options["wind"].value is not None:
            if _as_fraction(options["wind"].value) != 0:
                raise StudyError(ErrorCode.DOMAIN, f"$.scenarios.{scenario.id}.wind", "G6 limited to zero wind")
        speeds.setdefault(speed, []).append(scenario.id)

    # Plan must expand the same candidate×scenario product (identity already bound).
    if not plan.cases:
        raise StudyError(ErrorCode.INPUT, "$.plan", "empty plan")

    return {
        "study_identity": definition.study_identity,
        "study_id": definition.study_id,
        "rho": rho,
        "delta_mass": delta_mass,
        "delta_cda": delta_cda,
        "declared_lo": declared_lo,
        "declared_hi": declared_hi,
        "speeds": speeds,
        "case_count": len(plan.cases),
    }


def analyze(
    input_path: Path,
    crr_min: float | None,
    crr_max: float | None,
    *,
    expected_identity: str = EXPECTED_STUDY_IDENTITY,
) -> dict[str, Any]:
    """Load definition/plan and classify the optional Crr interval per positive speed."""
    diagnostics: list[str] = []
    try:
        definition = load_definition(input_path)
        plan = make_plan(definition)
        bound = bind_study(definition, plan)
    except StudyError as error:
        return {
            "schema": SCHEMA,
            "command_status": "failed",
            "interval_relation": REL_ILLEGAL,
            "error": {"code": str(error.code), "path": error.path, "reason": error.reason},
            "diagnostics": [str(error)],
            "labels": ["assumed", "analytical", "unvalidated"],
            "scientific_validation": "unvalidated",
        }
    except (OSError, ValueError, ZeroDivisionError) as error:
        return {
            "schema": SCHEMA,
            "command_status": "failed",
            "interval_relation": REL_ILLEGAL,
            "error": {"code": "invalid_input", "path": str(input_path), "reason": str(error)},
            "diagnostics": [str(error)],
            "labels": ["assumed", "analytical", "unvalidated"],
            "scientific_validation": "unvalidated",
        }

    if bound["study_identity"] != expected_identity:
        return {
            "schema": SCHEMA,
            "command_status": "failed",
            "interval_relation": REL_ILLEGAL,
            "study_identity": bound["study_identity"],
            "expected_study_identity": expected_identity,
            "error": {
                "code": "invalid_input",
                "path": "$.study_identity",
                "reason": (
                    f"study_identity {bound['study_identity']} differs from "
                    f"expected pilot {expected_identity}"
                ),
            },
            "diagnostics": [
                f"study_identity {bound['study_identity']} != {expected_identity}"
            ],
            "labels": ["assumed", "analytical", "unvalidated"],
            "scientific_validation": "unvalidated",
        }

    min_given = crr_min is not None
    max_given = crr_max is not None
    lo: Fraction | None = None
    hi: Fraction | None = None

    if min_given ^ max_given:
        return {
            "schema": SCHEMA,
            "command_status": "failed",
            "interval_relation": REL_ILLEGAL,
            "study_identity": bound["study_identity"],
            "error": {
                "code": "invalid_input",
                "path": "--crr-min/--crr-max",
                "reason": "provide both --crr-min and --crr-max, or neither for conditional-only output",
            },
            "diagnostics": ["only one Crr bound was provided"],
            "labels": ["assumed", "analytical", "unvalidated"],
            "scientific_validation": "unvalidated",
        }

    if min_given and max_given:
        if not _finite(float(crr_min)) or not _finite(float(crr_max)):
            return {
                "schema": SCHEMA,
                "command_status": "failed",
                "interval_relation": REL_ILLEGAL,
                "study_identity": bound["study_identity"],
                "error": {
                    "code": "invalid_input",
                    "path": "--crr-min/--crr-max",
                    "reason": "Crr bounds must be finite",
                },
                "diagnostics": ["non-finite Crr bound"],
                "labels": ["assumed", "analytical", "unvalidated"],
                "scientific_validation": "unvalidated",
            }
        lo = _as_fraction(crr_min)
        hi = _as_fraction(crr_max)
        if hi < lo:
            return {
                "schema": SCHEMA,
                "command_status": "failed",
                "interval_relation": REL_ILLEGAL,
                "study_identity": bound["study_identity"],
                "error": {
                    "code": "invalid_input",
                    "path": "--crr-min/--crr-max",
                    "reason": "reversed bounds: crr-max < crr-min",
                },
                "diagnostics": [f"reversed bounds [{lo}, {hi}]"],
                "labels": ["assumed", "analytical", "unvalidated"],
                "scientific_validation": "unvalidated",
            }
        declared_lo = bound["declared_lo"]
        declared_hi = bound["declared_hi"]
        if lo < declared_lo or hi > declared_hi:
            return {
                "schema": SCHEMA,
                "command_status": "failed",
                "interval_relation": REL_ILLEGAL,
                "study_identity": bound["study_identity"],
                "error": {
                    "code": "out_of_domain",
                    "path": "--crr-min/--crr-max",
                    "reason": (
                        f"Crr bounds [{float(lo)}, {float(hi)}] outside declared "
                        f"rolling-coefficient range [{float(declared_lo)}, {float(declared_hi)}]"
                    ),
                },
                "diagnostics": ["Crr bounds outside declared parameter range"],
                "labels": ["assumed", "analytical", "unvalidated"],
                "scientific_validation": "unvalidated",
            }

    rho: Fraction = bound["rho"]
    declared_lo = bound["declared_lo"]
    declared_hi = bound["declared_hi"]
    speed_rows: list[dict[str, Any]] = []
    relations: list[str] = []
    remeasure: list[str] = []

    for speed in sorted(bound["speeds"]):
        scenario_ids = sorted(bound["speeds"][speed])
        label = _speed_label(speed, scenario_ids)
        critical = crr_critical(speed, rho)
        relation = classify_interval(lo, hi, critical)
        relations.append(relation)
        in_declared = declared_lo <= critical <= declared_hi
        out_of_domain = not in_declared
        if out_of_domain:
            diagnostics.append(
                f"{label}: critical Crr {format(float(critical), '.17g')} is outside "
                f"declared range [{float(declared_lo)}, {float(declared_hi)}] "
                "(math intersection only; do not write into research config)"
            )
        row: dict[str, Any] = {
            "speed_label": label,
            "speed_mps": _json_float(speed),
            "speed_basis": "pilot_json_float_literal",
            "scenario_ids": scenario_ids,
            "crr_critical": _json_float(critical),
            "crr_critical_text": format(float(critical), ".17g"),
            "crr_critical_in_declared_range": in_declared,
            "out_of_domain_math": out_of_domain,
            "interval_relation": relation,
            "choice_below_critical": "lower_drag",
            "choice_at_critical": "tie",
            "choice_above_critical": "lighter",
        }
        if lo is None and hi is None:
            row["conditional"] = {
                "if_crr_below_critical": "lower_drag",
                "if_crr_equals_critical": "tie",
                "if_crr_above_critical": "lighter",
                "note": "no user Crr interval; keep conditional judgment only",
            }
            row["endpoint_deltas_W"] = None
            row["stable_choice_in_interval"] = None
        else:
            assert lo is not None and hi is not None
            row["endpoint_deltas_W"] = {
                "at_crr_min": _endpoint_payload(lo, speed, rho),
                "at_crr_max": _endpoint_payload(hi, speed, rho),
            }
            if relation == REL_STRICT:
                side = preferred(lo, speed, rho)
                row["stable_choice_in_interval"] = side
            elif relation == REL_TIE:
                row["stable_choice_in_interval"] = "tie"
            else:
                row["stable_choice_in_interval"] = None
            if relation == REL_CROSS:
                remeasure.append(label)
                row["remeasure_priority"] = True
                row["remeasure_note"] = (
                    "interval crosses critical at this speed; a single Crr "
                    "measurement here is most likely to change lighter vs lower_drag"
                )
            else:
                row["remeasure_priority"] = False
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

    return {
        "schema": SCHEMA,
        "command_status": "ok",
        "study_identity": bound["study_identity"],
        "study_id": bound["study_id"],
        "input": str(input_path),
        "case_count": bound["case_count"],
        "constants": {
            "g_m_s2": _json_float(G),
            "g_source": G_SOURCE,
            "rho_kg_m3": _json_float(rho),
            "rho_source": "pilot baseline air-density-kg-m3.value",
            "delta_mass_kg": _json_float(bound["delta_mass"]),
            "delta_cda_m2": _json_float(bound["delta_cda"]),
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
            "min": _json_float(declared_lo),
            "max": _json_float(declared_hi),
            "unit": "1",
            "source": "baseline.rolling-coefficient.range",
        },
        "crr_interval": (
            None
            if lo is None
            else {
                "min": _json_float(lo),
                "max": _json_float(hi),
                "unit": "1",
                "note": (
                    "user hypothesis only; not a distribution, measurement error, "
                    "certification bound, or calibrated value"
                ),
            }
        ),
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
    parser = argparse.ArgumentParser(
        prog="python -B -m tools.qa.rd72_interval",
        description=(
            "Classify a user Crr interval against critical rolling resistance "
            "for equal mass vs CdA initial power savings (RD72-G6)."
        ),
    )
    parser.add_argument("--input", required=True, type=Path, help="Pilot longitudinal-design-study-1 JSON")
    parser.add_argument(
        "--crr-min",
        type=float,
        default=None,
        help="Inclusive lower Crr hypothesis (omit both min/max for conditional-only)",
    )
    parser.add_argument(
        "--crr-max",
        type=float,
        default=None,
        help="Inclusive upper Crr hypothesis (omit both min/max for conditional-only)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as error:
        code = error.code
        return EXIT_FAIL if code else EXIT_OK

    result = analyze(args.input, args.crr_min, args.crr_max)
    print(json.dumps(result, allow_nan=False, sort_keys=True), file=sys.stdout)
    return EXIT_OK if result.get("command_status") == "ok" else EXIT_FAIL


if __name__ == "__main__":
    raise SystemExit(main())
