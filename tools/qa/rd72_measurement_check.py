"""Readonly offline precheck for RD72 rolling-resistance measurement intake."""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

from tools.qa.rd72_measurement_fields import (
    COMPLETE_FIELDS,
    INFLATION_CONTROL,
    INTENDED_USE,
    MAX_NOTES,
    MAX_RECORD_BYTES,
    MAX_STRING,
    OBSERVED_UNITS,
    PILOT_GAP_NOTES,
    PILOT_SPEED_KMH,
    PRESSURE_UNITS,
    REQUIRED_ALWAYS,
    ROOT_KEYS,
    SCHEMA,
    SOURCE_CATEGORIES,
    SPEED_UNITS,
    SURFACE_KINDS,
    TEST_TYPES,
    THERMAL_STATES,
    VERTICAL_FORCE_UNITS,
)

ROOT_KEY_SET = frozenset(ROOT_KEYS)


class MeasurementInputError(ValueError):
    """Malformed or oversized measurement record."""


def _reject_dup_keys(pairs: list[tuple[str, Any]]) -> dict:
    seen: set[str] = set()
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in seen:
            raise MeasurementInputError(f"duplicate key: {key}")
        seen.add(key)
        out[key] = value
    return out


def _finite_number(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise MeasurementInputError(f"{label} must be a finite number (bool rejected)")
    number = float(value)
    if not math.isfinite(number) or abs(number) >= 1e100:
        raise MeasurementInputError(f"{label} must be finite within bound")
    return number


def _opt_str(value: Any, label: str, *, limit: int = MAX_STRING) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or len(value) > limit or "\x00" in value:
        raise MeasurementInputError(f"{label} must be string/null within bounds")
    return value


def _opt_enum(value: Any, label: str, allowed: frozenset[str]) -> str | None:
    text = _opt_str(value, label)
    if text is not None and text not in allowed:
        raise MeasurementInputError(f"{label} not in allowed set")
    return text


def _opt_bool(value: Any, label: str) -> bool | None:
    if value is None:
        return None
    if not isinstance(value, bool):
        raise MeasurementInputError(f"{label} must be bool or null")
    return value


def _opt_num(payload: dict, key: str) -> float | None:
    value = payload.get(key)
    return None if value is None else _finite_number(value, key)


def parse_record_bytes(data: bytes) -> dict:
    if len(data) > MAX_RECORD_BYTES:
        raise MeasurementInputError("record exceeds byte budget")
    try:
        return parse_record_text(data.decode("utf-8"))
    except UnicodeDecodeError as error:
        raise MeasurementInputError("record is not valid UTF-8") from error


def parse_record_text(raw: str) -> dict:
    if len(raw.encode("utf-8")) > MAX_RECORD_BYTES:
        raise MeasurementInputError("record exceeds byte budget")
    try:
        payload = json.loads(raw, object_pairs_hook=_reject_dup_keys)
    except json.JSONDecodeError as error:
        raise MeasurementInputError(f"invalid JSON: {error.msg}") from error
    except RecursionError as error:
        raise MeasurementInputError("record structure too deep") from error
    if not isinstance(payload, dict):
        raise MeasurementInputError("record root must be an object")
    extras, missing = set(payload) - ROOT_KEY_SET, ROOT_KEY_SET - set(payload)
    if extras:
        raise MeasurementInputError(f"unknown root fields: {sorted(extras)}")
    if missing:
        raise MeasurementInputError(f"missing root fields: {sorted(missing)}")
    if payload.get("schema") != SCHEMA:
        raise MeasurementInputError("unsupported measurement schema")
    obs = payload.get("observed_quantity")
    if obs is None:
        observed: Any = None
    elif isinstance(obs, list):
        if len(obs) != 3:
            raise MeasurementInputError("observed_quantity ABC_tuple must have length 3")
        observed = [_finite_number(item, f"observed_quantity[{i}]") for i, item in enumerate(obs)]
    else:
        observed = _finite_number(obs, "observed_quantity")
    return {
        "schema": SCHEMA,
        "record_id": _opt_str(payload.get("record_id"), "record_id"),
        "source_locator": _opt_str(payload.get("source_locator"), "source_locator"),
        "source_category": _opt_enum(payload.get("source_category"), "source_category", SOURCE_CATEGORIES),
        "test_type": _opt_enum(payload.get("test_type"), "test_type", TEST_TYPES),
        "tire_identity": _opt_str(payload.get("tire_identity"), "tire_identity"),
        "tire_specification": _opt_str(payload.get("tire_specification"), "tire_specification"),
        "vertical_force_per_tire": _opt_num(payload, "vertical_force_per_tire"),
        "vertical_force_unit": _opt_enum(payload.get("vertical_force_unit"), "vertical_force_unit", VERTICAL_FORCE_UNITS),
        "inflation_pressure": _opt_num(payload, "inflation_pressure"),
        "inflation_pressure_unit": _opt_enum(payload.get("inflation_pressure_unit"), "inflation_pressure_unit", PRESSURE_UNITS),
        "inflation_control": _opt_enum(payload.get("inflation_control"), "inflation_control", INFLATION_CONTROL),
        "ambient_temperature_C": _opt_num(payload, "ambient_temperature_C"),
        "thermal_steady_state": _opt_enum(payload.get("thermal_steady_state"), "thermal_steady_state", THERMAL_STATES),
        "test_speed": _opt_num(payload, "test_speed"),
        "test_speed_unit": _opt_enum(payload.get("test_speed_unit"), "test_speed_unit", SPEED_UNITS),
        "surface_or_drum": _opt_enum(payload.get("surface_or_drum"), "surface_or_drum", SURFACE_KINDS),
        "surface_description": _opt_str(payload.get("surface_description"), "surface_description"),
        "observed_quantity": observed,
        "observed_unit": _opt_enum(payload.get("observed_unit"), "observed_unit", OBSERVED_UNITS),
        "correction_applied": _opt_bool(payload.get("correction_applied"), "correction_applied"),
        "correction_method": _opt_str(payload.get("correction_method"), "correction_method"),
        "uncertainty_note": _opt_str(payload.get("uncertainty_note"), "uncertainty_note"),
        "intended_use": _opt_enum(payload.get("intended_use"), "intended_use", INTENDED_USE),
        "notes": _opt_str(payload.get("notes"), "notes", limit=MAX_NOTES),
    }


def _speed_kmh(record: dict) -> float | None:
    speed, unit = record.get("test_speed"), record.get("test_speed_unit")
    if speed is None or unit is None:
        return None
    if unit == "km/h":
        return speed
    if unit == "m/s":
        return speed * 3.6
    if unit == "mph":
        return speed * 1.609344
    return None


def diagnose(record: dict) -> dict:
    missing = sorted(k for k in COMPLETE_FIELDS if record.get(k) is None)
    required_missing = sorted(k for k in REQUIRED_ALWAYS if record.get(k) is None)
    contradictions: list[str] = []
    condition_gaps: list[str] = []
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
    if unit in {"N/kN", "1"} and isinstance(record.get("observed_quantity"), list):
        contradictions.append("scalar RRC/Crr unit cannot use ABC_tuple quantity")
    if unit == "N/kN" and category == "road_measurement":
        condition_gaps.append("N/kN road_measurement is report-type RRC; not project dimensionless Crr")
    if unit == "1" and category == "tire_bench":
        condition_gaps.append("dimensionless 1 on tire_bench needs documented conversion; not UN R117 N/kN")
    if surface == "drum":
        condition_gaps.append("drum result is not automatically a flat-road target; curvature/method differences remain")
    if surface == "flat_road" and category == "tire_bench":
        contradictions.append("tire_bench source_category conflicts with flat_road surface_or_drum")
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
    notes = (record.get("notes") or "").lower()
    if record.get("intended_use") == "calibration_holdout" and (
        "pilot write" in notes or "write-in" in notes or "写入试点" in notes
    ):
        contradictions.append("calibration_holdout record cannot also claim pilot write-in")
    speed_kmh = _speed_kmh(record)
    if speed_kmh is not None and abs(speed_kmh - PILOT_SPEED_KMH) > 0.05:
        condition_gaps.append(f"test speed ≈ {speed_kmh:.4g} km/h differs from pilot 60 km/h; no silent rescale")
    if not record.get("uncertainty_note"):
        condition_gaps.append("measurement uncertainty not stated")
    if not record.get("tire_identity"):
        condition_gaps.append("tire identity missing; #111 cannot accept anonymous tire data")
    next_checks = [
        PILOT_GAP_NOTES,
        "Distinguish tire bench, road measurement, and vehicle A/B/C; never derive tire Crr from A-term alone",
        "No correction formula is applied by this tool; engineer must review methods",
    ]
    if contradictions:
        next_checks.append("Resolve contradictions before any engineering review")
    elif missing:
        next_checks.append("Fill null fields with measured values or keep null; never invent")
    else:
        next_checks.append("Record is structurally complete for engineer review only; still not auto-approved")
    if required_missing or contradictions:
        completeness, verdict = "invalid_or_incomplete", "reject_structure"
    elif missing:
        completeness, verdict = "incomplete", "gaps_for_review"
    else:
        completeness, verdict = "complete_for_review", "pending_engineer_review"
    return {
        "schema": SCHEMA,
        "verdict": verdict,
        "completeness": completeness,
        "pilot_write_approved": False,
        "missing_fields": missing,
        "contradictions": contradictions,
        "condition_gaps": condition_gaps,
        "next_checks": next_checks,
        "record_id": record.get("record_id"),
        "source_category": category,
        "observed_unit": unit,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="RD72 measurement intake precheck (readonly)")
    parser.add_argument("--input", required=True, help="path to measurement JSON record")
    args = parser.parse_args(argv)
    path = Path(args.input)
    label = path.name or "$input"
    try:
        data = path.read_bytes()
    except OSError:
        print(json.dumps({"ok": False, "error": "cannot_read_input", "input": label}, ensure_ascii=False))
        return 2
    try:
        report = diagnose(parse_record_bytes(data))
    except MeasurementInputError as error:
        print(json.dumps({"ok": False, "error": str(error), "input": label}, ensure_ascii=False))
        return 1
    print(json.dumps({"ok": True, "report": report}, ensure_ascii=False, sort_keys=True))
    return 1 if report["verdict"] == "reject_structure" else 3 if report["verdict"] == "gaps_for_review" else 0


if __name__ == "__main__":
    sys.exit(main())
