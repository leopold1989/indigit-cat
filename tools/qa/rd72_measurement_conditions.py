"""Condition findings for impossible ambient temperature, zero load or pressure, and negative ratios.

Pure: no I/O, no backfill, no unit conversion, no division, and no absolute-value rewrite.
Celsius uses the recorded Decimal or int. A non-integer float is not a source decimal and is not
compared with -273.15 (binary float collapses that bound). 0 K is -273.15 °C (NIST SI offset).
"""

from __future__ import annotations

import math
from decimal import Decimal

# Defined SI offset: t/°C = T/K - 273.15. Not a comfort band and not a tire threshold.
_ABS_ZERO_C = Decimal("-273.15")
_RATIO_UNITS = frozenset({"1", "N/kN"})


def _celsius_decimal(value):
    """Exact Celsius for the 0 K test, or None when the value is not a source decimal."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, Decimal):
        return value if value.is_finite() else None
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float) and math.isfinite(value) and value.is_integer() and abs(value) < 2**53:
        return Decimal(int(value))
    return None


def _exact_zero(value) -> bool:
    """True for numeric zero, including negative zero. Missing is not zero."""
    if isinstance(value, bool) or value is None or isinstance(value, (list, tuple, dict)):
        return False
    if isinstance(value, Decimal):
        return value.is_finite() and value == 0
    if isinstance(value, int):
        return value == 0
    if isinstance(value, float):
        return math.isfinite(value) and value == 0.0
    return False


def _is_negative(value) -> bool:
    """True only for a negative scalar. Negative zero is not negative. Lists stay signed."""
    if isinstance(value, bool) or value is None or isinstance(value, (list, tuple, dict)):
        return False
    if isinstance(value, Decimal):
        return value.is_finite() and value < 0
    if isinstance(value, int):
        return value < 0
    if isinstance(value, float):
        return math.isfinite(value) and value < 0.0
    return False


def _unit(record: dict, key: str) -> str:
    unit = record.get(key)
    if isinstance(unit, str) and unit.strip():
        return unit
    return "unit-unspecified"


def physical_condition_findings(record: dict) -> tuple[list[str], list[str]]:
    """Return (contradictions, condition_gaps). Does not mutate the record."""
    contradictions: list[str] = []
    gaps: list[str] = []
    temp = record.get("ambient_temperature_C")
    exact = _celsius_decimal(temp)
    if exact is not None:
        shown = str(temp)
        if exact < _ABS_ZERO_C:
            contradictions.append(
                f"ambient_temperature_C {shown} C is below -273.15 C (0 K); "
                "impossible ambient temperature; NIST SI Celsius offset; "
                "source decimal compared, not float"
            )
        elif exact == _ABS_ZERO_C:
            gaps.append(
                f"ambient_temperature_C {shown} C equals -273.15 C (0 K); "
                "absolute-zero bound needs engineer review; "
                "no comfort band and no tire-temperature threshold"
            )
    load = record.get("vertical_force_per_tire")
    if _exact_zero(load):
        gaps.append(
            f"vertical_force_per_tire {str(load)} {_unit(record, 'vertical_force_unit')} "
            "is zero and cannot be a ratio denominator; "
            "original value and unit retained; missing is distinct from zero"
        )
    press = record.get("inflation_pressure")
    if _exact_zero(press):
        gaps.append(
            f"inflation_pressure {str(press)} {_unit(record, 'inflation_pressure_unit')} "
            "is zero; pressure basis is not stated and is not inferred; "
            "original value and unit retained"
        )
    quantity = record.get("observed_quantity")
    unit = record.get("observed_unit")
    if unit in _RATIO_UNITS and _is_negative(quantity):
        gaps.append(
            f"observed_quantity {str(quantity)} observed_unit {unit} "
            "is a negative resistance ratio; sign definition needs review; record retained"
        )
    return contradictions, gaps
