"""Readonly offline precheck for RD72 rolling-resistance measurement intake."""

from __future__ import annotations

import argparse
import json
import sys
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

from tools.qa.rd72_measurement_fields import (
    COMPLETE_FIELDS,
    PILOT_GAP_NOTES,
    PILOT_SPEED_KMH,
    REQUIRED_ALWAYS,
    SCHEMA,
    abc_detail_documents_units,
    contact_condition_findings,
    looks_private_identifier,
    observed_role_findings,
)
from tools.qa.rd72_measurement_conditions import (
    physical_condition_facts,
    physical_reason_codes,
    render_physical_findings,
)
from tools.qa.rd72_measurement_input import (
    MeasurementInputError,
    parse_record_bytes,
    read_bounded_file,
)
from tools.qa.rd72_measurement_output import write_complete

# Exact km/h factors; do not mutate global Decimal context.
_MS_TO_KMH = Fraction(18, 5)  # 3.6
_MPH_TO_KMH = Fraction("1.609344")
_MAX_SPEED_DIGITS = 64  # coefficient digits and |exponent| cap (no unbounded big-int path)


def _emit(payload: dict) -> bool:
    # Always ASCII-safe JSON (\\uXXXX). Hosts like PowerShell 5.1 pipes must not
    # replace non-ASCII with '?'; parsed values stay intact after json.loads.
    text = json.dumps(payload, ensure_ascii=True, sort_keys=True)
    return write_complete(sys.stdout, text + "\n")


def _speed_as_fraction(speed) -> Fraction | None:
    """Exact rational from recorded speed; None when exponent/magnitude is out of bound."""
    if isinstance(speed, Decimal):
        if speed.is_nan() or speed.is_infinite():
            return None
        sign, digits, exp = speed.as_tuple()
        if abs(exp) > _MAX_SPEED_DIGITS or len(digits) > _MAX_SPEED_DIGITS:
            return None
        coeff = int("".join(str(d) for d in digits))
        if sign:
            coeff = -coeff
        if exp >= 0:
            return Fraction(coeff * (10 ** exp), 1)
        return Fraction(coeff, 10 ** (-exp))
    text = str(speed).strip()
    if not text or text.lower() in {"nan", "inf", "-inf", "+inf"}:
        return None
    try:
        frac = Fraction(text)
    except (ValueError, ZeroDivisionError):
        return None
    if (
        abs(frac.numerator).bit_length() > _MAX_SPEED_DIGITS * 4
        or abs(frac.denominator).bit_length() > _MAX_SPEED_DIGITS * 4
    ):
        return None
    return frac


def _speed_equals_pilot_kmh(record: dict) -> bool | None:
    """True/False when comparable exactly to pilot km/h; None if unit/value unsupported."""
    speed, unit = record.get("test_speed"), record.get("test_speed_unit")
    if speed is None or unit is None:
        return None
    value = _speed_as_fraction(speed)
    if value is None:
        return None
    pilot = Fraction(PILOT_SPEED_KMH)
    if unit == "km/h":
        return value == pilot
    if unit == "m/s":
        return value * _MS_TO_KMH == pilot
    if unit == "mph":
        return value * _MPH_TO_KMH == pilot
    return None


def _speed_literal(speed) -> str:
    if isinstance(speed, Decimal):
        return format(speed, "f")
    return str(speed)

def _absent(value) -> bool:
    if value is None:
        return True
    if isinstance(value, str) and not value.strip():
        return True
    return False


def diagnose(record: dict) -> dict:
    report, _reasons = assess(record)
    return report


def assess(record: dict) -> tuple[dict, tuple[str, ...]]:
    """Single-record report plus redacted physical reason codes from one fact pass."""
    missing = sorted(k for k in COMPLETE_FIELDS if _absent(record.get(k)))
    required_missing = sorted(k for k in REQUIRED_ALWAYS if _absent(record.get(k)))
    contradictions: list[str] = []
    condition_gaps: list[str] = []
    uncertainties: list[str] = []
    category, unit, test_type = record.get("source_category"), record.get("observed_unit"), record.get("test_type")
    surface, corr = record.get("surface_or_drum"), record.get("correction_applied")

    if category == "tire_bench" and unit == "ABC_tuple":
        contradictions.append("tire_bench cannot report vehicle coastdown ABC_tuple")
    if category == "vehicle_coastdown_poly" and unit in {"N/kN", "1"}:
        contradictions.append("vehicle_coastdown_poly cannot be read as tire RRC/Crr; keep A/B/C")
    if category == "vehicle_coastdown_poly" and test_type != "coastdown_poly_ABC":
        contradictions.append("vehicle_coastdown_poly requires test_type coastdown_poly_ABC")
    if test_type == "coastdown_poly_ABC" and unit != "ABC_tuple":
        contradictions.append("coastdown_poly_ABC requires observed_unit ABC_tuple")
    if unit == "ABC_tuple" and not isinstance(record.get("observed_quantity"), list):
        contradictions.append("ABC_tuple requires observed_quantity array of three finite numbers")
    if unit == "ABC_tuple" and not abc_detail_documents_units(record.get("observed_detail")):
        contradictions.append(
            "ABC_tuple requires observed_detail with A=force B=force/speed C=force/speed^2 "
            "in one self-consistent speed IV family (m/s or km/h); "
            "duplicates, unknown tokens, conflicts, and prefix-confused speed units reject"
        )
    if unit in {"N/kN", "1"} and isinstance(record.get("observed_quantity"), list):
        contradictions.append("scalar RRC/Crr unit cannot use ABC_tuple quantity")
    if unit == "N/kN" and category == "road_measurement":
        condition_gaps.append("N/kN road_measurement is report-type RRC; not project dimensionless Crr")
    if unit == "1" and category == "tire_bench":
        condition_gaps.append("dimensionless 1 on tire_bench needs documented conversion; not UN R117 N/kN")
    surf_c, surf_g, surf_u = contact_condition_findings(surface, category)
    contradictions.extend(surf_c)
    condition_gaps.extend(surf_g)
    uncertainties.extend(surf_u)
    role_c, role_g = observed_role_findings(test_type, unit)
    contradictions.extend(role_c)
    condition_gaps.extend(role_g)
    if corr is True and not record.get("correction_method"):
        contradictions.append("correction_applied true requires correction_method")
    if corr is False and record.get("correction_method"):
        contradictions.append("correction_applied false but correction_method is set")
    if record.get("vertical_force_per_tire") is not None and not record.get("vertical_force_unit"):
        contradictions.append("vertical_force_per_tire requires vertical_force_unit")
    if record.get("inflation_pressure") is not None and not record.get("inflation_pressure_unit"):
        contradictions.append("inflation_pressure requires inflation_pressure_unit")
    if record.get("test_speed") is not None and not record.get("test_speed_unit"):
        contradictions.append("test_speed requires test_speed_unit")
    vf = record.get("vertical_force_per_tire")
    if vf is not None and vf < 0:
        contradictions.append("vertical_force_per_tire must be non-negative under load semantics")
    press = record.get("inflation_pressure")
    if press is not None and press < 0:
        contradictions.append("inflation_pressure must be non-negative under pressure semantics")
    speed = record.get("test_speed")
    if speed is not None and speed <= 0:
        contradictions.append("test_speed must be positive under speed-magnitude semantics")
    facts = physical_condition_facts(record)
    extra_c, extra_g = render_physical_findings(facts)
    contradictions.extend(extra_c)
    condition_gaps.extend(extra_g)

    if record.get("inflation_control") == "unknown":
        uncertainties.append("inflation_control is unknown")
    if record.get("thermal_steady_state") == "unknown":
        uncertainties.append("thermal_steady_state is unknown")
    use = record.get("intended_use")
    if use in {"calibration", "holdout"}:
        condition_gaps.append(
            f"intended_use={use} is exclusive of the other; single-record precheck cannot confirm cross-batch dual use"
        )

    speed_match = _speed_equals_pilot_kmh(record)
    if speed_match is False:
        condition_gaps.append(
            f"test_speed recorded as {_speed_literal(record.get('test_speed'))} "
            f"{record.get('test_speed_unit')} (literal ≠ pilot {PILOT_SPEED_KMH} km/h); "
            "no silent rescale or correction"
        )
    elif (
        record.get("test_speed") is not None
        and record.get("test_speed_unit") in {"m/s", "km/h", "mph"}
        and speed_match is None
    ):
        uncertainties.append("test_speed magnitude or exponent out of bounded exact comparison")
    if not record.get("uncertainty_note"):
        condition_gaps.append("measurement uncertainty not stated")
    if not record.get("tire_identity"):
        condition_gaps.append("tire identity missing or blank; #111 cannot accept anonymous tire data")

    next_checks = [
        PILOT_GAP_NOTES,
        "Distinguish tire bench, road measurement, and vehicle A/B/C; never derive tire Crr from A-term alone",
        "No correction formula is applied by this tool; engineer must review methods",
        "Single-record precheck cannot detect cross-batch dual use of the same observation",
    ]
    if contradictions:
        next_checks.append("Resolve contradictions before any engineering review")
    elif missing:
        next_checks.append("Fill null/blank fields with measured values or keep null; never invent")
    else:
        next_checks.append("Structurally complete for engineer review only; not calibrated or independently validated")

    if required_missing or contradictions:
        completeness, verdict = "invalid_or_incomplete", "reject_structure"
    elif missing:
        completeness, verdict = "incomplete", "gaps_for_review"
    elif condition_gaps or uncertainties:
        completeness, verdict = "complete_with_condition_gaps", "condition_gaps_for_review"
    else:
        completeness, verdict = "complete_for_review", "pending_engineer_review"

    record_id = record.get("record_id")
    report = {
        "schema": SCHEMA,
        "verdict": verdict,
        "completeness": completeness,
        "pilot_write_approved": False,
        "missing_fields": missing,
        "contradictions": contradictions,
        "condition_gaps": condition_gaps,
        "uncertainties": uncertainties,
        "next_checks": next_checks,
        "record_id": None if looks_private_identifier(record_id) else record_id,
        "source_category": category,
        "observed_unit": unit,
        "intended_use": use,
    }
    return report, physical_reason_codes(facts)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="RD72 measurement intake precheck (readonly)")
    parser.add_argument("--input", required=True, help="path to measurement JSON record")
    args = parser.parse_args(argv)
    path = Path(args.input)
    label = path.name or "$input"
    try:
        data, nbytes = read_bounded_file(path)
        report = diagnose(parse_record_bytes(data))
    except MeasurementInputError as error:
        code = 2 if str(error) == "cannot_read_input" else 1
        return code if _emit({
            "ok": False,
            "error": str(error),
            "input": label,
            "bytes_read": None,
        }) else 1
    delivered = _emit({
        "ok": True,
        "bytes_read": nbytes,
        "report": report,
    })
    if report["verdict"] == "reject_structure":
        return 1
    if report["verdict"] in {"gaps_for_review", "condition_gaps_for_review"}:
        return 3 if delivered else 1
    return 0 if delivered else 1


if __name__ == "__main__":
    sys.exit(main())
