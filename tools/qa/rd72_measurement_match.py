"""Exact literal-value and condition matching for measurement split (stdlib only)."""

from __future__ import annotations

import hashlib
from decimal import Decimal
from typing import Any


def _token(text: str | None) -> str | None:
    if text is None or not isinstance(text, str) or not text.strip():
        return None
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def exact_values_equal(left: Any, right: Any) -> bool:
    """Decimal/list equality by exact value (0.011 == 0.0110; no float/rounding)."""
    if left is None and right is None:
        return True
    if left is None or right is None:
        return False
    if isinstance(left, list) and isinstance(right, list):
        return len(left) == len(right) and all(
            exact_values_equal(a, b) for a, b in zip(left, right)
        )
    if isinstance(left, Decimal) and isinstance(right, Decimal):
        return left == right
    return left == right


def _part(value: Any) -> Any:
    if isinstance(value, list):
        return tuple(_part(v) for v in value)
    return value


def observation_fingerprint(record: dict) -> tuple | None:
    """
    Observation + same-condition fingerprint. None if fields incomplete.

    Temperature, surface description, and correction are part of the condition so
    differing roads/temps/methods never count as highly similar.
    """
    qty, unit = record.get("observed_quantity"), record.get("observed_unit")
    speed, sunit = record.get("test_speed"), record.get("test_speed_unit")
    temp = record.get("ambient_temperature_C")
    surface_kind = record.get("surface_or_drum")
    surface_desc = record.get("surface_description")
    corr = record.get("correction_applied")
    if None in (qty, unit, speed, sunit, temp, surface_kind, surface_desc, corr):
        return None
    vf, vu = record.get("vertical_force_per_tire"), record.get("vertical_force_unit")
    press, pu = record.get("inflation_pressure"), record.get("inflation_pressure_unit")
    if vf is not None and vu is None:
        return None
    if press is not None and pu is None:
        return None
    return (
        _part(qty),
        unit,
        _part(speed),
        sunit,
        _part(vf),
        vu,
        _part(press),
        pu,
        surface_kind,
        _token(surface_desc),
        _part(temp),
        corr,
        _token(record.get("correction_method")),
        record.get("test_type"),
        record.get("source_category"),
    )
