"""Exact literal and pure-scale condition matching for measurement split (stdlib only)."""

from __future__ import annotations

from decimal import Decimal
from fractions import Fraction
from typing import Any

from tools.qa.rd72_measurement_fields import (
    SOURCE_CATEGORIES,
    SURFACE_KINDS,
    TEST_TYPES,
    _ABC_SPEED_IV,
    abc_detail_documents_units,
)

# Exact rational scales. kgf, psi, mph, lbf, and ABC families are intentionally absent.
_FORCE_TO_N = {"N": Fraction(1), "kN": Fraction(1000)}
_PRESSURE_TO_KPA = {"kPa": Fraction(1), "bar": Fraction(100)}
_SPEED_TO_MS = {"m/s": Fraction(1), "km/h": Fraction(5, 18)}
_RRC_TO_N_PER_KN = {"N/kN": Fraction(1), "1": Fraction(1000)}
_KNOWN_INFLATION = frozenset({"capped", "regulated", "not_applicable"})
_KNOWN_THERMAL = frozenset({"steady", "not_steady"})
# Legal intake enums are not identified conditions. flat_belt is comparison-only (#200 parser rejects it).
_EXPLICIT_SURFACE = (SURFACE_KINDS - {"other", "unknown"}) | frozenset({"flat_belt"})
_EXPLICIT_TEST = TEST_TYPES - {"other"}
_EXPLICIT_SOURCE = SOURCE_CATEGORIES - {"other_documented"}
# Same bound as intake |n| < 1e100. Do not build a larger power of ten.
_EXP_BUDGET = 100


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


def _decimal_fraction(value: Decimal) -> Fraction | None:
    """Exact rational inside the intake budget. None means undetermined, not equal."""
    if not value.is_finite():
        return None
    sign, digits, exp = value.as_tuple()
    if not isinstance(exp, int):
        return None
    coeffs = [d for d in digits if isinstance(d, int)]
    if len(coeffs) != len(digits):
        return None
    if not coeffs or all(d == 0 for d in coeffs):
        return Fraction(0)
    while len(coeffs) > 1 and coeffs[-1] == 0:
        coeffs.pop()
        exp += 1
    power = exp if exp >= 0 else -exp
    adjusted = exp + len(coeffs) - 1
    if power > _EXP_BUDGET or len(coeffs) > _EXP_BUDGET or adjusted >= _EXP_BUDGET:
        return None
    coeff = 0
    for digit in coeffs:
        coeff = coeff * 10 + digit
    if sign:
        coeff = -coeff
    if exp >= 0:
        return Fraction(coeff * 10**exp, 1)
    return Fraction(coeff, 10**(-exp))


def _fraction(value: Any) -> Fraction | tuple | None:
    """Exact rational value. Floats are refused so binary noise cannot match."""
    if isinstance(value, list):
        parts: list[Fraction] = []
        for item in value:
            got = _fraction(item)
            if not isinstance(got, Fraction):
                return None
            parts.append(got)
        return tuple(parts)
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, Decimal):
        return _decimal_fraction(value)
    if isinstance(value, int):
        if abs(value) >= 10**_EXP_BUDGET:
            return None
        return Fraction(value)
    return None


def _combine(parts: list[str]) -> str:
    if "different" in parts:
        return "different"
    if "incomplete" in parts:
        return "incomplete"
    if "inconclusive" in parts:
        return "inconclusive"
    return "equivalent"


def _cmp_scaled(left_v: Any, left_u: Any, right_v: Any, right_u: Any, scales: dict[str, Fraction]) -> str:
    if left_v is None or right_v is None or left_u is None or right_u is None:
        return "incomplete"
    left_f, right_f = _fraction(left_v), _fraction(right_v)
    if left_f is None or right_f is None:
        return "inconclusive"
    if left_u == right_u:
        return "equivalent" if left_f == right_f else "different"
    if (
        not isinstance(left_f, Fraction)
        or not isinstance(right_f, Fraction)
        or left_u not in scales
        or right_u not in scales
    ):
        return "inconclusive"
    return "equivalent" if left_f * scales[left_u] == right_f * scales[right_u] else "different"


def _cmp_known(left: Any, right: Any, known: frozenset[str]) -> str:
    if left not in known or right not in known:
        return "incomplete"
    return "equivalent" if left == right else "different"


def _cmp_required_text(left: Any, right: Any) -> str:
    if not isinstance(left, str) or not left.strip() or not isinstance(right, str) or not right.strip():
        return "incomplete"
    return "equivalent" if left == right else "different"


def _cmp_optional_text(left: Any, right: Any) -> str:
    if left is None and right is None:
        return "equivalent"
    if not isinstance(left, str) or not isinstance(right, str):
        return "different"
    return "equivalent" if left == right else "different"


def _flag(value: Any) -> str | None:
    if value is True:
        return "yes"
    if value is False:
        return "no"
    return None


def _abc_family(detail: Any) -> str | None:
    if not isinstance(detail, str) or not abc_detail_documents_units(detail):
        return None
    match = _ABC_SPEED_IV.search(detail)
    if match is None:
        return None
    return match.group(1).lower()


def _detail_relation(left: Any, right: Any) -> str:
    """Exact note identity. Differing free text is unresolved, never a fuzzy match."""
    if left is None and right is None:
        return "equivalent"
    if isinstance(left, str) and isinstance(right, str) and left == right and left.strip():
        return "equivalent"
    return "inconclusive"


def _cmp_observed(left: dict, right: dict) -> str:
    detail = _detail_relation(left.get("observed_detail"), right.get("observed_detail"))
    left_u, right_u = left.get("observed_unit"), right.get("observed_unit")
    left_q, right_q = left.get("observed_quantity"), right.get("observed_quantity")
    if detail != "equivalent":
        return "inconclusive"
    if left_u == "ABC_tuple" or right_u == "ABC_tuple":
        if left_u != "ABC_tuple" or right_u != "ABC_tuple":
            return "inconclusive"
        left_family = _abc_family(left.get("observed_detail"))
        right_family = _abc_family(right.get("observed_detail"))
        if left_family is None or right_family is None or left_family != right_family:
            return "inconclusive"
        return _cmp_scaled(left_q, "ABC", right_q, "ABC", {})
    same_semantics = (
        left.get("source_category") == right.get("source_category")
        and left.get("test_type") == right.get("test_type")
    )
    scales = _RRC_TO_N_PER_KN if same_semantics else {}
    return _cmp_scaled(left_q, left_u, right_q, right_u, scales)


def observation_relation(left: dict, right: dict) -> str:
    """Return equivalent, different, inconclusive, or incomplete.

    equivalent: explicit conditions and the same physical definition match exactly or by a supported pure scale.
    incomplete: legal but unresolved identity (unknown/other/other_documented or missing); not highly similar.
    inconclusive: notes, exponent budget, unit pair, or ABC family cannot be decided (not independence).
    """
    return _combine([
        _cmp_known(left.get("inflation_control"), right.get("inflation_control"), _KNOWN_INFLATION),
        _cmp_known(left.get("thermal_steady_state"), right.get("thermal_steady_state"), _KNOWN_THERMAL),
        _cmp_required_text(left.get("tire_specification"), right.get("tire_specification")),
        _cmp_scaled(
            left.get("vertical_force_per_tire"), left.get("vertical_force_unit"),
            right.get("vertical_force_per_tire"), right.get("vertical_force_unit"),
            _FORCE_TO_N,
        ),
        _cmp_scaled(
            left.get("inflation_pressure"), left.get("inflation_pressure_unit"),
            right.get("inflation_pressure"), right.get("inflation_pressure_unit"),
            _PRESSURE_TO_KPA,
        ),
        _cmp_scaled(
            left.get("test_speed"), left.get("test_speed_unit"),
            right.get("test_speed"), right.get("test_speed_unit"),
            _SPEED_TO_MS,
        ),
        _cmp_scaled(left.get("ambient_temperature_C"), "C", right.get("ambient_temperature_C"), "C", {}),
        _cmp_known(left.get("surface_or_drum"), right.get("surface_or_drum"), _EXPLICIT_SURFACE),
        _cmp_required_text(left.get("surface_description"), right.get("surface_description")),
        _cmp_known(_flag(left.get("correction_applied")), _flag(right.get("correction_applied")), frozenset({"yes", "no"})),
        _cmp_optional_text(left.get("correction_method"), right.get("correction_method")),
        _cmp_known(left.get("test_type"), right.get("test_type"), _EXPLICIT_TEST),
        _cmp_known(left.get("source_category"), right.get("source_category"), _EXPLICIT_SOURCE),
        _cmp_observed(left, right),
    ])
