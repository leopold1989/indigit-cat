"""Bounded JSON adapter, including path-preserving duplicate-key detection."""

from dataclasses import dataclass
from enum import StrEnum
import hashlib
import json
import math
from pathlib import Path
import re
from typing import Final, assert_never

from .errors import ErrorCode, StudyError
from .schema import ContentHash, Identifier

type JsonValue = str | float | bool | None | list[JsonValue] | dict[str, JsonValue]
type JsonObject = dict[str, JsonValue]
type JsonNode = str | float | bool | None | list[JsonNode] | Pairs
MAX_INPUT_BYTES: Final = 262144
MAX_DEPTH: Final = 16


@dataclass(frozen=True, slots=True)
class Pairs:
    values: tuple[tuple[str, JsonNode], ...]


def _pairs(values: list[tuple[str, JsonNode]]) -> Pairs:
    return Pairs(tuple(values))


def _normalize(value: JsonNode, path: str, allow_empty_strings: bool) -> JsonValue:
    match value:
        case Pairs(values=items):
            result: JsonObject = {}
            for key, child in items:
                text(key, path, 4096)
                child_path = f"{path}.{key}"
                if key in result:
                    raise StudyError(ErrorCode.DUPLICATE, child_path, "duplicate object key")
                result[key] = _normalize(child, child_path, allow_empty_strings)
            return result
        case list() as items:
            return [_normalize(child, f"{path}[{index}]", allow_empty_strings) for index, child in enumerate(items)]
        case bool() | None:
            return value
        case float() as number:
            if not math.isfinite(number):
                raise StudyError(ErrorCode.DOMAIN, path, "finite JSON number required")
            return 0.0 if number == 0 else number
        case str() as string:
            if allow_empty_strings and string == "":
                return string
            return text(string, path, 4096)
        case unreachable:
            assert_never(unreachable)


def read_json(path: Path, *, max_bytes: int = MAX_INPUT_BYTES, allow_empty_strings: bool = False) -> JsonValue:
    try:
        with path.open("rb") as stream:
            data = stream.read(max_bytes + 1)
    except OSError as error:
        raise StudyError(ErrorCode.IO, "$", str(error)) from error
    return parse_json(data, max_bytes=max_bytes, allow_empty_strings=allow_empty_strings)


def parse_json(data: bytes, *, max_bytes: int = MAX_INPUT_BYTES, allow_empty_strings: bool = False) -> JsonValue:
    """Apply the file reader's strict JSON checks to already bounded bytes."""
    if len(data) > max_bytes:
        raise StudyError(ErrorCode.BUDGET, "$", "input exceeds 256 KiB" if max_bytes == MAX_INPUT_BYTES else f"metadata exceeds {max_bytes} bytes")
    try:
        content = data.decode("utf-8")
        depth, quoted, escaped = 0, False, False
        for char in content:
            if quoted:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == '"':
                    quoted = False
            elif char == '"':
                quoted = True
            elif char in "[{":
                depth += 1
                if depth > MAX_DEPTH:
                    raise StudyError(ErrorCode.BUDGET, "$", "JSON nesting exceeds 16")
            elif char in "]}":
                depth -= 1
        decoded: JsonNode = json.loads(content, object_pairs_hook=_pairs, parse_int=float,
                                       parse_float=float, parse_constant=float)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise StudyError(ErrorCode.JSON, "$", str(error)) from error
    return _normalize(decoded, "$", allow_empty_strings)


def object_at(value: JsonValue, path: str) -> JsonObject:
    match value:
        case dict() as record:
            return record
        case str() | float() | bool() | None | list():
            raise StudyError(ErrorCode.INPUT, path, "object required")
        case unreachable:
            assert_never(unreachable)


def fields(value: JsonValue, expected: tuple[str, ...], path: str) -> JsonObject:
    record = object_at(value, path)
    for key in sorted(record):
        if key not in expected:
            raise StudyError(ErrorCode.INPUT, f"{path}.{key}", "unknown field")
    for key in expected:
        if key not in record:
            raise StudyError(ErrorCode.MISSING, f"{path}.{key}", "required field missing")
    return record


def array(value: JsonValue, path: str, maximum: int = 20) -> list[JsonValue]:
    match value:
        case list() as items if len(items) <= maximum:
            return items
        case list() | str() | float() | bool() | None | dict():
            raise StudyError(ErrorCode.INPUT, path, f"array of at most {maximum} items required")
        case unreachable:
            assert_never(unreachable)


def text(value: JsonValue, path: str, maximum: int = 512) -> str:
    match value:
        case str() as string if 0 < len(string) <= maximum:
            try:
                string.encode("utf-8")
            except UnicodeEncodeError as error:
                raise StudyError(ErrorCode.INPUT, path, "valid Unicode required") from error
            return string
        case str() | float() | bool() | None | list() | dict():
            raise StudyError(ErrorCode.INPUT, path, f"nonempty string of at most {maximum} characters required")
        case unreachable:
            assert_never(unreachable)


def identifier(value: JsonValue, path: str) -> Identifier:
    string = text(value, path, 64)
    if re.fullmatch(r"[A-Za-z0-9_-]+", string) is None:
        raise StudyError(ErrorCode.INPUT, path, "ASCII letters, digits, underscore and hyphen required")
    return Identifier(string)


def number(value: JsonValue, path: str) -> float:
    match value:
        case float() as numeric if math.isfinite(numeric):
            return numeric
        case float() | str() | bool() | None | list() | dict():
            raise StudyError(ErrorCode.INPUT, path, "finite JSON number required; booleans are not numbers")
        case unreachable:
            assert_never(unreachable)


def boolean(value: JsonValue, path: str) -> bool:
    match value:
        case bool() as flag:
            return flag
        case float() | str() | None | list() | dict():
            raise StudyError(ErrorCode.INPUT, path, "JSON boolean required")
        case unreachable:
            assert_never(unreachable)


def enum_value[E: StrEnum](value: JsonValue, enum: type[E], path: str) -> E:
    string = text(value, path)
    try:
        return enum(string)
    except ValueError as error:
        raise StudyError(ErrorCode.INPUT, path, "unsupported value: " + string) from error


def canonical(value: JsonValue) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False, separators=(",", ":"))


def identity(value: str) -> ContentHash:
    return ContentHash(hashlib.sha256(value.encode("utf-8")).hexdigest())
