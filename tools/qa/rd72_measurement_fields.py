"""Bounded parser for one RD72 measurement record. Stdlib only."""

from __future__ import annotations

import json
import math
import re
from typing import Any

MAX_BYTES = 8192
SCHEMA_ID = "rd72-measurement-record-1"

class MeasurementInputError(ValueError):
    def __init__(self, code: str, path: str, reason: str) -> None:
        super().__init__(reason)
        self.code = code
        self.path = path
        self.reason = reason


_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE = re.compile(r"(?<!\d)(?:\+?\d[\d\s().-]{8,}\d)(?!\d)")
_VIN = re.compile(r"(?<![A-HJ-NPR-Z0-9])[A-HJ-NPR-Z0-9]{17}(?![A-HJ-NPR-Z0-9])")
_CNID = re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)")
_SECRET = re.compile(r"(?i)(password|passwd|api[_-]?key|secret|bearer\b|token\s*=|身份证)")
_PATH = re.compile(r"(?:[A-Za-z]:\\|/(?:home|Users|root|data|tmp)/)")
_CMD = re.compile(r"`|\$\(|&&|\|\||;")
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,63}")
_KEY = re.compile(r"[A-Za-z0-9_.-]{1,64}")

ENUMS: dict[str, frozenset[str]] = {
    "source": frozenset({"tire_bench", "tire_road", "vehicle_coastdown"}),
    "test": frozenset({"steady", "stepwise_coastdown", "road_measurement", "vehicle_coastdown"}),
    "vf": frozenset({"N", "kN"}),
    "pu": frozenset({"kPa", "Pa", "bar", "psi"}),
    "pc": frozenset({"capped", "regulated"}),
    "tu": frozenset({"C", "K", "F"}),
    "th": frozenset({"steady", "warming", "not_steady"}),
    "su": frozenset({"km/h", "m/s", "mph"}),
    "sk": frozenset({"flat_road", "tire_drum"}),
    "gr": frozenset({"level", "not_level"}),
    "wi": frozenset({"calm", "not_calm"}),
    "fam": frozenset({"crr_dimensionless", "rrc_n_per_kn", "force_n", "vehicle_abc"}),
    "qu": frozenset({"1", "N/kN", "N"}),
    "au": frozenset({"N", "lbf"}),
    "bu": frozenset({"N/(m/s)", "lbf/mph", "N/(km/h)"}),
    "cu": frozenset({"N/(m/s)^2", "lbf/mph^2", "N/(km/h)^2"}),
    "uu": frozenset({
        "1", "N/kN", "N", "lbf", "N/(m/s)", "lbf/mph", "N/(km/h)",
        "N/(m/s)^2", "lbf/mph^2", "N/(km/h)^2",
    }),
}

TREE: dict[str, Any] = {
    "schema": ("const", SCHEMA_ID),
    "record": {"id": "id", "locator": "s"},
    "source_class": "e:source",
    "test_type": "e:test",
    "tire": {"brand": "s", "model": "s", "size_marking": "s", "dot_code": "s"},
    "vertical_force": {"per_tire_value": "n+", "unit": "u:vf"},
    "inflation": {"value": "n+", "unit": "u:pu", "control": "e:pc"},
    "temperature": {"ambient_value": "n*", "tire_value": "n*", "unit": "u:tu", "thermal_state": "e:th"},
    "speed": {"value": "n+", "unit": "u:su"},
    "surface": {"kind": "e:sk", "drum_diameter_m": "n+", "grade": "e:gr", "wind": "e:wi"},
    "quantity": {
        "family": "e:fam",
        "value": "n0",
        "unit": "u:qu",
        "vehicle_abc": {
            "a": "n*", "a_unit": "u:au", "b": "n*", "b_unit": "u:bu", "c": "n*", "c_unit": "u:cu",
        },
    },
    "correction": {"applied": "b", "method": "s"},
    "uncertainty": {"value": "n0", "unit": "u:uu", "note": "s"},
    "purpose": {"calibration": "b", "holdout": "b"},
}


def _pairs(pairs: list[tuple[str, Any]]) -> dict:
    seen: set[str] = set()
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in seen:
            path = f"$.{key}" if _KEY.fullmatch(key) else "$"
            raise MeasurementInputError("duplicate_key", path, "duplicate key rejected")
        seen.add(key)
        out[key] = value
    return out


def _const(_token: str) -> None:
    raise MeasurementInputError("non_finite", "$", "non-finite number rejected")


def _privacy(text: str, path: str) -> None:
    checks = (
        (_EMAIL, "email"),
        (_PHONE, "phone"),
        (_VIN, "vehicle-id"),
        (_CNID, "id-number"),
        (_SECRET, "secret"),
        (_PATH, "local-path"),
    )
    for pattern, label in checks:
        if pattern.search(text):
            raise MeasurementInputError("privacy", path, f"refused {label}-like text; redacted")


def _string(value: Any, path: str, *, ident: bool) -> str:
    if not isinstance(value, str):
        raise MeasurementInputError("bad_type", path, "expected string or null")
    if not value.strip() or len(value) > 200 or any(ord(ch) < 32 for ch in value):
        raise MeasurementInputError("bad_string", path, "string empty, too long, or has controls")
    if _CMD.search(value):
        raise MeasurementInputError("locator_refused", path, "command-like text refused; not executed")
    _privacy(value, path)
    if ident and not _ID.fullmatch(value):
        raise MeasurementInputError("bad_string", path, "id is not a short public token")
    return value


def _number(value: Any, path: str, kind: str) -> int | float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise MeasurementInputError("bad_type", path, "expected a finite number or null; bool rejected")
    if not math.isfinite(value):
        raise MeasurementInputError("non_finite", path, "number is not finite")
    if abs(value) >= 1e12:
        raise MeasurementInputError("out_of_range", path, "number exceeds the accepted magnitude")
    if kind == "n+" and not value > 0:
        raise MeasurementInputError("out_of_range", path, "expected a positive number")
    if kind == "n0" and value < 0:
        raise MeasurementInputError("out_of_range", path, "expected a non-negative number")
    return value


def _token(value: Any, path: str, kind: str) -> str:
    if not isinstance(value, str):
        raise MeasurementInputError("bad_type", path, "expected string or null")
    _privacy(value, path)
    name = kind.split(":", 1)[1]
    if value not in ENUMS[name]:
        code = "bad_unit" if kind.startswith("u:") else "bad_enum"
        raise MeasurementInputError(code, path, "value is not an allowed source token")
    return value


def _walk(spec: Any, value: Any, path: str) -> Any:
    if isinstance(spec, dict):
        if not isinstance(value, dict):
            raise MeasurementInputError("bad_type", path, "expected object")
        if set(value) != set(spec):
            raise MeasurementInputError("unknown_structure", path, "object keys do not match the schema")
        return {key: _walk(spec[key], value[key], f"{path}.{key}") for key in spec}
    if spec[0] == "const":
        if value != spec[1]:
            raise MeasurementInputError("bad_schema", path, "unsupported schema")
        return value
    if value is None:
        return None
    if spec in {"s", "id"}:
        return _string(value, path, ident=spec == "id")
    if spec[0] == "n":
        return _number(value, path, spec)
    if spec == "b":
        if not isinstance(value, bool):
            raise MeasurementInputError("bad_type", path, "expected bool or null")
        return value
    return _token(value, path, spec)


def _kelvin(record: dict) -> None:
    temp = record["temperature"]
    if temp["unit"] != "K":
        return
    for key in ("ambient_value", "tire_value"):
        number = temp[key]
        if number is not None and not number > 0:
            raise MeasurementInputError("out_of_range", f"$.temperature.{key}", "kelvin must be positive")


def parse_record_text(raw: str) -> dict:
    if len(raw.encode("utf-8")) > MAX_BYTES:
        raise MeasurementInputError("oversize", "$input", "input exceeds byte budget")
    try:
        payload = json.loads(raw, object_pairs_hook=_pairs, parse_constant=_const)
    except MeasurementInputError:
        raise
    except json.JSONDecodeError as error:
        raise MeasurementInputError("invalid_json", "$", "invalid JSON") from error
    except RecursionError as error:
        raise MeasurementInputError("unknown_structure", "$", "record structure too deep") from error
    if not isinstance(payload, dict):
        raise MeasurementInputError("unknown_structure", "$", "root must be an object")
    record = _walk(TREE, payload, "$")
    _kelvin(record)
    return record


def parse_record_bytes(data: bytes) -> dict:
    if len(data) > MAX_BYTES:
        raise MeasurementInputError("oversize", "$input", "input exceeds byte budget")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise MeasurementInputError("bad_encoding", "$input", "input is not UTF-8") from error
    return parse_record_text(text)
