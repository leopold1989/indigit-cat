"""Strict absolute-target parsing and frozen-pilot binding for rd72_proposal."""

from __future__ import annotations

import hashlib
import json
import math
import ntpath
import os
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


_READ_NAME = "cannot read definition: "


def scrub(reason: str, path: Path | None) -> str:
    """Redact a real path spelling. Do not edit a controlled diagnostic."""
    if path is None:
        return reason
    # read_bounded_bytes copies only the final name into this one sentence.
    text = _READ_NAME + "$input" if path.name and reason == _READ_NAME + path.name else reason
    for item in _path_forms(path):
        text = text.replace(item, "$input")
    return text


def _path_forms(path: Path) -> tuple[str, ...]:
    """Absolute and relative spellings that contain a separator or a drive.

    A bare filename is not a spelling. Replacing it would edit ordinary words
    such as "target" or "equals". The reader leak above is the name's source.
    """
    found: list[str] = []
    absolute = path.absolute()
    for item in (str(path), path.as_posix(), str(absolute), absolute.as_posix()):
        if item in found or not _path_material(item):
            continue
        found.append(item)
    found.sort(key=len, reverse=True)
    return tuple(found)


def _path_material(item: str) -> bool:
    if not item or item in {".", ".."}:
        return False
    if "/" in item or os.sep in item:
        return bool(item.strip("/" + os.sep))
    drive, colon, _rest = item.partition(":")
    return colon == ":" and len(drive) == 1 and drive.isalpha()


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


def _json_decimal(value: float) -> Decimal:
    """Shortest decimal after a JSON number write and the existing native re-read."""
    try:
        token = json.dumps(value, allow_nan=False)
        reread = json.loads(token, parse_float=float, parse_int=float, parse_constant=float)
    except (TypeError, ValueError, OverflowError) as error:
        raise StudyError(ErrorCode.INPUT, "$target", "change swallowed by precision/quantization") from error
    if type(reread) is not float or not math.isfinite(reread):
        raise StudyError(ErrorCode.DOMAIN, "$target", "non-finite target")
    return Decimal(json.dumps(reread, allow_nan=False))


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
    return parsed


def exact_quantity(dec: Decimal, value: float) -> bool:
    try:
        return _json_decimal(value) == dec
    except (StudyError, InvalidOperation, ValueError, OverflowError):
        return False


def accept_target(
    dec: Decimal, value: float, previous: float, baseline: float, lower: float, upper: float, flag: str,
) -> None:
    try:
        low, high = _json_decimal(lower), _json_decimal(upper)
        base, prior = _json_decimal(baseline), _json_decimal(previous)
    except (StudyError, InvalidOperation, ValueError, OverflowError) as error:
        raise StudyError(ErrorCode.DOMAIN, flag, "non-finite target") from error
    if dec == prior:
        raise StudyError(ErrorCode.INPUT, flag, "no-op: target equals the current override")
    if not low <= dec <= high:
        span = json.dumps([lower, upper], allow_nan=False)
        raise StudyError(ErrorCode.DOMAIN, flag, "target outside the original declared range " + span)
    if not (base > 0 and dec < base):
        raise StudyError(ErrorCode.INPUT, flag, "target must be strictly less than the baseline value")
    if not exact_quantity(dec, value):
        raise StudyError(ErrorCode.INPUT, flag, "change swallowed by precision/quantization")


def _remote_path(path: Path) -> bool:
    """UNC, double-slash, URI, and ADS forms that are known before stat or open."""
    text = os.fspath(path)
    drive = ntpath.splitdrive(text)[0]
    if drive.startswith(("\\\\", "//")) or text.startswith(("\\\\", "//")):
        return True
    return "://" in text or ":" in text[2:]


def load_pilot(path: Path) -> tuple[bytes, str, StudyDefinition]:
    """Read the frozen pilot once. Network paths and URIs never reach the snapshot reader."""
    if _remote_path(path):
        raise StudyError(ErrorCode.INPUT, "$input", "local file required")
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
