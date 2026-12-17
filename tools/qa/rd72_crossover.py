"""Offline RD72 speed-crossover report for fixed Crr assumptions (CLI)."""

from __future__ import annotations

import json
import sys
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any

from tools.design_study.cli import ArgumentParser
from tools.design_study.errors import ErrorCode, StudyError
from tools.qa.rd72_interval_input import definition_diagnostic
from tools.qa.rd72_output import write_complete
from tools.qa.rd72_interval_math import (
    G,
    G_SOURCE,
    as_fraction,
    bind_study,
    json_float,
    preferred,
)
from tools.qa.study_plan_input import load_side_snapshot

SCHEMA = "rd72-crossover-1"
EXPECTED_STUDY_IDENTITY = "d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933"
EXIT_OK = 0
EXIT_FAIL = 2
MPS_TO_KMH = Fraction(18, 5)


def speed_squared_critical(crr: Fraction, rho: Fraction, delta_mass: Fraction, delta_cda: Fraction) -> Fraction:
    """v*^2 = 2 g Crr Δm / (ρ ΔCdA) for v>0 tie between mass and drag savings."""
    if crr < 0:
        raise ValueError("Crr must be non-negative")
    if rho <= 0 or delta_cda <= 0 or delta_mass <= 0 or G <= 0:
        raise ZeroDivisionError("speed critical undefined")
    return (2 * G * crr * delta_mass) / (rho * delta_cda)


def _isqrt(n: int) -> int:
    if n < 2:
        return n
    x = 1 << ((n.bit_length() + 1) // 2)
    while True:
        y = (x + n // x) // 2
        if y >= x:
            return x
        x = y


def fraction_sqrt(value: Fraction) -> tuple[Fraction, bool]:
    """Return (sqrt, exact). Approximate Decimal sqrt is display-only, not an exact score."""
    if value < 0:
        raise ValueError("negative radicand")
    if value == 0:
        return Fraction(0), True
    n, d = value.numerator, value.denominator
    sn, sd = _isqrt(n), _isqrt(d)
    if sn * sn == n and sd * sd == d:
        return Fraction(sn, sd), True
    return Fraction((Decimal(n) / Decimal(d)).sqrt()), False


def frac_payload(value: Fraction) -> dict[str, Any]:
    text = format(Decimal(value.numerator) / Decimal(value.denominator), "f")
    return {
        "numerator": value.numerator,
        "denominator": value.denominator,
        "decimal_text": text,
        "float64": json_float(value),
    }


def speed_display(speed: Fraction, *, exact_sqrt: bool) -> dict[str, Any]:
    return {
        "m_s": frac_payload(speed),
        "km_h_display": format(float(speed * MPS_TO_KMH), ".12g"),
        "m_s_display": format(float(speed), ".17g"),
        "sqrt_status": "exact" if exact_sqrt else "approximate_display_only",
    }


def _strict_assumption_flip(p_lo: str, p_hi: str) -> bool:
    """True only when the two Crr assumptions pick opposite mass vs drag winners (no ties)."""
    return {p_lo, p_hi} == {"lighter", "lower_drag"}


def classify_speed(
    speed: Fraction,
    *,
    crr_lo: Fraction,
    crr_hi: Fraction,
    v_lo_sq: Fraction,
    v_hi_sq: Fraction,
    rho: Fraction,
) -> dict[str, Any]:
    if speed <= 0:
        return {
            "relation": "invalid_nonpositive_speed",
            "note": "v=0 common zero power is not a valid crossover",
        }
    v_sq = speed * speed
    # Preferences at exact boundaries follow algebra on v*^2; do not use display sqrt.
    if v_sq == v_lo_sq:
        p_lo, p_hi = "tie", preferred(crr_hi, speed, rho)
        relation = "at_lower_crr_boundary"
    elif v_sq == v_hi_sq:
        p_lo, p_hi = preferred(crr_lo, speed, rho), "tie"
        relation = "at_higher_crr_boundary"
    else:
        p_lo = preferred(crr_lo, speed, rho)
        p_hi = preferred(crr_hi, speed, rho)
        if v_sq < v_lo_sq:
            relation = "below_both_boundaries"
        elif v_sq < v_hi_sq:
            relation = "between_boundaries"
        else:
            relation = "above_both_boundaries"
    return {
        "relation": relation,
        "preferred_at_crr_lo": p_lo,
        "preferred_at_crr_hi": p_hi,
        "assumption_flip": _strict_assumption_flip(p_lo, p_hi),
        "boundary_tie": p_lo == "tie" or p_hi == "tie",
        "v_squared_exact": frac_payload(v_sq),
    }


def _fail(json_path: str, reason: str, *, code: str = "invalid_input", study_identity: str | None = None) -> dict:
    payload = {
        "schema": SCHEMA,
        "command_status": "failed",
        "error": {"code": code, "path": json_path, "reason": reason},
        "diagnostics": [reason],
        "labels": ["assumed", "analytical", "unvalidated"],
        "scientific_validation": "unvalidated",
    }
    if study_identity is not None:
        payload["study_identity"] = study_identity
    return payload


def _emit(payload: dict) -> bool:
    text = json.dumps(payload, allow_nan=False, sort_keys=True)
    try:
        text.encode(sys.stdout.encoding or "utf-8")
    except UnicodeEncodeError:
        text = json.dumps(payload, allow_nan=False, ensure_ascii=True, sort_keys=True)
    return write_complete(sys.stdout, text + "\n")


def _scenario_crr_pair(definition) -> tuple[Fraction, Fraction]:
    values = {
        as_fraction(item.value)
        for scenario in definition.scenarios
        for item in scenario.overrides
        if item.name == "rolling-coefficient" and item.value is not None
    }
    if len(values) < 2:
        raise StudyError(ErrorCode.INPUT, "$.scenarios.rolling-coefficient", "need two distinct assumed Crr values")
    ordered = sorted(values)
    return ordered[0], ordered[-1]


def analyze(input_path: Path, *, expected_identity: str = EXPECTED_STUDY_IDENTITY) -> dict[str, Any]:
    try:
        digest, definition, plan = load_side_snapshot(input_path)
        bound = bind_study(definition, plan)
        crr_lo, crr_hi = _scenario_crr_pair(definition)
    except StudyError as error:
        code, path, reason = definition_diagnostic(error)
        return _fail(path, reason, code=code)
    except (ValueError, ZeroDivisionError, OSError) as error:
        return _fail("$input", f"invalid definition content: {error}")

    if bound["study_identity"] != expected_identity:
        return _fail(
            "$.study_identity",
            f"study_identity {bound['study_identity']} differs from expected pilot {expected_identity}",
            study_identity=bound["study_identity"],
        )
    if crr_lo >= crr_hi:
        return _fail("$.scenarios.rolling-coefficient", "need lo < hi Crr assumptions", study_identity=bound["study_identity"])

    rho, delta_mass, delta_cda = bound["rho"], bound["delta_mass"], bound["delta_cda"]
    v_lo_sq = speed_squared_critical(crr_lo, rho, delta_mass, delta_cda)
    v_hi_sq = speed_squared_critical(crr_hi, rho, delta_mass, delta_cda)
    v_lo, exact_lo = fraction_sqrt(v_lo_sq)
    v_hi, exact_hi = fraction_sqrt(v_hi_sq)

    samples = []
    for speed in sorted(bound["speeds"]):
        row = classify_speed(speed, crr_lo=crr_lo, crr_hi=crr_hi, v_lo_sq=v_lo_sq, v_hi_sq=v_hi_sq, rho=rho)
        row["speed"] = speed_display(speed, exact_sqrt=True)
        row["scenario_ids"] = sorted(bound["speeds"][speed])
        row["in_pilot_sample"] = True
        samples.append(row)

    regions = [
        {"id": "below_both_boundaries", "assumption_flip": False, "boundary_tie": False, "meaning": "both Crr prefer lighter", "extent": "analytical extension"},
        {"id": "at_lower_crr_boundary", "assumption_flip": False, "boundary_tie": True, "meaning": "lower Crr ties; higher Crr prefers lighter", "extent": "exact v^2 boundary"},
        {"id": "between_boundaries", "assumption_flip": True, "boundary_tie": False, "meaning": "Crr assumption flips lighter vs lower_drag", "extent": "analytical extension"},
        {"id": "at_higher_crr_boundary", "assumption_flip": False, "boundary_tie": True, "meaning": "higher Crr ties; lower Crr prefers lower_drag", "extent": "exact v^2 boundary"},
        {"id": "above_both_boundaries", "assumption_flip": False, "boundary_tie": False, "meaning": "both Crr prefer lower_drag", "extent": "analytical extension"},
    ]

    return {
        "schema": SCHEMA,
        "command_status": "ok",
        "study_identity": bound["study_identity"],
        "input": "$input",
        "input_sha256": digest,
        "case_count": bound["case_count"],
        "crr_assumptions": {
            "unit": "1",
            "source": "scenario rolling-coefficient.value (assumed; not measured CI)",
            "lower": frac_payload(crr_lo),
            "higher": frac_payload(crr_hi),
        },
        "constants": {
            "g_m_s2": frac_payload(G),
            "g_source": G_SOURCE,
            "rho_kg_m3": frac_payload(rho),
            "delta_mass_kg": frac_payload(delta_mass),
            "delta_cda_m2": frac_payload(delta_cda),
            "formula": {
                "v_star_squared": "2 * g * Crr * delta_m / (rho * delta_CdA)",
                "domain": "v > 0; v=0 is not a valid crossover",
            },
        },
        "boundaries": {
            "lower_crr": {
                "crr": frac_payload(crr_lo),
                "v_star_squared": frac_payload(v_lo_sq),
                "v_star": speed_display(v_lo, exact_sqrt=exact_lo),
            },
            "higher_crr": {
                "crr": frac_payload(crr_hi),
                "v_star_squared": frac_payload(v_hi_sq),
                "v_star": speed_display(v_hi, exact_sqrt=exact_hi),
            },
            "compare_note": "Ties use exact v^2 equality; display sqrt is approximate unless sqrt_status=exact.",
        },
        "regions": regions,
        "pilot_speed_samples": samples,
        "labels": ["assumed", "analytical", "unvalidated"],
        "scientific_validation": "unvalidated",
        "note": "Analytical constant-Crr flat-road no-wind extension. Not CSV/measured/driving advice.",
    }


def build_parser() -> ArgumentParser:
    parser = ArgumentParser(prog="python -B -m tools.qa.rd72_crossover", allow_abbrev=False)
    parser.add_argument("--input", required=True, type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except StudyError:
        result = _fail("$arguments", "pass --input FILE (see --help)")
    except SystemExit as error:
        return EXIT_FAIL if error.code else EXIT_OK
    else:
        result = analyze(args.input)
    if not _emit(result):
        return 1
    return EXIT_OK if result.get("command_status") == "ok" else EXIT_FAIL


if __name__ == "__main__":
    raise SystemExit(main())
