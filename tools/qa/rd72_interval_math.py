"""Exact Fraction math for RD72 Crr-interval classification."""

from __future__ import annotations

import math
from fractions import Fraction
from typing import Any

G = Fraction("9.80665")
G_SOURCE = "fixed standard gravity 9.80665 m/s^2 (same as G1/G4 analytical)"
EXPECTED_DELTA_MASS = Fraction(50)
EXPECTED_DELTA_CDA = Fraction("0.03")

REL_STRICT = "strictly one side"
REL_TOUCH = "touches boundary"
REL_TIE = "only tie"
REL_CROSS = "crosses"
REL_UNKNOWN = "unknown"
REL_ILLEGAL = "illegal"


def finite(value: float) -> bool:
    return math.isfinite(value)


def as_fraction(value: float | Fraction | str) -> Fraction:
    if isinstance(value, Fraction):
        return value
    if isinstance(value, bool):
        raise ValueError("boolean is not a Crr bound")
    if isinstance(value, float):
        if not finite(value):
            raise ValueError("non-finite Crr bound")
        return Fraction(str(value))
    return Fraction(value)


def json_float(value: Fraction | float) -> float:
    number = float(value)
    if not finite(number):
        raise ValueError(f"non-finite float payload: {value!r}")
    return number


def fraction_text(value: Fraction) -> str:
    return format(float(value), ".17g") if value.denominator != 1 else str(value)


def saving_mass(crr: Fraction, speed: Fraction, delta_mass: Fraction = EXPECTED_DELTA_MASS) -> Fraction:
    return crr * delta_mass * G * speed


def saving_drag(
    speed: Fraction,
    rho: Fraction,
    delta_cda: Fraction = EXPECTED_DELTA_CDA,
) -> Fraction:
    return Fraction(1, 2) * rho * delta_cda * (speed ** 3)


def crr_critical(
    speed: Fraction,
    rho: Fraction,
    delta_mass: Fraction = EXPECTED_DELTA_MASS,
    delta_cda: Fraction = EXPECTED_DELTA_CDA,
) -> Fraction:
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
    if lo == critical or hi == critical:
        return REL_TOUCH
    return REL_ILLEGAL


def endpoint_payload(crr: Fraction, speed: Fraction, rho: Fraction) -> dict[str, Any]:
    from decimal import Decimal

    mass = saving_mass(crr, speed)
    drag = saving_drag(speed, rho)
    delta = drag - mass
    exact = format(Decimal(crr.numerator) / Decimal(crr.denominator), "f")
    return {
        "crr": json_float(crr),
        "crr_text": exact,
        "saving_mass_W": json_float(mass),
        "saving_drag_W": json_float(drag),
        "drag_minus_mass_W": json_float(delta),
        "preferred": preferred(crr, speed, rho),
        "units": {"power": "W", "crr": "1"},
    }


def speed_label(speed: Fraction, scenario_ids: list[str]) -> str:
    for scenario_id in scenario_ids:
        if scenario_id.startswith("v") and "_" in scenario_id:
            return scenario_id.split("_", 1)[0]
    kmh = speed * Fraction(18, 5)
    if kmh == int(kmh):
        return f"v{int(kmh)}"
    return f"v{format(float(speed), '.17g')}mps"


def _param_map(parameters) -> dict[str, Any]:
    return {item.name: item for item in parameters}


def _require_value(parameters, name: str, path: str) -> Fraction:
    from tools.design_study.errors import ErrorCode, StudyError

    item = _param_map(parameters).get(name)
    if item is None or item.value is None:
        raise StudyError(ErrorCode.MISSING, path, f"missing {name}")
    return as_fraction(item.value)


def bind_study(definition, plan) -> dict[str, Any]:
    from tools.design_study.errors import ErrorCode, StudyError

    if definition.study_identity != plan.study_identity:
        raise StudyError(ErrorCode.INPUT, "$.study_identity", "definition and plan study_identity differ")
    baseline = _param_map(definition.baseline)
    rho = _require_value(definition.baseline, "air-density-kg-m3", "$.baseline.air-density-kg-m3")
    mass_base = _require_value(definition.baseline, "mass-kg", "$.baseline.mass-kg")
    cda_base = _require_value(definition.baseline, "drag-area-m2", "$.baseline.drag-area-m2")
    if _require_value(definition.baseline, "road-grade", "$.baseline.road-grade") != 0:
        raise StudyError(ErrorCode.DOMAIN, "$.baseline.road-grade", "G6 limited to flat road (grade=0)")
    if _require_value(definition.baseline, "wind", "$.baseline.wind") != 0:
        raise StudyError(ErrorCode.DOMAIN, "$.baseline.wind", "G6 limited to zero wind")
    rolling = baseline.get("rolling-coefficient")
    if rolling is None or rolling.range is None:
        raise StudyError(ErrorCode.MISSING, "$.baseline.rolling-coefficient.range", "declared Crr range missing")
    declared_lo = as_fraction(rolling.range[0])
    declared_hi = as_fraction(rolling.range[1])
    if declared_hi < declared_lo:
        raise StudyError(ErrorCode.INPUT, "$.baseline.rolling-coefficient.range", "declared Crr range reversed")
    by_id = {candidate.id: candidate for candidate in definition.candidates}
    if "lighter" not in by_id or "lower_drag" not in by_id:
        raise StudyError(ErrorCode.MISSING, "$.candidates", "expected lighter and lower_drag candidates")
    delta_mass = mass_base - _require_value(by_id["lighter"].overrides, "mass-kg", "$.candidates.lighter.mass-kg")
    delta_cda = cda_base - _require_value(
        by_id["lower_drag"].overrides, "drag-area-m2", "$.candidates.lower_drag.drag-area-m2"
    )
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
        speed = as_fraction(options["initial-speed"].value)
        if speed <= 0:
            raise StudyError(ErrorCode.DOMAIN, f"$.scenarios.{scenario.id}.initial-speed", "need positive initial speed")
        if "road-grade" in options and options["road-grade"].value is not None:
            if as_fraction(options["road-grade"].value) != 0:
                raise StudyError(ErrorCode.DOMAIN, f"$.scenarios.{scenario.id}.road-grade", "G6 limited to flat road")
        if "wind" in options and options["wind"].value is not None:
            if as_fraction(options["wind"].value) != 0:
                raise StudyError(ErrorCode.DOMAIN, f"$.scenarios.{scenario.id}.wind", "G6 limited to zero wind")
        speeds.setdefault(speed, []).append(scenario.id)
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
