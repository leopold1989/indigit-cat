"""Input parsing and safe definition diagnostics for the RD72 interval CLI."""

from __future__ import annotations

import re
from fractions import Fraction

from tools.design_study.errors import ErrorCode, StudyError

# Optional leading sign, digits, optional fraction; no exponent (avoids float coercion traps).
_DECIMAL = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$")
_DEFINITION_FIELD = re.compile(r"\$(?:\.[A-Za-z0-9_-]+|\[[0-9]+\])*")
MAX_LITERAL_CHARS = 64


class BoundInputError(ValueError):
    """User Crr bound is not a safe decimal literal."""


def definition_diagnostic(error: StudyError) -> tuple[str, str, str]:
    if error.code == ErrorCode.IO:
        if isinstance(error.__cause__, FileNotFoundError):
            reason = "definition file not found"
        elif isinstance(error.__cause__, PermissionError):
            reason = "permission denied reading definition file"
        else:
            reason = "could not read definition file"
        return "io", "$input", reason

    path = error.path if _DEFINITION_FIELD.fullmatch(error.path) else "$input"
    # The definition reader includes the rejected enum value in this diagnostic.
    reason = "unsupported value" if error.reason.startswith("unsupported value: ") else error.reason
    return str(error.code), path, reason


def parse_crr_literal(raw: str | None, *, field: str) -> Fraction | None:
    if raw is None:
        return None
    if not isinstance(raw, str):
        raise BoundInputError(f"{field}: bound must be a decimal string literal")
    text = raw.strip()
    if not text:
        raise BoundInputError(f"{field}: empty bound")
    if len(text) > MAX_LITERAL_CHARS:
        raise BoundInputError(f"{field}: bound exceeds {MAX_LITERAL_CHARS} characters")
    lowered = text.lower()
    if lowered in {"true", "false", "nan", "inf", "+inf", "-inf", "infinity", "+infinity", "-infinity"}:
        raise BoundInputError(f"{field}: non-numeric or non-finite token rejected")
    if "e" in lowered or "x" in lowered:
        raise BoundInputError(f"{field}: exponent/hex forms rejected; use plain decimal")
    if not _DECIMAL.fullmatch(text):
        raise BoundInputError(f"{field}: invalid decimal literal")
    try:
        value = Fraction(text)
    except (ValueError, ZeroDivisionError) as error:
        raise BoundInputError(f"{field}: cannot parse decimal") from error
    # Reject values that would become non-finite as float display only after Fraction exists.
    as_float = float(value)
    if as_float != as_float or as_float in (float("inf"), float("-inf")):
        raise BoundInputError(f"{field}: non-finite magnitude")
    return value


def pair_bounds(
    crr_min: str | Fraction | float | None,
    crr_max: str | Fraction | float | None,
) -> tuple[Fraction | None, Fraction | None, str | None, str | None]:
    """Normalize CLI/API bounds to Fraction while remembering string literals when given."""

    def normalize(value, field: str) -> tuple[Fraction | None, str | None]:
        if value is None:
            return None, None
        if isinstance(value, Fraction):
            return value, format(value, "f") if value.denominator != 1 else str(value)
        if isinstance(value, str):
            parsed = parse_crr_literal(value, field=field)
            return parsed, value.strip()
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise BoundInputError(f"{field}: unsupported bound type")
        if isinstance(value, float):
            from tools.qa.rd72_interval_math import finite

            if not finite(value):
                raise BoundInputError(f"{field}: non-finite Crr bound")
            text = format(value, ".17g")
            return Fraction(str(value)), text
        return Fraction(value), str(value)

    lo, lo_text = normalize(crr_min, "--crr-min")
    hi, hi_text = normalize(crr_max, "--crr-max")
    return lo, hi, lo_text, hi_text
