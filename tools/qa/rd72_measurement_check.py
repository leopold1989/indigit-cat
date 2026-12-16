"""Readonly RD72 measurement precheck. Never approves a pilot write."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from tools.qa.rd72_measurement_fields import MAX_BYTES, MeasurementInputError, parse_record_bytes

REPORT = "rd72-measurement-check-1"
_NAME = re.compile(r"[A-Za-z0-9._-]{1,80}")
_ALWAYS = (
    "record.id", "record.locator", "source_class", "test_type",
    "tire.brand", "tire.model", "tire.size_marking", "tire.dot_code",
    "vertical_force.per_tire_value", "vertical_force.unit",
    "inflation.value", "inflation.unit", "inflation.control",
    "temperature.ambient_value", "temperature.tire_value", "temperature.unit", "temperature.thermal_state",
    "speed.value", "speed.unit", "surface.kind", "surface.grade", "surface.wind",
    "quantity.family", "correction.applied", "purpose.calibration", "purpose.holdout",
)
_TEST = {
    "tire_bench": frozenset({"steady", "stepwise_coastdown"}),
    "tire_road": frozenset({"road_measurement"}),
    "vehicle_coastdown": frozenset({"vehicle_coastdown"}),
}
_SURF = {"tire_bench": "tire_drum", "tire_road": "flat_road", "vehicle_coastdown": "flat_road"}
_FAM = {
    "tire_bench": frozenset({"crr_dimensionless", "rrc_n_per_kn", "force_n"}),
    "tire_road": frozenset({"crr_dimensionless", "rrc_n_per_kn", "force_n"}),
    "vehicle_coastdown": frozenset({"vehicle_abc"}),
}
_UNIT = {"crr_dimensionless": "1", "rrc_n_per_kn": "N/kN", "force_n": "N"}
_ABC = ("a", "a_unit", "b", "b_unit", "c", "c_unit")
_NEXT = {
    "speed_mismatch": "Retained speed is not 60 km/h; do not convert it.",
    "drum_not_road_target": "Tire-drum result is not a flat-road target.",
    "bench_not_road_question": "Tire-bench record is not the flat-road question.",
    "grade_not_level": "Question assumes a level road.",
    "wind_not_calm": "Question assumes calm air.",
    "not_thermal_steady": "Thermal state is not steady.",
    "unit_not_dimensionless": "N/kN stays N/kN; project coefficient unit is 1.",
    "force_not_coefficient": "Force is not a coefficient; do not divide by load.",
    "abc_not_crr": "Do not read polynomial term A as tire Crr.",
    "outside_declared_range": "Dimensionless value is outside declared planning range [0, 0.02].",
    "correction_not_raw": "Corrected values stay labeled; formulas are not applied.",
    "dual_purpose": "Split calibration and holdout into two records.",
    "purpose_unset": "Choose exactly one of calibration or holdout.",
    "purpose_incomplete": "Set both purpose flags so one use is explicit.",
}
_FIXED = (
    "Do not write this record into the pilot.",
    "Engineer review is required; completion is not approval.",
    "Locator text was not opened, fetched, or executed.",
    "No correction or unit conversion was applied.",
    "Tire bench, tire road, and vehicle coastdown stay separate.",
)


def _get(record: dict, path: str):
    cur: object = record
    for part in path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            raise KeyError(path)
        cur = cur[part]
    return cur


def _item(code: str, path: str, detail: str) -> dict:
    return {"code": code, "detail": detail, "path": path}


def assess(record: dict, input_name: str) -> dict:
    missing = [f"$.{path}" for path in _ALWAYS if _get(record, path) is None]
    contradictions: list[dict] = []
    conditions: list[dict] = []

    def contra(code: str, path: str, detail: str) -> None:
        contradictions.append(_item(code, path, detail))

    def cond(code: str, path: str) -> None:
        conditions.append(_item(code, path, _NEXT[code]))

    source, test = record["source_class"], record["test_type"]
    surface, quantity = record["surface"], record["quantity"]
    family, abc = quantity["family"], quantity["vehicle_abc"]
    if source and test and test not in _TEST[source]:
        contra("source_test", "$.test_type", "test type does not match source class")
    if source and surface["kind"] and surface["kind"] != _SURF[source]:
        contra("source_surface", "$.surface.kind", "surface does not match source class")
    if source and family and family not in _FAM[source]:
        contra("source_family", "$.quantity.family", "quantity family does not match source class")
    if family in _UNIT:
        if quantity["value"] is None:
            missing.append("$.quantity.value")
        if quantity["unit"] is None:
            missing.append("$.quantity.unit")
        elif quantity["unit"] != _UNIT[family]:
            contra("family_unit", "$.quantity.unit", "unit does not match quantity family")
        if any(abc[key] is not None for key in _ABC):
            contra("scalar_with_polynomial", "$.quantity.vehicle_abc", "scalar family cannot carry A/B/C")
    elif family == "vehicle_abc":
        if quantity["value"] is not None or quantity["unit"] is not None:
            contra("polynomial_with_scalar", "$.quantity.value", "polynomial family cannot carry a scalar coefficient")
        missing.extend(f"$.quantity.vehicle_abc.{key}" for key in _ABC if abc[key] is None)
    if surface["kind"] == "tire_drum" and surface["drum_diameter_m"] is None:
        missing.append("$.surface.drum_diameter_m")
    if surface["kind"] == "flat_road" and surface["drum_diameter_m"] is not None:
        contra("drum_on_road", "$.surface.drum_diameter_m", "flat road cannot include a drum diameter")
    if surface["kind"] is None and surface["drum_diameter_m"] is not None:
        contra("drum_without_surface", "$.surface.drum_diameter_m", "drum diameter set without a surface kind")
    applied, method = record["correction"]["applied"], record["correction"]["method"]
    if (applied is False or applied is None) and method is not None:
        contra("correction_method", "$.correction.method", "method set while correction is not true")
    if applied is True and method is None:
        contra("correction_method", "$.correction.method", "correction true requires a method label")
    cal, hold = record["purpose"]["calibration"], record["purpose"]["holdout"]
    if cal is True and hold is True:
        contra("dual_purpose", "$.purpose", "one record cannot be both calibration and holdout")
    elif cal is False and hold is False:
        contra("purpose_unset", "$.purpose", "record declares neither calibration nor holdout")
    elif (cal is None) != (hold is None):
        contra("purpose_incomplete", "$.purpose", "both purpose flags are required")
    uv, uu, note = (record["uncertainty"][key] for key in ("value", "unit", "note"))
    if uv is None and uu is None and note is None:
        missing.append("$.uncertainty")
    elif (uv is None) != (uu is None):
        contra("uncertainty_half", "$.uncertainty", "uncertainty value and unit must both be set or null")
    elif family == "vehicle_abc" and uv is not None:
        contra("uncertainty_on_polynomial", "$.uncertainty.value", "numeric uncertainty is not interpreted for A/B/C")
    elif family in _UNIT and uv is not None and quantity["unit"] and uu != quantity["unit"]:
        contra("uncertainty_unit", "$.uncertainty.unit", "uncertainty unit must match the retained quantity unit")
    elif uv == 0:
        contra("uncertainty_zero", "$.uncertainty.value", "zero is not a substitute for an unknown uncertainty")
    temps = (record["temperature"]["ambient_value"], record["temperature"]["tire_value"])
    unit = record["temperature"]["unit"]
    if unit is None and any(item is not None for item in temps):
        contra("temperature_half", "$.temperature.unit", "temperature values require a source unit")
    if unit is not None and all(item is None for item in temps):
        contra("temperature_half", "$.temperature.unit", "temperature unit set without values")
    for group, keys, code in (
        ("vertical_force", ("per_tire_value", "unit"), "force_half"),
        ("inflation", ("value", "unit"), "inflation_half"),
        ("speed", ("value", "unit"), "speed_half"),
    ):
        left, right = record[group][keys[0]], record[group][keys[1]]
        if (left is None) != (right is None):
            contra(code, f"$.{group}", "value and unit must both be set or null")
    speed = record["speed"]
    if speed["value"] is not None and speed["unit"] is not None and (speed["unit"] != "km/h" or speed["value"] != 60):
        cond("speed_mismatch", "$.speed")
    if surface["kind"] == "tire_drum":
        cond("drum_not_road_target", "$.surface.kind")
    if source == "tire_bench":
        cond("bench_not_road_question", "$.source_class")
    if surface["grade"] == "not_level":
        cond("grade_not_level", "$.surface.grade")
    if surface["wind"] == "not_calm":
        cond("wind_not_calm", "$.surface.wind")
    if record["temperature"]["thermal_state"] in {"warming", "not_steady"}:
        cond("not_thermal_steady", "$.temperature.thermal_state")
    if family == "rrc_n_per_kn" and quantity["unit"] == "N/kN":
        cond("unit_not_dimensionless", "$.quantity.family")
    elif family == "force_n" and quantity["unit"] == "N":
        cond("force_not_coefficient", "$.quantity.family")
    elif family == "vehicle_abc":
        cond("abc_not_crr", "$.quantity.family")
    elif family == "crr_dimensionless" and quantity["unit"] == "1" and quantity["value"] is not None:
        if not 0 <= quantity["value"] <= 0.02:
            cond("outside_declared_range", "$.quantity.value")
    if applied is True:
        cond("correction_not_raw", "$.correction.applied")
    contradictions.sort(key=lambda item: (item["code"], item["path"]))
    conditions.sort(key=lambda item: (item["code"], item["path"]))
    missing = sorted(set(missing))
    if contradictions:
        status, fit = "conflict", "conflicts"
    elif missing:
        status, fit = "incomplete", "not_assessed"
    elif conditions:
        status, fit = "pending_engineer_review", "differs"
    else:
        status, fit = "pending_engineer_review", "pending_review"
    checks = list(_FIXED)
    checks.extend(_NEXT[item["code"]] for item in contradictions if item["code"] in _NEXT)
    checks.extend(item["detail"] for item in conditions)
    return {
        "approval": "not_approved",
        "condition_differences": conditions,
        "contradictions": contradictions,
        "derived_crr": None,
        "input_name": input_name,
        "missing": missing,
        "next_checks": sorted(set(checks)),
        "pilot_write_allowed": False,
        "question_fit": fit,
        "record_status": status,
        "regulatory_compliance": None,
        "schema": REPORT,
        "scientific_validation": "unvalidated",
    }


def _fail(code: str, path: str, reason: str) -> int:
    payload = {
        "approval": "not_approved",
        "command_status": "failed",
        "derived_crr": None,
        "error": {"code": code, "path": path, "reason": reason},
        "pilot_write_allowed": False,
        "regulatory_compliance": None,
        "schema": REPORT,
        "scientific_validation": "unvalidated",
    }
    print(json.dumps(payload, allow_nan=False, separators=(",", ":"), sort_keys=True), file=sys.stderr)
    return 2


def _label(path: Path) -> str:
    name = path.name
    return name if _NAME.fullmatch(name) else "$input"


def _read(path: Path) -> bytes:
    with path.open("rb") as handle:
        blob = handle.read(MAX_BYTES + 1)
    if len(blob) > MAX_BYTES:
        raise MeasurementInputError("oversize", "$input", "input exceeds byte budget")
    return blob


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args in (["-h"], ["--help"]):
        print("usage: python -B -m tools.qa.rd72_measurement_check --input <record.json>")
        return 0
    if len(args) != 2 or args[0] != "--input" or not args[1] or args[1].startswith("-"):
        return _fail("argv", "--input", "expected --input <record.json>")
    path = Path(args[1])
    try:
        record = parse_record_bytes(_read(path))
    except MeasurementInputError as error:
        return _fail(error.code, error.path, error.reason)
    except OSError:
        return _fail("io", "$input", "cannot read input")
    payload = assess(record, _label(path))
    print(json.dumps(payload, allow_nan=False, separators=(",", ":"), sort_keys=True))
    reviewable = (
        payload["record_status"] == "pending_engineer_review" and payload["question_fit"] == "pending_review"
    )
    return 0 if reviewable else 1


if __name__ == "__main__":
    raise SystemExit(main())
