"""Exact initial-road-load deltas for one recorded mass or drag change.

Differences stay on Fractions of the shortest recorded decimals. Callers pass
baseline minus target, not the result of subtracting the two binary64 values.
"""

from __future__ import annotations

from fractions import Fraction

from tools.qa.rd72_interval_math import G, as_fraction, finite, json_float, saving_drag, saving_mass


def recorded(value: object) -> Fraction:
    """Shortest decimal of an accepted JSON number, or the exact integer."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("recorded value is not a finite decimal")
    if isinstance(value, float) and not finite(value):
        raise ValueError("recorded value is not a finite decimal")
    return as_fraction(value)


def choose(mass_saving: Fraction, drag_saving: Fraction) -> str:
    if mass_saving > drag_saving:
        return "lighter"
    if mass_saving < drag_saving:
        return "lower_drag"
    return "tie"


def _mass(crr: Fraction, speed: Fraction, delta_mass: Fraction) -> Fraction:
    saving = saving_mass(crr, speed, delta_mass)
    if saving != crr * delta_mass * G * speed:
        raise ValueError("mass saving drifted from standard gravity")
    return saving


def _drag(speed: Fraction, rho: Fraction, delta_cda: Fraction) -> Fraction:
    saving = saving_drag(speed, rho, delta_cda)
    if saving != Fraction(1, 2) * rho * delta_cda * (speed ** 3):
        raise ValueError("drag saving drifted from the recorded formula")
    return saving


def evaluate(
    changed: str,
    delta_before: Fraction,
    delta_after: Fraction,
    delta_other: Fraction,
    speed: Fraction,
    crr: Fraction,
    rho: Fraction,
) -> dict[str, object]:
    """One scenario. Positive saving is power reduction versus the original baseline."""
    if changed == "mass-kg":
        before = _mass(crr, speed, delta_before)
        after = _mass(crr, speed, delta_after)
        other = _drag(speed, rho, delta_other)
        mass_before, drag_before = before, other
        mass_after, drag_after = after, other
    elif changed == "drag-area-m2":
        before = _drag(speed, rho, delta_before)
        after = _drag(speed, rho, delta_after)
        other = _mass(crr, speed, delta_other)
        mass_before, drag_before = other, before
        mass_after, drag_after = other, after
    else:
        raise ValueError("unsupported changed parameter")
    preferred_before = choose(mass_before, drag_before)
    preferred_after = choose(mass_after, drag_after)
    return {
        "speed_m_s": json_float(speed),
        "crr": json_float(crr),
        "rho_kg_m3": json_float(rho),
        "before_saving_W": json_float(before),
        "after_saving_W": json_float(after),
        "change_in_saving_W": json_float(after - before),
        "other_saving_W": json_float(other),
        "margin_after_W": json_float(after - other),
        "preferred_before": preferred_before,
        "preferred_after": preferred_after,
        "preference_changed": preferred_before != preferred_after,
    }
