"""Bounded read + strict parse for RD72 measurement intake records."""

from __future__ import annotations

import json
import math
import re
from decimal import Decimal, DivisionByZero, InvalidOperation, Overflow, Underflow
from pathlib import Path
from typing import Any

from tools.qa.rd72_measurement_fields import (
    INFLATION_CONTROL,
    INTENDED_USE,
    LEGACY_INTENDED_USE,
    MAX_NOTES,
    MAX_RECORD_BYTES,
    MAX_STRING,
    OBSERVED_UNITS,
    PRESSURE_UNITS,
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
SCALAR_OBSERVED = OBSERVED_UNITS - {"ABC_tuple"}
_DIGITS_LIMIT = re.compile(r"(?i)digits|limit")
# JSON number, not Python literals: no quotes, underscores, spaces, or leading zeros.
_JSON_NUMBER = re.compile(r"-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?\Z")
_NUMERIC_FAILURES = (InvalidOperation, Overflow, DivisionByZero, Underflow, OverflowError)
_ABS_LIMIT = 100  # reject |n| >= 10**100; compare the adjusted exponent, not Decimal ops


class MeasurementInputError(ValueError):
    """Malformed or oversized measurement record."""


def _reject_dup_keys(pairs: list[tuple[str, Any]]) -> dict:
    seen: set[str] = set()
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in seen:
            raise MeasurementInputError("duplicate key rejected")
        seen.add(key)
        out[key] = value
    return out


def _adjusted_exponent(digits: tuple[int, ...], exp: int) -> int | None:
    """floor(log10(|n|)) from a coefficient, or None when the coefficient is zero."""
    if not digits or all(digit == 0 for digit in digits):
        return None
    return exp + len(digits) - 1


def _over_abs_limit(number: Decimal) -> bool:
    """|n| >= 1e100, or n is not finite. Uses the tuple only, never context rounding."""
    _sign, digits, exp = number.as_tuple()
    if not isinstance(exp, int):
        return True
    adjusted = _adjusted_exponent(digits, exp)
    return adjusted is not None and adjusted >= _ABS_LIMIT


def _decimal_from_parts(sign: int, digits: tuple[int, ...], exp: int) -> Decimal:
    try:
        number = Decimal((sign, digits, exp))
    except _NUMERIC_FAILURES as error:
        raise MeasurementInputError("non-finite or overflowing magnitude") from error
    if _over_abs_limit(number):
        raise MeasurementInputError("non-finite or overflowing magnitude")
    return number


def _json_number(token: str) -> Decimal:
    """Exact JSON number. Does not read or change the ambient Decimal context."""
    if not isinstance(token, str) or _JSON_NUMBER.fullmatch(token) is None:
        raise MeasurementInputError("invalid numeric literal")
    sign = 1 if token.startswith("-") else 0
    body = token[1:] if sign else token
    exp_at = body.find("e")
    if exp_at < 0:
        exp_at = body.find("E")
    if exp_at >= 0:
        mantissa, exp_text = body[:exp_at], body[exp_at + 1 :]
        try:
            power = int(exp_text)
        except ValueError as error:
            raise MeasurementInputError("invalid numeric literal") from error
    else:
        mantissa, power = body, 0
    dot = mantissa.find(".")
    if dot >= 0:
        digits_text = mantissa[:dot] + mantissa[dot + 1 :]
        power -= len(mantissa) - dot - 1
    else:
        digits_text = mantissa
    trimmed = digits_text.lstrip("0")
    if not trimmed:
        return Decimal((sign, (0,), 0))
    # adjusted = power + width - 1 >= 100. Reject before any Decimal operation.
    if power + len(trimmed) > _ABS_LIMIT:
        raise MeasurementInputError("non-finite or overflowing magnitude")
    return _decimal_from_parts(sign, tuple(int(ch) for ch in trimmed), power)


def _reject_nonfinite(_token: str) -> None:
    raise MeasurementInputError("non-finite or overflowing magnitude")


def _finite_number(value: Any, label: str) -> Decimal:
    # Quoted text is not a measurement. Intake records require a JSON number.
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise MeasurementInputError(f"{label}: finite number required (bool rejected)")
    try:
        if isinstance(value, Decimal):
            number = value
        elif isinstance(value, int):
            if value == 0:
                number = Decimal((0, (0,), 0))
            else:
                text = str(abs(value))
                if len(text) > _ABS_LIMIT:
                    raise MeasurementInputError(f"{label}: integer magnitude exceeds bound")
                number = _decimal_from_parts(1 if value < 0 else 0, tuple(int(ch) for ch in text), 0)
        else:
            if not math.isfinite(value):
                raise MeasurementInputError(f"{label}: non-finite or overflowing magnitude")
            number = _json_number(str(value))
    except MeasurementInputError as error:
        message = str(error)
        if message.startswith(f"{label}:"):
            raise
        raise MeasurementInputError(f"{label}: {message}") from error
    except _NUMERIC_FAILURES as error:
        raise MeasurementInputError(f"{label}: non-finite or overflowing magnitude") from error
    if _over_abs_limit(number):
        raise MeasurementInputError(f"{label}: non-finite or overflowing magnitude")
    return number


def _opt_str(value: Any, label: str, *, limit: int = MAX_STRING) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or len(value) > limit or "\x00" in value:
        raise MeasurementInputError(f"{label}: string/null within bounds required")
    return value


def _filled_str(value: Any, label: str) -> str | None:
    """None or whitespace-only → None (counts as unfilled)."""
    text = _opt_str(value, label)
    if text is None:
        return None
    stripped = text.strip()
    return stripped or None


def _opt_enum(value: Any, label: str, allowed: frozenset[str]) -> str | None:
    text = _opt_str(value, label)
    if text is None:
        return None
    if label == "intended_use" and text in LEGACY_INTENDED_USE:
        raise MeasurementInputError(
            "intended_use: ambiguous legacy value rejected; use calibration or holdout"
        )
    if text not in allowed:
        raise MeasurementInputError(f"{label}: value not in allowed set")
    return text


def _opt_bool(value: Any, label: str) -> bool | None:
    if value is None:
        return None
    if not isinstance(value, bool):
        raise MeasurementInputError(f"{label}: bool or null required")
    return value


def read_bounded_file(path: Path, *, limit: int = MAX_RECORD_BYTES) -> tuple[bytes, int]:
    """Read at most limit+1 bytes; return (data_or_prefix, bytes_read)."""
    try:
        with path.open("rb") as stream:
            data = stream.read(limit + 1)
    except OSError as error:
        raise MeasurementInputError("cannot_read_input") from error
    nbytes = len(data)
    if nbytes > limit:
        raise MeasurementInputError("record exceeds byte budget")
    return data, nbytes


def parse_record_bytes(data: bytes) -> dict:
    if len(data) > MAX_RECORD_BYTES:
        raise MeasurementInputError("record exceeds byte budget")
    try:
        raw = data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise MeasurementInputError("record is not valid UTF-8") from error
    return parse_record_text(raw)


def parse_record_text(raw: str) -> dict:
    if len(raw.encode("utf-8")) > MAX_RECORD_BYTES:
        raise MeasurementInputError("record exceeds byte budget")
    try:
        # Exact JSON literals. Do not use the ambient Decimal context or float().
        payload = json.loads(
            raw,
            object_pairs_hook=_reject_dup_keys,
            parse_float=_json_number,
            parse_int=_json_number,
            parse_constant=_reject_nonfinite,
        )
    except MeasurementInputError:
        raise
    except json.JSONDecodeError as error:
        raise MeasurementInputError(f"invalid JSON: {error.msg}") from error
    except RecursionError as error:
        raise MeasurementInputError("record structure too deep") from error
    except _NUMERIC_FAILURES as error:
        raise MeasurementInputError("non-finite or overflowing magnitude") from error
    except ValueError as error:
        if _DIGITS_LIMIT.search(str(error)):
            raise MeasurementInputError("integer magnitude exceeds bound") from error
        raise MeasurementInputError("invalid numeric literal") from error
    if not isinstance(payload, dict):
        raise MeasurementInputError("record root must be an object")
    extras = set(payload) - ROOT_KEY_SET
    missing = ROOT_KEY_SET - set(payload)
    if extras:
        raise MeasurementInputError(f"unknown root fields count={len(extras)}")
    if missing:
        raise MeasurementInputError(f"missing root fields count={len(missing)}")
    if payload.get("schema") != SCHEMA:
        raise MeasurementInputError("unsupported measurement schema")
    obs = payload.get("observed_quantity")
    unit = _opt_enum(payload.get("observed_unit"), "observed_unit", OBSERVED_UNITS)
    if obs is None:
        observed: Any = None
    elif isinstance(obs, list):
        if unit != "ABC_tuple":
            raise MeasurementInputError("array observed_quantity only allowed with observed_unit ABC_tuple")
        if len(obs) != 3:
            raise MeasurementInputError("ABC_tuple requires exactly three finite coefficients")
        observed = [_finite_number(item, f"observed_quantity[{i}]") for i, item in enumerate(obs)]
    else:
        if unit == "ABC_tuple":
            raise MeasurementInputError("ABC_tuple requires a three-number array")
        observed = _finite_number(obs, "observed_quantity")
    return {
        "schema": SCHEMA,
        "record_id": _filled_str(payload.get("record_id"), "record_id"),
        "source_locator": _filled_str(payload.get("source_locator"), "source_locator"),
        "source_category": _opt_enum(payload.get("source_category"), "source_category", SOURCE_CATEGORIES),
        "test_type": _opt_enum(payload.get("test_type"), "test_type", TEST_TYPES),
        "tire_identity": _filled_str(payload.get("tire_identity"), "tire_identity"),
        "tire_specification": _filled_str(payload.get("tire_specification"), "tire_specification"),
        "vertical_force_per_tire": None if payload.get("vertical_force_per_tire") is None else _finite_number(payload.get("vertical_force_per_tire"), "vertical_force_per_tire"),
        "vertical_force_unit": _opt_enum(payload.get("vertical_force_unit"), "vertical_force_unit", VERTICAL_FORCE_UNITS),
        "inflation_pressure": None if payload.get("inflation_pressure") is None else _finite_number(payload.get("inflation_pressure"), "inflation_pressure"),
        "inflation_pressure_unit": _opt_enum(payload.get("inflation_pressure_unit"), "inflation_pressure_unit", PRESSURE_UNITS),
        "inflation_control": _opt_enum(payload.get("inflation_control"), "inflation_control", INFLATION_CONTROL),
        "ambient_temperature_C": None if payload.get("ambient_temperature_C") is None else _finite_number(payload.get("ambient_temperature_C"), "ambient_temperature_C"),
        "thermal_steady_state": _opt_enum(payload.get("thermal_steady_state"), "thermal_steady_state", THERMAL_STATES),
        "test_speed": None if payload.get("test_speed") is None else _finite_number(payload.get("test_speed"), "test_speed"),
        "test_speed_unit": _opt_enum(payload.get("test_speed_unit"), "test_speed_unit", SPEED_UNITS),
        "surface_or_drum": _opt_enum(payload.get("surface_or_drum"), "surface_or_drum", SURFACE_KINDS),
        "surface_description": _filled_str(payload.get("surface_description"), "surface_description"),
        "observed_quantity": observed,
        "observed_unit": unit,
        "observed_detail": _filled_str(payload.get("observed_detail"), "observed_detail"),
        "correction_applied": _opt_bool(payload.get("correction_applied"), "correction_applied"),
        "correction_method": _filled_str(payload.get("correction_method"), "correction_method"),
        "uncertainty_note": _filled_str(payload.get("uncertainty_note"), "uncertainty_note"),
        "intended_use": _opt_enum(payload.get("intended_use"), "intended_use", INTENDED_USE),
        "notes": _opt_str(payload.get("notes"), "notes", limit=MAX_NOTES),
    }
