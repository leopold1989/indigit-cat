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
# Fixed batch codes, in emit order. They name the existing check and carry no recorded value.
BELOW_ABSOLUTE_ZERO = "below_absolute_zero"
EQUALS_ABSOLUTE_ZERO = "equals_absolute_zero"
ZERO_LOAD = "zero_load"
ZERO_PRESSURE = "zero_pressure"
NEGATIVE_RESISTANCE_RATIO_SIGN = "negative_resistance_ratio_sign"
PHYSICAL_REASON_ORDER = (
    BELOW_ABSOLUTE_ZERO,
    EQUALS_ABSOLUTE_ZERO,
    ZERO_LOAD,
    ZERO_PRESSURE,
    NEGATIVE_RESISTANCE_RATIO_SIGN,
)
_EXPLAIN_FLAG = "--explain-conditions"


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


def physical_condition_facts(record: dict) -> tuple[tuple[str, str, str], ...]:
    """One pass: (code, layer, single-record text). Does not mutate the record.

    layer is ``contradiction`` or ``gap``. The text is only for the existing
    single-record wording. Batch output uses the code, never this text.
    """
    facts: list[tuple[str, str, str]] = []
    temp = record.get("ambient_temperature_C")
    exact = _celsius_decimal(temp)
    if exact is not None:
        shown = str(temp)
        if exact < _ABS_ZERO_C:
            facts.append((
                BELOW_ABSOLUTE_ZERO,
                "contradiction",
                f"ambient_temperature_C {shown} C is below -273.15 C (0 K); "
                "impossible ambient temperature; NIST SI Celsius offset; "
                "source decimal compared, not float",
            ))
        elif exact == _ABS_ZERO_C:
            facts.append((
                EQUALS_ABSOLUTE_ZERO,
                "gap",
                f"ambient_temperature_C {shown} C equals -273.15 C (0 K); "
                "absolute-zero bound needs engineer review; "
                "no comfort band and no tire-temperature threshold",
            ))
    load = record.get("vertical_force_per_tire")
    if _exact_zero(load):
        facts.append((
            ZERO_LOAD,
            "gap",
            f"vertical_force_per_tire {str(load)} {_unit(record, 'vertical_force_unit')} "
            "is zero and cannot be a ratio denominator; "
            "original value and unit retained; missing is distinct from zero",
        ))
    press = record.get("inflation_pressure")
    if _exact_zero(press):
        facts.append((
            ZERO_PRESSURE,
            "gap",
            f"inflation_pressure {str(press)} {_unit(record, 'inflation_pressure_unit')} "
            "is zero; pressure basis is not stated and is not inferred; "
            "original value and unit retained",
        ))
    quantity = record.get("observed_quantity")
    unit = record.get("observed_unit")
    if unit in _RATIO_UNITS and _is_negative(quantity):
        facts.append((
            NEGATIVE_RESISTANCE_RATIO_SIGN,
            "gap",
            f"observed_quantity {str(quantity)} observed_unit {unit} "
            "is a negative resistance ratio; sign definition needs review; record retained",
        ))
    return tuple(facts)


def render_physical_findings(facts: tuple[tuple[str, str, str], ...]) -> tuple[list[str], list[str]]:
    """Split one fact list into the existing contradiction and gap strings."""
    contradictions = [text for _code, layer, text in facts if layer == "contradiction"]
    gaps = [text for _code, layer, text in facts if layer == "gap"]
    return contradictions, gaps


def physical_reason_codes(facts: tuple[tuple[str, str, str], ...]) -> tuple[str, ...]:
    """Deduped codes in PHYSICAL_REASON_ORDER. Ignores rendered text."""
    present = {code for code, _layer, _text in facts}
    return tuple(code for code in PHYSICAL_REASON_ORDER if code in present)


def physical_condition_findings(record: dict) -> tuple[list[str], list[str]]:
    """Return (contradictions, condition_gaps). Does not mutate the record."""
    return render_physical_findings(physical_condition_facts(record))


def explain_flag(argv: list[str]) -> tuple[list[str], bool] | None:
    """Exact ``--explain-conditions`` once. A repeat is refused. Other spellings stay in argv."""
    count = argv.count(_EXPLAIN_FLAG)
    if count > 1:
        return None
    return [item for item in argv if item != _EXPLAIN_FLAG], count == 1


def batch_record(entry: dict, explain: bool) -> dict:
    """Public batch record. The reason array is omitted unless explain mode and a code fired."""
    row = {key: entry[key] for key in (
        "index",
        "sha256",
        "bytes_read",
        "intended_use",
        "single_verdict",
        "record_id_present",
        "source_locator_present",
    )}
    reasons = entry.get("physical_reasons") or ()
    if explain and reasons:
        row["physical_reasons"] = list(reasons)
    return row
