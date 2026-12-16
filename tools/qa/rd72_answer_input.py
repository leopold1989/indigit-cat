"""Strict bounded parser for RD72-G14 answer JSON. Stdlib only. No eval."""

from __future__ import annotations

import json
import math
import re
from typing import Any

MAX_ANSWER_BYTES = 16384
MAX_ASSERTIONS = 32
_TOKEN = re.compile(r"[A-Za-z0-9_-]{1,64}\Z")
_HEX64 = re.compile(r"[0-9a-f]{64}\Z")
ALLOWED_TYPES = frozenset({
    "preferred",
    "saving_W",
    "index_numerical_reproduction",
    "replay_receipt_state",
})
ALLOWED_PREFERRED = frozenset({"lighter", "lower_drag", "tie", "unknown"})
ALLOWED_INDEX = frozenset({"not_checked", "reproduced", "mismatch", "unknown"})
ALLOWED_RECEIPT = frozenset({"reproduced", "mismatch", "unknown"})
_TOP = frozenset({"schema", "study_identity", "index_sha256", "assertions"})


class AnswerInputError(ValueError):
    """Malformed, oversized, or otherwise unusable answer payload."""


def _pairs(pairs: list[tuple[str, Any]]) -> dict:
    seen: set[str] = set()
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in seen:
            raise AnswerInputError(f"duplicate key: {key}")
        seen.add(key)
        out[key] = value
    return out


def _token(value: Any, label: str) -> str:
    if not isinstance(value, str) or _TOKEN.fullmatch(value) is None:
        raise AnswerInputError(f"{label} must be an ASCII identifier")
    return value


def _hex64(value: Any, label: str) -> str:
    if not isinstance(value, str) or _HEX64.fullmatch(value) is None:
        raise AnswerInputError(f"{label} must be 64 lowercase hex characters")
    return value


def _finite(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise AnswerInputError(f"{label} must be a finite number; booleans are not numbers")
    number = float(value)
    if not math.isfinite(number):
        raise AnswerInputError(f"{label} must be finite")
    return number


def _exact_keys(item: dict, entry: dict) -> None:
    extras = set(item) - set(entry) - {"type"}
    if extras:
        raise AnswerInputError("unknown assertion fields: " + ",".join(sorted(extras)))


def _saving(item: dict, entry: dict) -> None:
    entry["scenario_id"] = _token(item.get("scenario_id"), "scenario_id")
    candidate = _token(item.get("candidate_id"), "candidate_id")
    if candidate not in {"lighter", "lower_drag"}:
        raise AnswerInputError("candidate_id must be lighter or lower_drag")
    entry["candidate_id"] = candidate
    if "unit" in item and item["unit"] != "W":
        raise AnswerInputError("unit must be W; other units are rejected")
    if "unit" in item:
        entry["unit"] = "W"
    if "value" not in item:
        raise AnswerInputError("saving_W.value is required")
    if item["value"] is None:
        entry["value"] = None
    else:
        entry["value"] = _finite(item["value"], "saving_W.value")
    if "display_decimals" in item:
        decimals = item["display_decimals"]
        if isinstance(decimals, bool) or not isinstance(decimals, int) or not 0 <= decimals <= 12:
            raise AnswerInputError("display_decimals must be an int from 0 to 12")
        if entry["value"] is None:
            raise AnswerInputError("display rounding requires a finite saving")
        entry["display_decimals"] = decimals


def _replay(item: dict, entry: dict) -> None:
    if "receipt_index" in item:
        index = item["receipt_index"]
        if isinstance(index, bool) or not isinstance(index, int) or index < 0:
            raise AnswerInputError("receipt_index must be a non-negative int")
        entry["receipt_index"] = index
    if "receipt_sha256" in item:
        entry["receipt_sha256"] = _hex64(item["receipt_sha256"], "receipt_sha256")
    value = item.get("value")
    if not isinstance(value, str) or value not in ALLOWED_RECEIPT:
        raise AnswerInputError("replay_receipt_state value not allowed")
    entry["value"] = value


def _one(item: dict, seen: set[str]) -> dict:
    if not isinstance(item, dict):
        raise AnswerInputError("assertion must be an object")
    assertion_id = _token(item.get("id"), "id")
    if assertion_id in seen:
        raise AnswerInputError(f"duplicate assertion id: {assertion_id}")
    seen.add(assertion_id)
    kind = item.get("type")
    if not isinstance(kind, str) or kind not in ALLOWED_TYPES:
        raise AnswerInputError("unknown assertion type")
    entry: dict[str, Any] = {"id": assertion_id, "type": kind}
    if kind == "preferred":
        entry["scenario_id"] = _token(item.get("scenario_id"), "scenario_id")
        value = item.get("value")
        if value not in ALLOWED_PREFERRED:
            raise AnswerInputError("preferred value not allowed")
        entry["value"] = value
    elif kind == "saving_W":
        _saving(item, entry)
    elif kind == "index_numerical_reproduction":
        value = item.get("value")
        if value not in ALLOWED_INDEX:
            raise AnswerInputError("index_numerical_reproduction value not allowed")
        entry["value"] = value
    else:
        _replay(item, entry)
    _exact_keys(item, entry)
    return entry


def parse_answer_text(raw: str) -> dict:
    if len(raw.encode("utf-8")) > MAX_ANSWER_BYTES:
        raise AnswerInputError("answer exceeds byte budget")
    try:
        payload = json.loads(raw, object_pairs_hook=_pairs, parse_constant=lambda name: float("nan"))
    except json.JSONDecodeError as error:
        raise AnswerInputError("invalid JSON") from error
    if not isinstance(payload, dict):
        raise AnswerInputError("answer root must be an object")
    extras = set(payload) - _TOP
    if extras:
        raise AnswerInputError("unknown answer fields: " + ",".join(sorted(extras)))
    if payload.get("schema") != "rd72-answer-check-1":
        raise AnswerInputError("unsupported answer schema")
    assertions = payload.get("assertions")
    if not isinstance(assertions, list) or not assertions or len(assertions) > MAX_ASSERTIONS:
        raise AnswerInputError("assertions must be a non-empty array of at most 32")
    seen: set[str] = set()
    return {
        "schema": "rd72-answer-check-1",
        "study_identity": _hex64(payload.get("study_identity"), "study_identity"),
        "index_sha256": _hex64(payload.get("index_sha256"), "index_sha256"),
        "assertions": [_one(item, seen) for item in assertions],
    }
