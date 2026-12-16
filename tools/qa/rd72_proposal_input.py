"""Strict absolute-target parsing and frozen-pilot binding for rd72_proposal."""

from __future__ import annotations

import hashlib
import json
import math
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import cast

from tools.design_study.definition import load_definition
from tools.design_study.errors import ErrorCode, StudyError
from tools.design_study.schema import StudyDefinition
from tools.qa.study_plan_input import _Snapshot, read_bounded_bytes

EXPECTED_SHA256 = "8ccda10c0b00d7e08bb2e118bf48c72f2564a7674f301882e9481e8a89d23d38"
EXPECTED_IDENTITY = "d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933"
_DECIMAL = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$")
_NONFINITE = frozenset({
    "nan", "+nan", "-nan", "inf", "+inf", "-inf", "infinity", "+infinity", "-infinity",
})


def scrub(reason: str, path: Path | None) -> str:
    text = reason
    if path is None:
        return text
    for item in (str(path), str(path.absolute())):
        if item and item not in {".", ""}:
            text = text.replace(item, "$input")
    return text


def require_label(source: str, calibration: str, path: str) -> None:
    if source == "measured" or calibration == "measured":
        raise StudyError(ErrorCode.INPUT, path, "measured source or calibration is rejected")
    if source != "assumed" or calibration != "unvalidated":
        raise StudyError(
            ErrorCode.INPUT, path,
            "design target source and calibration must remain assumed and unvalidated",
        )


def _decimal_float(token: str) -> tuple[Decimal, float] | None:
    try:
        dec = Decimal(token)
        value = float(dec)
    except (InvalidOperation, ValueError, OverflowError):
        return None
    if not dec.is_finite() or not math.isfinite(value):
        return None
    return dec, value


def parse_target(token: str, flag: str) -> tuple[Decimal, float]:
    if not isinstance(token, str) or token.strip() != token or not token or len(token) > 64:
        raise StudyError(ErrorCode.INPUT, flag, "absolute decimal number required; unit strings are rejected")
    if token.lower() in _NONFINITE:
        raise StudyError(ErrorCode.DOMAIN, flag, "non-finite target")
    if any(char.isalpha() for char in token):
        if any(char.isalpha() and char.lower() != "e" for char in token):
            raise StudyError(ErrorCode.INPUT, flag, "absolute decimal number required; unit strings are rejected")
        if _decimal_float(token) is None:
            raise StudyError(ErrorCode.DOMAIN, flag, "non-finite target")
        raise StudyError(ErrorCode.INPUT, flag, "plain absolute decimal required")
    if not _DECIMAL.fullmatch(token):
        raise StudyError(ErrorCode.INPUT, flag, "absolute decimal number required; unit strings are rejected")
    parsed = _decimal_float(token)
    if parsed is None:
        raise StudyError(ErrorCode.DOMAIN, flag, "non-finite target")
    dec, value = parsed
    if json.loads(json.dumps(value, allow_nan=False)) != value:
        raise StudyError(ErrorCode.INPUT, flag, "change swallowed by precision/quantization")
    return dec, value


def exact_quantity(dec: Decimal, value: float) -> bool:
    return dec == Decimal(json.dumps(value, allow_nan=False))


def accept_target(
    dec: Decimal, value: float, previous: float, baseline: float, lower: float, upper: float, flag: str,
) -> None:
    if value == previous:
        if exact_quantity(dec, previous):
            raise StudyError(ErrorCode.INPUT, flag, "no-op: target equals the current override")
        raise StudyError(ErrorCode.INPUT, flag, "change swallowed by precision/quantization")
    if not lower <= value <= upper:
        span = json.dumps([lower, upper], allow_nan=False)
        raise StudyError(ErrorCode.DOMAIN, flag, "target outside the original declared range " + span)
    if not (baseline > 0 and value < baseline):
        if dec < Decimal(json.dumps(baseline, allow_nan=False)):
            raise StudyError(ErrorCode.INPUT, flag, "change swallowed by precision/quantization")
        raise StudyError(ErrorCode.INPUT, flag, "target must be strictly less than the baseline value")


def load_pilot(path: Path) -> tuple[bytes, str, StudyDefinition]:
    """Read the input once. Reject any byte string other than the frozen pilot."""
    data = read_bounded_bytes(path)
    digest = hashlib.sha256(data).hexdigest()
    if digest != EXPECTED_SHA256:
        raise StudyError(ErrorCode.INPUT, "$input", "input SHA-256 does not match the frozen pilot")
    study = load_definition(cast(Path, _Snapshot(data)))
    if study.study_identity != EXPECTED_IDENTITY:
        raise StudyError(ErrorCode.INPUT, "$.study_identity", "upstream is not the frozen pilot")
    return data, digest, study


def load_snapshot(data: bytes) -> StudyDefinition:
    return load_definition(cast(Path, _Snapshot(data)))
