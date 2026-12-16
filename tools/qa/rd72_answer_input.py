"""Strict, bounded parsing for RD72 answer-check inputs (stdlib only)."""

from __future__ import annotations

import json
import math
from typing import Any

MAX_ANSWER_BYTES = 16_384
MAX_ASSERTIONS = 32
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
    seen: set[str] = set()
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in seen:
            raise AnswerInputError(f"duplicate key: {key}")
        seen.add(key)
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


def _require_finite_number(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise AnswerInputError(f"{label} must be a finite number (bool rejected)")
    if isinstance(value, int) and abs(value) >= 10**100:
        raise AnswerInputError(f"{label} magnitude exceeds bound")
    number = float(value)
    if not math.isfinite(number) or abs(number) >= 1e100:
        raise AnswerInputError(f"{label} must be finite within bound")
    return number


def parse_answer_bytes(data: bytes) -> dict:
    if len(data) > MAX_ANSWER_BYTES:
        raise AnswerInputError("answer exceeds byte budget")
    try:
        raw = data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise AnswerInputError("answer is not valid UTF-8") from error
    return parse_answer_text(raw)


def parse_answer_text(raw: str) -> dict:
    if len(raw.encode("utf-8")) > MAX_ANSWER_BYTES:
        raise AnswerInputError("answer exceeds byte budget")
    try:
        payload = json.loads(raw, object_pairs_hook=_reject_dup_keys)
    except json.JSONDecodeError as error:
        raise AnswerInputError(f"invalid JSON: {error.msg}") from error
    except RecursionError as error:
        raise AnswerInputError("answer structure too deep") from error
    if not isinstance(payload, dict):
        raise AnswerInputError("answer root must be an object")
    extras = set(payload) - ROOT_KEYS
    missing = ROOT_KEYS - set(payload)
    if extras:
        raise AnswerInputError(f"unknown root fields: {sorted(extras)}")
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
            raise AnswerInputError(f"duplicate assertion id: {assertion_id}")
        seen_ids.add(assertion_id)
        kind = _require_str(item, "type")
        if kind not in ALLOWED_TYPES:
            raise AnswerInputError(f"unknown assertion type: {kind}")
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
            entry["value"] = _require_finite_number(item.get("value"), "saving_W.value")
            decimals = item.get("display_decimals")
            if decimals is not None:
                if isinstance(decimals, bool) or not isinstance(decimals, int) or not 0 <= decimals <= 12:
                    raise AnswerInputError("display_decimals must be int 0..12")
                entry["display_decimals"] = decimals
        elif kind == "index_numerical_reproduction":
            value = _require_str(item, "value")
            if value not in ALLOWED_INDEX:
                raise AnswerInputError("index_numerical_reproduction value not allowed")
            entry["value"] = value
        else:
            index = item.get("receipt_index", 0)
            if isinstance(index, bool) or not isinstance(index, int) or index < 0:
                raise AnswerInputError("receipt_index must be a non-negative int")
            entry["receipt_index"] = index
            value = _require_str(item, "value")
            if value not in ALLOWED_RECEIPT:
                raise AnswerInputError("replay_receipt_state value not allowed")
            entry["value"] = value
        allowed = set(entry) | {"type"}
        extras = set(item) - allowed
        if extras:
            raise AnswerInputError(f"unknown assertion fields: {sorted(extras)}")
        parsed.append(entry)
    return {
        "schema": schema,
        "study_identity": study_identity,
        "index_sha256": index_sha256,
        "assertions": parsed,
    }
