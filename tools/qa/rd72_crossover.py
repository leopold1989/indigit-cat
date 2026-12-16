"""Offline RD72 speed-crossover report for fixed Crr assumptions (CLI)."""

from __future__ import annotations

import hashlib
import json
import sys
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any

from tools.design_study.cli import ArgumentParser
from tools.design_study.definition import load_definition
from tools.design_study.errors import ErrorCode, StudyError
from tools.design_study.planning import make_plan
from tools.qa.rd72_interval_input import definition_diagnostic
from tools.qa.rd72_interval_math import (
    G,
    G_SOURCE,
    as_fraction,
    bind_study,
    json_float,
    preferred,
)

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


def fraction_sqrt(value: Fraction) -> Fraction:
    if value < 0:
        raise ValueError("negative radicand")
    if value == 0:
        return Fraction(0)
    n, d = value.numerator, value.denominator
    sn, sd = _isqrt(n), _isqrt(d)
    if sn * sn == n and sd * sd == d:
        return Fraction(sn, sd)
    return Fraction((Decimal(n) / Decimal(d)).sqrt())


def frac_payload(value: Fraction) -> dict[str, Any]:
    text = format(Decimal(value.numerator) / Decimal(value.denominator), "f")
    return {
        "numerator": value.numerator,
        "denominator": value.denominator,
        "decimal_text": text,
        "float64": json_float(value),
    }


def speed_display(speed: Fraction) -> dict[str, Any]:
    return {
        "m_s": frac_payload(speed),
        "km_h_display": format(float(speed * MPS_TO_KMH), ".12g"),
        "m_s_display": format(float(speed), ".17g"),
    }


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
        "assumption_flip": p_lo != p_hi,
        "v_squared_exact": frac_payload(v_sq),
    }


def _fail(path: str, reason: str, *, code: str = "invalid_input", study_identity: str | None = None) -> dict:
    payload = {
        "schema": SCHEMA,
        "command_status": "failed",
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


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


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
        definition = load_definition(input_path)
        bound = bind_study(definition, make_plan(definition))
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
    v_lo, v_hi = fraction_sqrt(v_lo_sq), fraction_sqrt(v_hi_sq)

    samples = []
    for speed in sorted(bound["speeds"]):
        row = classify_speed(speed, crr_lo=crr_lo, crr_hi=crr_hi, v_lo_sq=v_lo_sq, v_hi_sq=v_hi_sq, rho=rho)
        row["speed"] = speed_display(speed)
        row["scenario_ids"] = sorted(bound["speeds"][speed])
        row["in_pilot_sample"] = True
        samples.append(row)

    regions = [
        {"id": "below_both_boundaries", "assumption_flip": False, "meaning": "both Crr prefer lighter", "extent": "analytical extension"},
        {"id": "at_lower_crr_boundary", "assumption_flip": True, "meaning": "lower Crr ties; higher Crr prefers lighter", "extent": "exact v^2 boundary"},
        {"id": "between_boundaries", "assumption_flip": True, "meaning": "Crr assumption flips lighter vs lower_drag", "extent": "analytical extension"},
        {"id": "at_higher_crr_boundary", "assumption_flip": True, "meaning": "higher Crr ties; lower Crr prefers lower_drag", "extent": "exact v^2 boundary"},
        {"id": "above_both_boundaries", "assumption_flip": False, "meaning": "both Crr prefer lower_drag", "extent": "analytical extension"},
    ]

    return {
        "schema": SCHEMA,
        "command_status": "ok",
        "study_identity": bound["study_identity"],
        "input": _input_alias(input_path),
        "input_sha256": _file_sha256(input_path),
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
            "lower_crr": {"crr": frac_payload(crr_lo), "v_star_squared": frac_payload(v_lo_sq), "v_star": speed_display(v_lo)},
            "higher_crr": {"crr": frac_payload(crr_hi), "v_star_squared": frac_payload(v_hi_sq), "v_star": speed_display(v_hi)},
            "compare_note": "Ties use exact v^2 equality; never display rounding.",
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
    print(json.dumps(result, allow_nan=False, sort_keys=True), file=sys.stdout)
    return EXIT_OK if result.get("command_status") == "ok" else EXIT_FAIL


if __name__ == "__main__":
    raise SystemExit(main())
