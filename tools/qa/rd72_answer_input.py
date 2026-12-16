"""Strict, bounded parsing for RD72 answer-check inputs (stdlib only)."""

from __future__ import annotations

from decimal import Context, Decimal, InvalidOperation
import json
from pathlib import Path
from typing import Any

MAX_ANSWER_BYTES = 16_384
MAX_ASSERTIONS = 32
MAX_STRUCTURE_DEPTH = 32
MAX_SAVING_MAGNITUDE = 10**100
ROOT_KEYS = frozenset({"schema", "study_identity", "index_sha256", "assertions"})
ALLOWED_TYPES = frozenset({
    "preferred",
    "saving_W",
    "index_numerical_reproduction",
    "replay_receipt_state",
})
ALLOWED_PREFERRED = frozenset({"lighter", "lower_drag", "tie", "unknown"})
ALLOWED_INDEX = frozenset({"not_checked", "reproduced", "mismatch", "unknown"})
ALLOWED_RECEIPT = frozenset({"reproduced", "mismatch", "unknown"})
_HEX64 = frozenset("0123456789abcdef")


class AnswerInputError(ValueError):
    """Malformed or oversized answer payload."""


def _reject_dup_keys(pairs: list[tuple[str, Any]]) -> dict:
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in out:
            raise AnswerInputError("duplicate key in answer object")
        out[key] = value
    return out


def _require_str(obj: dict, key: str) -> str:
    value = obj.get(key)
    if not isinstance(value, str) or not value:
        raise AnswerInputError(f"{key} must be a non-empty string")
    return value


def _require_hex64(value: Any, label: str) -> str:
    if not isinstance(value, str) or len(value) != 64 or any(ch not in _HEX64 for ch in value):
        raise AnswerInputError(f"{label} must be 64 lowercase hex")
    return value


def _parse_integer(token: str) -> int:
    try:
        return int(token)
    except ValueError as error:
        raise AnswerInputError("JSON integer exceeds the supported length") from error


def _parse_decimal(token: str) -> Decimal:
    try:
        return Decimal(token, context=Context(traps=[InvalidOperation]))
    except InvalidOperation as error:
        raise AnswerInputError("JSON number is outside the supported decimal range") from error


def _reject_nonfinite(_token: str) -> None:
    raise AnswerInputError("JSON numbers must be finite")


def _require_saving(value: Any) -> int | Decimal:
    if isinstance(value, bool) or not isinstance(value, (int, Decimal)):
        raise AnswerInputError("saving_W.value must be a finite JSON number")
    if not -MAX_SAVING_MAGNITUDE < value < MAX_SAVING_MAGNITUDE:
        raise AnswerInputError("saving_W.value magnitude must be less than 1e100")
    return value


def parse_answer_file(path: Path) -> dict:
    try:
        with path.open("rb", buffering=0) as stream:
            data = stream.read(MAX_ANSWER_BYTES + 1)
    except (OSError, ValueError) as error:
        raise AnswerInputError("cannot read answer file; check the path and permissions") from error
    return parse_answer_bytes(data)


def parse_answer_bytes(data: bytes) -> dict:
    if len(data) > MAX_ANSWER_BYTES:
        raise AnswerInputError("answer exceeds byte budget")
    try:
        raw = data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise AnswerInputError("answer is not valid UTF-8") from error
    return _parse_answer(raw)


def parse_answer_text(raw: str) -> dict:
    try:
        if len(raw) > MAX_ANSWER_BYTES or len(raw.encode("utf-8")) > MAX_ANSWER_BYTES:
            raise AnswerInputError("answer exceeds byte budget")
    except UnicodeEncodeError as error:
        raise AnswerInputError("answer is not valid UTF-8") from error
    return _parse_answer(raw)


def _reject_excessive_structure_depth(raw: str) -> None:
    """Bound container nesting before json.loads (cross-platform; skip string contents)."""
    depth = 0
    index = 0
    length = len(raw)
    while index < length:
        ch = raw[index]
        if ch == '"' :
            index += 1
            while index < length:
                inner = raw[index]
                if inner == "\\":
                    index += 2
                    continue
                if inner == '"':
                    index += 1
                    break
                index += 1
            else:
                return  # let json.loads report the unterminated string
            continue
        if ch in "{[":
            depth += 1
            if depth > MAX_STRUCTURE_DEPTH:
                raise AnswerInputError("answer structure too deep")
        elif ch in "}]":
            if depth:
                depth -= 1
        index += 1


def _parse_answer(raw: str) -> dict:
    _reject_excessive_structure_depth(raw)
    try:
        payload = json.loads(raw, object_pairs_hook=_reject_dup_keys, parse_int=_parse_integer,
                             parse_float=_parse_decimal, parse_constant=_reject_nonfinite)
    except json.JSONDecodeError as error:
        raise AnswerInputError(f"invalid JSON at line {error.lineno}, column {error.colno}") from error
    except RecursionError as error:
        raise AnswerInputError("answer structure too deep") from error
    if not isinstance(payload, dict):
        raise AnswerInputError("answer root must be an object")
    extras = set(payload) - ROOT_KEYS
    missing = ROOT_KEYS - set(payload)
    if extras:
        raise AnswerInputError("unknown root fields; use schema, study_identity, index_sha256 and assertions")
    if missing:
        raise AnswerInputError(f"missing root fields: {sorted(missing)}")
    schema = _require_str(payload, "schema")
    if schema != "rd72-answer-check-1":
        raise AnswerInputError("unsupported answer schema")
    study_identity = _require_hex64(payload.get("study_identity"), "study_identity")
    index_sha256 = _require_hex64(payload.get("index_sha256"), "index_sha256")
    assertions = payload.get("assertions")
    if not isinstance(assertions, list) or not assertions:
        raise AnswerInputError("assertions must be a non-empty array")
    if len(assertions) > MAX_ASSERTIONS:
        raise AnswerInputError("too many assertions")
    parsed = []
    seen_ids: set[str] = set()
    for item in assertions:
        if not isinstance(item, dict):
            raise AnswerInputError("assertion must be an object")
        assertion_id = _require_str(item, "id")
        if assertion_id in seen_ids:
            raise AnswerInputError("duplicate assertion id; use unique ids in assertions")
        seen_ids.add(assertion_id)
        kind = _require_str(item, "type")
        if kind not in ALLOWED_TYPES:
            raise AnswerInputError("unknown assertion type; use a declared rd72-answer-check-1 type")
        entry: dict[str, Any] = {"id": assertion_id, "type": kind}
        if kind == "preferred":
            entry["scenario_id"] = _require_str(item, "scenario_id")
            value = _require_str(item, "value")
            if value not in ALLOWED_PREFERRED:
                raise AnswerInputError("preferred value not allowed")
            entry["value"] = value
        elif kind == "saving_W":
            entry["scenario_id"] = _require_str(item, "scenario_id")
            entry["candidate_id"] = _require_str(item, "candidate_id")
            if entry["candidate_id"] not in {"lighter", "lower_drag"}:
                raise AnswerInputError("candidate_id must be lighter or lower_drag")
            entry["value"] = _require_saving(item.get("value"))
            if "display_decimals" in item:
                decimals = item["display_decimals"]
                if isinstance(decimals, bool) or not isinstance(decimals, int) or not 0 <= decimals <= 12:
                    raise AnswerInputError("display_decimals must be int 0..12")
                entry["display_decimals"] = decimals
        elif kind == "index_numerical_reproduction":
            value = _require_str(item, "value")
            if value not in ALLOWED_INDEX:
                raise AnswerInputError("index_numerical_reproduction value not allowed")
            entry["value"] = value
        else:
            has_index = "receipt_index" in item
            has_sha = "receipt_sha256" in item
            if has_index and has_sha:
                raise AnswerInputError("receipt_index and receipt_sha256 are mutually exclusive")
            if has_sha:
                entry["receipt_sha256"] = _require_hex64(item.get("receipt_sha256"), "receipt_sha256")
            else:
                index = item.get("receipt_index", 0)
                if isinstance(index, bool) or not isinstance(index, int) or index < 0:
                    raise AnswerInputError("receipt_index must be a non-negative int")
                entry["receipt_index"] = index
            value = _require_str(item, "value")
            if value not in ALLOWED_RECEIPT:
                raise AnswerInputError("replay_receipt_state value not allowed")
            entry["value"] = value
        extras = set(item) - entry.keys()
        if extras:
            raise AnswerInputError(f"unknown assertion fields; check the allowed fields for {kind}")
        parsed.append(entry)
    return {
        "schema": schema,
        "study_identity": study_identity,
        "index_sha256": index_sha256,
        "assertions": parsed,
    }
